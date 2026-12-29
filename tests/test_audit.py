# -*- coding: utf-8 -*-
"""audit 模块测试：JSONL 写入/清理、toast_suppressed 审计（含 backend_tried）。"""

import json
import os
import time
from unittest.mock import patch

import core.audit as audit


def test_write_scan_log_appends_jsonl(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    record = {"scan_time": "2026-07-22T20:00:00", "user": "tester", "alerts": []}
    path = audit.write_scan_log(record)

    assert os.path.isfile(path)
    assert os.path.basename(path).startswith("scan_")
    assert path.endswith(".jsonl")

    with open(path, "r", encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    assert len(lines) == 1
    assert json.loads(lines[0]) == record


def test_write_scan_log_appends_without_overwrite(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    audit.write_scan_log({"n": 1})
    audit.write_scan_log({"n": 2})
    with open(
        os.path.join(tmp_path, "logs", os.listdir(tmp_path / "logs")[0]),
        "r",
        encoding="utf-8",
    ) as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    assert len(lines) == 2
    assert json.loads(lines[0])["n"] == 1
    assert json.loads(lines[1])["n"] == 2


def test_prune_old_logs_removes_expired_and_audits(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    logs = tmp_path / "logs"
    logs.mkdir()
    old = logs / "scan_20200101.jsonl"
    recent = logs / "scan_20991231.jsonl"
    old.write_text("{}\n", encoding="utf-8")
    recent.write_text("{}\n", encoding="utf-8")
    old_mtime = time.time() - 40 * 86400
    os.utime(old, (old_mtime, old_mtime))

    deleted = audit.prune_old_logs(days=30, silent=True)

    assert old.name in deleted
    assert not old.exists()
    assert recent.exists()

    maint = logs / "maintenance.jsonl"
    assert maint.exists()
    with open(maint, "r", encoding="utf-8") as f:
        last = json.loads(f.read().strip().splitlines()[-1])
    assert last["event"] == "prune_old_logs"
    assert last["deleted"] == [old.name]


def test_prune_old_logs_no_old_files_is_noop(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "scan_20991231.jsonl").write_text("{}\n", encoding="utf-8")
    deleted = audit.prune_old_logs(days=30, silent=True)
    assert deleted == []
    assert not (logs / "maintenance.jsonl").exists()


def test_send_toast_suppressed_records_backend_tried(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # 屏蔽所有 GUI 后端，模拟依赖缺失的守护环境
    monkeypatch.setattr(audit, "_try_import", lambda name, pip_name=None: None)

    audit.send_toast("巡检告警", "临时文件超阈值", silent=True)

    maint = tmp_path / "logs" / "maintenance.jsonl"
    assert maint.exists()
    with open(maint, "r", encoding="utf-8") as f:
        rec = json.loads(f.read().strip().splitlines()[-1])

    assert rec["event"] == "toast_suppressed"
    assert rec["reason"] == "silent_mode_no_gui_backend"
    assert rec["backend_tried"] == ["winotify", "win10toast"]


def test_send_toast_non_silent_no_suppress_record(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(audit, "_try_import", lambda name, pip_name=None: None)
    # 模拟 Windows 兜底通知，避免无人值守的测试等待真实弹窗关闭。
    with patch("ctypes.windll", create=True) as windll:
        backend = audit.send_toast("巡检告警", "临时文件超阈值", silent=False)
        windll.user32.MessageBoxW.assert_called_once_with(0, "临时文件超阈值", "巡检告警", 0x30)

    assert backend == "ctypes"
    maint = tmp_path / "logs" / "maintenance.jsonl"
    events = [json.loads(line) for line in maint.read_text(encoding="utf-8").splitlines()]
    assert [record["event"] for record in events] == ["toast_sent"]
    assert events[0]["backend_used"] == "ctypes"


def test_toast_backends_registry():
    from core.audit import TOAST_BACKENDS, TOAST_GUI_BACKENDS

    assert set(TOAST_BACKENDS) >= {"winotify", "win10toast", "ctypes"}
    assert TOAST_GUI_BACKENDS == ("winotify", "win10toast")


def test_send_toast_winotify_backend_used(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    class FakeNotification:
        def __init__(self, *a, **k):
            pass

        def show(self):
            pass

    class FakeWinotify:
        Notification = FakeNotification

    def fake_try_import(name, pip_name=None):
        return FakeWinotify() if name == "winotify" else None

    monkeypatch.setattr(audit, "_try_import", fake_try_import)
    backend = audit.send_toast("t", "m", silent=False)
    assert backend == "winotify"

    maint = tmp_path / "logs" / "maintenance.jsonl"
    rec = json.loads(maint.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert rec["event"] == "toast_sent"
    assert rec["backend_used"] == "winotify"
    assert rec["backend_label"] == audit.TOAST_BACKENDS["winotify"]["label"]


def test_run_scan_records_toast_backend(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(audit, "_try_import", lambda n, p=None: None)
    monkeypatch.setattr(
        audit,
        "collect_disk_stats",
        lambda: [{"mountpoint": "C:", "used_mb": 1, "total_mb": 2, "percent": 95.0}],
    )
    record, _ = audit.run_scan(threshold_mb=0.0, silent=True)
    assert record["toast_backend"] is None  # silent 抑制，无后端生效
    maint = tmp_path / "logs" / "maintenance.jsonl"
    rec = json.loads(maint.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert rec["event"] == "toast_suppressed"
    assert rec["backend_tried"] == ["winotify", "win10toast"]


def test_run_scan_disk_alert_respects_threshold(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(audit, "_try_import", lambda n, p=None: None)
    monkeypatch.setattr(audit, "estimate_temp_usage", lambda: ({}, 0.0))
    monkeypatch.setattr(
        audit,
        "collect_disk_stats",
        lambda: [{"mountpoint": "C:", "used_mb": 1, "total_mb": 2, "percent": 93.0}],
    )
    # 阈值 95：93% 不触发磁盘告警
    rec_high, _ = audit.run_scan(
        threshold_mb=10**9, silent=True, disk_alert_percent=95.0
    )
    assert all("磁盘" not in a for a in rec_high["alerts"])
    # 阈值 90：93% 触发磁盘告警
    rec_low, _ = audit.run_scan(
        threshold_mb=10**9, silent=True, disk_alert_percent=90.0
    )
    assert any("磁盘" in a for a in rec_low["alerts"])
    assert any("超过 90%" in a for a in rec_low["alerts"])
