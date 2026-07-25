# -*- coding: utf-8 -*-
"""daemon 模块测试：计划任务命令应包含工作目录 /c，使 config.json 可被读取。"""

import os
import subprocess
import sys

import core.daemon as daemon
from core.config import load_config, CONFIG_FILENAME


def test_daemon_install_sets_workdir_for_config(tmp_path, monkeypatch):
    proj = tmp_path / "project"
    proj.mkdir()
    (proj / CONFIG_FILENAME).write_text('{"disk_alert_percent": 88}', encoding="utf-8")
    script = proj / "system_optimizer.py"

    # 模拟脚本以 proj/system_optimizer.py 运行
    monkeypatch.setattr(sys, "argv", [str(script)])
    monkeypatch.setattr(daemon, "_write_audit", lambda *a, **k: None)

    captured = {}

    def fake_check_call(args, *a, **k):
        captured["args"] = list(args)
        return 0

    monkeypatch.setattr(subprocess, "check_call", fake_check_call)

    daemon.daemon_install()

    args = captured["args"]
    assert "/c" in args
    workdir = os.path.dirname(str(script))
    assert workdir in args  # /c 的值为脚本所在目录（项目根）

    # 若计划任务从 workdir 运行，config.json 应被读取（守护巡检应用外置阈值）
    monkeypatch.chdir(proj)
    assert load_config()["disk_alert_percent"] == 88.0
