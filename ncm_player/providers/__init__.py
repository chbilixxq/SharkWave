#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""音源注册表与工厂。

用法::

    from ncm_player.providers import get_provider
    api = get_provider("netease", cfg_dir)

接第二个音源的步骤：

1. 在 ``providers/`` 下新建 ``<名字>.py``，实现
   :class:`~ncm_player.providers.base.MusicProvider`；
2. 在这里 ``register_provider("名字", 你的类)``。

上层（``app`` / ``engine`` / ``commands`` / ``ui`` / ``downloader``）
只依赖 :class:`MusicProvider` 接口，不需要改动。
"""
from __future__ import annotations

from typing import Dict, List, Type

from .base import MusicProvider
from .netease import NeteaseProvider

#: 提供方代号 -> 实现类
PROVIDERS: Dict[str, Type[MusicProvider]] = {
    NeteaseProvider.name: NeteaseProvider,
}

#: 默认提供方
DEFAULT_PROVIDER = NeteaseProvider.name


def register_provider(name: str, cls: Type[MusicProvider]) -> None:
    """注册一个音源实现。"""
    PROVIDERS[str(name)] = cls


def available_providers() -> List[str]:
    """已注册的提供方代号。"""
    return list(PROVIDERS)


def get_provider(name: str = DEFAULT_PROVIDER, cfg_dir: str = "") -> MusicProvider:
    """按代号取一个音源实例；未登记的代号回退到默认提供方。"""
    cls = PROVIDERS.get(str(name or "").strip().lower())
    if cls is None:
        cls = PROVIDERS[DEFAULT_PROVIDER]
    return cls(cfg_dir)


__all__ = [
    "MusicProvider",
    "NeteaseProvider",
    "PROVIDERS",
    "DEFAULT_PROVIDER",
    "register_provider",
    "available_providers",
    "get_provider",
]
