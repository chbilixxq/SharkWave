#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本号的**唯一来源**。

以前版本号同时写在 ``ncm_player/constants.py`` 与 ``pyproject.toml`` 里，
两处各改各的，`main.py --version` 与包元数据会漂移。现在：

* 本文件是唯一的真值来源；
* ``pyproject.toml`` 用 ``dynamic = ["version"]`` 从这里取值；
* ``ncm_player/constants.py`` 里的 ``APP_VERSION`` 从这里转发；
* ``tests/test_version.py`` 与 ``tools/check_version.py`` 校验三者一致。

改版本号只需要改这一行。
"""
from __future__ import annotations

__version__ = "1.0.4 Pre-Release"

#: 供 ``from .version import APP_VERSION`` 使用的别名
APP_VERSION = __version__
