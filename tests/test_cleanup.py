# -*- coding: utf-8 -*-
"""cleanup 模块测试：dir_size 异常边界与 collect_temp_targets 形态。"""

import os

import pytest

import core.cleanup as cleanup


def test_dir_size_normal(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "a.txt").write_bytes(b"abcd")
    sub = d / "sub"
    sub.mkdir()
    (sub / "b.txt").write_bytes(b"1234567890")
    total, count, truncated = cleanup.dir_size(str(d))
    assert total == 14
    assert count == 2
    assert truncated is False


def test_dir_size_nonexistent(tmp_path):
    errors = []
    total, count, truncated = cleanup.dir_size(
        str(tmp_path / "nope"),
        on_error=lambda p, e: errors.append((p, type(e).__name__)),
    )
    assert (total, count, truncated) == (0, 0, False)
    assert errors == []  # 路径不存在时直接返回，不触发 on_error


def test_dir_size_file_path_records_error(tmp_path):
    f = tmp_path / "file.txt"
    f.write_bytes(b"hello")
    errors = []
    total, count, truncated = cleanup.dir_size(
        str(f), on_error=lambda p, e: errors.append((p, type(e).__name__))
    )
    assert (total, count, truncated) == (0, 0, False)
    assert len(errors) == 1
    assert errors[0][0] == str(f)


def test_dir_size_permission_error(tmp_path, monkeypatch):
    d = tmp_path / "d"
    d.mkdir()
    (d / "a.txt").write_bytes(b"x")

    def fake_scandir(p, *a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr(os, "scandir", fake_scandir)
    errors = []
    total, count, truncated = cleanup.dir_size(
        str(d), on_error=lambda p, e: errors.append((p, type(e).__name__))
    )
    assert (total, count, truncated) == (0, 0, False)
    assert len(errors) == 1
    assert errors[0][1] == "PermissionError"


def test_dir_size_skips_symlink(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "a.txt").write_bytes(b"12345")  # 5 bytes, 在函数外、仅经 symlink 可达
    root = tmp_path / "root"
    root.mkdir()
    (root / "real").mkdir()
    (root / "real" / "b.txt").write_bytes(b"xxxx")  # 4 bytes

    link = root / "link"
    try:
        os.symlink(str(target), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境无法创建符号链接（需要特权），跳过")

    total, count, truncated = cleanup.dir_size(str(root))
    # 仅 real/b.txt (4)，不应重复计入 symlink 指向的 target/a.txt
    assert total == 4
    assert count == 1


def test_collect_temp_targets_shape():
    targets = cleanup.collect_temp_targets()
    assert isinstance(targets, list)
    for item in targets:
        assert isinstance(item, tuple) and len(item) == 3
        label, path, exists = item
        assert isinstance(label, str)
        assert isinstance(path, str)
        assert isinstance(exists, bool)


def test_cleanup_dry_run_deletes_nothing(tmp_path, monkeypatch, capsys):
    d = tmp_path / "cache"
    d.mkdir()
    (d / "a.tmp").write_bytes(b"hello")
    (d / "b.tmp").write_bytes(b"world!!")
    monkeypatch.setattr(
        cleanup, "collect_temp_targets", lambda: [("测试缓存", str(d), True)]
    )
    cleanup.cleanup_temp_files(dry_run=True)
    # 预演：不删除任何文件
    assert (d / "a.tmp").exists()
    assert (d / "b.tmp").exists()
    out = capsys.readouterr().out
    assert "预演" in out
    assert "不实际删除" in out
    assert "12.00 B" in out  # hello(5) + world!!(7)


def test_cleanup_dry_run_lists_samples(tmp_path, monkeypatch, capsys):
    d = tmp_path / "cache"
    d.mkdir()
    for i in range(3):
        (d / f"f{i}.tmp").write_bytes(b"x" * (i + 1))
    monkeypatch.setattr(
        cleanup, "collect_temp_targets", lambda: [("测试缓存", str(d), True)]
    )
    cleanup.cleanup_temp_files(dry_run=True)
    out = capsys.readouterr().out
    assert "6.00 B" in out  # 1 + 2 + 3 字节


def test_cleanup_real_deletes_with_confirm(tmp_path, monkeypatch, capsys):
    d = tmp_path / "cache"
    d.mkdir()
    (d / "a.tmp").write_bytes(b"hello")
    monkeypatch.setattr(
        cleanup, "collect_temp_targets", lambda: [("测试缓存", str(d), True)]
    )
    monkeypatch.setattr(cleanup, "confirm", lambda prompt: True)
    cleanup.cleanup_temp_files(dry_run=False)
    assert not (d / "a.tmp").exists()
