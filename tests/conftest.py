#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pytest 公共夹具。

两条原则：

1. **测试不碰用户的真实配置目录**。每个用例都拿到一个一次性的
   ``NCM_CONFIG_DIR``，避免把 Cookie、设备标识写进 ``~/.config/ncm-player``。
2. **界面语言固定**。断言都写简体中文文案，所以把 ``NCM_LANG`` 钉死成
   ``zh_CN``，否则在英文 locale 的机器上会整片失败。
"""
from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """把配置目录与下载目录指向一次性目录，并把语言钉成简体中文。"""
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()

    monkeypatch.setenv("NCM_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg.parent / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("NCM_LANG", "zh_CN")
    monkeypatch.delenv("NCM_DECRYPT_MODE", raising=False)
    monkeypatch.delenv("NCM_CRYPTO_BACKEND", raising=False)
    monkeypatch.delenv("NCM_MUSIC_U", raising=False)

    # 兜底：万一有代码往当前目录写文件（device.json / 便携配置目录），
    # 也只落在临时目录里，不污染仓库
    monkeypatch.chdir(tmp_path)

    # util 模块缓存了「最近一次提示」，测试之间不能互相污染
    from ncm_player import util

    util._LAST_NOTICE = ""
    return cfg


@pytest.fixture()
def sample_songs():
    """三条假歌曲。"""
    from ncm_player.models import Song

    return [
        Song(id=1, name="第一首", artists=["歌手甲"], album="专辑一", duration=200_000),
        Song(id=2, name="第二首", artists=["歌手乙"], album="专辑二", duration=210_000),
        Song(id=3, name="第三首", artists=["歌手丙"], album="专辑三", duration=220_000),
    ]
