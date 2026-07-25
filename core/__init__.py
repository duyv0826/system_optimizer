# -*- coding: utf-8 -*-
"""
core 包：Windows 系统性能检测与优化工具的内部模块。

子模块分工（单向依赖，无循环）：
  common    -> 共享工具：颜色/提示/尺寸/确认/依赖懒加载 + psutil 引导
  monitoring-> 进程扫描、资源监控、磁盘统计（只读）
  cleanup    -> 临时目录收集、目录大小估算、安全清理（写操作需确认）
  startup    -> 启动项只读检测
  browser    -> Edge 浏览器私有数据「肥胖度」只读检查
  audit      -> 巡检日志、审计日志、阈值告警、run_scan
  daemon     -> 任务计划注册/卸载、常驻巡检循环
  cli        -> 参数解析、交互菜单、main 入口

主脚本 system_optimizer.py 仅作为 CLI 启动器，import core.cli.main。
"""

from . import common  # 触发 psutil 自动安装引导与 ANSI 初始化

__all__ = ["common"]
