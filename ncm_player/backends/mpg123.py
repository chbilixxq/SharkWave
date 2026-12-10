#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import subprocess
import threading
import time
from typing import Callable, Optional, Tuple

from ..i18n import t
from .base import BackendError, _find_binary
from .ffplay import FfplayBackend


class Mpg123Backend(FfplayBackend):
    name = "mpg123"
    label = "mpg123"
    aliases: Tuple[str, ...] = ()   # 别继承 ffplay 那边的 ffmpeg 别名 —— 那是另一个内核
    caps = {"pause", "seek"}

    def __init__(self, volume: int = 80, cfg_dir: Optional[str] = None):
        super().__init__(volume, cfg_dir)
        self.binary = _find_binary(["mpg123"])
        # 这一档用的是 mpg123 自己：别继承 ffplay 那边的工具名，
        # 否则界面上会显示成「ffplay」，跟真正跑的进程对不上
        self.tool = "mpg123"
        self.tool_name = "mpg123"

    @classmethod
    def available(cls) -> bool:
        return bool(_find_binary(["mpg123"]))

    @classmethod
    def probe(cls) -> Tuple[bool, str]:
        return (True, "") if _find_binary(["mpg123"]) else (False, t('未找到 mpg123'))

    def start(self, url: str, offset: float = 0.0, duration: float = 0.0,
              on_end: Optional[Callable[[str], None]] = None,
              on_error: Optional[Callable[[str], None]] = None) -> None:
        self._bump_gen()                 # 先失效旧监听线程
        self.stop()
        self._on_end, self._on_error = on_end, on_error
        self.duration = float(duration or 0.0)
        self._ended_flag = False
        self._current_url = url
        binary = self.binary
        if not binary:
            raise BackendError(t('未找到 mpg123'))
        cmd = [binary, "--quiet", "-r", "44100"]
        if offset and offset > 0.3:
            cmd += ["--start", f"{offset:.2f}"]
        cmd.append(url)
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            raise BackendError(t('启动 mpg123 失败：{exc}', exc=exc)) from exc
        gen = self._gen
        with self._lock:
            self._running = True
            self._start_ts = time.monotonic()
            self._base_offset = float(offset or 0.0)
            self._paused_total = 0.0
            self._paused = False
            self._pause_ts = 0.0
        threading.Thread(target=self._watch, args=(gen,), daemon=True).start()


# -- 模拟后端：无声环境 / 自动化测试 --------------------------------------
