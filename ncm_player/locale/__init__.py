#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""消息目录包。

每个已翻译的语言一个模块（``en.py`` / ``zh_TW.py`` …），
模块里只有一个 ``MESSAGES: Dict[str, str]``：

* **键**是源码里的简体中文原文（可含 ``{name}`` 占位符）；
* **值**是该语言的译文。

简体中文（``zh_CN``）是源码语言，不需要目录 —— ``i18n.t`` 会直接返回键。
新增语言时在这里加一个模块，并在 ``i18n.LOCALE_TO_LANG`` /
``i18n.CATALOG_MODULE`` 里登记即可。
"""
from __future__ import annotations
