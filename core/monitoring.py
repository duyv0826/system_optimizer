# -*- coding: utf-8 -*-
"""
监控模块（只读）：进程扫描、资源监控渲染、磁盘统计。

依赖：core.common（提示/颜色/尺寸）、psutil。
不依赖包内其他业务模块，是 core 的叶子之一。
"""

import os
import sys
import time
from collections import deque
from datetime import datetime

import psutil
from core.common import C, info, ok, warn, title, human_size, confirm


# ----------------------------------------------------------------------------
# 功能 1：扫描高资源占用进程并生成报告（只读）
# ----------------------------------------------------------------------------
def scan_resource_hogs(cpu_threshold=10.0, mem_threshold=5.0, top_n=10, silent=False):
    """
    扫描当前占用 CPU / 内存较高的进程。
    cpu_threshold / mem_threshold 为“百分比”阈值，仅用于标记“偏高”。
    返回 (by_cpu, by_mem, report_text)。
    """
    if not silent:
        info("正在采集进程快照（需要几秒以统计 CPU 占用）……")
    psutil.cpu_percent(interval=None)
    time.sleep(1.5)

    procs = []
    for p in psutil.process_iter(
        ["pid", "name", "username", "cpu_percent", "memory_percent", "memory_info"]
    ):
        try:
            with p.oneshot():
                cpu = p.info["cpu_percent"]
                mem = p.info["memory_percent"] or 0.0
                rss = (p.info["memory_info"].rss if p.info["memory_info"] else 0)
                procs.append(
                    {
                        "pid": p.info["pid"],
                        "name": p.info["name"] or "未知",
                        "user": p.info["username"] or "未知",
                        "cpu": cpu if cpu is not None else 0.0,
                        "mem": mem,
                        "rss": rss,
                    }
                )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    by_cpu = sorted(procs, key=lambda x: x["cpu"], reverse=True)[:top_n]
    by_mem = sorted(procs, key=lambda x: x["rss"], reverse=True)[:top_n]

    lines = []
    lines.append("【CPU 占用 Top %d】" % top_n)
    lines.append(f"{'PID':>8}  {'进程名':<22} {'CPU%':>7}  {'用户':<20}")
    for r in by_cpu:
        flag = " ⚠偏高" if r["cpu"] >= cpu_threshold else ""
        lines.append(
            f"{r['pid']:>8}  {r['name'][:22]:<22} {r['cpu']:>6.1f}%  {r['user'][:20]:<20}{flag}"
        )

    lines.append("")
    lines.append("【内存占用 Top %d】（按物理内存 RSS）" % top_n)
    lines.append(f"{'PID':>8}  {'进程名':<22} {'内存%':>7}  {'RSS':>10}")
    for r in by_mem:
        flag = " ⚠偏高" if r["mem"] >= mem_threshold else ""
        lines.append(
            f"{r['pid']:>8}  {r['name'][:22]:<22} {r['mem']:>6.1f}%  {human_size(r['rss']):>10}{flag}"
        )

    return by_cpu, by_mem, "\n".join(lines)


def save_report(report_text):
    """将报告保存到当前目录的 txt 文件，返回路径。"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(os.getcwd(), f"性能报告_{ts}.txt")
    header = (
        f"Windows 系统性能报告\n生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}\n"
        f"{'=' * 60}\n\n"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + report_text + "\n")
    return path


# ----------------------------------------------------------------------------
# 功能 4：监控 CPU / 内存 / 磁盘（实时刷新 / 一次性）
# ----------------------------------------------------------------------------
def clear_screen():
    # 使用 ANSI 转义清屏（无需 shell 调用，跨终端一致，无 os.system 闪烁/依赖）
    sys.stdout.write(C.CLEAR_SCREEN)
    sys.stdout.flush()


# ----------------------------------------------------------------------------
# 可视化增强：CPU 趋势 sparkline 与状态行
# ----------------------------------------------------------------------------
# CPU 均值采样环形缓冲（近 30 次），用于趋势 sparkline 渲染。
CPU_HISTORY = deque(maxlen=30)

# sparkline 用的 8 级 Unicode 方块（由低到高）
_SPARK_CHARS = "▁▂▃▄▅▆▇█"


def sparkline(values, min_v=0.0, max_v=100.0):
    """把数值序列渲染为 ASCII/Unicode sparkline 趋势条。

    纯函数：空序列返回空串；越界值自动 clamp 到 [min_v, max_v]。
    用于终端下直观展示 CPU 等指标的短期走势，无需额外图形依赖。
    """
    if not values:
        return ""
    if max_v <= min_v:
        max_v = min_v + 1.0
    out = []
    span = max_v - min_v
    levels = len(_SPARK_CHARS) - 1
    for v in values:
        v = max(min_v, min(max_v, v))
        idx = int(round((v - min_v) / span * levels))
        idx = max(0, min(levels, idx))
        out.append(_SPARK_CHARS[idx])
    return "".join(out)


def _status_level(cpu_avg, mem_pct, disk_pcts):
    """根据各资源占用返回 (状态标签, 颜色码)。

    规则：任一资源 > 严重阈值(CPU/内存 85、磁盘 90) -> "严重"(红)；
    否则任一 > 注意阈值(CPU/内存 70、磁盘 75) -> "注意"(黄)；
    否则 -> "正常"(绿)。供监控状态行收敛分散的 ⚠ 提示。
    """
    severe = False
    notice = False
    if cpu_avg > 85 or mem_pct > 85 or any(p > 90 for p in disk_pcts):
        severe = True
    elif cpu_avg > 70 or mem_pct > 70 or any(p > 75 for p in disk_pcts):
        notice = True
    if severe:
        return ("严重", C.RED)
    if notice:
        return ("注意", C.YELLOW)
    return ("正常", C.GREEN)


def _render_monitor():
    cpu_per_core = psutil.cpu_percent(interval=1.0, percpu=True)
    cpu_avg = sum(cpu_per_core) / len(cpu_per_core)
    vm = psutil.virtual_memory()
    sm = psutil.swap_memory()

    disks = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            du = psutil.disk_usage(part.mountpoint)
        except PermissionError:
            continue
        disks.append((part.mountpoint, du))

    # ---- 状态行（顶部总览，收敛分散的 ⚠）----
    disk_pcts = [d.used / d.total * 100 for _, d in disks]
    label, color = _status_level(cpu_avg, vm.percent, disk_pcts)
    flag_bits = []
    if cpu_avg > 85:
        flag_bits.append(f"CPU {cpu_avg:.0f}%")
    elif cpu_avg > 70:
        flag_bits.append(f"CPU {cpu_avg:.0f}%")
    if vm.percent > 85:
        flag_bits.append(f"内存 {vm.percent:.0f}%")
    elif vm.percent > 70:
        flag_bits.append(f"内存 {vm.percent:.0f}%")
    for mp, d in disks:
        p = d.used / d.total * 100
        if p > 90:
            flag_bits.append(f"磁盘 {mp} {p:.0f}%")
        elif p > 75:
            flag_bits.append(f"磁盘 {mp} {p:.0f}%")
    status_line = f"{color}●{C.RESET} 状态：{color}{label}{C.RESET}"
    if flag_bits:
        status_line += f"  触发项：{color}{'、'.join(flag_bits)}{C.RESET}"
    print(status_line)

    # ---- CPU ----
    print(
        f"ℹ CPU 平均占用：{C.BOLD}{cpu_avg:.1f}%{C.RESET}"
        f"（逻辑核心 {len(cpu_per_core)} 个）"
        + (f"  {C.RED}⚠ 负载偏高{C.RESET}" if cpu_avg > 85 else "")
    )
    CPU_HISTORY.append(cpu_avg)
    trend = sparkline(list(CPU_HISTORY))
    print(f"    CPU 趋势：{C.CYAN}{trend}{C.RESET}  (近 {len(CPU_HISTORY)} 次采样)")
    for i, c in enumerate(cpu_per_core):
        print(f"    核心 {i:>2}: {_bar(c, warn_at=90)} {c:5.1f}%")

    # ---- 内存 ----
    print()
    flag = C.YELLOW + "⚠ " if vm.percent > 85 else "ℹ "
    print(
        f"{flag}内存占用：{vm.used / vm.total * 100:.1f}%  "
        f"（{human_size(vm.used)} / {human_size(vm.total)}）{C.RESET}"
    )
    print(f"    {_bar(vm.percent, warn_at=85)}")
    if vm.available and vm.total:
        print(f"    可用内存：{human_size(vm.available)}")

    if sm.total:
        print()
        print(
            f"ℹ 虚拟内存(页面文件)：{sm.used / sm.total * 100:.1f}%  "
            f"（{human_size(sm.used)} / {human_size(sm.total)}）"
        )

    # ---- 磁盘 ----
    print()
    info("磁盘使用情况：")
    for mp, d in disks:
        used_pct = d.used / d.total * 100
        print(
            f"    {mp:<4} {_bar(used_pct, warn_at=90)} "
            f"{used_pct:5.1f}%  （{human_size(d.used)} / {human_size(d.total)}）"
        )

    # ---- 告警 ----
    print()
    if cpu_avg > 85:
        warn("CPU 负载较高，可结束高占用进程以缓解卡顿。")
    if vm.percent > 85:
        warn("内存接近耗尽，建议关闭不用的程序或增加内存。")
    for mp, d in disks:
        if d.used / d.total * 100 > 90:
            warn(f"磁盘 {mp} 空间严重不足，请尽快清理。")


def monitor_summary():
    title("系统资源实时摘要")
    _render_monitor()


def monitor_live(interval=1.5):
    """动态刷新显示系统资源（供 --monitor 使用），Ctrl+C 退出。"""
    try:
        while True:
            clear_screen()
            title("系统资源实时监控（动态刷新 · 按 Ctrl+C 退出）")
            _render_monitor()
            print(f"\n{C.GRAY}（每 {interval} 秒刷新，按 Ctrl+C 停止）{C.RESET}")
            time.sleep(interval)
    except KeyboardInterrupt:
        clear_screen()
        ok("已停止实时监控。")


def _bar(pct, warn_at=85, color=None):
    """20 格进度条（▰ 实心 / ▱ 空心），超阈值标红并加 ⚠。"""
    filled = int(pct / 100 * 20)
    filled = max(0, min(20, filled))
    if color is None:
        color = (
            C.RED
            if pct > warn_at
            else (C.YELLOW if pct > warn_at * 0.8 else C.GREEN)
        )
    marker = f" {C.RED}⚠{C.RESET}" if pct > warn_at else ""
    return f"[{color}{'▰' * filled}{C.RESET}{'▱' * (20 - filled)}{marker}]"


def collect_disk_stats():
    """返回各磁盘分区占用统计列表（MB / 百分比）。"""
    stats = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            du = psutil.disk_usage(part.mountpoint)
        except PermissionError:
            continue
        stats.append(
            {
                "mountpoint": part.mountpoint,
                "used_mb": round(du.used / 1024 / 1024, 2),
                "total_mb": round(du.total / 1024 / 1024, 2),
                "percent": round(du.used / du.total * 100, 1),
            }
        )
    return stats
