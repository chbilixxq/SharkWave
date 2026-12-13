#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
from typing import Any, Dict

# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------

class Config:
    """持久化配置（JSON）。"""

    DEFAULTS: Dict[str, Any] = {
        "backend": "auto",        # auto / mpv / ffplay(ffmpeg) / mpg123 / sim
        "provider": "netease",    # 音源提供方（见 ncm_player/providers/）
        "quality": "exhigh",      # 音质偏好（服务端按权限实际下发）
        "volume": 80,
        "mode": "list",           # list / one / seq / shuffle
        "theme": "color",         # 主题 id（ncm_player/theme/*.json 的文件名主干）
        "translation": True,      # 显示歌词翻译
        "roman": False,           # 显示罗马音
        "page_size": 30,
        "show_queue": True,
        "download_dir": "",       # 空 = 用户数据目录下的 download/
    }

    def __init__(self, cfg_dir: str):
        self.path = os.path.join(cfg_dir, "config.json")
        self.data: Dict[str, Any] = dict(self.DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            if os.path.exists(self.path):
                with open(self.path, encoding="utf-8") as fh:
                    stored = json.load(fh) or {}
                for key in self.DEFAULTS:
                    if key in stored:
                        self.data[key] = stored[key]
        except Exception:
            pass

    def save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, self.DEFAULTS.get(key, default))

    def set(self, key: str, value: Any, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()
