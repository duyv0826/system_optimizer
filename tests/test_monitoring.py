# -*- coding: utf-8 -*-
"""monitoring 可视化增强测试：sparkline 趋势条与 _status_level 状态行逻辑。"""

from core.monitoring import sparkline, _status_level


def test_sparkline_empty():
    assert sparkline([]) == ""


def test_sparkline_basic():
    s = sparkline([0, 50, 100])
    assert s[0] == "▁"  # 最低
    assert s[-1] == "█"  # 最高
    assert len(s) == 3


def test_sparkline_clamps_out_of_range():
    s = sparkline([-50, 200])
    assert s[0] == "▁"
    assert s[-1] == "█"


def test_sparkline_custom_range():
    # 区间 0-50：值 25 经 round(0.5*7)=4 映射到第 5 级方块 ▅
    assert sparkline([25], min_v=0, max_v=50)[0] == "▅"


def test_status_level_normal():
    assert _status_level(10, 20, [30])[0] == "正常"


def test_status_level_notice_cpu():
    assert _status_level(80, 20, [30])[0] == "注意"


def test_status_level_severe_cpu():
    assert _status_level(90, 20, [30])[0] == "严重"


def test_status_level_severe_mem():
    assert _status_level(10, 90, [30])[0] == "严重"


def test_status_level_severe_disk():
    assert _status_level(10, 20, [95])[0] == "严重"


def test_status_level_notice_disk():
    assert _status_level(10, 20, [80])[0] == "注意"
