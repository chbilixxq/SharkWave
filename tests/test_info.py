#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""``info`` 命令的附加信息（发布日期 / bpm / 曲风 / 播放次数）。

背景：这几个字段**不在搜索结果里** —— 搜索结果只有歌名、歌手、专辑、时长，
发布日期要另外查 ``/api/v3/song/detail``，bpm / 曲风 / 播放次数要查
网易云的「歌曲详情」页（``/api/song/play/about/block/page``）。

因此这一组用例盯住三件事：

* 字段解析对不对（各接口的结构不同，缺字段不能崩）；
* 歌曲没有首发时间时**回退到专辑日期并标注**；
* 接口挂了 / 字段缺失时显示 ``--``，不转圈、不报错。
"""
from __future__ import annotations

import os
import threading
import time

import pytest

from ncm_player.models import Song, SongMeta, format_publish_date
from ncm_player.theme import Theme, load_theme, strip_ansi

# --------------------------------------------------------------------------
# 夹具：假的接口应答
# --------------------------------------------------------------------------

#: 2017-01-01 00:00（北京时间）—— 用一个不常见的日子，避免和别的用例撞上
PUBLISH_MS = 1483228800000

SONG_DETAIL_OK = {
    "code": 200,
    "songs": [{
        "id": 185809,
        "name": "彩虹",
        "publishTime": PUBLISH_MS,
        "al": {"id": 18886, "name": "我很忙"},
    }],
}

SONG_DETAIL_NO_PUBLISH = {
    "code": 200,
    "songs": [{
        "id": 185809,
        "name": "彩虹",
        "publishTime": 0,
        "al": {"id": 18886, "name": "我很忙"},
    }],
}

ALBUM_OK = {"code": 200, "album": {"id": 18886, "publishTime": 1193932800007}}

ABOUT_OK = {
    "code": 200,
    "data": {
        "blocks": [
            {
                "code": "SONG_PLAY_ABOUT_SONG_BASIC",
                "creatives": [
                    {"creativeType": "songTag", "resources": [
                        {"uiElement": {"mainTitle": {"title": "流行-华语流行"}}}]},
                    {"creativeType": "songBizTag", "resources": [
                        {"uiElement": {"mainTitle": {"title": "思念"}}},
                        {"uiElement": {"mainTitle": {"title": ["KTV", "治愈"]}}}]},
                    {"creativeType": "bpm",
                     "uiElement": {"textLinks": [{"text": "73"}]}},
                    {"creativeType": "language",
                     "uiElement": {"textLinks": [{"text": "国语"}]}},
                ],
            },
            {
                "code": "SONG_PLAY_ABOUT_MUSIC_MEMORY",
                "creatives": [
                    {"creativeType": "memoryGrid", "resources": [
                        {"resourceType": "FIRST_LISTEN",
                         "resourceExt": {"musicFirstListenDto": {"date": "2026.02.09 11:03"}}},
                        {"resourceType": "TOTAL_PLAY",
                         "resourceExt": {"musicTotalPlayDto": {"playCount": 3}}},
                    ]},
                ],
            },
        ],
    },
}

ABOUT_EMPTY = {"code": 200, "data": {"blocks": []}}


def _provider(tmp_path, monkeypatch, routes):
    """造一个 ``request`` 被替换掉的 Provider。

    ``routes`` 是 ``路径前缀 -> 应答``（值也可以是异常，用来模拟网络故障）。
    """
    from ncm_player.providers.netease import NeteaseProvider

    provider = NeteaseProvider(cfg_dir=str(tmp_path))

    def fake_request(path, data=None, weapi=False, method=None,
                     timeout=15.0, retries=2):
        for prefix, payload in routes.items():
            if path.startswith(prefix):
                if isinstance(payload, Exception):
                    raise payload
                return payload
        raise AssertionError("意料之外的请求：%s" % path)

    monkeypatch.setattr(provider, "request", fake_request)
    return provider


# --------------------------------------------------------------------------
# 模型层
# --------------------------------------------------------------------------

def test_format_publish_date_uses_utc_plus_8():
    """网易云的 publishTime 是北京时间零点，日期必须按 UTC+8 换算。"""
    # 1193932800007 毫秒 == 北京时间 2007-11-02 00:00
    assert format_publish_date(1193932800007) == "2007-11-02"


def test_format_publish_date_rejects_garbage():
    assert format_publish_date(0) == ""
    assert format_publish_date(-1) == ""
    assert format_publish_date(10 ** 20) == ""


def test_song_meta_publish_date_prefers_the_song():
    meta = SongMeta(publish_time=PUBLISH_MS, album_publish_time=1193932800007)
    assert meta.publish_date == format_publish_date(PUBLISH_MS)


def test_song_meta_publish_date_falls_back_to_the_album():
    meta = SongMeta(publish_time=0, album_publish_time=1193932800007,
                     publish_from_album=True)
    assert meta.publish_date == "2007-11-02"


def test_song_meta_text_helpers_ignore_empty_items():
    meta = SongMeta(genres=["流行", "", "摇滚"], tags=[])
    assert meta.genre_text == "流行、摇滚"
    assert meta.tag_text == ""


# --------------------------------------------------------------------------
# Provider 层
# --------------------------------------------------------------------------

def test_song_meta_parses_all_fields(tmp_path, monkeypatch):
    provider = _provider(tmp_path, monkeypatch, {
        "/api/v3/song/detail": SONG_DETAIL_OK,
        "/api/song/play/about/block/page": ABOUT_OK,
    })
    meta = provider.song_meta(185809)
    assert meta.publish_time == PUBLISH_MS
    assert meta.publish_date == format_publish_date(PUBLISH_MS)
    assert meta.bpm == 73
    assert meta.genres == ["流行-华语流行"]
    assert meta.language == "国语"
    assert meta.tags == ["思念", "KTV", "治愈"]
    assert meta.play_count == 3
    assert meta.first_listen == "2026.02.09 11:03"


def test_song_meta_falls_back_to_the_album_date(tmp_path, monkeypatch):
    """歌曲没有首发时间时，日期回退成专辑的发行时间。"""
    provider = _provider(tmp_path, monkeypatch, {
        "/api/v3/song/detail": SONG_DETAIL_NO_PUBLISH,
        "/api/v1/album/": ALBUM_OK,
        "/api/song/play/about/block/page": ABOUT_EMPTY,
    })
    meta = provider.song_meta(185809)
    assert meta.publish_time == 0
    assert meta.album_publish_time == 1193932800007
    assert meta.publish_from_album is True
    assert meta.publish_date == "2007-11-02"


def test_song_meta_survives_a_broken_network(tmp_path, monkeypatch):
    """接口全挂时返回空信息，不抛异常 —— 界面上显示 ``--`` 即可。"""
    provider = _provider(tmp_path, monkeypatch, {
        "/api/v3/song/detail": RuntimeError("网络炸了"),
        "/api/song/play/about/block/page": RuntimeError("网络炸了"),
    })
    meta = provider.song_meta(185809)
    assert meta.publish_time == 0
    assert meta.bpm == 0
    assert meta.genres == []
    assert meta.play_count == 0


def test_song_meta_ignores_a_broken_song_id(tmp_path, monkeypatch):
    provider = _provider(tmp_path, monkeypatch, {})
    assert provider.song_meta(0).publish_time == 0


def test_meta_requests_are_bounded_by_a_total_budget(tmp_path, monkeypatch):
    """三个接口加起来最多等 META_TOTAL_TIMEOUT 秒 —— 不能让人干等。"""
    import time

    from ncm_player.providers.netease import META_TIMEOUT, META_TOTAL_TIMEOUT

    provider = _provider(tmp_path, monkeypatch, {})
    full = provider._meta_timeout(time.monotonic() + META_TOTAL_TIMEOUT)
    assert 0 < full <= META_TIMEOUT
    # 预算用光了也只给 1 秒，不给无限等待
    assert provider._meta_timeout(time.monotonic() - 1.0) == 1.0


def test_song_meta_accepts_broken_block_shapes(tmp_path, monkeypatch):
    """结构对不上时不能崩 —— 拿不到就当没有。"""
    provider = _provider(tmp_path, monkeypatch, {
        "/api/v3/song/detail": {"code": 200, "songs": []},
        "/api/song/play/about/block/page": {
            "code": 200,
            "data": {"blocks": [{"code": "X", "creatives": [
                {"creativeType": "bpm"},                    # 没有 uiElement
                {"creativeType": "songTag", "resources": "?"},  # resources 不是列表
            ]}]},
        },
    })
    meta = provider.song_meta(185809)
    assert meta.bpm == 0
    assert meta.genres == []


# --------------------------------------------------------------------------
# 命令层
# --------------------------------------------------------------------------

def _make_app():
    from ncm_player import i18n
    from ncm_player.app import Application

    i18n.set_language("zh_CN")
    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    app = Application(args)
    spec, err = load_theme("amethyst")
    assert spec is not None and not err
    app.theme = Theme(spec, enabled=True)
    return app


def _run_info(app, args):
    from ncm_player.commands.info import cmd_info

    app.messages.clear()
    cmd_info(app, list(args), "info")
    return [strip_ansi(m) for m in app.messages]


def _setup(app, monkeypatch, meta):
    app.engine.current = Song(id=185809, name="彩虹", artists=["周杰伦"],
                              album="我很忙", album_id=18886, duration=269_000)
    # v1.0.9 起 info 走预取器（P3-27），最终落到 api.song_meta(sid, budget)
    monkeypatch.setattr(app.api, "song_meta",
                        lambda sid, budget=0.0: meta)


def test_info_shows_the_eight_fields_in_order(tmp_path, monkeypatch):
    app = _make_app()
    _setup(app, monkeypatch, SongMeta(
        publish_time=PUBLISH_MS, bpm=73, genres=["流行-华语流行"], play_count=3))
    lines = _run_info(app, [])
    labels = [ln.split("：", 1)[0] for ln in lines if "：" in ln]
    assert labels == ["歌名", "作者", "所属专辑", "时长", "歌曲发布日期",
                      "bpm", "曲风", "播放次数"]
    assert "彩虹" in lines[1]
    assert "周杰伦" in lines[2]
    assert "我很忙" in lines[3]


def test_info_shows_dashes_for_missing_fields(tmp_path, monkeypatch):
    app = _make_app()
    _setup(app, monkeypatch, SongMeta())
    lines = _run_info(app, [])
    assert "歌曲发布日期：--" in lines
    assert "bpm：--" in lines
    assert "曲风：--" in lines
    assert "播放次数：--" in lines


def test_info_marks_the_album_date_fallback(tmp_path, monkeypatch):
    app = _make_app()
    _setup(app, monkeypatch, SongMeta(album_publish_time=1193932800007,
                                       publish_from_album=True))
    lines = _run_info(app, [])
    assert any("2007-11-02（专辑日期）" in ln for ln in lines)


def test_info_all_shows_more_fields(tmp_path, monkeypatch):
    app = _make_app()
    _setup(app, monkeypatch, SongMeta(
        publish_time=PUBLISH_MS, bpm=73, genres=["流行-华语流行"],
        language="国语", tags=["思念"], play_count=3,
        first_listen="2026.02.09 11:03"))
    lines = _run_info(app, ["--all"])
    labels = [ln.split("：", 1)[0] for ln in lines if "：" in ln]
    assert labels[:8] == ["歌名", "作者", "所属专辑", "时长", "歌曲发布日期",
                           "bpm", "曲风", "播放次数"]
    assert "语种" in labels
    assert "推荐标签" in labels
    assert "首次收听" in labels
    assert "歌曲 ID" in labels


def test_info_rejects_unknown_arguments(tmp_path, monkeypatch):
    app = _make_app()
    _setup(app, monkeypatch, SongMeta())
    lines = _run_info(app, ["--nope"])
    assert any("未知参数" in ln for ln in lines)
    # 参数不对时不该去查接口
    assert not any("读取歌曲信息" in ln for ln in lines)


def test_info_uses_three_different_colors(tmp_path, monkeypatch):
    """歌名 / 作者 / 所属专辑要用三种不同的颜色。"""
    import re

    app = _make_app()
    _setup(app, monkeypatch, SongMeta())
    app.messages.clear()
    from ncm_player.commands.info import cmd_info

    cmd_info(app, [], "info")
    raw = [m for m in app.messages if "：" in m]
    codes = [tuple(re.findall(r"\x1b\[([0-9;]*)m", line)) for line in raw[:3]]
    assert len(codes) == 3
    assert len(set(codes)) == 3, codes
    # 三种颜色都要真的上色（不能是空元组）
    assert all(c for c in codes)


# --------------------------------------------------------------------------
# 预取 + 缓存（P3-27）
# --------------------------------------------------------------------------

def test_info_second_call_sends_no_request(tmp_path, monkeypatch):
    """同一首歌连敲两次 ``info``：第二次命中缓存，一个请求都不发。"""
    app = _make_app()
    app.engine.current = Song(id=185809, name="彩虹", artists=["周杰伦"],
                              album="我很忙", album_id=18886, duration=269_000)
    calls = []

    def fake_meta(sid, budget=0.0):
        calls.append(sid)
        return SongMeta(bpm=73, genres=["流行"], play_count=3)

    monkeypatch.setattr(app.api, "song_meta", fake_meta)

    first = _run_info(app, [])
    second = _run_info(app, [])
    assert len(calls) == 1, "第二次应当命中缓存，不该再发请求：%s" % calls
    assert "bpm：73" in first
    assert "bpm：73" in second, "两次显示的内容必须一致"


def test_info_gives_up_quickly_when_the_network_is_slow(tmp_path, monkeypatch):
    """网络极慢时 ``info`` 不再干等 12 秒：最多等 WAIT_SECONDS，然后显示 ``--``。

    而后台那次请求**继续跑**，跑完入缓存 —— 下一次 ``info`` 立刻就有。
    """
    import time

    from ncm_player import metacache

    app = _make_app()
    app.engine.current = Song(id=185809, name="彩虹", artists=["周杰伦"],
                              album="我很忙", album_id=18886, duration=269_000)
    release = threading.Event()

    def slow_meta(sid, budget=0.0):
        release.wait(5.0)
        return SongMeta(bpm=73, genres=["流行"], play_count=3)

    monkeypatch.setattr(app.api, "song_meta", slow_meta)
    monkeypatch.setattr(metacache, "WAIT_SECONDS", 0.05)

    begin = time.monotonic()
    lines = _run_info(app, [])
    elapsed = time.monotonic() - begin
    assert elapsed < 2.0, "info 不该干等：%.2f 秒" % elapsed
    assert "bpm：--" in lines
    assert "曲风：--" in lines

    release.set()
    for _ in range(300):
        if app.meta_cache.get(185809) is not None:
            break
        time.sleep(0.01)
    lines = _run_info(app, [])
    assert "bpm：73" in lines, "后台跑完后，第二次 info 应当立刻命中缓存"


def test_track_event_triggers_a_background_prefetch(tmp_path, monkeypatch):
    """开始播放一首歌时就要在后台预取（P3-27）。"""
    app = _make_app()
    calls = []

    def fake_meta(sid, budget=0.0):
        calls.append(sid)
        return SongMeta(bpm=73)

    monkeypatch.setattr(app.api, "song_meta", fake_meta)
    song = Song(id=185809, name="彩虹", artists=["周杰伦"],
                album="我很忙", album_id=18886, duration=269_000)
    app.engine.events.put(("track", song))
    app.pump_events()

    for _ in range(300):
        if calls:
            break
        time.sleep(0.01)
    assert calls == [185809], "track 事件应当触发一次后台预取"
    for _ in range(300):
        if app.meta_cache.get(185809) is not None:
            break
        time.sleep(0.01)
    assert app.meta_cache.get(185809) is not None
