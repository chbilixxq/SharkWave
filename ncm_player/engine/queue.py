#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放队列：歌曲列表 / 当前下标 / 已播历史 / 播放模式。

从 ``engine.py`` 里独立出来的一块 —— 它只管「接下来播哪一首」，
不碰播放内核、歌词与网络请求。
"""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

from ..models import Song

#: 四种播放模式
PLAY_MODES = ("list", "one", "seq", "shuffle")


class PlaybackQueue:
    """播放队列。"""

    def __init__(self, mode: str = "list"):
        self.songs: List[Song] = []
        self.index: int = -1
        self.history: List[int] = []
        self.mode: str = mode if mode in PLAY_MODES else "list"
        self.source: str = ""

    # -- 基本操作 ------------------------------------------------------
    def set(self, songs: List[Song], start: int = 0, source: str = "") -> int:
        """整队列替换，返回钳制后的起始下标（队列为空时返回 -1）。"""
        self.songs = [s for s in songs if s]
        self.index = -1
        self.history = []
        self.source = source
        if not self.songs:
            return -1
        return max(0, min(start, len(self.songs) - 1))

    def append(self, songs: List[Song], source: str = "") -> None:
        """追加到队尾。"""
        self.songs.extend(s for s in songs if s)
        if source:
            self.source = source

    def clear(self) -> None:
        self.songs = []
        self.index = -1
        self.history = []
        self.source = ""

    @property
    def length(self) -> int:
        return len(self.songs)

    @property
    def current(self) -> Optional[Song]:
        if 0 <= self.index < len(self.songs):
            return self.songs[self.index]
        return None

    def at(self, index: int) -> Optional[Song]:
        if 0 <= index < len(self.songs):
            return self.songs[index]
        return None

    def upcoming(self, count: int = 5) -> List[Tuple[int, Song]]:
        """接下来要播的若干首（下标 + 歌曲）。"""
        out: List[Tuple[int, Song]] = []
        for i in range(self.index + 1, min(len(self.songs), self.index + 1 + count)):
            out.append((i, self.songs[i]))
        return out

    def mark_played(self, index: int) -> None:
        """记入已播历史（随机模式用它避免立刻重复）。"""
        if index in self.history[-50:]:
            return
        self.history.append(index)

    # -- 下一首 --------------------------------------------------------
    def next_index(self) -> Optional[int]:
        """按当前播放模式算出下一首的下标；没有下一首时返回 None。"""
        n = len(self.songs)
        if n == 0:
            return None
        if self.mode == "one":
            return self.index
        if self.mode == "shuffle":
            if n == 1:
                return 0
            pool = [i for i in range(n) if i != self.index]
            recent = set(self.history[-max(1, n // 2):])
            preferred = [i for i in pool if i not in recent]
            choices = preferred or pool
            return random.choice(choices)
        if self.mode == "seq":
            if self.index + 1 >= n:
                return None
            return self.index + 1
        return (self.index + 1) % n
