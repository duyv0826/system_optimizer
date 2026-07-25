# -*- coding: utf-8 -*-
"""
审计与日志模块：巡检 JSONL 写入、审计日志、阈值告警、run_scan 编排。

写操作边界：
  • write_scan_log    -> logs/scan_YYYYMMDD.jsonl（JSON Lines，逐行追加）
  • _write_audit      -> logs/maintenance.jsonl（所有写/删/注册动作的可追溯记录）
  • send_toast        -> 超阈值时弹 Windows Toast（silent 模式跳过模态框并写审计）
依赖：core.common、core.monitoring(scan_resource_hogs/collect_disk_stats)、core.cleanup(estimate_temp_usage)。
"""

import os
import json
import getpass
from datetime import datetime

from core.common import info, ok, warn, err, _try_import
from core.monitoring import scan_resource_hogs, collect_disk_stats
from core.cleanup import estimate_temp_usage


def write_scan_log(record):
    """将一条巡检记录以 JSON Lines 追加写入 logs/scan_YYYYMMDD.jsonl。"""
    log_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(log_dir, exist_ok=True)
    path = os.path.join(log_dir, f"scan_{datetime.now():%Y%m%d}.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def _write_audit(record):
    """将一次写操作（如日志清理、任务计划注册/卸载）记入审计日志。
    写入 logs/maintenance.jsonl（与 scan_*.jsonl 分开，避免被自身清理策略误删）。
    """
    log_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(log_dir, exist_ok=True)
    path = os.path.join(log_dir, "maintenance.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def prune_old_logs(days=30, silent=False):
    """清理超过 days 天的 logs/scan_*.jsonl 巡检日志（仅删除过期文件）。
    清理动作本身写入审计日志 maintenance.jsonl，保证可追溯。
    返回被删除的文件名列表。
    """
    import time as _time

    log_dir = os.path.join(os.getcwd(), "logs")
    if not os.path.isdir(log_dir):
        return []
    now = _time.time()
    cutoff = now - days * 86400
    deleted = []
    for fn in os.listdir(log_dir):
        if not (fn.startswith("scan_") and fn.endswith(".jsonl")):
            continue
        fp = os.path.join(log_dir, fn)
        try:
            if os.path.getmtime(fp) < cutoff:
                os.remove(fp)
                deleted.append(fn)
        except OSError:
            continue
    if deleted:
        _write_audit(
            {
                "event": "prune_old_logs",
                "time": datetime.now().isoformat(timespec="seconds"),
                "days": days,
                "deleted": deleted,
            }
        )
        if not silent:
            info(
                f"已清理 {len(deleted)} 个超过 {days} 天的旧巡检日志：{', '.join(deleted)}"
            )
    return deleted


# ----------------------------------------------------------------------------
# Toast 后端注册表：统一管理各平台后端标识符与审计字段映射
# ----------------------------------------------------------------------------
# 后端 key -> 元数据；label 用于审计/展示，platform 标注适用平台，kind 区分 GUI/兜底。
# 新增后端只需在此登记，send_toast 的审计字段会自动带上对应映射，保证可追溯性。
TOAST_BACKENDS = {
    "winotify":   {"label": "Winotify (Win11 原生)",        "platform": "windows", "kind": "gui"},
    "win10toast": {"label": "Win10Toast (Win10 兼容)",      "platform": "windows", "kind": "gui"},
    "ctypes":     {"label": "ctypes MessageBoxW (零依赖兜底)", "platform": "windows", "kind": "fallback"},
}

# 触发抑制审计时，逐层尝试的 GUI 后端顺序（不含 ctypes，ctypes 为最终公共回退）。
TOAST_GUI_BACKENDS = ("winotify", "win10toast")


def _audit_toast(event, title, msg, backend_tried, backend_used=None, reason=None):
    """写入一条 toast 审计记录（统一字段映射，保证各后端可追溯）。"""
    rec = {
        "event": event,
        "time": datetime.now().isoformat(timespec="seconds"),
        "title": title,
        "msg": msg,
        "backend_tried": list(backend_tried),
    }
    if backend_used is not None:
        rec["backend_used"] = backend_used
        rec["backend_label"] = TOAST_BACKENDS.get(backend_used, {}).get("label", backend_used)
    if reason is not None:
        rec["reason"] = reason
    _write_audit(rec)


def send_toast(title, msg, silent=False):
    """弹出 Windows Toast 通知：winotify → win10toast → ctypes 兜底。
    silent=True 时（后台/守护模式）跳过会阻塞 UI 的 MessageBoxW 模态框，
    并写入审计日志，避免 schtasks 因等待进程退出而卡死调度。

    返回实际生效的后端 key（'winotify' / 'win10toast' / 'ctypes'）；
    silent 模式被抑制时返回 None。所有结果均写入审计日志：
      • 成功 -> event=toast_sent，含 backend_used / backend_label
      • 抑制 -> event=toast_suppressed，含 backend_tried（已尝试的 GUI 后端）

    backend_tried 记录触发抑制前已逐层尝试的 GUI 后端名称，
    便于排查「守护模式为何从不弹窗」时区分「依赖缺失」与「设计预期」。
    """
    backend_tried = list(TOAST_GUI_BACKENDS)

    winotify = _try_import("winotify")
    if winotify is not None:
        try:
            n = winotify.Notification(app_id="系统性能优化工具", title=title, msg=msg)
            n.show()
            _audit_toast("toast_sent", title, msg, backend_tried, backend_used="winotify")
            return "winotify"
        except Exception:  # noqa: BLE001
            pass

    win10toast = _try_import("win10toast")
    if win10toast is not None:
        try:
            win10toast.ToastNotifier().show_toast(title, msg, duration=10, threaded=True)
            _audit_toast("toast_sent", title, msg, backend_tried, backend_used="win10toast")
            return "win10toast"
        except Exception:  # noqa: BLE001
            pass

    # 零依赖兜底：模态消息框（会阻塞，仅交互模式使用）
    if silent:
        # 后台/守护模式下不弹窗，避免卡死调度；记录审计保证可追溯
        _audit_toast(
            "toast_suppressed", title, msg, backend_tried,
            reason="silent_mode_no_gui_backend",
        )
        return None
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, str(msg), str(title), 0x30)  # 0x30 = 警告图标
        _audit_toast("toast_sent", title, msg, backend_tried, backend_used="ctypes")
        return "ctypes"
    except Exception:  # noqa: BLE001
        return None


def run_scan(threshold_mb=1024.0, silent=False, disk_alert_percent=90.0):
    """
    执行一次只读系统扫描，写入 JSONL 日志，超阈值弹 Toast。
    threshold_mb       : 临时文件占用告警阈值（MB），来自 --threshold 或配置
    disk_alert_percent : 磁盘使用率告警阈值（%），来自 --disk-threshold 或配置
    返回 (record, report_text)。
    """
    by_cpu, by_mem, report = scan_resource_hogs(silent=silent)
    disks = collect_disk_stats()
    temp_usage, temp_total_mb = estimate_temp_usage()

    alerts = []
    if temp_total_mb > threshold_mb:
        alerts.append(
            f"临时文件占用 {temp_total_mb:.0f} MB，超过阈值 {threshold_mb:.0f} MB，建议清理。"
        )
    for d in disks:
        if d["percent"] > disk_alert_percent:
            alerts.append(
                f"磁盘 {d['mountpoint']} 占用 {d['percent']}% 超过 {disk_alert_percent:.0f}%。"
            )

    record = {
        "scan_time": datetime.now().isoformat(timespec="seconds"),
        "user": getpass.getuser(),
        "top_cpu": [
            {"pid": r["pid"], "name": r["name"], "cpu": round(r["cpu"], 1)}
            for r in by_cpu
        ],
        "top_mem": [
            {"pid": r["pid"], "name": r["name"], "rss_mb": round(r["rss"] / 1024 / 1024, 1)}
            for r in by_mem
        ],
        "disks": disks,
        "temp_usage_mb": temp_usage,
        "temp_total_mb": temp_total_mb,
        "alerts": alerts,
        "toast_backend": None,
    }

    path = write_scan_log(record)
    if not silent:
        ok(f"巡检记录已写入：{path}")
        for a in alerts:
            warn(a)
    if alerts:
        backend = send_toast("系统性能巡检告警", "；".join(alerts), silent=silent)
        record["toast_backend"] = backend
    return record, report
