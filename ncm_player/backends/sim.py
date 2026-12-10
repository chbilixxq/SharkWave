#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import threading
import time
from typing import Callable, Optional, Tuple

from ..i18n import t
from ..util import clamp
from .base import PlaybackBackend


class SimBackend(PlaybackBackend):
    name = "sim"
    label = t('模拟播放')
    caps = {"pause", "seek", "volume", "exact"}

    def __init__(self, volume: int = 80, cfg_dir: Optional[str] = None):
        super().__init__(volume, cfg_dir)
        self._pos = 0.0
        self._tick_stop = threading.Event()

    @classmethod
    def probe(cls) -> Tuple[bool, str]:
        return True, ""

    def display_name(self) -> str:
        """界面上显示成「模拟播放」，别让人以为真在出声。"""
        return t('模拟播放')

    def start(self, url: str, offset: float = 0.0, duration: float = 0.0,
              on_end: Optional[Callable[[str], None]] = None,
              on_error: Optional[Callable[[str], None]] = None) -> None:
        self._bump_gen()                 # 先失效旧的 tick 线程
        self.stop()
        self._on_end, self._on_error = on_end, on_error
        self.duration = float(duration or 0.0)
        self._ended_flag = False
        self._pos = float(offset or 0.0)
        with self._lock:
            self._running = True
            self._start_ts = time.monotonic()
            self._base_offset = self._pos
            self._paused_total = 0.0
            self._paused = False
            self._pause_ts = 0.0
            self._pos_cache = self._pos
        gen = self._gen
        self._tick_stop.clear()
        threading.Thread(target=self._tick, args=(gen,), daemon=True).start()

    def _tick(self, gen: int) -> None:
        while not self._tick_stop.is_set() and self._gen_alive(gen):
            time.sleep(0.1)
            with self._lock:
                if not self._running or self._paused:
                    continue
            pos = self._wall_position()
            self._pos = pos
            if self.duration and pos >= self.duration - 0.05:
                self._pos = self.duration
                self._mark_end("eof")
                return

    def stop(self) -> None:
        self._tick_stop.set()
        with self._lock:
            self._running = False
            self._ended_flag = True

    def pause(self) -> bool:
        with self._lock:
            if self._paused:
                return True
            self._pos = self._wall_position()
            self._paused = True
            self._pause_ts = time.monotonic()
            self._running = False
        return True

    def resume(self) -> bool:
        with self._lock:
            if not self._paused:
                return True
            self._paused = False
            self._base_offset = self._pos
            self._start_ts = time.monotonic()
            self._paused_total = 0.0
            self._running = True
        return True

    def seek(self, position: float) -> bool:
        position = max(0.0, position)
        with self._lock:
            self._pos = position
            self._base_offset = position
            self._start_ts = time.monotonic()
            self._paused_total = 0.0
        return True

    def set_volume(self, volume: int) -> bool:
        self.volume = int(clamp(volume, 0, 100))
        return True

    def position(self) -> float:
        with self._lock:
            if self._paused or not self._running:
                return min(self._pos, self.duration or self._pos)
        return min(self._wall_position(), self.duration or 10 ** 9)
