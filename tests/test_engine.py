#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放引擎测试（评审第 7 条：engine 拆成 queue / lyrics / cache / backends / player）。

拆开之后最容易出问题的不是「能不能跑」，而是**公开 API 没变**：
``app.py`` / ``commands/`` / ``ui/`` 还在用 ``eng.queue``、``eng.index``、
``eng.lyric`` 这些属性，代理层必须保持原来的读写语义。
"""
from __future__ import annotations

import os
import threading
import time

import pytest

from ncm_player.engine import LyricState, PlaybackQueue, SongCache
from ncm_player.engine.cache import CACHE_LIMIT_BYTES
from ncm_player.engine.queue import PLAY_MODES
from ncm_player.models import LyricSheet, Song

# --------------------------------------------------------------------------
# 播放队列
# --------------------------------------------------------------------------

def test_queue_set_and_index(sample_songs):
    q = PlaybackQueue()
    start = q.set(sample_songs, start=1, source="search")
    assert start == 1
    assert q.length == 3
    assert q.index == -1
    assert q.source == "search"


def test_queue_set_clamps_start(sample_songs):
    q = PlaybackQueue()
    assert q.set(sample_songs, start=99) == 2
    assert q.set(sample_songs, start=-5) == 0


def test_queue_set_empty_returns_minus_one():
    q = PlaybackQueue()
    assert q.set([]) == -1
    assert q.length == 0
    assert q.current is None


def test_queue_append(sample_songs):
    q = PlaybackQueue()
    q.set(sample_songs[:1])
    q.append(sample_songs[1:], source="playlist")
    assert q.length == 3
    assert q.source == "playlist"


def test_queue_clear(sample_songs):
    q = PlaybackQueue()
    q.set(sample_songs)
    q.clear()
    assert q.length == 0
    assert q.index == -1
    assert q.history == []


def test_queue_current_and_at(sample_songs):
    q = PlaybackQueue()
    q.set(sample_songs)
    q.index = 1
    assert q.current is sample_songs[1]
    assert q.at(0) is sample_songs[0]
    assert q.at(99) is None
    assert q.at(-1) is None


def test_queue_upcoming(sample_songs):
    q = PlaybackQueue()
    q.set(sample_songs)
    q.index = 0
    upcoming = q.upcoming(2)
    assert [i for i, _ in upcoming] == [1, 2]
    assert len(q.upcoming(10)) == 2


def test_queue_next_index_list_mode(sample_songs):
    q = PlaybackQueue(mode="list")
    q.set(sample_songs)
    q.index = 0
    assert q.next_index() == 1
    q.index = 2
    assert q.next_index() == 0            # 列表模式循环


def test_queue_next_index_seq_mode_stops_at_end(sample_songs):
    q = PlaybackQueue(mode="seq")
    q.set(sample_songs)
    q.index = 2
    assert q.next_index() is None


def test_queue_next_index_one_mode_repeats(sample_songs):
    q = PlaybackQueue(mode="one")
    q.set(sample_songs)
    q.index = 1
    assert q.next_index() == 1


def test_queue_next_index_shuffle_avoids_repeat(sample_songs):
    q = PlaybackQueue(mode="shuffle")
    q.set(sample_songs)
    q.index = 0
    q.mark_played(0)
    nxt = q.next_index()
    assert nxt in (1, 2)


def test_queue_next_index_empty():
    assert PlaybackQueue().next_index() is None


def test_queue_unknown_mode_falls_back_to_list():
    assert PlaybackQueue(mode="nonsense").mode == "list"


def test_queue_play_modes_are_declared():
    assert PLAY_MODES == ("list", "one", "seq", "shuffle")


def test_queue_mark_played_dedupes(sample_songs):
    q = PlaybackQueue()
    q.set(sample_songs)
    q.mark_played(1)
    q.mark_played(1)
    assert q.history.count(1) == 1


# --------------------------------------------------------------------------
# 歌词
# --------------------------------------------------------------------------

def test_lyric_state_initial():
    lyric = LyricState()
    assert lyric.sheet is not None
    assert lyric.loading is False
    assert lyric.index_at(0) == -1


def test_lyric_reset_clears():
    lyric = LyricState()
    lyric.reset()
    assert lyric.loading is True
    assert len(lyric.sheet.lines) == 0


def test_lyric_load_async_calls_back():
    lyric = LyricState()
    got = []
    done = threading.Event()

    def fetch(song_id):
        sheet = LyricSheet()
        sheet.lines = []
        return sheet

    def on_loaded(song, sheet):
        got.append((song.id, sheet))
        done.set()

    lyric.load_async(Song(id=7, name="x"), fetch, on_loaded)
    assert done.wait(5)
    assert got and got[0][0] == 7
    assert lyric.loading is False


def test_lyric_stale_request_is_discarded():
    """切歌后，旧请求的结果不能覆盖新歌的歌词。"""
    lyric = LyricState()
    started = threading.Event()
    release = threading.Event()
    got = []

    def fetch(song_id):
        started.set()
        release.wait(5)
        sheet = LyricSheet()
        return sheet

    def on_loaded(song, sheet):
        got.append(song.id)

    lyric.load_async(Song(id=1, name="old"), fetch, on_loaded)
    assert started.wait(5)
    lyric.reset()                       # 切歌
    release.set()
    time.sleep(0.3)
    assert got == []                    # 旧请求的结果被丢弃


# --------------------------------------------------------------------------
# 缓存
# --------------------------------------------------------------------------

def test_cache_directory_created(tmp_path):
    cache = SongCache(str(tmp_path / "cfg"))
    assert os.path.isdir(cache.directory)


def test_cache_ext_for():
    cache = SongCache(str(os.getcwd()))
    assert cache.ext_for("https://x/y.mp3").startswith(".")
    assert cache.ext_for("https://x/y.flac") == ".flac"


def test_cache_limit_is_positive():
    assert CACHE_LIMIT_BYTES > 0


def test_cache_prune_keeps_recent_files(tmp_path):
    """缓存清理：只保留最近的 keep 个文件。"""
    cache = SongCache(str(tmp_path / "cfg"))
    directory = cache.directory
    files = []
    for i in range(5):
        path = os.path.join(directory, f"{i}.mp3")
        with open(path, "wb") as fh:
            fh.write(b"x" * 100)
        os.utime(path, (1000 + i, 1000 + i))     # 越新 mtime 越大
        files.append(path)

    cache.prune(keep=2)
    assert sorted(os.listdir(directory)) == ["3.mp3", "4.mp3"]


def test_cache_prune_exists(tmp_path):
    """回归：拆分 engine 时 SongCache.prune 曾被调用但没实现，
    命中缓存路径会直接 AttributeError。"""
    cache = SongCache(str(tmp_path / "cfg"))
    assert callable(cache.prune)
    cache.prune()          # 空目录也不该抛异常


def test_cache_fetch_calls_prune(tmp_path, monkeypatch):
    """缓存成功后必须触发清理。"""
    cache = SongCache(str(tmp_path / "cfg"))
    calls = []
    monkeypatch.setattr(cache, "prune", lambda *a, **k: calls.append(1))

    def download(path):
        with open(path, "wb") as fh:
            fh.write(b"y" * 4096)

    from ncm_player.models import Song

    result = cache.fetch(Song(id=42, name="x"), {"url": "https://a/b.mp3"},
                         download)
    assert result is not None
    assert os.path.exists(result)
    assert calls, "缓存成功后没有调用 prune"


# --------------------------------------------------------------------------
# 编排层（公开 API 的代理语义）
# --------------------------------------------------------------------------

@pytest.fixture()
def engine(tmp_path):
    """一个不联网、不起真实播放进程的引擎实例。"""
    from ncm_player.config import Config
    from ncm_player.engine import PlayerEngine

    cfg = Config(str(tmp_path / "cfg"))
    cfg.data["backend"] = "sim"          # 用模拟内核，避免拉起 ffplay
    return PlayerEngine(api=None, cfg=cfg, cfg_dir=str(tmp_path / "cfg"))


def test_player_engine_keeps_public_api(engine):
    """拆分之后，eng.queue / eng.index / eng.mode 这些属性必须还能用。"""
    assert hasattr(engine, "queue")
    assert hasattr(engine, "index")
    assert hasattr(engine, "mode")
    assert hasattr(engine, "history")
    assert hasattr(engine, "lyric")
    assert hasattr(engine, "lyric_loading")
    assert hasattr(engine, "backend")
    assert hasattr(engine, "backend_name")
    assert hasattr(engine, "queue_source")


def test_player_engine_queue_setter(engine):
    """commands/playback.py 会给 eng.queue 赋一个列表，代理层要能接住。"""
    engine.queue = [Song(id=1, name="a"), Song(id=2, name="b")]
    assert len(engine.queue) == 2
    assert engine.queue[0].name == "a"


def test_player_engine_index_roundtrip(engine):
    engine.queue = [Song(id=1, name="a")]
    engine.index = 0
    assert engine.index == 0
    assert engine._queue.index == 0


def test_player_engine_history_is_mutable(engine):
    engine.history = [1, 2, 3]
    assert engine.history == [1, 2, 3]
    assert engine._queue.history == [1, 2, 3]


def test_player_engine_mode_roundtrip(engine):
    engine.mode = "seq"
    assert engine.mode == "seq"
    assert engine._queue.mode == "seq"


def test_player_engine_queue_source_roundtrip(engine):
    engine.queue_source = "search"
    assert engine.queue_source == "search"
    assert engine._queue.source == "search"
