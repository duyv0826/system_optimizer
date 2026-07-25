# -*- coding: utf-8 -*-
"""
启动项检测模块（只读）：读取注册表 Run/RunOnce 与启动文件夹，输出清单与建议。

仅只读，不修改注册表、不禁用任何项。依赖 core.common。
"""

import os

from core.common import title, ok, warn, err


def detect_startup_items():
    """读取注册表 Run/RunOnce 与启动文件夹，输出清单与建议（只读）。"""
    title("开机启动项检测")
    items = []

    reg_paths = [
        (r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run", "当前用户-Run"),
        (r"HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\Run", "本机-Run"),
        (r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\RunOnce", "当前用户-RunOnce"),
        (r"HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\RunOnce", "本机-RunOnce"),
    ]

    try:
        import winreg
    except ImportError:
        err("当前系统不支持 winreg（非 Windows？），无法读取注册表启动项。")
        return

    for full_path, label in reg_paths:
        try:
            hive_name, sub = full_path.split("\\", 1)
            hive = getattr(winreg, hive_name)
            with winreg.OpenKey(hive, sub) as key:
                i = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, i)
                        items.append((label, name, value))
                        i += 1
                    except OSError:
                        break
        except FileNotFoundError:
            continue
        except PermissionError:
            warn(f"无权限读取：{label}")
            continue

    startup_folder = os.path.join(
        os.environ.get("APPDATA", ""),
        "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
    )
    if os.path.isdir(startup_folder):
        for f in os.listdir(startup_folder):
            if f.lower() == "desktop.ini":
                continue
            items.append(("启动文件夹", f, os.path.join(startup_folder, f)))

    if not items:
        ok("未发现明显的注册表/文件夹启动项。")
        return

    print(f"\n  共检测到 {len(items)} 个启动项：\n")
    for idx, (scope, name, value) in enumerate(items, 1):
        print(f"  {idx:>2}. [{scope}] {name}")
        print(f"      命令：{value}")

    print()
    warn("优化建议：")
    print("  • 启动项越多，开机越慢。建议仅保留杀软、驱动管理器等必要项。")
    print("  • 云盘/聊天/更新类程序通常可改为手动启动，能显著缩短开机时间。")
    print("  • 可在「任务管理器 → 启动」中右键禁用，比直接改注册表更安全。")
    print("  • 本脚本出于安全考虑不直接禁用启动项，请按建议手动操作。")
