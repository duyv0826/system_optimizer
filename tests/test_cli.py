# -*- coding: utf-8 -*-
"""cli 模块测试：parse_interval 与参数解析（纯函数，无副作用）。"""

import builtins
import sys

import pytest

from core.cli import parse_args, parse_interval, main, print_usage, interactive_menu


def test_parse_interval_units():
    assert parse_interval("30m") == 30
    assert parse_interval("2h") == 120
    assert parse_interval("1d") == 1440
    assert parse_interval("45") == 45


def test_parse_interval_defaults():
    assert parse_interval("abc") == 30
    assert parse_interval(None) == 30
    assert parse_interval("") == 30
    assert parse_interval("  3h  ") == 180


def test_parse_args_scan_silent_threshold():
    opts, params = parse_args(["--scan", "--silent", "--threshold", "500"])
    assert "--scan" in opts
    assert "silent" in opts  # --silent 被剥离前缀存储
    assert params.get("threshold") == 500.0


def test_parse_args_schedule():
    opts, params = parse_args(["--schedule", "2h"])
    assert "--schedule" not in opts  # --schedule 的值进入 params
    assert params.get("schedule") == "2h"


def test_parse_args_daemon_remove():
    opts, params = parse_args(["--daemon", "--remove"])
    assert "--daemon" in opts  # --daemon 保留前缀
    assert "remove" in opts  # --remove 被剥离前缀存储


def test_parse_args_all():
    opts, params = parse_args(["--all"])
    assert "--all" in opts
    assert params == {}


def test_parse_args_mixed_flags():
    opts, params = parse_args(["--monitor", "--threshold", "xyz", "--silent"])
    assert "--monitor" in opts
    assert "silent" in opts
    # 非法阈值被忽略（保持默认 1024），不写入 params
    assert "threshold" not in params


def test_parse_args_dry_run():
    opts, params = parse_args(["--clean", "--dry-run"])
    assert "--clean" in opts
    assert "dry-run" in opts
    assert params == {}


def test_parse_args_disk_threshold():
    opts, params = parse_args(["--scan", "--disk-threshold", "85"])
    assert "--scan" in opts
    assert params.get("disk_threshold") == 85.0


def test_parse_args_disk_threshold_invalid():
    opts, params = parse_args(["--scan", "--disk-threshold", "bad"])
    assert "disk_threshold" not in params


def test_print_usage_lists_key_flags(capsys):
    print_usage()
    out = capsys.readouterr().out
    for flag in ("--scan", "--clean", "--dry-run", "--daemon", "--help"):
        assert flag in out


def test_main_help_exits_cleanly(monkeypatch, capsys):
    """--help 应打印用法并干净返回（不进入交互菜单、不 sys.exit 非 0）。"""
    monkeypatch.setattr(sys, "argv", ["system_optimizer.py", "--help"])
    # 若误入 input()，直接失败
    monkeypatch.setattr(builtins, "input", lambda *a, **k: pytest.fail("不应进入交互菜单"))
    main()  # 不应抛异常
    out = capsys.readouterr().out
    assert "用法" in out and "--help" in out


def test_main_short_help_flag(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["system_optimizer.py", "-h"])
    monkeypatch.setattr(builtins, "input", lambda *a, **k: pytest.fail("不应进入交互菜单"))
    main()
    out = capsys.readouterr().out
    assert "用法" in out


def test_interactive_menu_eoferror_exits(monkeypatch, capsys):
    """非交互环境下交互菜单的 input() 抛 EOFError 时应优雅退出，不冒泡异常。"""

    def _raise_eof(*a, **k):
        raise EOFError

    monkeypatch.setattr(builtins, "input", _raise_eof)
    # 不应抛异常，应在读到 EOF 时 break 退出循环
    interactive_menu(threshold=1024.0, disk_alert_percent=90.0)
    out = capsys.readouterr().out
    assert "非交互环境" in out
