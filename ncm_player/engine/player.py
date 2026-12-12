#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放引擎：把「歌曲队列 + 播放内核 + 歌词」粘在一起。

本模块只做**编排**：状态机、事件广播、切歌策略。
具体职责拆到了同包的其它模块里：

======================  ====================================================
``queue.py``            播放队列 / 四种播放模式 / 下一首的计算
``lyrics.py``           歌词的异步加载与当前行定位
``cache.py``            本地缓存（直连失败时下载再播）
``backends.py``         播放内核的选择、探测与自动降级
``player.py``（本文件）  状态机与编排
======================  ====================================================

对外的接口（属性与方法名）与拆分前保持完全一致，
上层（``app`` / ``commands`` / ``ui`` / ``render``）不需要改动。
"""
from __future__ import annotations

import os
import queue
import threading
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from ..backends.base import BackendError
from ..client import ApiError
from ..constants import PLAY_MODE_NAMES, PLAY_MODES
from ..i18n import t
from ..models import Song
from ..textwidth import fmt_time
from ..util import clamp
from .backends import BackendManager
from .cache import CACHE_LIMIT_BYTES, SongCache
from .lyrics import LyricState
from .queue import PlaybackQueue

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..config import Config
    from ..providers.base import MusicProvider

# --------------------------------------------------------------------------
# 播放引擎：队列 / 模式 / 进度 / 歌词
# --------------------------------------------------------------------------

class PlayerEngine:
    """播放引擎。"""

    def __init__(self, api: "MusicProvider", cfg: "Config", cfg_dir: str,
                 backend: str = ""):
        self.api = api
        self.cfg = cfg
        self.cfg_dir = cfg_dir
        self.events: "queue.Queue[Tuple[Any, ...]]" = queue.Queue()

        self._queue = PlaybackQueue(str(cfg.get("mode", "list")))
        self._lyrics = LyricState()
        self._cache = SongCache(cfg_dir)
        self._lyric_song_id: int = -1

        self.state: str = "idle"              # idle / loading / playing / paused
        self.current: Optional[Song] = None

        self.volume: int = int(clamp(int(cfg.get("volume", 80)), 0, 100))
        self.duration: float = 0.0
        self.started_at: float = 0.0          # 本首歌开始时间（用于 prev 判断）

        self._url_cache: Dict[int, Dict[str, Any]] = {}   # id -> {url, expire, br, type}
        self._file_fallback: bool = False   # 当前曲目是否已降级为本地缓存播放
        self._fail_streak: int = 0
        self._op_lock = threading.RLock()
        self._stopping = False

        self._backends = BackendManager(cfg, cfg_dir, self.volume, self.emit,
                                       override=backend)
        self._backends.init()

    # -- 与拆分前一致的公开属性（代理到子模块） --------------------------
    @property
    def queue(self) -> List[Song]:
        return self._queue.songs

    @queue.setter
    def queue(self, value: List[Song]) -> None:
        self._queue.songs = list(value)

    @property
    def index(self) -> int:
        return self._queue.index

    @index.setter
    def index(self, value: int) -> None:
        self._queue.index = value

    @property
    def mode(self) -> str:
        return self._queue.mode

    @mode.setter
    def mode(self, value: str) -> None:
        self._queue.mode = value

    @property
    def history(self) -> List[int]:
        return self._queue.history

    @history.setter
    def history(self, value: List[int]) -> None:
        self._queue.history = list(value)

    @property
    def queue_source(self) -> str:
        return self._queue.source

    @queue_source.setter
    def queue_source(self, value: str) -> None:
        self._queue.source = value

    @property
    def lyric(self) -> Any:
        return self._lyrics.sheet

    @lyric.setter
    def lyric(self, value: Any) -> None:
        self._lyrics.sheet = value

    @property
    def lyric_loading(self) -> bool:
        return self._lyrics.loading

    @property
    def backend(self) -> Any:
        return self._backends.backend

    @property
    def backend_name(self) -> str:
        return self._backends.backend_name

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
            self._queue.set(songs, start, source)
        if not songs:
            self.emit("warn", t('队列为空'))
            return
        if autoplay:
            self.play_index(max(0, min(start, len(songs) - 1)))
        else:
            self.index = max(0, min(start, len(songs) - 1))
            self.current = self._queue.at(self.index)

    def append_queue(self, songs: List[Song], source: str = "") -> None:
        with self._op_lock:
            self._queue.append(songs, source)

    @property
    def queue_len(self) -> int:
        return len(self.queue)

    def upcoming(self, count: int = 5) -> List[Tuple[int, Song]]:
        return self._queue.upcoming(count)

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
            end_value = trial_info.get("end")
            trial = float(end_value) if end_value else 0.0
        elif info.get("time"):
            time_value = info.get("time")
            trial = float(time_value) / 1000.0 if time_value else 0.0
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
        return self._cache.directory

    @staticmethod
    def _ext_for(url: str, kind: str = "") -> str:
        return SongCache.ext_for(url, kind)

    def _download_to_file(self, url: str, tmp: str) -> None:
        """把直链下载到临时文件（缓存模块只管文件，不碰 HTTP）。"""
        limit = CACHE_LIMIT_BYTES
        with self.api.open_url(url, timeout=30) as resp, open(tmp, "wb") as fh:
            total = 0
            while True:
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > limit:
                    raise IOError(t('文件超过缓存上限'))
                fh.write(chunk)

    def download_song(self, song: Song) -> Optional[str]:
        """把当前曲目下载到本地缓存，返回本地路径（失败返回 None）。"""
        info = self.resolve_url(song)
        if not info:
            return None
        return self._cache.fetch(
            song, info,
            lambda tmp: self._download_to_file(str(info["url"]), tmp))

    def _prune_cache(self, keep: int = 30) -> None:
        self._cache.prune(keep)

    def play_index(self, index: int) -> bool:
        with self._op_lock:
            if not self.queue:
                return False
            index = index % len(self.queue)
            song = self.queue[index]
            self.index = index
            self._queue.mark_played(index)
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
            self._auto_next(from_failure=True)
            return False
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
        callbacks = {
            "on_end": lambda reason: self._post("backend_end", reason),
            "on_error": lambda msg: self._post("backend_error", msg),
        }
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
        return self._queue.next_index()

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
        return self._lyrics.index_at(self.position())

    def _load_lyric_async(self, song: Song) -> None:
        """后台加载歌词（切歌后旧请求的结果自动作废）。"""
        if self.lyric_loading and self._lyric_song_id == song.id:
            return
        self._lyric_song_id = song.id
        self._lyrics.reset()
        self._lyrics.load_async(song, self.api.lyric, self._on_lyric_loaded)

    def _on_lyric_loaded(self, song: Song, sheet: Any) -> None:
        if self.current is not None and self.current.id == song.id:
            self._post("lyric", sheet)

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

    # -- 命令层可用的公开接口 ------------------------------------------
    #
    # 命令层以前直接拿引擎的下划线私有成员当公共 API 用
    # （``_init_backend`` / ``_url_cache`` / ``_op_lock`` / ``_file_fallback``），
    # 引擎一重构就断（P2-11）。这里把真正需要的几件事收成公开方法。

    def reload_backend(self) -> None:
        """重新初始化播放内核（切换内核、探测失败回退时用）。"""
        self._init_backend()

    def clear_url_cache(self) -> None:
        """清空播放地址缓存（音质偏好变更后必须清）。"""
        self._url_cache.clear()

    def cached_url(self, song_id: int) -> Optional[Dict[str, Any]]:
        """取某首歌已缓存的播放地址信息；没有缓存则 None。"""
        return self._url_cache.get(song_id)

    @property
    def file_fallback(self) -> bool:
        """当前曲目是否已降级为本地缓存播放。"""
        return self._file_fallback

    def clear_queue(self) -> int:
        """清空播放队列与播放历史，返回被清掉的歌曲数（0 = 本来就是空的）。

        队列、游标、历史必须在同一把锁里改 —— 命令层以前直接
        ``with engine._op_lock:``（私有成员），引擎一重构就断（P2-11）。
        """
        with self._op_lock:
            total = len(self.queue)
            if total == 0:
                return 0
            self.queue = []
            self.index = -1
            self.history = []
        return total

    # -- 播放内核（代理到 BackendManager） ------------------------------
    def _init_backend(self) -> None:
        self._backends.init()

    def set_backend_override(self, name: str = "") -> None:
        """设置/清除本次运行的内核覆盖（启动参数 ``--backend``）。

        界面里的 ``backend`` 命令要改内核时先清掉覆盖，
        否则命令行的优先级更高，命令会「改了但不生效」。
        """
        self._backends.override = str(name or "")

    def _create_backend(self, cls: Any) -> None:
        self._backends.create(cls)

    def rotate_backend(self) -> bool:
        return self._backends.rotate()

    def backend_info(self) -> str:
        return self._backends.info()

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
