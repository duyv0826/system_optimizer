#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Windows 系统性能检测与优化脚本 —— CLI 启动器（薄封装）

业务逻辑已拆分至 core/ 包：
  core.monitoring  进程扫描 / 资源监控 / 磁盘统计（只读）
  core.cleanup     临时目录收集 / 目录大小估算 / 安全清理
  core.startup     启动项只读检测
  core.browser     Edge 浏览器私有数据「肥胖度」只读检查
  core.audit       巡检日志 / 审计日志 / 阈值告警 / run_scan
  core.daemon      任务计划注册/卸载 / 常驻巡检循环
  core.cli         参数解析 / 交互菜单 / main 入口

命令一览（与历史版本完全一致）：
  --monitor        实时监控 CPU/内存/磁盘（动态刷新，Ctrl+C 退出）
  --scan           进程扫描 + 生成报告，并写入巡检日志（JSONL）
  --startup        检测开机启动项与优化建议
  --clean          清理临时文件与缓存（逐项确认，仅删文件保留目录）
  --browser-check  Edge 浏览器私有数据「肥胖度」只读检查（不清理）
  --schedule <间隔>  进程常驻巡检循环（如 30m / 2h），仅只读扫描
  --daemon         注册 Windows 任务计划程序（每日自动只读巡检）
  --daemon --remove  卸载上述任务
  --all            依次执行：扫描+日志 / 监控 / 启动项 / 浏览器检查 / 清理
  无参数            进入交互式菜单（0-9 选项）

设计原则（安全 / 克制）：
  • 系统层：仅做只读检测 + 安全的临时文件清理；写操作有确认与审计日志。
  • 应用层（浏览器）：只读统计，绝不触碰用户私有数据，引导手动清理。
  • 阈值告警：临时文件超阈值时弹 Windows Toast（winotify→win10toast→ctypes 兜底）。
"""

import sys

from core.cli import main

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n已取消操作。")
        sys.exit(0)
