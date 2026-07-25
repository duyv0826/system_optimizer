# -*- coding: utf-8 -*-
"""platforms 接口预留测试：Windows 委托、Linux/macOS 占位抛错、工厂分发。"""

import os

import pytest

import core.audit as audit
import core.startup as startup
from core.platforms import (
    WindowsServices,
    LinuxServices,
    MacServices,
    get_platform,
)


def test_get_platform_windows_on_nt(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    assert isinstance(get_platform(), WindowsServices)


def test_get_platform_linux_on_posix(monkeypatch):
    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setattr("sys.platform", "linux")
    assert isinstance(get_platform(), LinuxServices)


def test_get_platform_macos(monkeypatch):
    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setattr("sys.platform", "darwin")
    assert isinstance(get_platform(), MacServices)


def test_windows_notify_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        audit,
        "send_toast",
        lambda title, msg, silent=False: (calls.append((title, msg, silent)) or "winotify"),
    )
    assert WindowsServices().notify("T", "M", silent=True) == "winotify"
    assert calls and calls[0] == ("T", "M", True)


def test_windows_startup_delegates(monkeypatch):
    calls = []
    monkeypatch.setattr(startup, "detect_startup_items", lambda: calls.append(1))
    WindowsServices().list_startup_items()
    assert calls == [1]


def test_unimplemented_raises(monkeypatch):
    monkeypatch.setattr(os, "name", "posix")
    monkeypatch.setattr("sys.platform", "linux")
    svc = get_platform()
    with pytest.raises(NotImplementedError):
        svc.notify("t", "m")
    with pytest.raises(NotImplementedError):
        svc.install_scheduler()
    with pytest.raises(NotImplementedError):
        svc.list_startup_items()


def test_macos_placeholder_name():
    assert MacServices().name == "macos"
