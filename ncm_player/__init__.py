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
    providers                              音源抽象层（当前实现：网易云）
    qrcode                                 内嵌 python-qrcode 与终端二维码渲染
    selftest                               离线自检

入口有三种等价写法::

    python3 main.py            # 源码运行
    python -m ncm_player       # 以模块方式运行
    sharkwave                  # pip 安装后的命令行入口

语言
----
界面语言必须在**导入任何会调用** ``i18n.t()`` **的子模块之前**定下来：
消息键在导入期就定型了（命令注册表的 ``@command`` 装饰器就是例子），
语言晚一步就只剩「设了但没生效」的假象。所以本文件在导入
``.constants`` 之前先把命令行里的 ``--lang`` 吃掉 —— 无论从
``main.py``、``python -m ncm_player`` 还是 ``sharkwave`` 进来，
走的都是同一条路径。
"""
from __future__ import annotations

import sys

from .i18n import apply_language_option

# 先定语言，再导入任何会调用 i18n.t() 的模块
apply_language_option(sys.argv[1:])

from .constants import APP_NAME, APP_VERSION  # noqa: E402
from .version import __version__  # noqa: E402

__all__ = ["APP_NAME", "APP_VERSION", "__version__"]
