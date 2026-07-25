# -*- coding: utf-8 -*-
"""config 模块测试：默认值、读取文件、损坏回退、忽略未知键。"""

from core.config import load_config, CONFIG_FILENAME, DEFAULTS


def test_load_config_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = load_config()
    assert cfg["temp_threshold_mb"] == DEFAULTS["temp_threshold_mb"]
    assert cfg["disk_alert_percent"] == DEFAULTS["disk_alert_percent"]


def test_load_config_reads_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / CONFIG_FILENAME).write_text(
        '{"temp_threshold_mb": 500, "disk_alert_percent": 85}', encoding="utf-8"
    )
    cfg = load_config()
    assert cfg["temp_threshold_mb"] == 500.0
    assert cfg["disk_alert_percent"] == 85.0


def test_load_config_malformed_falls_back(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / CONFIG_FILENAME).write_text("{not valid json", encoding="utf-8")
    cfg = load_config()
    assert cfg["disk_alert_percent"] == DEFAULTS["disk_alert_percent"]
    assert cfg["temp_threshold_mb"] == DEFAULTS["temp_threshold_mb"]


def test_load_config_ignores_unknown_keys(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / CONFIG_FILENAME).write_text(
        '{"temp_threshold_mb": 256, "junk": true}', encoding="utf-8"
    )
    cfg = load_config()
    assert cfg["temp_threshold_mb"] == 256.0
    assert "junk" not in cfg
