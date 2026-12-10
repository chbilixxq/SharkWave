#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import shutil
import struct
import threading
import time
from typing import Callable, Optional, Sequence, Tuple

from ..constants import APP_ROOT
from ..i18n import t
from ..util import clamp, config_home

# --------------------------------------------------------------------------
# 播放后端（mpv / ffplay / mpg123 / 模拟），统一抽象
# --------------------------------------------------------------------------

class BackendError(Exception):
    """后端启动或运行失败。"""


def _find_binary(names: Sequence[str]) -> Optional[str]:
    """在 PATH 与若干常见位置查找可执行文件（支持 tools/ffbin 便携目录）。"""
    extra_dirs = [
        os.path.join(APP_ROOT, "tools", "ffbin"),
        os.path.join(APP_ROOT, "tools"),
        os.path.join(os.getcwd(), "tools", "ffbin"),
    ]
    for name in names:
        found = shutil.which(name)
        if found:
            return found
        for d in extra_dirs:
            cand = os.path.join(d, name)
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand
    return None


def _silent_wav(path: str) -> bool:
    """生成 0.08 秒静音 WAV，用于探测播放器是否真的可用。"""
    try:
        rate = 8000
        frames = rate * 8 // 100
        data = b"\x00\x00" * frames
        with open(path, "wb") as fh:
            fh.write(b"RIFF")
            fh.write(struct.pack("<I", 36 + len(data)))
            fh.write(b"WAVEfmt ")
            fh.write(struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16))
            fh.write(b"data")
            fh.write(struct.pack("<I", len(data)))
            fh.write(data)
        return True
    except OSError:
        return False


class PlaybackBackend:
    """播放内核基类：只负责“把一个 URL 播出来”，队列逻辑归 Player 管。"""

    name = "base"
    label = t('基础')
    #: 同一内核的其它叫法（命令行里等价可用）
    aliases: Tuple[str, ...] = ()
    caps: set = set()          # pause / seek / volume / exact

    def __init__(self, volume: int = 80, cfg_dir: Optional[str] = None):
        self.volume = int(clamp(volume, 0, 100))
        self.cfg_dir = cfg_dir or config_home()
        self.duration = 0.0
        self.tool_name = self.name      # 实际使用的可执行文件名（可能与 name 不同）
        self._on_end: Optional[Callable[[str], None]] = None
        self._on_error: Optional[Callable[[str], None]] = None
        self._lock = threading.RLock()
        self._running = False
        self._start_ts = 0.0
        self._base_offset = 0.0
        self._paused_total = 0.0
        self._pause_ts = 0.0
        self._paused = False
        self._ended_flag = False
        self._gen = 0            # 播放“代际”：防止旧进程监听线程误杀新音轨

    def _bump_gen(self) -> int:
        with self._lock:
            self._gen += 1
            return self._gen

    def _gen_alive(self, gen: int) -> bool:
        with self._lock:
            return gen == self._gen

    # -- 能力探测 ------------------------------------------------------
    @classmethod
    def available(cls) -> bool:
        return True

    @classmethod
    def probe(cls) -> Tuple[bool, str]:
        """轻量探测后端能否正常工作，返回 (可用, 原因)。"""
        return True, ""

    # -- 展示 ----------------------------------------------------------
    def display_name(self) -> str:
        """界面上显示的内核名。

        默认用真正被调起来的那个可执行程序名（``ffplay`` / ``ffmpeg`` /
        ``mpv`` / ``mpg123``），这样界面上写什么就去跑什么。
        """
        return self.tool_name

    # -- 播放控制 ------------------------------------------------------
    def start(self, url: str, offset: float = 0.0, duration: float = 0.0,
              on_end: Optional[Callable[[str], None]] = None,
              on_error: Optional[Callable[[str], None]] = None) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def pause(self) -> bool:
        return False

    def resume(self) -> bool:
        return False

    def seek(self, position: float) -> bool:
        return False

    def set_volume(self, volume: int) -> bool:
        self.volume = int(clamp(volume, 0, 100))
        return False

    def position(self) -> float:
        """当前播放位置（秒）。"""
        return 0.0

    def is_playing(self) -> bool:
        return self._running

    # -- 内部 ----------------------------------------------------------
    def _mark_end(self, reason: str = "eof") -> None:
        with self._lock:
            if self._ended_flag or not self._running:
                return
            self._ended_flag = True
            self._running = False
        cb = self._on_end
        if cb:
            cb(reason)

    def _fail(self, message: str) -> None:
        with self._lock:
            if self._ended_flag:
                return
            self._ended_flag = True
            self._running = False
        cb = self._on_error
        if cb:
            cb(message)

    def _wall_position(self) -> float:
        """基于墙钟的位置估算（用于非精确定位的后端）。"""
        with self._lock:
            if not self._running:
                return max(0.0, min(self._base_offset, self.duration or self._base_offset))
            now = time.monotonic()
            paused = self._paused_total + (
                (now - self._pause_ts) if self._paused else 0.0
            )
            pos = self._base_offset + (now - self._start_ts) - paused
        if self.duration > 0:
            pos = min(pos, self.duration)
        return max(0.0, pos)


# -- mpv：功能最完整的后端（推荐） ----------------------------------------
