#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from .i18n import t

# --------------------------------------------------------------------------
# 基本常量
# --------------------------------------------------------------------------

APP_NAME = t('SharkWave')
APP_VERSION = "1.0.0"

# 项目根目录（main.py 所在目录）。本文件位于 ncm_player/ 下，因此取上一级。
# 默认下载目录、便携配置目录、tools/ffbin 查找都以此为基准。
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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
