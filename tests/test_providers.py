#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""音源抽象层测试（评审第 8 条：api 与网易云强绑定）。

目标：**换音源不用改上层**。所以注册表、工厂、抽象接口都要站得住；
`ncm_player.api` 兼容垫片已在 v1.0.9 删除（P3-31），这里改成断言它**不再存在**。
"""
from __future__ import annotations

import os

import pytest

from ncm_player.providers import (
    DEFAULT_PROVIDER,
    PROVIDERS,
    MusicProvider,
    available_providers,
    get_provider,
    register_provider,
)
from ncm_player.providers.netease import NeteaseProvider

# --------------------------------------------------------------------------
# 注册表
# --------------------------------------------------------------------------

def test_default_provider_is_registered():
    assert DEFAULT_PROVIDER in PROVIDERS


def test_netease_is_registered():
    assert "netease" in PROVIDERS
    assert PROVIDERS["netease"] is NeteaseProvider


def test_available_providers_lists_all():
    names = available_providers()
    assert "netease" in names
    assert set(names) == set(PROVIDERS)


def test_register_provider():
    class Dummy(MusicProvider):
        name = "dummy-test"

        def __init__(self, cfg_dir=""):
            self.cfg_dir = cfg_dir

    # 这里只关心「注册表能存能取」，不想把三十多个抽象方法都抄一遍
    Dummy.__abstractmethods__ = frozenset()
    register_provider("dummy-test", Dummy)
    try:
        assert "dummy-test" in available_providers()
        assert isinstance(get_provider("dummy-test", "/tmp"), Dummy)
    finally:
        PROVIDERS.pop("dummy-test", None)


# --------------------------------------------------------------------------
# 工厂
# --------------------------------------------------------------------------

def test_get_provider_returns_instance():
    provider = get_provider("netease", "/tmp")
    assert isinstance(provider, MusicProvider)
    assert isinstance(provider, NeteaseProvider)


def test_get_provider_is_case_insensitive():
    assert isinstance(get_provider("NetEase", "/tmp"), NeteaseProvider)


def test_get_provider_falls_back_on_unknown():
    """未知代号回退到默认提供方，而不是抛异常。"""
    assert isinstance(get_provider("no-such-provider", "/tmp"), NeteaseProvider)


def test_get_provider_default_argument():
    assert isinstance(get_provider(), NeteaseProvider)


# --------------------------------------------------------------------------
# 抽象接口
# --------------------------------------------------------------------------

def test_music_provider_is_abstract():
    with pytest.raises(TypeError):
        MusicProvider()          # type: ignore[abstract]


def test_netease_implements_the_interface():
    assert issubclass(NeteaseProvider, MusicProvider)


def test_netease_declares_a_name():
    assert NeteaseProvider.name == "netease"


@pytest.mark.parametrize("method", [
    "logged_in", "save_cookies", "logout", "account", "search", "song_detail",
    "song_urls", "resolve_song_url", "lyric", "cover_url", "playlist_tracks",
])
def test_interface_declares_the_core_methods(method):
    assert hasattr(MusicProvider, method)


def test_cannot_instantiate_a_partial_implementation():
    class Partial(MusicProvider):
        name = "partial"

    with pytest.raises(TypeError):
        Partial()                 # type: ignore[abstract]


# --------------------------------------------------------------------------
# 兼容垫片（已删除，P3-31）
# --------------------------------------------------------------------------

def test_api_shim_is_gone():
    """``ncm_player/api.py`` 兼容垫片已删（v1.0.9，P3-31）。

    它只剩 ``NcmApi = NeteaseProvider`` 一行，仓库里最后两处引用
    （``tools/add_test.py`` 与本文件）已改到 ``providers.netease``，
    仓库所有者也确认过没有外部用户 —— 所以整文件删掉。
    """
    import importlib

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert not os.path.exists(os.path.join(root, "ncm_player", "api.py")), \
        "ncm_player/api.py 兼容垫片不该重新长出来"
    with pytest.raises(ImportError):
        importlib.import_module("ncm_player.api")
    # 真正的实现仍在
    assert NeteaseProvider is not None


def test_app_uses_the_provider_factory():
    """app.py 必须通过工厂拿音源，不能直接 new NeteaseProvider。"""
    src = open(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "ncm_player", "app.py"),
        encoding="utf-8").read()
    assert "get_provider" in src
    assert "NeteaseProvider" not in src


# --------------------------------------------------------------------------
# 评论接口（v1.0.9：v2 主列表 / 楼中楼 / 点赞）
# --------------------------------------------------------------------------

class _Recorder:
    """假 ``request``：记下每次调用，按顺序吐预设应答。"""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, path, data, weapi=False, retries=0, **kwargs):
        self.calls.append({"path": path, "data": dict(data),
                           "weapi": weapi, "retries": retries})
        reply = self.replies.pop(0) if self.replies else {"code": 200, "data": {}}
        if isinstance(reply, Exception):
            raise reply
        return reply


def _provider(tmp_path, replies):
    provider = NeteaseProvider(cfg_dir=str(tmp_path))
    provider.request = _Recorder(replies)      # type: ignore[assignment]
    return provider


def test_the_interface_declares_the_comment_methods():
    for method in ("post_comment", "comments", "comment_floor", "like_comment"):
        assert hasattr(MusicProvider, method), method


def test_comments_uses_the_v2_endpoint_and_normalizes(tmp_path):
    provider = _provider(tmp_path, [{
        "code": 200,
        "data": {"comments": [{"commentId": 1}], "totalCount": 7,
                 "hasMore": True, "cursor": "abc"},
    }])
    res = provider.comments(186016, page_size=20, page_no=1, cursor="0")

    assert res == {"comments": [{"commentId": 1}], "total": 7,
                   "more": True, "cursor": "abc"}
    call = provider.request.calls[0]
    assert call["path"] == "/api/v2/resource/comments"
    assert call["data"]["threadId"] == "R_SO_4_186016"
    assert call["data"]["pageNo"] == 1
    assert call["data"]["pageSize"] == 20


def test_comments_next_page_sends_both_page_no_and_cursor(tmp_path):
    """v2 分页不是 offset：页号要递增，**并且**要带上一页的游标。"""
    provider = _provider(tmp_path, [{"code": 200, "data": {}}])
    provider.comments(186016, page_no=2, cursor="abc")
    data = provider.request.calls[0]["data"]
    assert data["pageNo"] == 2
    assert data["cursor"] == "abc"


def test_comments_raises_on_a_business_error(tmp_path):
    from ncm_player.client import ApiError

    provider = _provider(tmp_path, [{"code": 301, "message": "需要登录"}])
    with pytest.raises(ApiError):
        provider.comments(186016)


def test_comment_floor_prefers_the_v2_endpoint(tmp_path):
    provider = _provider(tmp_path, [{
        "code": 200,
        "data": {"comments": [{"commentId": 9}], "totalCount": 3,
                 "hasMore": False, "time": 123},
    }])
    res = provider.comment_floor(186016, 42, limit=5)

    assert res == {"comments": [{"commentId": 9}], "total": 3,
                   "more": False, "time": 123}
    assert len(provider.request.calls) == 1, "v2 成功就不该再试 v1"
    assert provider.request.calls[0]["path"] == "/api/v2/resource/comment/floor/get"
    assert provider.request.calls[0]["data"]["parentCommentId"] == 42


def test_comment_floor_falls_back_to_v1_when_v2_fails(tmp_path):
    """实测 v1 对某些父评论直接 ``code=400 参数错误``，v2 才是主力。"""
    provider = _provider(tmp_path, [
        {"code": 400, "message": "参数错误"},
        {"code": 200, "data": {"comments": [{"commentId": 9}], "totalCount": 1,
                               "hasMore": False, "time": 7}},
    ])
    res = provider.comment_floor(186016, 42)
    paths = [c["path"] for c in provider.request.calls]
    assert paths == ["/api/v2/resource/comment/floor/get",
                     "/api/resource/comment/floor/get"]
    assert res["comments"] == [{"commentId": 9}]


def test_comment_floor_raises_when_both_endpoints_fail(tmp_path):
    from ncm_player.client import ApiError

    provider = _provider(tmp_path, [
        {"code": 400, "message": "参数错误"},
        {"code": 400, "message": "参数错误"},
    ])
    with pytest.raises(ApiError):
        provider.comment_floor(186016, 42)


def test_comment_floor_paginates_with_the_time_cursor(tmp_path):
    provider = _provider(tmp_path, [{"code": 200, "data": {}}])
    provider.comment_floor(186016, 42, limit=5, time=1560355051380)
    assert provider.request.calls[0]["data"]["time"] == 1560355051380


def test_like_comment_hits_the_like_endpoint(tmp_path):
    provider = _provider(tmp_path, [{"code": 200}])
    provider.like_comment(186016, 42, like=True)
    call = provider.request.calls[0]
    assert call["path"] == "/api/v1/comment/like"
    assert call["data"] == {"threadId": "R_SO_4_186016", "commentId": 42}
    assert call["retries"] == 0, "写操作不重试"


def test_like_comment_hits_the_unlike_endpoint(tmp_path):
    provider = _provider(tmp_path, [{"code": 200}])
    provider.like_comment(186016, 42, like=False)
    assert provider.request.calls[0]["path"] == "/api/v1/comment/unlike"


def test_like_comment_treats_a_message_as_a_failure(tmp_path):
    """``code=200`` **不代表成功**：不存在的评论返回 ``code=200`` + ``msg='nexist'``。"""
    from ncm_player.client import ApiError

    provider = _provider(tmp_path, [{"code": 200, "msg": "nexist"}])
    with pytest.raises(ApiError):
        provider.like_comment(186016, 42)


def test_like_comment_raises_on_a_non_200_code(tmp_path):
    from ncm_player.client import ApiError

    provider = _provider(tmp_path, [{"code": 301, "message": "需要登录"}])
    with pytest.raises(ApiError):
        provider.like_comment(186016, 42)
