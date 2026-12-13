#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终端宿主（terminal host）的判定 —— 目前只关心 Windows。

Windows 上有两类完全不同的终端宿主：

* **Windows Terminal**（wt.exe）：现代终端，自己处理 VT 序列、宽字符、缩放；
* **conhost**（conhost.exe，Windows 的传统「控制台宿主」）：Windows 10/11 自带，
  也是「cmd.exe / PowerShell 的默认宿主」。

本程序是**重绘型 TUI**（备用屏幕 + 光标定位 + 盒绘 + 东亚宽字符），
在 conhost 上渲染问题很多（光标定位不精确、宽字符占位错位、备用屏幕行为不同、
滚动区处理不一致……）。项目方的决定：**在 conhost 上直接拒绝启动**，
让用户去装 Windows Terminal；确实要用 conhost 的，可以加 ``--conhost`` 强制启动，
但会先看到一条醒目的警告，且**不支持**由此产生的任何问题。

判定只读环境变量，不调 Win32 API —— 这样在 Linux / macOS 上也能跑，
测试也能直接构造环境变量来覆盖各种情况。

判定顺序：

1. 非 Windows 平台 → :data:`HOST_OTHER`（不拦）；
2. ``WT_SESSION`` 有值，或 ``TERM_PROGRAM`` 是 ``Windows_Terminal``
   → :data:`HOST_WINDOWS_TERMINAL`；
3. ``MSYSTEM`` 有值（MSYS2 / Git Bash 的 mintty），或 ``TERM_PROGRAM`` 是 ``vscode``
   → :data:`HOST_OTHER`（都不是 conhost，不拦）；
4. 其余 → :data:`HOST_CONHOST`（拦）。
"""
from __future__ import annotations

import os
import sys
from typing import Mapping, Optional

#: Windows Terminal（wt.exe）
HOST_WINDOWS_TERMINAL = "windows-terminal"
#: conhost（Windows 传统控制台宿主）
HOST_CONHOST = "conhost"
#: 其它宿主（Linux / macOS 的终端、mintty、VS Code 集成终端 …）
HOST_OTHER = "other"


def detect_host(env: Optional[Mapping[str, str]] = None,
                platform: Optional[str] = None) -> str:
    """判定当前跑在哪种终端宿主上。

    返回 :data:`HOST_WINDOWS_TERMINAL` / :data:`HOST_CONHOST` /
    :data:`HOST_OTHER` 之一。

    ``env`` / ``platform`` 可以传进来（测试用），默认取真实环境。
    """
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform

    if platform != "win32":
        return HOST_OTHER

    if env.get("WT_SESSION") or env.get("TERM_PROGRAM") == "Windows_Terminal":
        return HOST_WINDOWS_TERMINAL

    # mintty（MSYS2 / Git Bash）与 VS Code 集成终端都不是 conhost，
    # 它们自己实现了 VT 序列，不拦。
    if env.get("MSYSTEM") or env.get("TERM_PROGRAM") == "vscode":
        return HOST_OTHER

    return HOST_CONHOST


def is_conhost(env: Optional[Mapping[str, str]] = None,
               platform: Optional[str] = None) -> bool:
    """当前是否跑在 conhost 上（**只有 Windows 上才可能为真**）。"""
    return detect_host(env, platform) == HOST_CONHOST


def is_windows_terminal(env: Optional[Mapping[str, str]] = None,
                        platform: Optional[str] = None) -> bool:
    """当前是否跑在 Windows Terminal 上。"""
    return detect_host(env, platform) == HOST_WINDOWS_TERMINAL
