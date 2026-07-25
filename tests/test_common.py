# -*- coding: utf-8 -*-
"""common 模块测试：confirm 在非交互环境的安全降级。"""

import builtins

from core.common import confirm, human_size


def test_human_size_units():
    assert human_size(0) == "0.00 B"
    assert human_size(1024) == "1.00 KB"
    assert human_size(1024 * 1024) == "1.00 MB"


def test_confirm_yes(monkeypatch):
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "y")
    assert confirm("删除？") is True


def test_confirm_default_no(monkeypatch):
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "")
    assert confirm("删除？") is False


def test_confirm_eoferror_returns_false(monkeypatch):
    """非交互环境（input 抛 EOFError）时按安全语义返回 False，且不抛异常。"""

    def _raise_eof(*a, **k):
        raise EOFError

    monkeypatch.setattr(builtins, "input", _raise_eof)
    assert confirm("删除？") is False
