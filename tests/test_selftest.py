#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""内置自检（``--selftest``）的 pytest 包装。

``ncm_player/selftest.py`` 是一套离线自检：不需要联网、不需要账号，
覆盖加密、解密、封面内嵌、命令解析、locale、排版、歌词、二维码等。
它是这个项目**唯一**能离线跑的回归网，所以必须在 CI 里跑。
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ncm_player.selftest import run_selftest  # noqa: E402


def test_selftest_passes():
    """整套自检必须一项不挂。"""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = run_selftest()
    output = buffer.getvalue()
    assert code == 0, output
    assert "[FAIL]" not in output, output


def test_selftest_cli_entry():
    """``main.py --selftest`` 也要能跑通。"""
    env = dict(os.environ)
    env.setdefault("NCM_LANG", "zh_CN")
    proc = subprocess.run(
        [sys.executable, "main.py", "--selftest"],
        capture_output=True, text=True, cwd=ROOT, env=env, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "自检完成" in proc.stdout


def test_selftest_covers_every_area():
    """自检项数不能悄悄变少（防止有人把失败项删掉）。"""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        run_selftest()
    output = buffer.getvalue()
    assert output.count("[PASS]") >= 15
