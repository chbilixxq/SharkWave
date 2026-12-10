#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放引擎（拆分后的包）。

拆分前是一个 594 行的 ``engine.py``，同时承担六类职责：
播放队列、四种播放模式、歌词状态、进度计算、下一首预取、后端降级。
现在按职责拆成几个小模块，:class:`PlayerEngine` 只做编排：

* :mod:`~ncm_player.engine.queue`    —— 队列与播放模式
* :mod:`~ncm_player.engine.lyrics`   —— 歌词状态
* :mod:`~ncm_player.engine.cache`    —— 本地缓存
* :mod:`~ncm_player.engine.backends` —— 播放内核管理
* :mod:`~ncm_player.engine.player`   —— 状态机与编排

对外接口（``PlayerEngine`` 的属性与方法名）与拆分前完全一致。
"""
from __future__ import annotations

from .backends import BackendManager
from .cache import SongCache
from .lyrics import LyricState
from .player import PlayerEngine
from .queue import PlaybackQueue

__all__ = [
    "PlayerEngine",
    "PlaybackQueue",
    "LyricState",
    "SongCache",
    "BackendManager",
]
