#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 ``tools/*_test.py`` 里已有的测试接进 pytest（评审第 14 条）。

以前这些测试是**自建断言**的独立脚本（自己收集 ``FAILURES``、自己
``sys.exit(1)``），CI 里一个都跑不到 —— 评审清单里 190 项测试全靠人肉执行。

这里用 pytest 把它们包起来：

* **离线工具**（add / download）每次 CI 都跑：不需要账号、不需要联网、秒级完成；
* **联网工具**（tui_sim / backend / tui / pty_size）默认跳过，
  设 ``SHARKWAVE_FULL_TESTS=1`` 才跑（本地或夜间任务用）。

注意：这些脚本会往 ``screenshots/`` 里写截图，CI 上跑完记得别把
截图的改动提交回去。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")

#: 离线、秒级、不需要账号 —— CI 必跑
OFFLINE_TOOLS = [
    "add_test.py",
    "download_test.py",
]

#: 需要联网 / 需要真实播放内核 / 需要 pty —— 本地或夜间任务跑
FULL_TOOLS = [
    "tui_sim_test.py",
    "backend_test.py",
    "tui_test.py",
    "pty_size_test.py",
]

#: 打开这个开关才跑联网工具
FULL_ENV = "SHARKWAVE_FULL_TESTS"


def _run_tool(name: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.setdefault("NCM_LANG", "zh_CN")
    # 配置目录必须落在**仓库外** —— 里面可能有 cookies.txt（真实凭证）。
    # 以前默认值是 ROOT/.pytest-cache/config，直接写进仓库里（P3-15）。
    if not env.get("NCM_CONFIG_DIR"):
        env["NCM_CONFIG_DIR"] = tempfile.mkdtemp(prefix="sharkwave-test-config-")
    return subprocess.run(
        [sys.executable, os.path.join(TOOLS, name)],
        capture_output=True, text=True, cwd=ROOT, env=env, timeout=600)


@pytest.mark.parametrize("name", OFFLINE_TOOLS)
def test_offline_tool_passes(name):
    """离线工具必须全绿。"""
    proc = _run_tool(name)
    assert proc.returncode == 0, (
        "%s 失败（退出码 %d）：\n%s\n%s"
        % (name, proc.returncode, proc.stdout[-4000:], proc.stderr[-2000:]))
    assert "[FAIL]" not in proc.stdout, proc.stdout[-4000:]


@pytest.mark.parametrize("name", FULL_TOOLS)
def test_full_tool_passes(name):
    """联网 / 重工具：默认跳过，设 SHARKWAVE_FULL_TESTS=1 才跑。"""
    if os.environ.get(FULL_ENV) not in ("1", "true", "yes"):
        pytest.skip("需要联网或真实播放内核，设 %s=1 才跑" % FULL_ENV)
    proc = _run_tool(name)
    assert proc.returncode == 0, (
        "%s 失败（退出码 %d）：\n%s\n%s"
        % (name, proc.returncode, proc.stdout[-4000:], proc.stderr[-2000:]))
