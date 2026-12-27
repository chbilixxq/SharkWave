#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NCM 解密的进程隔离阈值（v1.0.9：8 MB → 64 MB）。

这个阈值决定的是「**要不要起子进程**」，与「怎么判断文件是不是加密流」无关。
子进程要重新拉起一个 Python 解释器（打包版里就是重新启动整个可执行程序），
启动开销固定；而解密本身对几十兆的文件并不慢 —— 原先 8 MB 就隔离，
等于把绝大多数文件都赶进了「付启动开销」的那条路。

**这是性能取舍，不是 bug 修复**：8~64 MB 的文件现在在进程内解密，
期间会占住 GIL，界面可能有极短停顿（已登记为 P3-32）。
想退回旧行为不用改代码，设 ``NCM_DECRYPT_MIN_BYTES=8388608`` 即可。
"""
from __future__ import annotations

from ncm_player import decryptor


def test_default_threshold_is_64_mb():
    assert decryptor.DEFAULT_MIN_BYTES == 64 * 1024 * 1024


def test_threshold_is_documented_as_64_mb():
    """模块文档里的数字必须跟常量一致 —— 文档漂移比代码漂移更难发现。"""
    doc = decryptor.__doc__ or ""
    assert "64 MB" in doc
    assert "默认 8 MB" not in doc, "文档里还留着旧的默认阈值"


def test_env_can_still_override_the_threshold(monkeypatch):
    """想退回旧行为：设环境变量即可，不用改代码。"""
    monkeypatch.setenv(decryptor.MIN_BYTES_ENV, str(8 * 1024 * 1024))
    assert decryptor._min_bytes() == 8 * 1024 * 1024


def test_broken_env_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv(decryptor.MIN_BYTES_ENV, "不是数字")
    assert decryptor._min_bytes() == decryptor.DEFAULT_MIN_BYTES
    monkeypatch.setenv(decryptor.MIN_BYTES_ENV, "")
    assert decryptor._min_bytes() == decryptor.DEFAULT_MIN_BYTES


def _touch(path, size):
    with open(path, "wb") as fh:
        fh.write(b"\0" * size)
    return str(path)


def test_files_below_the_threshold_stay_in_process(tmp_path, monkeypatch):
    monkeypatch.delenv(decryptor.MIN_BYTES_ENV, raising=False)
    monkeypatch.delenv(decryptor.MODE_ENV, raising=False)
    src = _touch(tmp_path / "small.ncm", 10 * 1024 * 1024)
    assert decryptor.should_isolate(src) is False


def test_files_at_or_above_the_threshold_are_isolated(tmp_path, monkeypatch):
    monkeypatch.delenv(decryptor.MIN_BYTES_ENV, raising=False)
    monkeypatch.delenv(decryptor.MODE_ENV, raising=False)
    src = _touch(tmp_path / "big.ncm", 64 * 1024 * 1024)
    assert decryptor.should_isolate(src) is True


def test_mode_overrides_the_threshold(tmp_path, monkeypatch):
    monkeypatch.delenv(decryptor.MIN_BYTES_ENV, raising=False)
    src = _touch(tmp_path / "small.ncm", 1024)
    monkeypatch.setenv(decryptor.MODE_ENV, "inline")
    assert decryptor.should_isolate(src) is False
    monkeypatch.setenv(decryptor.MODE_ENV, "process")
    assert decryptor.should_isolate(src) is True


def test_missing_file_is_not_isolated(tmp_path, monkeypatch):
    monkeypatch.delenv(decryptor.MODE_ENV, raising=False)
    assert decryptor.should_isolate(str(tmp_path / "不存在.ncm")) is False
