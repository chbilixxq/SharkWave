#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import queue
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from .backends import available_backends, select_backend
from .backends.base import BackendError, PlaybackBackend
from .backends.sim import SimBackend
from .client import ApiError
from .constants import PLAY_MODES, PLAY_MODE_NAMES
from .models import LyricSheet, Song
from .textwidth import fmt_time
from .util import clamp, ensure_dir
from .i18n import t
if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from .api import NcmApi
    from .config import Config

# --------------------------------------------------------------------------
# 播放引擎：队列 / 模式 / 歌词 / 进度
# --------------------------------------------------------------------------

class PlayerEngine:
    """把“歌曲队列 + 播放内核 + 歌词”粘在一起。"""

    def __init__(self, api: NcmApi, cfg: Config, cfg_dir: str):
        self.api = api
        self.cfg = cfg
        self.cfg_dir = cfg_dir
        self.events: "queue.Queue[Tuple[Any, ...]]" = queue.Queue()

        self.queue: List[Song] = []
        self.index: int = -1
        self.mode: str = str(cfg.get("mode", "list"))
        self.queue_source: str = ""
        self.history: List[int] = []          # 已播放的下标（随机模式用）

        self.state: str = "idle"              # idle / loading / playing / paused
        self.current: Optional[Song] = None
        self.lyric = LyricSheet()
        self.lyric_loading = False

        self.volume: int = int(clamp(int(cfg.get("volume", 80)), 0, 100))
        self.duration: float = 0.0
        self.started_at: float = 0.0          # 本首歌开始时间（用于 prev 判断）

        self._url_cache: Dict[int, Dict[str, Any]] = {}   # id -> {url, expire, br, type}
        self._file_fallback: bool = False   # 当前曲目是否已降级为本地缓存播放
        self._fail_streak: int = 0
        self._op_lock = threading.RLock()
        self._stopping = False

        self._backend_pool: List[Any] = available_backends()
        self._backend_idx: int = 0
        self.backend: Optional[PlaybackBackend] = None
        self.backend_name: str = "-"
        self._init_backend()

    # -- 后端管理 ------------------------------------------------------
    def _init_backend(self) -> None:
        pref = str(self.cfg.get("backend", "auto"))
        chosen = select_backend(pref)
        if chosen is None:
            chosen = SimBackend
        if pref != "auto" and chosen.name != pref:
            # 显式指定但不可用
            chosen = SimBackend
        if pref != "auto" and chosen.name != "sim":
            ok, reason = chosen.probe()      # 探测：确认可用并锁定能力降级
            if not ok:
                self.emit("warn",
                          t('{_chosen_label} 不可用（{_reason_or__探测失败_}），自动改用其它内核', _chosen_label=chosen.label, _reason_or__探测失败_=reason or '探测失败'))
                chosen = select_backend("auto") or SimBackend
        self._backend_pool = [c for c in available_backends() if c.name != "sim"]
        self._backend_idx = 0
        if chosen.name != "sim":
            for i, c in enumerate(self._backend_pool):
                if c.name == chosen.name:
                    self._backend_idx = i
                    break
            if not any(c.name == chosen.name for c in self._backend_pool):
                self._backend_pool.insert(0, chosen)
        self._create_backend(chosen)

    def _create_backend(self, cls: Any) -> None:
        self.backend = cls(volume=self.volume, cfg_dir=self.cfg_dir)
        self.backend_name = getattr(self.backend, "tool_name", cls.name)
        note = f" → {self.backend_name}" if self.backend_name != cls.name else ""
        self.emit("info", t('播放内核：{_cls_label}{note}', _cls_label=cls.label, note=note))

    def backend_info(self) -> str:
        cls = type(self.backend) if self.backend else None
        caps = sorted(cls.caps) if cls else []
        return t('{_self_backend_name}（能力：{_____join_caps__or____}）', _self_backend_name=self.backend_name, _____join_caps__or____='/'.join(caps) or '-')

    def rotate_backend(self) -> bool:
        """换一个可用后端（当前后端出问题时自动降级）。返回是否还有新后端。"""
        pool = [c for c in available_backends() if c.name != "sim"]
        if not pool:
            return False
        current_name = self.backend_name
        for _ in range(len(pool) + 1):
            self._backend_idx = (self._backend_idx + 1) % len(self._backend_pool or pool)
            nxt = (self._backend_pool or pool)[self._backend_idx]
            if nxt.name == current_name and len(pool) > 1:
                continue
            ok, reason = nxt.probe()
            if ok:
                self._create_backend(nxt)
                return True
        return False

    # -- 事件 ----------------------------------------------------------
    def emit(self, level: str, text: str) -> None:
        self.events.put(("log", level, text))

    def _post(self, kind: str, *payload: Any) -> None:
        self.events.put((kind,) + payload)

    def drain(self) -> List[Tuple[Any, ...]]:
        out: List[Tuple[Any, ...]] = []
        while True:
            try:
                out.append(self.events.get_nowait())
            except queue.Empty:
                break
        return out

    # -- 队列管理 ------------------------------------------------------
    def set_queue(self, songs: List[Song], start: int = 0, source: str = "",
                  autoplay: bool = True) -> None:
        songs = [s for s in songs if s]
        with self._op_lock:
            self.queue = list(songs)
            self.index = -1
            self.history = []
            self.queue_source = source
        if not songs:
            self.emit("warn", t('队列为空'))
            return
        if autoplay:
            self.play_index(max(0, min(start, len(songs) - 1)))
        else:
            self.index = max(0, min(start, len(songs) - 1))
            self.current = self.queue[self.index]

    def append_queue(self, songs: List[Song], source: str = "") -> None:
        with self._op_lock:
            self.queue.extend(songs)
            if source:
                self.queue_source = source

    @property
    def queue_len(self) -> int:
        return len(self.queue)

    def upcoming(self, count: int = 5) -> List[Tuple[int, Song]]:
        out = []
        for i in range(self.index + 1, min(len(self.queue), self.index + 1 + count)):
            out.append((i, self.queue[i]))
        return out

    # -- 播放 ----------------------------------------------------------
    def resolve_url(self, song: Song) -> Optional[Dict[str, Any]]:
        """解析播放地址（带缓存与音质回退）。"""
        cached = self._url_cache.get(song.id)
        if (cached and "trial" in cached
                and cached.get("expire", 0) > time.time()):
            return dict(cached)
        info = self.api.resolve_song_url(song)
        if not info or not info.get("url"):
            # 最后一次尝试：请求最低音质
            info = self.api.song_urls([song.id], br=96000).get(song.id) or {}
            if info and not info.get("url"):
                return None
        if not info.get("url"):
            return None
        expire = time.time() + max(60, int(info.get("expi") or 1200) - 60)
        trial = 0.0
        trial_info = info.get("freeTrialInfo") or {}
        if isinstance(trial_info, dict) and trial_info.get("end"):
            trial = float(trial_info.get("end") or 0)
        elif info.get("time"):
            trial = float(info.get("time")) / 1000.0
        entry = {
            "url": info["url"],
            "expire": expire,
            "br": int(info.get("br") or 0),
            "type": str(info.get("type") or "").lower(),
            "trial": trial,
        }
        self._url_cache[song.id] = entry
        return dict(entry)

    # -- 本地缓存播放（直连失败 / 需要时自动下载） ---------------------
    @property
    def cache_dir(self) -> str:
        return ensure_dir(os.path.join(self.cfg_dir, "cache"))

    @staticmethod
    def _ext_for(url: str, kind: str = "") -> str:
        if kind in ("mp3", "flac", "aac", "m4a", "ogg", "wav"):
            return "." + kind
        path = urllib.parse.urlparse(url).path
        ext = os.path.splitext(path)[1].lower()
        return ext if ext in (".mp3", ".flac", ".aac", ".m4a", ".ogg", ".wav") else ".mp3"

    def download_song(self, song: Song) -> Optional[str]:
        """把当前曲目下载到本地缓存，返回本地路径（失败返回 None）。"""
        info = self.resolve_url(song)
        if not info:
            return None
        target = os.path.join(self.cache_dir,
                              f"{song.id}{self._ext_for(info['url'], info.get('type', ''))}")
        if os.path.exists(target) and os.path.getsize(target) > 4096:
            return target
        tmp = target + ".part"
        limit = 80 * 1024 * 1024          # 单曲上限 80MB
        try:
            with self.api.open_url(info["url"], timeout=30) as resp, open(tmp, "wb") as fh:
                total = 0
                while True:
                    chunk = resp.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limit:
                        raise IOError(t('文件超过缓存上限'))
                    fh.write(chunk)
            if total < 1024:
                raise IOError(t('下载内容过短'))
            os.replace(tmp, target)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return None
        self._prune_cache()
        return target

    def _prune_cache(self, keep: int = 30) -> None:
        try:
            files = [os.path.join(self.cache_dir, f)
                     for f in os.listdir(self.cache_dir)
                     if f.endswith((".mp3", ".flac", ".aac", ".m4a", ".ogg", ".wav"))]
            files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
            for stale in files[keep:]:
                try:
                    os.remove(stale)
                except OSError:
                    pass
        except OSError:
            pass

    def play_index(self, index: int) -> bool:
        with self._op_lock:
            if not self.queue:
                return False
            index = index % len(self.queue)
            song = self.queue[index]
            self.index = index
            if index in self.history[-50:]:
                pass
            else:
                self.history.append(index)
            return self._start_locked(song, 0.0)

    def _start_locked(self, song: Song, offset: float,
                      use_file: bool = False) -> bool:
        self._stopping = False
        self.state = "loading"
        self.current = song
        self.duration = song.duration_s
        self._file_fallback = bool(use_file)
        self._post("track", song)          # UI 立即显示曲目信息
        info = self.resolve_url(song)
        # VIP 歌曲可能只下发“试听片段”，进度/跳转要按真实可听长度算
        trial = float((info or {}).get("trial") or 0.0)
        if 0 < trial < self.duration:
            self.duration = trial
            self.emit("info", t('该歌曲为 VIP 试听（{_int_trial_} 秒）：登录并开通会员可播放完整版', _int_trial_=int(trial)))
        if not info:
            self._fail_streak += 1
            self.emit("error", t('无法播放：{_song_display__}（版权或 VIP 限制）', _song_display__=song.display()))
            if self._fail_streak >= min(3, max(1, len(self.queue))):
                self.emit("error", t('连续多首无法播放，已停止'))
                self._stop_backend()
                self.state = "idle"
                return False
            return self._auto_next(from_failure=True)
        if self.backend is None:
            self._init_backend()
        source = info["url"]
        if use_file:
            local = self.download_song(song)
            if local:
                source = local
                self.emit("info", t('使用本地缓存播放：{_os_path_basename_local_}', _os_path_basename_local_=os.path.basename(local)))
            else:
                self._file_fallback = False
        callbacks = dict(
            on_end=lambda reason: self._post("backend_end", reason),
            on_error=lambda msg: self._post("backend_error", msg),
        )
        try:
            self.backend.start(source, offset=offset, duration=self.duration,
                               **callbacks)
        except BackendError as exc:
            self.emit("error", str(exc))
            if self.rotate_backend() and self.backend is not None:
                try:
                    self.backend.start(source, offset=offset,
                                       duration=self.duration, **callbacks)
                except BackendError as exc2:
                    self.emit("error", str(exc2))
                    self.state = "idle"
                    return False
            else:
                self.state = "idle"
                return False
        self.state = "playing"
        self.started_at = time.time()
        self._fail_streak = 0
        self._load_lyric_async(song)
        self._prefetch_next()
        return True

    def play_song(self, song: Song, source: str = "") -> bool:
        with self._op_lock:
            if source:
                self.queue_source = source
            if song not in self.queue:
                self.queue.insert(self.index + 1 if self.index >= 0 else 0, song)
                self.index = self.queue.index(song)
            else:
                self.index = self.queue.index(song)
            return self._start_locked(song, 0.0)

    def _stop_backend(self) -> None:
        if self.backend:
            try:
                self.backend.stop()
            except Exception:
                pass

    def stop(self) -> None:
        with self._op_lock:
            self._stopping = True
            self._stop_backend()
            self.state = "idle"
            self.current = None
            self.duration = 0.0
        self.emit("info", t('已停止播放'))

    # -- 结束 / 切歌 ---------------------------------------------------
    def handle_backend_end(self, reason: str = "eof") -> None:
        if self._stopping:
            return
        self._auto_next(reason=reason)

    def handle_backend_error(self, message: str) -> None:
        if self._stopping:
            return
        self.emit("error", message)
        # 第一层降级：直连播放失败时，改用本地缓存文件重试同一首
        if (self.current is not None and not self._file_fallback
                and self.state not in ("idle",)):
            song = self.current
            self.emit("warn", t('直连播放失败，改为下载到本地后播放'))
            with self._op_lock:
                ok = self._start_locked(song, 0.0, use_file=True)
            if ok:
                return
        self._fail_streak += 1
        if self._fail_streak >= 3 and self.rotate_backend():
            self.emit("warn", t('已自动切换播放内核并重试'))
        if self._fail_streak >= min(4, max(1, len(self.queue))):
            self.emit("error", t('连续播放失败，已停止'))
            self.state = "idle"
            return
        self._auto_next(from_failure=True)

    def _next_index(self) -> Optional[int]:
        n = len(self.queue)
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

    def _auto_next(self, from_failure: bool = False, reason: str = "eof") -> None:
        with self._op_lock:
            if self._stopping:
                return
            # 私人 FM 队列见底时自动补充
            if (self.queue_source == "fm"
                    and self.index + 1 >= len(self.queue)
                    and not from_failure):
                threading.Thread(target=self._refill_fm, daemon=True).start()
            nxt = self._next_index()
            if nxt is None:
                if from_failure:
                    self.emit("error", t('没有更多可播放的歌曲了'))
                else:
                    self.emit("info", t('播放完毕'))
                self._stop_backend()
                self.state = "idle"
                return
            if not from_failure:
                self.history.append(self.index)
            self.play_index(nxt)

    def _refill_fm(self) -> None:
        try:
            songs = self.api.personal_fm()
        except ApiError as exc:
            self.emit("error", t('私人 FM 加载失败：{_exc_message}', _exc_message=exc.message))
            return
        except Exception as exc:      # 网络异常
            self.emit("error", t('私人 FM 加载失败：{exc}', exc=exc))
            return
        if songs:
            start = self.queue_len
            self.append_queue(songs, source="fm")
            self.emit("info", t('私人 FM 补充了 {_len_songs_} 首', _len_songs_=len(songs)))
            with self._op_lock:
                if self.state in ("idle",) or self.index < 0:
                    self.play_index(start)

    def next(self) -> bool:
        with self._op_lock:
            if not self.queue:
                return False
            if self.mode == "one":
                return self._start_locked(self.queue[self.index], 0.0)
            nxt = self._next_index()
            if nxt is None:
                self.emit("info", t('已经是最后一首'))
                return False
            self.history.append(self.index)
            return self.play_index(nxt)

    def prev(self) -> bool:
        with self._op_lock:
            if not self.queue:
                return False
            if self.position() > 4.0:
                return self._start_locked(self.queue[self.index], 0.0)
            idx = self.index - 1
            if idx < 0:
                idx = len(self.queue) - 1 if self.mode in ("list", "shuffle") else 0
            return self.play_index(idx)

    def retry(self) -> bool:
        with self._op_lock:
            if self.index < 0:
                return False
            self._url_cache.pop(self.queue[self.index].id, None)
            return self._start_locked(self.queue[self.index], 0.0)

    # -- 控制 ----------------------------------------------------------
    def toggle_pause(self) -> str:
        if self.backend is None or self.state not in ("playing", "paused"):
            return t('当前没有正在播放的歌曲')
        if self.state == "playing":
            ok = self.backend.pause()
            if ok:
                self.state = "paused"
                return t('已暂停')
            return t('该播放内核不支持暂停')
        ok = self.backend.resume()
        if ok:
            self.state = "playing"
            return t('继续播放')
        return t('恢复失败')

    def seek_to(self, seconds: float) -> str:
        if self.backend is None or self.current is None:
            return t('当前没有正在播放的歌曲')
        if "seek" not in type(self.backend).caps:
            return t('该播放内核不支持跳转进度')
        seconds = clamp(seconds, 0, max(0.1, self.duration - 0.5) if self.duration else seconds)
        ok = self.backend.seek(seconds)
        if ok:
            return t('跳转到 {_fmt_time_seconds_}', _fmt_time_seconds_=fmt_time(seconds))
        return t('跳转失败')

    def seek_by(self, delta: float) -> str:
        return self.seek_to(max(0.0, self.position() + delta))

    def set_volume(self, volume: int) -> str:
        self.volume = int(clamp(volume, 0, 100))
        self.cfg.set("volume", self.volume)
        if self.backend is not None:
            if "volume" in type(self.backend).caps:
                self.backend.set_volume(self.volume)
                return t('音量 {_self_volume}%', _self_volume=self.volume)
            self.backend.volume = self.volume
            return t('音量 {_self_volume}%（切换歌曲后生效）', _self_volume=self.volume)
        return t('音量 {_self_volume}%', _self_volume=self.volume)

    def set_mode(self, mode: str) -> str:
        if mode not in PLAY_MODES:
            return t('未知模式：{mode}（可选 {_____join_PLAY_MODES_}）', mode=mode, _____join_PLAY_MODES_='/'.join(PLAY_MODES))
        self.mode = mode
        self.cfg.set("mode", mode)
        return t('播放模式：{_PLAY_MODE_NAMES_mode_}', _PLAY_MODE_NAMES_mode_=PLAY_MODE_NAMES[mode])

    # -- 进度 / 歌词 ---------------------------------------------------
    def position(self) -> float:
        if self.backend is None or self.state in ("idle",):
            return 0.0
        return self.backend.position() if self.backend else 0.0

    def progress(self) -> float:
        pos = self.position()
        if self.duration <= 0:
            return 0.0
        return clamp(pos / self.duration, 0.0, 1.0)

    def lyric_index(self) -> int:
        if self.lyric is None:
            return -1
        return self.lyric.index_at(self.position())

    def _load_lyric_async(self, song: Song) -> None:
        if self.lyric_loading:
            return
        self.lyric_loading = True
        self.lyric = LyricSheet()

        def worker() -> None:
            sheet: Optional[LyricSheet] = None
            try:
                sheet = self.api.lyric(song.id)
            except Exception:
                sheet = None
            self.lyric_loading = False
            if sheet is not None and self.current is not None and self.current.id == song.id:
                self.lyric = sheet
                self._post("lyric", sheet)

        threading.Thread(target=worker, daemon=True).start()

    def _prefetch_next(self) -> None:
        """后台预取下一首的播放地址，切换时更顺滑。"""
        nxt = self._next_index()
        if nxt is None or not self.queue or nxt >= len(self.queue):
            return
        song = self.queue[nxt]
        if song.id in self._url_cache:
            return

        def worker() -> None:
            try:
                self.resolve_url(song)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    # -- 便捷状态 ------------------------------------------------------
    def status_icon(self) -> str:
        return {"playing": "▶", "paused": "⏸", "loading": "◌",
                "idle": "■"}.get(self.state, "■")

    def summary_line(self) -> str:
        if not self.current:
            return t('未在播放')
        pos, dur = self.position(), self.duration
        return (f"{self.status_icon()} {self.current.name} - {self.current.artist} "
                f"[{fmt_time(pos)}/{fmt_time(dur)}] {PLAY_MODE_NAMES.get(self.mode, '')}")
