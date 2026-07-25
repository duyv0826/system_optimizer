# -*- coding: utf-8 -*-
"""
清理模块：临时目录收集、目录大小估算、安全清理（写操作需确认）。

设计原则：
  • dir_size 仅做只读字节统计，使用 os.scandir + 显式栈递归，跳过符号链接。
  • cleanup_temp_files 的删除操作均在逐项 confirm()（默认否）之下，仅删文件保留目录。
依赖：core.common。estimate_temp_usage 与 cleanup_temp_files 为内部工具，供 audit/cli 复用。
"""

import os
from collections import deque

from core.common import title, warn, ok, info, human_size, confirm, C


# ----------------------------------------------------------------------------
# 功能 2：清理临时文件与系统缓存（执行前确认）
# ----------------------------------------------------------------------------
def collect_temp_targets():
    """
    收集可清理的临时目录（仅用户/系统临时与常见缓存，不碰系统关键目录）。
    返回 [(label, path, exists)]。
    """
    targets = []

    for env in ("TEMP", "TMP"):
        p = os.environ.get(env)
        if p:
            targets.append(("用户临时目录 (%s)" % env, p))

    windir = os.environ.get("WINDIR", r"C:\Windows")
    targets.append(("系统临时目录", os.path.join(windir, "Temp")))
    targets.append(("预读取缓存(Prefetch)", os.path.join(windir, "Prefetch")))

    local = os.environ.get("LOCALAPPDATA")
    if local:
        # 仅针对浏览器 Cache 目录，不触碰 Cookies / 历史等隐私数据
        targets.append(
            (
                "Edge 浏览器缓存",
                os.path.join(local, "Microsoft", "Edge", "User Data", "Default", "Cache"),
            )
        )
        targets.append(("Steam 下载缓存", os.path.join(local, "Steam", "htmlcache")))

    seen = set()
    result = []
    for label, path in targets:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        result.append((label, path, os.path.exists(path)))
    return result


# 目录估算的异常收集器（有界，避免刷屏；可经 get_dir_size_errors() 读取/审计）
_DIR_SIZE_ERRORS = deque(maxlen=200)


def default_dir_error(path, exc):
    """目录遍历异常默认记录：有界收集，安全跳过，不污染 stdout。"""
    _DIR_SIZE_ERRORS.append({"path": path, "error": type(exc).__name__})


def get_dir_size_errors():
    """返回本次进程内目录遍历跳过的异常清单（供审计/排查）。"""
    return list(_DIR_SIZE_ERRORS)


def clear_dir_size_errors():
    """清空异常收集器（建议在每次独立扫描前调用，避免跨扫描累积）。"""
    _DIR_SIZE_ERRORS.clear()


def dir_size(path, max_files=20000, on_error=default_dir_error):
    """估算目录大小（限制遍历文件数，避免长时间卡顿）。
    使用 os.scandir + 显式栈递归以降低系统调用开销；自动跳过符号链接防止循环引用；
    对权限不足/路径不存在/非目录等异常安全捕获，并经由 on_error 回调记录后跳过。
    返回 (total_bytes, file_count, truncated)。

    注意（Windows junction point）：entry.is_symlink() 对目录 junction point
    （如 C:\\Users\\All Users）返回 False，is_dir() 返回 True，仍会被遍历进入。
    当前扫描目标仅为 Temp/Cache 等用户级目录，极少遇到 junction，风险可忽略；
    若后续扩展到全盘扫描，建议在递归前增加 `os.path.islink(entry.path)` 二次校验。
    """
    total = 0
    count = 0
    truncated = False
    if not os.path.exists(path):
        return total, count, truncated
    stack = [path]
    while stack and not truncated:
        p = stack.pop()
        try:
            with os.scandir(p) as it:
                for entry in it:
                    if count >= max_files:
                        truncated = True
                        break
                    try:
                        if entry.is_symlink():
                            continue  # 跳过符号链接，防止循环引用与重复计数
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                            count += 1
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                    except (OSError, PermissionError, FileNotFoundError) as e:
                        if callable(on_error):
                            on_error(entry.path, e)
                        continue
        except (OSError, PermissionError, FileNotFoundError) as e:
            if callable(on_error):
                on_error(p, e)
    return total, count, truncated


def _preview_dir(path, max_samples=10, max_files=20000):
    """只读预演：遍历 path，返回 (total_bytes, file_count, sample_paths, truncated)。不删除、不询问。

    用于 --clean --dry-run：在真实清理前展示「将删除哪些文件、释放多少空间」的预览。
    对权限不足/符号链接/缺失项安全跳过，避免刷屏或异常中断。
    """
    total = 0
    count = 0
    samples = []
    truncated = False
    if not os.path.exists(path):
        return total, count, samples, truncated
    try:
        for root, _dirs, files in os.walk(path, topdown=False, onerror=lambda e: None):
            for name in files:
                if count >= max_files:
                    truncated = True
                    break
                fp = os.path.join(root, name)
                try:
                    if os.path.islink(fp):
                        continue  # 跳过符号链接，避免重复计入
                    sz = os.path.getsize(fp)
                except (OSError, PermissionError, FileNotFoundError):
                    continue
                total += sz
                count += 1
                if len(samples) < max_samples:
                    samples.append(fp)
            if count >= max_files:
                truncated = True
                break
    except (OSError, PermissionError):
        pass
    return total, count, samples, truncated


def cleanup_temp_files(dry_run=False):
    """清理临时文件：先统计展示，执行前逐项确认（dry_run 时仅预览不删）。

    dry_run=True（--clean --dry-run）：只读遍历统计文件数/总大小/样例路径并输出预览，
    不调用 confirm()、不删除任何文件，也不写审计——纯预演。
    真实清理仅删文件、保留目录结构，且经逐项 confirm() 守护。
    """
    targets = collect_temp_targets()
    mode = " [预演模式 --dry-run，不实际删除]" if dry_run else ""
    title(f"临时文件与缓存清理（--clean）{mode}")
    warn("以下目录仅清理其中的临时/缓存文件，不会删除目录本身。")
    if dry_run:
        warn("预演模式：仅展示将要删除的内容，不会询问、不会删除任何文件。")
    else:
        warn("清理前会逐项询问确认；误删文件可能无法恢复，请谨慎选择。")

    total_reclaimed = 0
    any_found = False
    for label, path, exists in targets:
        if not exists:
            info(f"{label}: 目录不存在，跳过。")
            continue
        if dry_run:
            size, count, samples, truncated = _preview_dir(path)
            if size == 0:
                continue
            any_found = True
            more = "（文件较多，预览已截断）" if truncated else ""
            print(
                f"\n  {C.BOLD}{label}{C.RESET}\n"
                f"    路径：{path}\n"
                f"    预计删除：{C.YELLOW}{human_size(size)}{C.RESET}  "
                f"约 {count} 个文件 {more}"
            )
            info(f"[预演] 「{label}」将删除 {count} 个文件，释放 {human_size(size)}（不实际删除）。")
            for s in samples:
                info(f"     · {s}")
            if count > len(samples):
                info(f"     · …等共 {count} 个文件")
            total_reclaimed += size
            continue
        # 真实清理路径
        size, count, truncated = dir_size(path)
        if size == 0:
            continue
        any_found = True
        more = "（估算，文件较多已截断）" if truncated else ""
        print(
            f"\n  {C.BOLD}{label}{C.RESET}\n"
            f"    路径：{path}\n"
            f"    占用：{C.YELLOW}{human_size(size)}{C.RESET}  "
            f"约 {count} 个文件 {more}"
        )
        if confirm(f"是否清理「{label}」？"):
            deleted = 0
            freed = 0
            for root, _dirs, files in os.walk(path, topdown=False):
                for name in files:
                    fp = os.path.join(root, name)
                    try:
                        sz = os.path.getsize(fp)
                        os.remove(fp)
                        deleted += 1
                        freed += sz
                    except (OSError, FileNotFoundError, PermissionError):
                        continue
                if root != path:
                    try:
                        if not os.listdir(root):
                            os.rmdir(root)
                    except (OSError, PermissionError):
                        continue
            total_reclaimed += freed
            ok(f"已清理 {deleted} 个文件，释放 {human_size(freed)}。")
        else:
            info(f"已跳过「{label}」。")

    if not any_found:
        if dry_run:
            ok("预演完成：未发现可清理的临时文件。")
        else:
            ok("未发现可清理的临时文件，系统已经很干净。")
    elif dry_run:
        print()
        ok(
            f"预演完成：若确认执行，可释放约 {C.GREEN}{human_size(total_reclaimed)}{C.RESET} "
            f"磁盘空间（未实际删除任何文件）。"
        )
    else:
        print()
        ok(f"本次共释放约 {C.GREEN}{human_size(total_reclaimed)}{C.RESET} 磁盘空间。")


def estimate_temp_usage():
    """估算各临时目录占用（MB）与合计。供 run_scan 生成告警使用。"""
    usage = {}
    total = 0
    for label, path, exists in collect_temp_targets():
        if not exists:
            continue
        size, count, _ = dir_size(path)
        usage[label] = {"mb": round(size / 1024 / 1024, 2), "files": count}
        total += size
    return usage, round(total / 1024 / 1024, 2)
