# -*- coding: utf-8 -*-
"""
通用工具：彩色输出 / 友好提示 / 模块懒加载 / psutil 依赖引导。

本模块不依赖包内其他模块，是 core 包的最底层（leaf）。
所有其他模块通过 `from core.common import ...` 复用这些工具，
从而在导入 common 时一并完成 psutil 的自动安装引导与 ANSI 初始化。
"""

import os
import sys
import subprocess

# ----------------------------------------------------------------------------
# 依赖管理：优先使用 psutil；缺失时尝试自动安装（需联网）
# ----------------------------------------------------------------------------
try:
    import psutil
except ImportError:
    print("【提示】当前环境缺少 psutil 模块，正在尝试自动安装……")
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet", "psutil"]
        )
        import psutil
        print("【成功】psutil 已安装。")
    except Exception as exc:  # noqa: BLE001
        print(
            "【错误】无法自动安装 psutil，请手动执行：\n"
            f"        {sys.executable} -m pip install psutil\n        原因：{exc}"
        )
        sys.exit(1)


# ----------------------------------------------------------------------------
# 彩色输出
# ----------------------------------------------------------------------------
class C:
    """简单的 ANSI 颜色（Windows 10+ 终端默认可用）。"""

    RESET = "\033[0m"
    BOLD = "\033[1m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    GRAY = "\033[90m"

    # ANSI 转义：清屏并归位光标（替代 os.system("cls"/"clear")，跨终端一致、无 shell 依赖）
    CLEAR_SCREEN = "\033[2J\033[H"


def _enable_color():
    """在 Windows 旧版控制台启用 ANSI 转义（失败时静默降级）。"""
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            kernel32.GetConsoleMode(handle, ctypes.byref(mode))
            kernel32.SetConsoleMode(
                handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING
            )
        except Exception:  # noqa: BLE001
            pass


_enable_color()


def info(msg):
    print(f"{C.CYAN}ℹ {C.RESET}{msg}")


def ok(msg):
    print(f"{C.GREEN}✔ {C.RESET}{msg}")


def warn(msg):
    print(f"{C.YELLOW}⚠ {C.RESET}{msg}")


def err(msg):
    print(f"{C.RED}✘ {C.RESET}{msg}")


def title(msg):
    print(f"\n{C.BOLD}{C.CYAN}{'=' * 60}{C.RESET}")
    print(f"{C.BOLD}{C.CYAN}  {msg}{C.RESET}")
    print(f"{C.BOLD}{C.CYAN}{'=' * 60}{C.RESET}")


def human_size(num):
    """把字节数转换为人类可读的单位。"""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(num) < 1024.0:
            return f"{num:.2f} {unit}"
        num /= 1024.0
    return f"{num:.2f} PB"


def confirm(prompt):
    """要求用户确认，返回 True / False（默认不执行）。

    在无终端 / stdin 关闭的环境（CI、管道、计划任务）中，input() 会抛
    EOFError；此时按「默认不执行」的安全语义返回 False，而非让异常冒泡
    导致进程崩溃。
    """
    while True:
        try:
            ans = input(f"{C.YELLOW}? {C.RESET}{prompt} [y/N]：").strip().lower()
        except EOFError:
            warn("检测到非交互环境（无 stdin），默认按「否」处理，不执行该操作。")
            return False
        if ans in ("y", "yes", "是"):
            return True
        if ans in ("", "n", "no", "否"):
            return False
        print("    请输入 y（是）或 n（否）。")


_import_failed = set()


def _try_import(name, pip_name=None):
    """尝试导入模块；缺失时悄悄 pip 安装一次。失败则缓存并返回 None。"""
    pip_name = pip_name or name
    if name in _import_failed:
        return None
    try:
        return __import__(name)
    except ImportError:
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--quiet", pip_name]
            )
            return __import__(name)
        except Exception:  # noqa: BLE001
            _import_failed.add(name)
            return None
