#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import random
import socket
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..i18n import t
from ..util import clamp, ensure_dir, safe_json
from .base import BackendError, PlaybackBackend, _find_binary, _silent_wav


class MpvBackend(PlaybackBackend):
    name = "mpv"
    label = "mpv"
    caps = {"pause", "seek", "volume", "exact"}
    _probe_ao: Optional[str] = None      # None=未探测 / "auto"=系统默认 / "null"=静音驱动

    def __init__(self, volume: int = 80, cfg_dir: Optional[str] = None):
        super().__init__(volume, cfg_dir)
        self.binary = _find_binary(["mpv"])
        self._ao = type(self)._probe_ao
        self.proc: Optional[subprocess.Popen] = None
        self.sock_path = ""
        self.sock: Optional[socket.socket] = None
        self._reader: Optional[threading.Thread] = None
        self._req_id = 0
        self._responses: Dict[int, Dict[str, Any]] = {}
        self._props: Dict[str, Any] = {}

    @classmethod
    def available(cls) -> bool:
        return bool(_find_binary(["mpv"]))

    @classmethod
    def probe(cls) -> Tuple[bool, str]:
        """先试系统默认音频输出；不行再退回 ao=null（无声环境仍可驱动）。"""
        binary = _find_binary(["mpv"])
        if not binary:
            cls._probe_ao = None
            return False, t('未找到 mpv')
        tmp = os.path.join(ensure_dir(os.path.join(tempfile.gettempdir(), "ncm-probe")),
                           f"p{os.getpid()}.wav")
        if not _silent_wav(tmp):
            cls._probe_ao = None
            return False, t('无法写入临时文件')
        last_err = ""
        for ao in (None, "null"):
            cmd = [binary, "--no-video", "--really-quiet"]
            if ao:
                cmd.append(f"--ao={ao}")
            cmd += ["--frames=1", tmp]
            try:
                proc = subprocess.run(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    timeout=20,
                )
            except subprocess.TimeoutExpired:
                cls._probe_ao = "auto" if ao is None else "null"
                return True, ""
            except Exception as exc:        # noqa: BLE001
                last_err = str(exc)
                continue
            if proc.returncode == 0:
                cls._probe_ao = "auto" if ao is None else "null"
                return True, ("" if ao is None
                              else t('已找到 mpv（无音频设备，仅静音驱动）'))
            last_err = proc.stderr.decode("utf-8", "replace")[-160:]
        cls._probe_ao = None
        return False, last_err or t('mpv 无法播放')

    # -- IPC -----------------------------------------------------------
    def _connect(self, timeout: float = 6.0) -> None:
        end = time.monotonic() + timeout
        last: Optional[Exception] = None
        while time.monotonic() < end:
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(1.0)
                s.connect(self.sock_path)
                s.settimeout(None)
                self.sock = s
                return
            except OSError as exc:
                last = exc
                time.sleep(0.15)
        raise BackendError(t('无法连接 mpv IPC：{last}', last=last))

    def _send(self, command: List[Any], wait_id: bool = True,
              timeout: float = 4.0) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self.sock:
                return None
            self._req_id += 1
            rid = self._req_id
            payload = json.dumps({"command": command, "request_id": rid}) + "\n"
            try:
                self.sock.sendall(payload.encode())
            except OSError:
                return None
        if not wait_id:
            return None
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                if rid in self._responses:
                    return self._responses.pop(rid)
            time.sleep(0.02)
        return None

    def _reader_loop(self, gen: int) -> None:
        buf = b""
        sock = self.sock
        if sock is None:
            return
        while self._gen_alive(gen):
            try:
                chunk = sock.recv(8192)
            except (OSError, ConnectionError):
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                msg = safe_json(line.decode("utf-8", "replace"), None)
                if not isinstance(msg, dict):
                    continue
                if "request_id" in msg and msg["request_id"] is not None:
                    with self._lock:
                        self._responses[int(msg["request_id"])] = msg
                    continue
                if msg.get("event") == "property-change":
                    name = str(msg.get("name") or "")
                    if not name:
                        continue
                    self._props[name] = msg.get("data")
                    if name == "eof-reached" and msg.get("data"):
                        self._mark_end("eof")

    # -- 控制 ----------------------------------------------------------
    def start(self, url: str, offset: float = 0.0, duration: float = 0.0,
              on_end: Optional[Callable[[str], None]] = None,
              on_error: Optional[Callable[[str], None]] = None) -> None:
        self._bump_gen()                 # 先失效旧监听线程，避免误判为“播放结束”
        self.stop()
        self._on_end, self._on_error = on_end, on_error
        self.duration = float(duration or 0.0)
        self._ended_flag = False
        self._props = {}
        sock_dir = ensure_dir(os.path.join(tempfile.gettempdir(), "ncm-mpv"))
        self.sock_path = os.path.join(
            sock_dir, f"mpv-{os.getpid()}-{random.randint(1000, 9999)}.sock")
        try:
            os.remove(self.sock_path)
        except OSError:
            pass
        if self._ao is None:                 # 用户显式指定内核时也要探测一次
            ok, _ = type(self).probe()
            self._ao = type(self)._probe_ao if ok else "auto"
        binary = self.binary
        if not binary:
            raise BackendError(t('未找到 mpv'))
        cmd = [
            binary, "--no-video", "--really-quiet",
            f"--input-ipc-server={self.sock_path}",
            f"--volume={self.volume}",
            "--no-input-default-bindings", "--input-terminal=no",
            "--msg-level=all=warn",
        ]
        if self._ao == "null":
            cmd.append("--ao=null")
        if offset and offset > 0.5:
            cmd.append(f"--start={offset:.3f}")
        if self.duration > 0:
            cmd.append(f"--length={self.duration + 1:.3f}")
        cmd.append(url)
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise BackendError(t('启动 mpv 失败：{exc}', exc=exc)) from exc
        self._connect()
        gen = self._gen
        with self._lock:
            self._running = True
            self._start_ts = time.monotonic()
            self._base_offset = float(offset or 0.0)
            self._paused_total = 0.0
            self._paused = False
            self._pause_ts = 0.0
        for prop in ("time-pos", "duration", "pause", "eof-reached", "volume"):
            self._send(["observe_property", random.randint(1, 1 << 30), prop], wait_id=False)
        self._reader = threading.Thread(target=self._reader_loop, args=(gen,), daemon=True)
        self._reader.start()
        threading.Thread(target=self._wait_exit, args=(gen,), daemon=True).start()

    def _wait_exit(self, gen: int) -> None:
        proc = self.proc
        if not proc:
            return
        code = proc.wait()
        time.sleep(0.15)
        if not self._gen_alive(gen):
            return                     # 已被新一代播放取代，忽略本次退出
        with self._lock:
            ended = self._ended_flag
        if not ended:
            if code == 0:
                self._mark_end("eof")
            else:
                self._fail(t('mpv 异常退出（code={code}）', code=code))

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        with self._lock:
            self._running = False
            self._ended_flag = True
        try:
            if self.sock:
                self._send(["quit"], wait_id=False, timeout=0.3)
        except Exception:
            pass
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if self.sock_path:
            try:
                os.remove(self.sock_path)
            except OSError:
                pass

    def pause(self) -> bool:
        ok = self._send(["set_property", "pause", True]) is not None
        if ok:
            with self._lock:
                if not self._paused:
                    self._paused = True
                    self._pause_ts = time.monotonic()
        return ok

    def resume(self) -> bool:
        ok = self._send(["set_property", "pause", False]) is not None
        if ok:
            with self._lock:
                if self._paused:
                    self._paused_total += time.monotonic() - self._pause_ts
                    self._paused = False
        return ok

    def seek(self, position: float) -> bool:
        position = max(0.0, position)
        ok = self._send(["seek", position, "absolute"]) is not None
        if ok:
            with self._lock:
                self._base_offset = position
                self._start_ts = time.monotonic()
                self._paused_total = 0.0
                if self._paused:
                    self._pause_ts = time.monotonic()
        return ok

    def set_volume(self, volume: int) -> bool:
        self.volume = int(clamp(volume, 0, 100))
        return self._send(["set_property", "volume", float(self.volume)]) is not None

    def position(self) -> float:
        resp = self._send(["get_property", "time-pos"], timeout=1.0)
        if resp and resp.get("data") is not None:
            try:
                return max(0.0, float(resp["data"]))
            except (TypeError, ValueError):
                pass
        cached = self._props.get("time-pos")
        if isinstance(cached, (int, float)):
            return float(cached)
        return self._wall_position()


# -- ffplay：ffmpeg 自带播放器，功能精简但普及率高 --------------------------
