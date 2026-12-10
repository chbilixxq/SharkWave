#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""歌词状态：加载（异步）、当前行定位。

从 ``engine.py`` 里独立出来的一块 —— 它只管歌词，
不碰队列、播放内核与下载。
"""
from __future__ import annotations

import threading
from typing import Callable, Optional

from ..models import LyricSheet, Song


class LyricState:
    """当前这首歌的歌词。"""

    def __init__(self) -> None:
        self.sheet: LyricSheet = LyricSheet()
        self.loading: bool = False
        self._token: int = 0

    def reset(self) -> None:
        """切歌时清空歌词。"""
        self._token += 1
        self.sheet = LyricSheet()
        self.loading = True

    def load_async(self, song: Song,
                   fetch: Callable[[int], LyricSheet],
                   on_loaded: Callable[[Song, LyricSheet], None]) -> None:
        """后台加载歌词；切歌后旧请求的结果会被丢弃。"""
        token = self._token
        song_id = song.id

        def worker() -> None:
            try:
                sheet: Optional[LyricSheet] = fetch(song_id)
            except Exception:
                sheet = None
            if token != self._token:
                return                       # 已经切到别的歌了
            self.loading = False
            if sheet is not None:
                self.sheet = sheet
                on_loaded(song, sheet)

        threading.Thread(target=worker, daemon=True).start()

    def index_at(self, position: float) -> int:
        """当前播放位置对应的歌词行下标（-1 表示尚未开始）。"""
        if self.sheet is None:
            return -1
        return self.sheet.index_at(position)
