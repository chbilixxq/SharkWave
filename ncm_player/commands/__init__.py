#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令系统：注册表 + 按职责分组的命令模块。

导入本包会把全部命令注册进 ``registry.COMMANDS`` / ``registry.ALIASES``，
因此 ``main.py`` 需要显式 ``import ncm_player.commands``。
"""
from __future__ import annotations

# 逐个导入命令模块：它们的 @command 装饰器会把命令注册进 registry。
# 这些导入是「副作用导入」，不能因为「未使用」而被删掉。
from . import account          # noqa: F401  登录 / 扫码 / Cookie
from . import comment          # noqa: F401  评论页
from . import discover         # noqa: F401  排行榜 / 歌单 / 歌手 / 专辑 / 推荐
from . import download         # noqa: F401  下载
from . import help as _help    # noqa: F401  help / about（避免遮蔽内置 help）
from . import info             # noqa: F401  歌曲信息 / 歌词
from . import misc             # noqa: F401  界面与其它
from . import playback         # noqa: F401  播放控制
from . import search           # noqa: F401  搜索 / 翻页
from .registry import ALIASES, COMMANDS, command

__all__ = ["ALIASES", "COMMANDS", "command"]
