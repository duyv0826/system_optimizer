# -*- coding: utf-8 -*-
"""
配置外置：从项目根目录（当前工作目录）的 config.json 读取阈值，CLI 可覆盖。

写操作边界：本模块仅读取配置，不写入/修改 config.json（避免悄悄改动用户设定）。
配置文件缺失或格式错误时安全回退到 DEFAULTS，不中断主流程。
"""

import json
import os

CONFIG_FILENAME = "config.json"

DEFAULTS = {
    "temp_threshold_mb": 1024.0,
    "disk_alert_percent": 90.0,
}


def config_path():
    """返回项目根目录下的 config.json 路径。"""
    return os.path.join(os.getcwd(), CONFIG_FILENAME)


def load_config():
    """读取 config.json 并合并到 DEFAULTS。

    仅接受 DEFAULTS 中已知键且为数值（int/float）的项；其余忽略。
    文件不存在或 JSON 损坏时返回 DEFAULTS 副本，不抛异常。
    """
    cfg = dict(DEFAULTS)
    path = config_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (ValueError, OSError):
            return cfg
        if isinstance(data, dict):
            for key in DEFAULTS:
                if key in data and isinstance(data[key], (int, float)):
                    cfg[key] = float(data[key])
    return cfg
