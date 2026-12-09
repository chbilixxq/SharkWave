#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终端界面层：全屏 TUI、纯文本模式、行内输入。

这里只导出轻量的 ``prompt_secret``；``TerminalUI`` / ``PlainUI`` 由
``ncm_player.ui.terminal`` / ``ncm_player.ui.plain`` 单独导入，
避免与命令系统形成循环导入。
"""
from __future__ import annotations

from .prompt import prompt_secret

__all__ = ["prompt_secret"]
