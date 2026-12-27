#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""歌曲附加信息的预取 + 缓存（P3-27）。

**背景**：``info`` 要显示发布日期 / bpm / 曲风 / 播放次数，这四项不在搜索结果里，
得另外发两三个请求。v1.0.8 里这三步是**同步**跑的 —— 网络极慢时界面最多干等
12 秒（P3-27）。

**现在**：预取 + TTL/LRU 缓存 + single-flight + 前台最多等 5 秒。
这一组用例盯住四条：

1. **缓存语义** —— TTL 过期、LRU 淘汰、容量上限、线程安全；
2. **single-flight** —— 同一首歌同时只有一个请求在飞（预取 + ``info`` 不重复发）；
3. **短兜底** —— 前台等不到就返回空信息，但**后台那次请求继续跑并入缓存**；
4. **失败不缓存** —— 请求抛异常时不写缓存、不死等。
"""
from __future__ import annotations

import threading
import time

import pytest

from ncm_player import metacache
from ncm_player.metacache import MetaCache, MetaPrefetcher
from ncm_player.models import SongMeta


def _meta(bpm=73):
    return SongMeta(bpm=bpm, genres=["流行"], play_count=3)


# --------------------------------------------------------------------------
# 1. 缓存语义
# --------------------------------------------------------------------------

def test_cache_returns_what_was_put():
    cache = MetaCache()
    cache.put(1, _meta())
    got = cache.get(1)
    assert got is not None and got.bpm == 73


def test_cache_miss_returns_none():
    assert MetaCache().get(42) is None


def test_cache_expires_after_the_ttl():
    """TTL 用可注入的时钟验证 —— 不真等 5 分钟。"""
    now = [1000.0]
    cache = MetaCache(ttl=300.0, clock=lambda: now[0])
    cache.put(1, _meta())
    now[0] += 299.0
    assert cache.get(1) is not None, "还没过期，不该丢"
    now[0] += 2.0
    assert cache.get(1) is None, "超过 TTL 应当过期"
    assert len(cache) == 0, "过期的条目应当顺手清掉"


def test_cache_evicts_the_least_recently_used():
    now = [0.0]
    cache = MetaCache(ttl=0.0, max_entries=2, clock=lambda: now[0])
    cache.put(1, _meta(1))
    cache.put(2, _meta(2))
    # 碰一下 1 → 2 变成最久没用的
    assert cache.get(1) is not None
    cache.put(3, _meta(3))
    assert cache.get(2) is None, "LRU 应当淘汰最久没用的 2"
    assert cache.get(1) is not None
    assert cache.get(3) is not None


def test_cache_respects_the_capacity():
    cache = MetaCache(max_entries=3)
    for i in range(1, 11):
        cache.put(i, _meta(i))
    assert len(cache) == 3


def test_cache_rejects_broken_ids():
    cache = MetaCache()
    cache.put(0, _meta())
    cache.put(-1, _meta())
    cache.put("不是数字", _meta())      # type: ignore[arg-type]
    assert len(cache) == 0
    assert cache.get(0) is None
    assert cache.get("不是数字") is None   # type: ignore[arg-type]


def test_cache_discard_and_clear():
    cache = MetaCache()
    cache.put(1, _meta())
    cache.put(2, _meta())
    cache.discard(1)
    assert cache.get(1) is None
    assert cache.get(2) is not None
    cache.clear()
    assert len(cache) == 0


def test_cache_is_thread_safe():
    """预取线程与主线程同时读写 —— 不能抛异常、不能丢数据。"""
    cache = MetaCache(max_entries=64)
    errors = []

    def worker(base):
        try:
            for i in range(200):
                cache.put(base + i, _meta(i))
                cache.get(base + i)
        except Exception as exc:      # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(b * 1000,))
               for b in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert len(cache) <= 64


# --------------------------------------------------------------------------
# 2. single-flight
# --------------------------------------------------------------------------

def test_same_song_only_fetches_once():
    """预取 + 立刻 ``info``：只发**一次**请求。"""
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append((song_id, budget))
        time.sleep(0.05)
        return _meta()

    pre = MetaPrefetcher(fetch)
    pre.request(7)                 # 播放时后台预取
    got = pre.get(7)               # 用户马上敲 info
    assert got.bpm == 73
    assert len(calls) == 1, calls


def test_concurrent_gets_share_one_request():
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append(song_id)
        time.sleep(0.1)
        return _meta()

    pre = MetaPrefetcher(fetch)
    results = []

    def worker():
        results.append(pre.get(9))

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1, "5 个线程同时取同一首，只该发一次请求"
    assert all(r.bpm == 73 for r in results)


def test_cache_hit_sends_no_request_at_all():
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append(song_id)
        return _meta()

    pre = MetaPrefetcher(fetch)
    pre.get(3)
    assert len(calls) == 1
    for _ in range(5):
        assert pre.get(3).bpm == 73
    assert len(calls) == 1, "命中缓存时一个请求都不该发"


def test_prefetch_request_is_not_blocking():
    """``request()`` 必须立刻返回（它是播放时调的，不能卡住界面）。"""
    started = threading.Event()
    release = threading.Event()

    def fetch(song_id, budget=0.0):
        started.set()
        release.wait(5.0)
        return _meta()

    pre = MetaPrefetcher(fetch)
    begin = time.monotonic()
    pre.request(11)
    elapsed = time.monotonic() - begin
    assert elapsed < 0.5, "request() 阻塞了 %.2f 秒" % elapsed
    assert started.wait(2.0), "后台线程根本没跑起来"
    release.set()


def test_prefetch_skips_when_already_cached():
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append(song_id)
        return _meta()

    pre = MetaPrefetcher(fetch)
    pre.get(5)
    pre.request(5)
    assert calls == [5]


# --------------------------------------------------------------------------
# 3. 短兜底：等不到就返回空信息，但后台继续跑
# --------------------------------------------------------------------------

def test_get_gives_up_after_the_wait_but_keeps_fetching():
    release = threading.Event()
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append(budget)
        release.wait(5.0)
        return _meta()

    pre = MetaPrefetcher(fetch)
    begin = time.monotonic()
    got = pre.get(13, wait=0.05)
    elapsed = time.monotonic() - begin
    assert elapsed < 1.0, "前台不该干等：%.2f 秒" % elapsed
    assert got.bpm == 0, "等不到就该返回空信息（界面显示 --）"
    assert pre.pending(13), "后台那次请求应当还在飞"

    release.set()
    # 等后台跑完 → 结果入缓存 → 下一次立刻就有
    for _ in range(200):
        if pre.cache.get(13) is not None:
            break
        time.sleep(0.01)
    assert pre.get(13, wait=0.05).bpm == 73, "后台跑完后，第二次应当立刻命中缓存"


def test_wait_is_read_at_call_time(monkeypatch):
    """``WAIT_SECONDS`` 在**调用时**才读 —— 测试才能把它压到几毫秒。"""
    monkeypatch.setattr(metacache, "WAIT_SECONDS", 0.01)
    release = threading.Event()

    def fetch(song_id, budget=0.0):
        release.wait(5.0)
        return _meta()

    pre = MetaPrefetcher(fetch)
    begin = time.monotonic()
    assert pre.get(17).bpm == 0
    assert time.monotonic() - begin < 1.0
    release.set()


def test_foreground_wait_becomes_the_request_budget():
    """前台只等 5 秒，就该给这次请求 5 秒的预算（别让它在放弃后继续占连接）。"""
    seen = []

    def fetch(song_id, budget=0.0):
        seen.append(budget)
        return _meta()

    pre = MetaPrefetcher(fetch)
    pre.get(19, wait=5.0)
    assert seen == [5.0]

    seen.clear()
    pre2 = MetaPrefetcher(fetch)
    pre2.request(23)                 # 后台预取：budget=0 → 用音源默认值
    for _ in range(200):
        if pre2.cache.get(23) is not None:
            break
        time.sleep(0.01)
    assert seen == [0.0]


# --------------------------------------------------------------------------
# 4. 失败不缓存、不死等
# --------------------------------------------------------------------------

def test_failure_is_swallowed_and_not_cached():
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append(song_id)
        raise RuntimeError("网络炸了")

    pre = MetaPrefetcher(fetch)
    got = pre.get(29, wait=1.0)
    assert got.bpm == 0
    assert not pre.pending(29), "失败后不该卡在 in-flight 状态"
    assert pre.cache.get(29) is None, "失败的结果不该写进缓存"
    # 下一次会重新发请求（不是永久失败）
    pre.get(29, wait=1.0)
    assert calls == [29, 29]


def test_failure_wakes_up_waiters_immediately():
    def fetch(song_id, budget=0.0):
        raise RuntimeError("网络炸了")

    pre = MetaPrefetcher(fetch)
    begin = time.monotonic()
    pre.get(31, wait=5.0)
    assert time.monotonic() - begin < 1.0, "失败必须立刻唤醒等待方，不能白等到超时"


def test_non_songmeta_result_is_ignored():
    """fetch 回调返回了奇怪的东西：不当成结果，也不缓存。"""
    pre = MetaPrefetcher(lambda song_id, budget=0.0: "不是 SongMeta")
    assert pre.get(37, wait=0.5).bpm == 0
    assert pre.cache.get(37) is None


def test_broken_song_id_never_starts_a_request():
    calls = []

    def fetch(song_id, budget=0.0):
        calls.append(song_id)
        return _meta()

    pre = MetaPrefetcher(fetch)
    assert pre.get(0).bpm == 0
    assert pre.get(-5).bpm == 0
    assert pre.get("x").bpm == 0       # type: ignore[arg-type]
    pre.request(0)
    assert calls == []


# --------------------------------------------------------------------------
# 5. 接线：Application 与 info 命令
# --------------------------------------------------------------------------

def test_application_prefetches_on_track_event():
    """收到 ``track`` 事件就要在后台预取这一首。"""
    import inspect

    from ncm_player import app as app_mod

    src = inspect.getsource(app_mod.Application.pump_events)
    assert "meta_prefetch.request" in src, "pump_events 里没有触发预取"


def test_info_command_goes_through_the_prefetcher():
    """``info`` 必须走预取器（而不是自己同步调 ``api.song_meta``）。"""
    import inspect

    from ncm_player.commands import info as info_mod

    src = inspect.getsource(info_mod._fetch_song_meta)
    assert "meta_prefetch.get" in src
    assert "api.song_meta" not in src


@pytest.mark.parametrize("path", ["ncm_player/metacache.py"])
def test_metacache_has_no_network_or_ui_imports(path):
    """这个模块只管缓存，不该自己碰网络 / 界面（保持可测）。"""
    import ast
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, path), encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    banned = {"client", "providers", "ui", "commands", "urllib", "http"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            head = name.split(".")[0]
            assert head not in banned, "%s 不该 import %s" % (path, name)
