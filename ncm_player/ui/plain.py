#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import queue
import sys
import threading
import time
from typing import TYPE_CHECKING, Optional

from ..ansi import _CSI_RE
from ..i18n import t
from ..textwidth import fmt_time

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

# --------------------------------------------------------------------------
# 纯文本模式（管道 / 脚本 / 无 TTY 环境）
# --------------------------------------------------------------------------

class PlainUI:
    def __init__(self, app: Application):
        self.app = app
        if not sys.stdout.isatty():
            app.theme.enable(False)
        self._printed = 0
        self._lyric_idx = -2
        self._last_progress = 0.0

    def _flush_messages(self) -> None:
        msgs = self.app.messages
        for line in msgs[self._printed:]:
            print(_CSI_RE.sub("", line))
        self._printed = len(msgs)

    def _tick(self) -> None:
        self.app.pump_events()
        self._flush_messages()
        engine = self.app.engine
        if engine.state in ("playing", "paused"):
            idx = engine.lyric_index()
            if idx != self._lyric_idx and idx >= 0 and engine.lyric.lines:
                self._lyric_idx = idx
                line = engine.lyric.lines[idx]
                text = line.main
                if line.trans and self.app.cfg.get("translation", True):
                    text = f"{text} / {line.trans}"
                print(f"♪ {text}")
                sys.stdout.flush()
            now = time.time()
            if now - self._last_progress >= 15:
                self._last_progress = now
                print(f"  {engine.status_icon()} {fmt_time(engine.position())}"
                      f"/{fmt_time(engine.duration)} "
                      f"({int(engine.progress() * 100)}%)")
                sys.stdout.flush()

    def run(self) -> None:
        app = self.app
        app.startup()
        self._flush_messages()
        eof = False
        idle_ticks = 0
        # 标准输入改用后台线程读取：Windows 的 select() 只支持套接字，
        # 不能用来等管道；用线程 + 队列在所有平台行为一致。
        inbox: "queue.Queue[Optional[str]]" = queue.Queue()

        def _pump() -> None:
            try:
                for line in sys.stdin:
                    inbox.put(line)
            except (OSError, ValueError):
                pass
            inbox.put(None)                     # EOF 哨兵

        reader = threading.Thread(target=_pump, daemon=True)
        reader.start()
        try:
            while app.running:
                if not eof:
                    try:
                        line = inbox.get(timeout=0.5)
                    except queue.Empty:
                        line = ""                # 超时无输入，继续跑界面
                    else:
                        if line is None:        # 输入结束
                            eof = True
                            eng = app.engine
                            if not sys.stdin.isatty() and eng.queue:
                                # 脚本模式：把队列改成"顺序播完即停"，保证进程能自然退出
                                eng.mode = "seq"
                                if eng.index > 0:
                                    eng.queue = eng.queue[eng.index:]
                                    eng.index = 0
                                self.app.info(
                                    t('（输入结束：按顺序播放一遍队列后自动退出，Ctrl-C 可立即退出）'))
                            else:
                                self.app.info(
                                    t('（输入结束，播放仍在继续，Ctrl-C 退出）'))
                        else:
                            self._flush_messages()
                            app.execute(line.strip())
                            self._flush_messages()
                            if not app.running:
                                break
                else:
                    time.sleep(0.35)
                self._tick()
                # 输入结束后：若播放自然停稳（顺序播放到尾 / 无队列）且没有
                # 后台任务（例如 download），即可退出
                if eof:
                    if app.engine.state == "idle" and not app.has_pending_jobs():
                        idle_ticks += 1
                        if idle_ticks >= 3:
                            break
                    else:
                        idle_ticks = 0
        except KeyboardInterrupt:
            app.info(t('已中断'))
        finally:
            self._flush_messages()
            app.shutdown()
