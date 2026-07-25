# -*- coding: utf-8 -*-
"""
浏览器私有数据「肥胖度」检查模块（只读，不清理）。

仅对 Edge 各 Profile 的缓存目录做字节级大小估算（dir_size），
绝不解析浏览器内部结构、不读取 Cookie 明文/历史/文档。
依赖：core.common、core.monitoring(_bar)、core.cleanup(dir_size)。
"""

import os

from core.common import title, warn, info, C
from core.monitoring import _bar
from core.cleanup import dir_size

EDGE_CATEGORIES = {
    "Cookies": ["Cookies", "Network/Cookies"],
    "LocalStorage": ["Local Storage", "Local Storage/leveldb"],
    "Cache": ["Cache", "Cache/Cache_Data", "GPUCache", "Code Cache"],
    "IndexedDB": ["IndexedDB"],
    "Service Worker": ["Service Worker"],
}


def browser_check():
    """
    只读统计 Edge 各 Profile 的 Cookies / LocalStorage / Cache /
    IndexedDB / Service Worker 占用（MB），生成「肥胖度」可视化报告。
    工具不删除任何浏览器私有数据，仅引导用户手动清理。
    """
    title("Edge 浏览器私有数据「肥胖度」检查（只读）")
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        warn("未找到 LOCALAPPDATA 环境变量，跳过。")
        return
    base = os.path.join(local, "Microsoft", "Edge", "User Data")
    if not os.path.isdir(base):
        warn("未检测到 Edge 用户数据目录，可能未安装或未使用 Edge。")
        return

    profiles = []
    if os.path.isdir(os.path.join(base, "Default")):
        profiles.append("Default")
    for name in sorted(os.listdir(base)):
        if name.startswith("Profile "):
            profiles.append(name)
    if not profiles:
        warn("未发现任何 Edge 配置文件。")
        return

    print(f"\n  检测到 {len(profiles)} 个 Profile：{', '.join(profiles)}\n")
    results = []
    max_mb = 0
    for prof in profiles:
        prof_dir = os.path.join(base, prof)
        cats = {}
        total = 0
        for cat, subpaths in EDGE_CATEGORIES.items():
            s = 0
            for sp in subpaths:
                s += dir_size(os.path.join(prof_dir, sp))[0]
            mb = round(s / 1024 / 1024, 2)
            cats[cat] = mb
            total += s
        total_mb = round(total / 1024 / 1024, 2)
        max_mb = max(max_mb, total_mb)
        results.append((prof, cats, total_mb))

    scale = max(max_mb, 1.0)
    for prof, cats, total_mb in results:
        print(f"  {C.BOLD}{prof}{C.RESET}  总计 {C.YELLOW}{total_mb:.1f} MB{C.RESET}")
        for cat, mb in cats.items():
            pct = mb / scale * 100 if scale else 0
            print(f"    {cat:<12} {_bar(pct, warn_at=80)} {mb:8.1f} MB")
        print()

    print()
    warn("以上仅为占用统计，工具不直接清理任何浏览器私有数据。")
    info("如需清理，请在 Edge 中按 Ctrl+Shift+Delete 打开「清除浏览数据」，")
    info("按需勾选 Cookie、缓存、站点数据等，再点击「清除数据」。")
