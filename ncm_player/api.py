#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口封装（兼容入口）。

原来的 ``NcmApi`` 定义在这里。现在实现搬到了
:mod:`ncm_player.providers.netease`，本模块只保留一个别名，
让 ``from ncm_player.api import NcmApi`` 这种写法继续可用。

新代码请直接用 :mod:`ncm_player.providers`。
"""
from __future__ import annotations

from .providers.netease import NeteaseProvider

#: 兼容旧名字
NcmApi = NeteaseProvider

__all__ = ["NcmApi", "NeteaseProvider"]
