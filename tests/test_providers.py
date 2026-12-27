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
