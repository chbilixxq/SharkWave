#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys

# 版本号的唯一来源是 ncm_player/version.py（pyproject.toml 也从那里取值）。
# 这里做**显式再导出**（as 同名），让 ruff 知道这是对外接口而不是没用到的导入。
from .i18n import t
from .version import APP_VERSION as APP_VERSION

# --------------------------------------------------------------------------
# 基本常量
# --------------------------------------------------------------------------

APP_NAME = t('SharkWave')

#: 版权年份（about 页的版权行用）。
#: 写**作品首次发布那一年**，不是「当前年份」——
#: 版权年份随年份自动滚动是错的，明年还挂着 2026 就成了假信息。
#: 跨年发布时写成**年份区间**（首个发布年 - 最后一个发布年）。
COPYRIGHT_YEAR = "2026-2027"


def _app_root() -> str:
    """程序所在目录：默认下载目录、便携配置目录、tools/ffbin 查找都以此为基准。

    源码运行时是项目根目录（main.py 所在目录，本文件位于 ncm_player/ 下故取上一级）。

    打包成单文件可执行程序后（PyInstaller / Nuitka 等），``__file__`` 指向的是
    运行时解压出来的临时目录（``/tmp/_MEIxxxx`` / ``/tmp/onefile_xxx``），
    每次运行路径都不同，下载到那里会被系统清理。因此改用**用户实际双击的
    那个可执行文件**所在目录 —— 这样 ``download/`` 与便携配置会落在
    用户放程序的那个文件夹里。

    两种打包器的路径语义不同，需要分别处理：

    * PyInstaller onefile：``sys.frozen`` 为 True，``sys.executable`` 指向
      原始可执行文件（解包出的副本不会覆盖它），直接用它。
    * Nuitka onefile：``sys.frozen`` 仍为 False（不是 PyInstaller 语义），
      ``sys.executable`` 指向解包目录里的 python，必须改用 ``sys.argv[0]``。
    """
    if getattr(sys, "frozen", False):
        # PyInstaller：可执行文件所在目录
        return os.path.dirname(os.path.abspath(sys.executable))

    # Nuitka onefile：sys.frozen 为 False，但 argv[0] 仍是用户的可执行文件
    argv0 = (sys.argv or [""])[0]
    if argv0:
        base = os.path.basename(argv0)
        # 源码运行时空 argv0 是 main.py（同名脚本），仍按项目根目录处理
        if base and base != "main.py" and not base.endswith(".py"):
            return os.path.dirname(os.path.abspath(argv0))

    # 源码运行：项目根目录
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


APP_ROOT = _app_root()

API_HOST = "https://music.163.com"

# 通用请求头：模拟网页端，减少被风控的概率
BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://music.163.com",
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
    "Content-Type": "application/x-www-form-urlencoded",
    "Origin": "https://music.163.com",
    "Connection": "keep-alive",
}

# weapi 加密参数（公开的固定值）
WEAPI_IV = b"0102030405060708"
WEAPI_PRESET_KEY = b"0CoJUm6Qyw8W8jud"
WEAPI_RSA_MODULUS = (
    "e0b509f6259df8642dbc35662901477df22677ec152b5ff68ace615bb7b725152b"
    "3ab17a876aea8a5aa76d2e417629ec4ee341f56135fccf695280104e0312ecbda"
    "92557c93870114af6c9d05c4f7f0c3685b7a46bee255932575cce10b424d813cf"
    "e4875d3e82047b97ddef52741d546b8e289dc6935b3ece0462db0a22b8e7"
)
WEAPI_RSA_EXPONENT = 0x10001

# 可选音质阶梯（从高到低，播放时逐级回退）
QUALITY_LADDER = [
    ("lossless", 999000),  # 无损 FLAC
    ("hires", 320000),
    ("exhigh", 320000),
    ("higher", 192000),
    ("standard", 128000),
    ("lower", 96000),
]

SEARCH_TYPES = {
    "song": 1,
    "artist": 100,
    "album": 10,
    "playlist": 1000,
    "lyric": 1006,
    "user": 1002,
    "mv": 1004,
}

PLAY_MODES = ("list", "one", "seq", "shuffle")
PLAY_MODE_NAMES = {
    "list": t('列表循环'),
    "one": t('单曲循环'),
    "seq": t('顺序播放'),
    "shuffle": t('随机播放'),
}

ESC = "\x1b["
