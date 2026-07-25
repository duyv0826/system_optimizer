# -*- coding: utf-8 -*-
"""
跨平台服务抽象层（接口预留）。

定义统一的服务调用入口 PlatformServices，为 Windows / Linux / macOS 提供
一致的接口契约；当前仅 Windows 后端落地（委托给现有 core 模块），
Linux / macOS 以 NotImplementedError 占位，预留后续扩展能力。

错误处理策略：
  • Windows 后端委托现有实现，错误由被委托函数内部 try/except 处理并审计；
  • Linux / macOS 未实现的方法统一抛出 NotImplementedError，并给出明确提示，
    避免静默降级导致用户误以为功能可用。

注意：本层仅做接口预留，不改变现有 CLI 行为与 Windows-only 硬闸；
依赖：core.audit / core.daemon / core.startup（均为单向，无循环依赖）。
"""

import os
import sys

import core.audit as audit
import core.daemon as daemon
import core.startup as startup


class PlatformServices:
    """各平台公共服务契约（抽象基类）。

    子类须实现：list_startup_items / install_scheduler / remove_scheduler / notify。
    """

    name = "abstract"

    def list_startup_items(self):
        """读取开机启动项（只读）。"""
        raise NotImplementedError

    def install_scheduler(self):
        """注册系统级定时调度（写操作，需确认+审计）。"""
        raise NotImplementedError

    def remove_scheduler(self):
        """卸载系统级定时调度（写操作，需确认+审计）。"""
        raise NotImplementedError

    def notify(self, title, msg, silent=False):
        """发送桌面通知；返回实际后端 key 或 None（供审计追溯）。"""
        raise NotImplementedError


class WindowsServices(PlatformServices):
    """Windows 后端：委托现有 core 实现，行为完全兼容。"""

    name = "windows"

    def list_startup_items(self):
        return startup.detect_startup_items()

    def install_scheduler(self):
        return daemon.daemon_install()

    def remove_scheduler(self):
        return daemon.daemon_remove()

    def notify(self, title, msg, silent=False):
        return audit.send_toast(title, msg, silent=silent)


class _UnimplementedServices(PlatformServices):
    """Linux / macOS 的占位后端：方法统一抛 NotImplementedError。"""

    def _unsupported(self, method):
        raise NotImplementedError(
            f"平台 {self.name} 的 {method} 尚未实现（接口已预留，"
            f"当前工具仅正式支持 Windows）。"
        )

    def list_startup_items(self):
        self._unsupported("list_startup_items")

    def install_scheduler(self):
        self._unsupported("install_scheduler")

    def remove_scheduler(self):
        self._unsupported("remove_scheduler")

    def notify(self, title, msg, silent=False):
        self._unsupported("notify")


class LinuxServices(_UnimplementedServices):
    name = "linux"


class MacServices(_UnimplementedServices):
    name = "macos"


def get_platform():
    """返回当前平台的服务实现（接口预留，行为向后兼容）。

    当前仅在 Windows 上返回落地后端；Linux/macOS 返回占位后端，
    调用其方法会得到明确的 NotImplementedError 提示。
    """
    if os.name == "nt":
        return WindowsServices()
    if sys.platform == "darwin":
        return MacServices()
    return LinuxServices()
