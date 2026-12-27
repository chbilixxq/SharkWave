#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""歌曲附加信息的**预取 + 缓存**（P3-27）。

背景：``info`` 命令要显示发布日期 / bpm / 曲风 / 播放次数，
这四项**不在搜索结果里**，得另外发两三个请求。v1.0.8 里这三步是**同步**跑的 ——
网络极慢时界面最多干等 12 秒（虽然有总时限兜住，但「等 12 秒」本身就很糟）。

这里把「数据怎么来」换成三条规矩，**不改动 ``info`` 显示什么**：

1. **后台预取** —— 开始播放一首歌时（``track`` 事件）就在后台把附加信息取回来；
2. **TTL + LRU 缓存** —— 同一首歌的结果留 :data:`TTL_SECONDS` 秒，
   最多存 :data:`MAX_ENTRIES` 首，反复 ``info`` 不再发请求；
3. **single-flight** —— 同一首歌**同时只有一个请求在飞**，
   预取与 ``info`` 共用同一次请求，不会重复发。

前台最多等 :data:`WAIT_SECONDS` 秒：等不到就返回空信息（界面显示 ``--``），
而后台那次请求**继续跑完并入缓存** —— 下一次 ``info`` 立刻就有。

本模块只依赖 ``models``，不碰网络、不碰界面 —— 真正的请求由调用方传进来的
``fetch`` 回调负责（``Application`` 传的是 ``api.song_meta``）。
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, Optional

from .models import SongMeta

#: 缓存有效期（秒）。5 分钟足够覆盖「反复 info 同一首歌」，
#: 又不会让播放次数这类会变的字段长时间不更新。
TTL_SECONDS = 300.0

#: 最多缓存多少首歌（LRU 淘汰最久没用的那首）。
MAX_ENTRIES = 64

#: 前台（``info``）最多等多久（秒）。等不到就显示 ``--``，不再干等。
WAIT_SECONDS = 5.0


class MetaCache:
    """按歌曲 ID 缓存 :class:`~ncm_player.models.SongMeta`：TTL 过期 + LRU 淘汰。

    线程安全（预取线程与主线程都会读写）。命中即算「最近使用」，
    所以淘汰掉的是**最久没用过**的那一首。
    """

    def __init__(self, ttl: float = TTL_SECONDS, max_entries: int = MAX_ENTRIES,
                 clock: Callable[[], float] = time.monotonic) -> None:
        #: 有效期（秒）；``<= 0`` 表示永不过期（测试用）
        self.ttl = float(ttl)
        #: 容量；``<= 0`` 表示不缓存
        self.max_entries = int(max_entries)
        #: 时钟可注入（测试用），默认单调时钟 —— 不受系统时间调整影响
        self._clock = clock
        self._lock = threading.Lock()
        #: 歌曲 ID → (写入时刻, SongMeta)
        self._store: "OrderedDict[int, tuple]" = OrderedDict()

    def get(self, song_id: int) -> Optional[SongMeta]:
        """取缓存；没有或已过期返回 ``None``。命中会把该项挪到「最近使用」。"""
        key = self._key(song_id)
        if key is None:
            return None
        with self._lock:
            hit = self._store.get(key)
            if hit is None:
                return None
            stamp, meta = hit
            if self._expired(stamp):
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return meta

    def put(self, song_id: int, meta: SongMeta) -> None:
        """写入缓存；超过容量就淘汰最久没用的那首。"""
        key = self._key(song_id)
        if key is None or self.max_entries <= 0:
            return
        with self._lock:
            self._store[key] = (self._clock(), meta)
            self._store.move_to_end(key)
            while len(self._store) > self.max_entries:
                self._store.popitem(last=False)

    def discard(self, song_id: int) -> None:
        """主动丢掉某一首的缓存（重新登录等场景用）。"""
        key = self._key(song_id)
        if key is None:
            return
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        """清空全部缓存。"""
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)

    # -- 内部 ----------------------------------------------------------
    def _expired(self, stamp: float) -> bool:
        if self.ttl <= 0:
            return False
        return (self._clock() - stamp) > self.ttl

    @staticmethod
    def _key(song_id: Any) -> Optional[int]:
        """把歌曲 ID 规整成缓存 key；不合法返回 ``None``（不缓存）。"""
        try:
            key = int(song_id)
        except (TypeError, ValueError):
            return None
        return key if key > 0 else None


class MetaPrefetcher:
    """后台预取 + single-flight + TTL/LRU 缓存。

    ``fetch`` 是真正发请求的回调：``fetch(song_id, budget) -> SongMeta``。
    它**可以抛异常** —— 异常在这里被吞掉（附加信息是锦上添花），
    并且**不写缓存**，等待方立刻醒过来显示 ``--``。

    ``budget`` 是这次请求的总时限（秒）：``<= 0`` 表示「用音源自己的默认值」。
    """

    def __init__(self, fetch: Callable[..., SongMeta],
                 cache: Optional[MetaCache] = None) -> None:
        self._fetch = fetch
        self.cache = cache if cache is not None else MetaCache()
        self._lock = threading.Lock()
        #: 正在飞的请求：歌曲 ID → 完成信号（single-flight 的关键）
        self._pending: Dict[int, threading.Event] = {}

    # -- 对外 ----------------------------------------------------------
    def request(self, song_id: int) -> None:
        """后台预取（**不阻塞**）：缓存里已有或在飞就直接返回。"""
        key = MetaCache._key(song_id)
        if key is None:
            return
        if self.cache.get(key) is not None:
            return
        self._start(key, 0.0)

    def get(self, song_id: int, wait: Optional[float] = None) -> SongMeta:
        """取附加信息：缓存命中立刻返回，否则发起一次请求并**最多等 ``wait`` 秒**。

        等不到就返回空 :class:`SongMeta`（界面显示 ``--``）——
        但后台那次请求**继续跑**，结果落进缓存，下一次 ``get`` 立刻就有。

        ``wait`` 省略时用 :data:`WAIT_SECONDS`（**调用时**才读模块常量，
        所以测试可以直接改 ``metacache.WAIT_SECONDS`` 把等待时间压到几毫秒）。
        """
        if wait is None:
            wait = WAIT_SECONDS
        key = MetaCache._key(song_id)
        if key is None:
            return SongMeta()
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        budget = float(wait) if wait and wait > 0 else 0.0
        event = self._start(key, budget)
        event.wait(max(0.0, float(wait)))
        cached = self.cache.get(key)
        return cached if cached is not None else SongMeta()

    def pending(self, song_id: int) -> bool:
        """这一首现在是不是有请求在飞（测试 / 调试用）。"""
        key = MetaCache._key(song_id)
        if key is None:
            return False
        with self._lock:
            return key in self._pending

    def clear(self) -> None:
        """清空缓存（在飞的请求不受影响，跑完照样会写进来）。"""
        self.cache.clear()

    # -- 内部 ----------------------------------------------------------
    def _start(self, key: int, budget: float) -> threading.Event:
        """发起（或复用）一次请求，返回它的完成信号。

        **single-flight**：同一首歌已经有请求在飞时，直接复用那个信号，
        **不会**再发第二次请求 —— 这就是「预取 + 用户马上敲 info」不会重复发请求的原因。
        """
        with self._lock:
            event = self._pending.get(key)
            if event is not None:
                return event
            event = threading.Event()
            self._pending[key] = event
        thread = threading.Thread(target=self._run, args=(key, budget, event),
                                  name="meta-prefetch-%s" % key, daemon=True)
        thread.start()
        return event

    def _run(self, key: int, budget: float, event: threading.Event) -> None:
        """在后台线程里真正发请求。**任何异常都不外泄**，但一定 ``set()``。"""
        try:
            meta = self._fetch(key, budget)
        except Exception:      # noqa: BLE001 —— 附加信息取不到不影响本地字段
            meta = None
        try:
            if isinstance(meta, SongMeta):
                self.cache.put(key, meta)
        finally:
            with self._lock:
                self._pending.pop(key, None)
            # 一定要唤醒等待方，否则前台会白等到超时
            event.set()
