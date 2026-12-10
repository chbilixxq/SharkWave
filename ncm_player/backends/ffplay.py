#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import threading
import time
from typing import Callable, List, Optional, Tuple

from ..i18n import t
from ..util import clamp, ensure_dir
from .base import BackendError, PlaybackBackend, _find_binary, _silent_wav

# SIGSTOP / SIGCONT 是 POSIX 专有信号，Windows 上不存在。
# 用信号挂起/恢复 ffplay 的做法在 Windows 上不可用，需要先探测。
_HAS_SIGSTOP = hasattr(signal, "SIGSTOP")
_HAS_SIGCONT = hasattr(signal, "SIGCONT")

class FfplayBackend(PlaybackBackend):
    """ffplay 后端；系统里没有 ffplay 时自动改用 ffmpeg（同参数体系）。

    自动探测时这一档叫「ffmpeg」：有 ffplay 就用 ffplay（能暂停），
    没有就用 ffmpeg（同一套参数体系），界面上显示真正被调起来的那个。
    """

    name = "ffplay"
    label = "ffmpeg"
    aliases: Tuple[str, ...] = ("ffmpeg",)
    caps = {"pause", "seek", "volume"}
    _ffmpeg_out: Optional[Tuple[str, str]] = None    # (格式, 目标) 探测缓存

    _prefer_tool: Optional[str] = None     # 探测后锁定实际可用的工具

    @classmethod
    def _resolve(cls) -> Tuple[Optional[str], str]:
        if cls._prefer_tool == "ffmpeg":
            ffmpeg = _find_binary(["ffmpeg"])
            if ffmpeg:
                return ffmpeg, "ffmpeg"
        ffplay = _find_binary(["ffplay"])
        if ffplay:
            return ffplay, "ffplay"
        ffmpeg = _find_binary(["ffmpeg"])
        if ffmpeg:
            return ffmpeg, "ffmpeg"
        return None, ""

    def __init__(self, volume: int = 80, cfg_dir: Optional[str] = None):
        super().__init__(volume, cfg_dir)
        self.binary, self.tool = self._resolve()
        self.tool_name = self.tool or "ffplay"
        self.proc: Optional[subprocess.Popen] = None
        self._current_url: Optional[str] = None
        self._stderr_tail: List[str] = []

    @classmethod
    def available(cls) -> bool:
        return bool(cls._resolve()[0])

    @classmethod
    def probe(cls) -> Tuple[bool, str]:
        binary, tool = cls._resolve()
        if not binary:
            return False, t('未找到 ffplay / ffmpeg')
        tmp = os.path.join(ensure_dir(os.path.join(tempfile.gettempdir(), "ncm-probe")),
                           f"p{os.getpid()}.wav")
        if not _silent_wav(tmp):
            return False, t('无法写入临时文件')
        try:
            if tool == "ffplay":
                proc = subprocess.run(
                    [binary, "-nodisp", "-autoexit", "-loglevel", "error",
                     "-t", "0.05", tmp],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, timeout=25,
                )
                err = proc.stderr.decode("utf-8", "replace").strip()
                # ffplay 在无声卡环境也会以 0 退出，需同时检查 stderr
                if proc.returncode == 0 and "audio open failed" not in err \
                        and "Failed to open" not in err:
                    cls._prefer_tool = None
                    return True, ""
                # ffplay 不可用（多为无声卡环境）→ 继续尝试 ffmpeg 通道
                cls._prefer_tool = "ffmpeg"
                binary, tool = cls._resolve()
                if not binary or tool != "ffmpeg":
                    return False, err[-160:] or t('ffplay 无法播放')
            # ffmpeg：按 alsa → pulse → null 顺序找可用输出
            for fmt, target in (("alsa", "default"), ("pulse", "default"),
                                ("null", "-")):
                proc = subprocess.run(
                    [binary, "-v", "error", "-nostdin", "-i", tmp, "-t", "0.05",
                     "-f", fmt, "-y", target],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, timeout=25,
                )
                if proc.returncode == 0:
                    cls._ffmpeg_out = (fmt, target)
                    return True, ("" if fmt != "null"
                                  else t('已找到 ffmpeg（无音频设备，仅静音驱动）'))
            return False, t('ffmpeg 无法输出音频')
        except subprocess.TimeoutExpired:
            return True, ""     # 卡住说明在放，只是没退出
        except Exception as exc:
            return False, str(exc)

    def start(self, url: str, offset: float = 0.0, duration: float = 0.0,
              on_end: Optional[Callable[[str], None]] = None,
              on_error: Optional[Callable[[str], None]] = None) -> None:
        self._bump_gen()                 # 先失效旧监听线程，避免误判为“播放结束”
        self.stop()
        self._on_end, self._on_error = on_end, on_error
        self.duration = float(duration or 0.0)
        self._ended_flag = False
        self._stderr_tail = []
        self._current_url = url
        gain = round(self.volume / 100.0 * 4.0, 2)   # ffplay 音量为 0~4 倍
        if not self.binary:
            self.binary, self.tool = self._resolve()
        if not self.binary:
            raise BackendError(t('未找到 ffplay / ffmpeg'))
        if self.tool == "ffmpeg":
            out = type(self)._ffmpeg_out or ("null", "-")
            cmd = [self.binary, "-v", "error", "-nostdin", "-re"]
            if offset and offset > 0.3:
                cmd += ["-ss", f"{offset:.3f}"]
            cmd += ["-i", url, "-vn", "-sn", "-af", f"volume={gain}",
                    "-f", out[0], "-y", out[1]]
        else:
            # 注意：ffplay 不接受 -re（会把它当成带值选项）；音量用 -volume，
            # 音频输出本身按实时速率节流，无需 -re
            cmd = [self.binary, "-nodisp", "-autoexit", "-loglevel", "warning",
                   "-vn", "-sn", "-volume", str(self.volume)]
            if offset and offset > 0.3:
                cmd += ["-ss", f"{offset:.3f}"]
            cmd.append(url)
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            raise BackendError(
                t('启动 {_self_tool} 失败：{exc}', _self_tool=self.tool, exc=exc)
            ) from exc
        gen = self._gen
        with self._lock:
            self._running = True
            self._start_ts = time.monotonic()
            self._base_offset = float(offset or 0.0)
            self._paused_total = 0.0
            self._paused = False
            self._pause_ts = 0.0
        threading.Thread(target=self._watch, args=(gen,), daemon=True).start()

    def _watch(self, gen: int) -> None:
        proc = self.proc
        if not proc:
            return
        born = time.monotonic()

        def pump() -> None:
            try:
                stderr = proc.stderr
                if stderr is None:
                    return
                for raw in iter(stderr.readline, b""):
                    line = raw.decode("utf-8", "replace").rstrip()
                    if line:
                        self._stderr_tail.append(line)
                        if len(self._stderr_tail) > 12:
                            self._stderr_tail.pop(0)
            except (ValueError, OSError):
                pass

        # 注意：这里别叫 t —— t 是 i18n 的翻译函数，遮蔽了会在出错分支里炸
        thread = threading.Thread(target=pump, daemon=True)
        thread.start()
        code = proc.wait()
        thread.join(timeout=1.0)
        if not self._gen_alive(gen):
            return                     # 旧进程：已被新一代播放取代
        alive = time.monotonic() - born
        with self._lock:
            ended = self._ended_flag
        if ended:
            return
        detail = self._stderr_tail[-1] if self._stderr_tail else ""
        audio_broken = any("audio open failed" in ln or "Failed to open" in ln
                           for ln in self._stderr_tail)
        if audio_broken or (alive < 1.5 and code != 0):
            self._fail(t('{_self_tool} 无法播放（{_detail_or_f_退出码__code__}）', _self_tool=self.tool, _detail_or_f_退出码__code__=detail or f'退出码 {code}'))
        else:
            self._mark_end("eof")

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        with self._lock:
            was_running = self._running
            self._running = False
            self._ended_flag = True
        if proc:
            try:
                if was_running and proc.poll() is None:
                    if _HAS_SIGCONT:
                        try:
                            os.kill(proc.pid, signal.SIGCONT)
                        except (OSError, AttributeError, ValueError):
                            pass
                    proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                if proc.stderr:
                    proc.stderr.close()
            except Exception:
                pass

    def pause(self) -> bool:
        proc = self.proc
        if not proc or proc.poll() is not None:
            return False
        if not _HAS_SIGSTOP:
            # Windows 没有 SIGSTOP/SIGCONT，无法用信号挂起 ffplay
            return False
        try:
            os.kill(proc.pid, signal.SIGSTOP)
        except (OSError, AttributeError, ValueError):
            return False
        with self._lock:
            if not self._paused:
                self._paused = True
                self._pause_ts = time.monotonic()
        return True

    def resume(self) -> bool:
        proc = self.proc
        if not proc or proc.poll() is not None:
            return False
        if not _HAS_SIGCONT:
            return False
        try:
            os.kill(proc.pid, signal.SIGCONT)
        except (OSError, AttributeError, ValueError):
            return False
        with self._lock:
            if self._paused:
                self._paused_total += time.monotonic() - self._pause_ts
                self._paused = False
        return True

    def seek(self, position: float) -> bool:
        position = max(0.0, position)
        if not self._current_url:
            return False
        self._restart(max(position, 0.0))
        return True

    def set_volume(self, volume: int) -> bool:
        self.volume = int(clamp(volume, 0, 100))
        if self._current_url and self.is_playing() and not self._paused:
            self._restart(self.position())
        return True

    def _restart(self, offset: float) -> None:
        url = self._current_url
        if not url:
            return
        on_end, on_error = self._on_end, self._on_error
        duration = self.duration
        self.start(url, offset=offset, duration=duration,
                   on_end=on_end, on_error=on_error)

    def position(self) -> float:
        return self._wall_position()


# -- mpg123：极轻量后备 ----------------------------------------------------
