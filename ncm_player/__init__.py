#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SharkWave —— 一个网易云音乐播放器（模块化实现，纯 Python 标准库，无第三方依赖）。

包结构（自下而上）::

    constants / textwidth / theme / util   基础常量、全角文本排版、主题、通用小工具
    crypto / audio / cover                 weapi 加密、NCM 解密与命名、封面内嵌/旁挂
    client / models / api                  HTTP 客户端、数据模型、接口封装
    backends / config / engine             播放后端、持久化配置、播放引擎
    ansi / render                          带 ANSI 的度量排版、渲染部件
    app / keys / ui                        应用核心、按键解析、终端界面
    downloader / commands                  下载器、命令系统
    qrcode                                 内嵌 python-qrcode 与终端二维码渲染
    selftest                               离线自检

入口是项目根目录的 ``main.py``::

    python3 main.py
    python3 main.py --help
    python3 main.py --plain
"""
from __future__ import annotations

from .constants import APP_NAME, APP_VERSION

__version__ = APP_VERSION

__all__ = ["APP_NAME", "APP_VERSION", "__version__"]
