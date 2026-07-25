# -*- coding: utf-8 -*-
"""
命令行入口模块：参数解析、交互菜单、main 编排。

负责把各业务模块串起来，CLI 语义与历史版本完全一致：
  --monitor / --scan / --startup / --clean / --browser-check
  --schedule <间隔> / --daemon [--remove] / --all / 无参数=交互菜单
依赖：core.common 及各业务模块（monitoring/cleanup/startup/browser/audit/daemon）。
"""

import os
import sys
import getpass
from datetime import datetime

from core.common import C, info, ok, warn, title, confirm
from core.monitoring import (
    scan_resource_hogs,
    save_report,
    monitor_summary,
    monitor_live,
)
from core.cleanup import cleanup_temp_files
from core.startup import detect_startup_items
from core.browser import browser_check
from core.audit import run_scan, prune_old_logs
from core.config import load_config
from core.daemon import (
    daemon_install,
    daemon_remove,
    parse_interval,
    run_schedule_loop,
)

KNOWN_FLAGS = {
    "--scan",
    "--monitor",
    "--startup",
    "--clean",
    "--browser-check",
    "--schedule",
    "--daemon",
    "--all",
    "--dry-run",
}


USAGE = """\
Windows 系统性能检测与优化工具  system_optimizer.py

用法：
  python system_optimizer.py [选项]
  无参数运行则进入交互菜单。

选项：
  --scan                扫描进程资源占用并生成报告 + 写入巡检日志
  --monitor             系统资源实时监控（Ctrl+C 退出）
  --startup             检测开机启动项与建议
  --clean               清理临时文件与缓存（逐项确认）
  --clean --dry-run     预演清理：只统计不删除、不确认、不写审计
  --browser-check       Edge 浏览器私有数据「肥胖度」检查（只读）
  --all                 依次执行 扫描+监控摘要+启动项+浏览器检查+清理
  --schedule <间隔>     临时常驻巡检（如 30m / 2h），进程常驻
  --daemon [--remove]   注册 / 卸载 Windows 每日只读巡检计划任务
  --threshold <MB>      临时文件告警阈值（默认取 config.json）
  --disk-threshold <%>  磁盘占用告警阈值（默认取 config.json）
  --silent              静默模式（抑制交互与弹窗，供计划任务使用）
  -h, --help            显示本帮助并退出

配置：config.json（temp_threshold_mb / disk_alert_percent）；详见 README.md。
"""


def print_usage():
    """打印用法说明（供 --help / -h 使用）。"""
    print(USAGE)


def parse_args(argv):
    opts = set()
    params = {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--silent":
            opts.add("silent")
        elif a == "--remove":
            opts.add("remove")
        elif a == "--schedule":
            params["schedule"] = argv[i + 1] if i + 1 < len(argv) else "30m"
            i += 1
        elif a == "--threshold":
            try:
                params["threshold"] = float(argv[i + 1])
            except (IndexError, ValueError):
                pass
            i += 1
        elif a == "--dry-run":
            opts.add("dry-run")
        elif a == "--disk-threshold":
            try:
                params["disk_threshold"] = float(argv[i + 1])
            except (IndexError, ValueError):
                pass
            i += 1
        else:
            opts.add(a)
        i += 1
    return opts, params


def interactive_menu(threshold, disk_alert_percent=90.0, silent=False, dry_run=False):
    title("Windows 系统性能检测与优化工具")
    info(f"当前用户：{getpass.getuser()}    时间：{datetime.now():%Y-%m-%d %H:%M:%S}")
    info("所有清理/删除操作执行前都会单独确认，默认不会执行。")
    while True:
        print(f"\n{C.BOLD}请选择要执行的操作：{C.RESET}")
        print("  1) 扫描进程并生成报告 + 写入巡检日志")
        print("  2) 清理临时文件与缓存（--clean，逐项确认；可加 --dry-run 预演）")
        print("  3) 检测开机启动项与建议")
        print("  4) 系统资源实时监控（--monitor，Ctrl+C 退出）")
        print("  5) Edge 浏览器私有数据「肥胖度」检查（只读）")
        print("  6) 注册 Windows 任务计划（每日自动只读巡检）")
        print("  7) 卸载 Windows 任务计划")
        print("  8) 临时常驻巡检（--schedule，进程常驻）")
        print("  9) 全部执行（扫描+监控+启动项+浏览器检查+清理）")
        print("  0) 退出")
        try:
            choice = input(f"{C.CYAN}> {C.RESET}").strip()
        except EOFError:
            # 非交互环境（无 stdin / CI / 管道）：优雅退出，等同选择 0
            print()
            ok("检测到非交互环境（无 stdin），已退出交互菜单。")
            break

        if choice == "1":
            _rec, report = run_scan(
                threshold_mb=threshold, disk_alert_percent=disk_alert_percent
            )
            print("\n" + report)
            if confirm("是否将报告另存为 txt 文件？"):
                p = save_report(report)
                ok(f"报告已保存：{p}")
        elif choice == "2":
            cleanup_temp_files(dry_run=dry_run)
        elif choice == "3":
            detect_startup_items()
        elif choice == "4":
            monitor_live()
        elif choice == "5":
            browser_check()
        elif choice == "6":
            daemon_install()
        elif choice == "7":
            daemon_remove()
        elif choice == "8":
            iv = input("请输入巡检间隔（如 30m / 2h，默认 30m）：").strip() or "30m"
            run_schedule_loop(parse_interval(iv), threshold)
        elif choice == "9":
            _rec, report = run_scan(
                threshold_mb=threshold,
                silent=silent,
                disk_alert_percent=disk_alert_percent,
            )
            print("\n" + report)
            p = save_report(report)
            ok(f"报告已保存：{p}")
            monitor_summary()
            detect_startup_items()
            browser_check()
            cleanup_temp_files(dry_run=dry_run)
        elif choice == "0":
            ok("已退出。感谢使用！")
            break
        else:
            warn("输入无效，请输入 0-9 之间的数字。")


def main():
    # --help / -h 优先处理：先于平台检查，任何环境都能查看用法后干净退出
    if "--help" in sys.argv[1:] or "-h" in sys.argv[1:]:
        print_usage()
        return

    if os.name != "nt":
        from core.common import err

        err("本脚本仅兼容 Windows 系统。当前系统不是 Windows，已终止。")
        sys.exit(1)

    opts, params = parse_args(sys.argv[1:])
    # 配置外置：以 config.json 为默认，CLI 参数覆盖
    cfg = load_config()
    threshold = params.get("threshold", cfg["temp_threshold_mb"])
    disk_alert_percent = params.get("disk_threshold", cfg["disk_alert_percent"])
    silent = "silent" in opts
    dry_run = "dry-run" in opts

    # 启动时执行日志生命周期维护：清理超过 30 天的旧巡检日志（动作记入审计日志）
    prune_old_logs(days=30, silent=silent)

    if opts & KNOWN_FLAGS:
        if "--daemon" in opts:
            if "remove" in opts:
                daemon_remove()
            else:
                daemon_install()
            return
        if "--schedule" in opts:
            run_schedule_loop(
                parse_interval(params.get("schedule", "30m")),
                threshold,
                disk_alert_percent,
            )
            return
        if "--scan" in opts:
            _rec, report = run_scan(
                threshold_mb=threshold,
                silent=silent,
                disk_alert_percent=disk_alert_percent,
            )
            if not silent:
                print("\n" + report)
                if confirm("是否将报告另存为 txt 文件？"):
                    p = save_report(report)
                    ok(f"报告已保存：{p}")
            return
        if "--monitor" in opts:
            monitor_live()
            return
        if "--startup" in opts:
            detect_startup_items()
            return
        if "--clean" in opts:
            cleanup_temp_files(dry_run=dry_run)
            return
        if "--browser-check" in opts:
            browser_check()
            return
        if "--all" in opts:
            _rec, report = run_scan(
                threshold_mb=threshold,
                silent=silent,
                disk_alert_percent=disk_alert_percent,
            )
            if not silent:
                print("\n" + report)
                p = save_report(report)
                ok(f"报告已保存：{p}")
            monitor_summary()
            detect_startup_items()
            browser_check()
            cleanup_temp_files(dry_run=dry_run)
            return

    interactive_menu(threshold, disk_alert_percent, silent, dry_run)
