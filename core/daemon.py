# -*- coding: utf-8 -*-
"""
定时调度模块：Windows 任务计划程序注册/卸载、进程常驻巡检循环。

写操作边界：
  • daemon_install -> schtasks /create（列表传参 + 路径双引号包裹，防注入），结果写审计
  • daemon_remove  -> 先 confirm()（默认取消），再 schtasks /delete，结果写审计
依赖：core.common、core.audit(_write_audit / run_scan)。
"""

import os
import sys
import time
import subprocess
from datetime import datetime

from core.common import info, ok, warn, err, confirm, _try_import
from core.audit import _write_audit, run_scan

TASK_NAME = "SystemOptimizerDailyScan"


def daemon_install():
    py = sys.executable
    # 注册入口必须是用户实际运行的启动器（system_optimizer.py），
    # 而非 core/daemon.py 自身，故取 sys.argv[0] 并经 abspath 规范化。
    script = os.path.abspath(sys.argv[0])
    workdir = os.path.dirname(script)  # 项目根目录：计划任务从项目目录运行，config.json 方可被读取
    # 每个含空格/中文的路径单独用双引号包裹（"\{path\}" 形式），再以列表传参，
    # 交由 subprocess 完成命令行转义，避免 os.system 拼接导致注入或解析错误。
    cmd = '"{}" "{}" --scan --silent'.format(py, script)
    info(f"将通过 schtasks 注册每日任务「{TASK_NAME}」：")
    info(f"  命令：{cmd}")
    info(f"  工作目录：{workdir}（读取 config.json 以应用外置阈值）")
    warn("注册任务计划程序可能需要管理员权限；若失败请右键「以管理员身份运行」。")
    try:
        subprocess.check_call(
            [
                "schtasks",
                "/create",
                "/tn",
                TASK_NAME,
                "/tr",
                cmd,
                "/sc",
                "daily",
                "/st",
                "09:00",
                "/c",
                workdir,
                "/f",
            ]
        )
        ok(f"任务「{TASK_NAME}」已注册，每日 09:00 自动执行只读巡检。")
        _write_audit(
            {
                "event": "daemon_install",
                "time": datetime.now().isoformat(timespec="seconds"),
                "task_name": TASK_NAME,
                "command": cmd,
                "result": "installed",
            }
        )
        info("卸载方式：本脚本加 --daemon --remove，或在任务计划程序中手动删除。")
    except subprocess.CalledProcessError as e:
        err(f"注册任务失败（返回码 {e.returncode}）。请尝试以管理员身份运行。")
        _write_audit(
            {
                "event": "daemon_install",
                "time": datetime.now().isoformat(timespec="seconds"),
                "task_name": TASK_NAME,
                "result": "failed",
                "returncode": e.returncode,
            }
        )


def daemon_remove():
    if not confirm(
        f"确认卸载任务计划程序任务「{TASK_NAME}」吗？"
        f"（此操作不可逆，将停止每日自动只读巡检）"
    ):
        info("已取消卸载，任务保持不变。")
        _write_audit(
            {
                "event": "daemon_remove",
                "time": datetime.now().isoformat(timespec="seconds"),
                "task_name": TASK_NAME,
                "result": "cancelled",
            }
        )
        return
    info(f"正在卸载任务「{TASK_NAME}」……")
    try:
        subprocess.check_call(["schtasks", "/delete", "/tn", TASK_NAME, "/f"])
        ok(f"任务「{TASK_NAME}」已卸载。")
        _write_audit(
            {
                "event": "daemon_remove",
                "time": datetime.now().isoformat(timespec="seconds"),
                "task_name": TASK_NAME,
                "result": "removed",
            }
        )
    except subprocess.CalledProcessError:
        err("删除失败，任务可能不存在或需要管理员权限。")
        _write_audit(
            {
                "event": "daemon_remove",
                "time": datetime.now().isoformat(timespec="seconds"),
                "task_name": TASK_NAME,
                "result": "failed",
            }
        )


def parse_interval(s):
    """把 '30m'/'2h'/'1d'/数字 解析为分钟数，默认 30。"""
    s = (s or "30m").strip().lower()
    try:
        if s.endswith("m"):
            return int(s[:-1])
        if s.endswith("h"):
            return int(s[:-1]) * 60
        if s.endswith("d"):
            return int(s[:-1]) * 1440
        return int(s)
    except ValueError:
        return 30


def run_schedule_loop(interval_min, threshold_mb, disk_alert_percent=90.0):
    """进程常驻巡检循环（临时测试用），依赖 schedule 库。"""
    schedule = _try_import("schedule", "schedule")
    if schedule is None:
        err("无法安装 schedule 库，--schedule 模式不可用。")
        return
    info(f"进程常驻巡检已启动，每 {interval_min} 分钟扫描一次（Ctrl+C 退出）。")

    def job():
        try:
            run_scan(
                threshold_mb=threshold_mb,
                silent=True,
                disk_alert_percent=disk_alert_percent,
            )
            ok(f"[{datetime.now():%H:%M:%S}] 巡检完成，记录已写入日志。")
        except Exception as e:  # noqa: BLE001
            err(f"巡检出错：{e}")

    job()
    schedule.every(interval_min).minutes.do(job)
    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        ok("已停止常驻巡检。")
