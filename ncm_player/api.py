#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""接口封装（兼容入口）。

原来的 ``NcmApi`` 定义在这里。现在实现搬到了
:mod:`ncm_player.providers.netease`，本模块只保留一个别名，
让 ``from ncm_player.api import NcmApi`` 这种写法继续可用。

新代码请直接用 :mod:`ncm_player.providers`。

为什么还留着：本仓库自己还有两处在 import 它 ——
``tools/add_test.py``（离线测试脚本）与 ``tests/test_providers.py``
（覆盖「老写法仍可用」这一条）。仓库所有者也确认过没有外部用户，
所以它只是**自己人用的兼容垫片**，不是对外承诺的 API；
等这两处改到 ``providers.netease`` 之后，整个文件就可以删掉。
"""
from __future__ import annotations

from .providers.netease import NeteaseProvider

#: 兼容旧名字
NcmApi = NeteaseProvider

__all__ = ["NcmApi", "NeteaseProvider"]
