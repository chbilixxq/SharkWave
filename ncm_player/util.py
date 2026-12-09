#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import time
from typing import Any

from .constants import APP_ROOT


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def ensure_dir(path: str) -> str:
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def now_ms() -> int:
    return int(time.time() * 1000)


def safe_json(text: Any, default: Any = None) -> Any:
    try:
        return json.loads(text)
    except Exception:
        return default


def config_home() -> str:
    """配置目录：优先 $NCM_CONFIG_DIR，其次 ~/.config/ncm-player，不可写时退化。"""
    candidates = []
    custom = os.environ.get("NCM_CONFIG_DIR")
    if custom:
        candidates.append(custom)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        candidates.append(os.path.join(xdg, "ncm-player"))
    home = os.path.expanduser("~")
    if home and home != "~":
        candidates.append(os.path.join(home, ".config", "ncm-player"))
    candidates.append(os.path.join(APP_ROOT, ".ncm-player"))
    candidates.append(os.path.join(os.environ.get("TMPDIR", "/tmp"), "ncm-player"))
    for path in candidates:
        if not path:
            continue
        try:
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, ".probe")
            with open(probe, "w") as fh:
                fh.write("ok")
            os.remove(probe)
            return path
        except OSError:
            continue
    return candidates[-1]
