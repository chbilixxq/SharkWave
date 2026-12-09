#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any, List, Optional

from .ffplay import FfplayBackend
from .mpg123 import Mpg123Backend
from .mpv import MpvBackend
from .sim import SimBackend

BACKEND_CLASSES: List[Any] = [MpvBackend, FfplayBackend, Mpg123Backend, SimBackend]


def available_backends() -> List[Any]:
    return [cls for cls in BACKEND_CLASSES if cls.available()]


def select_backend(preference: str = "auto") -> Optional[Any]:
    """按偏好与可用性挑选后端类。"""
    pool = available_backends()
    if preference and preference != "auto":
        for cls in pool:
            if cls.name == preference:
                return cls
        return None
    for cls in pool:
        if cls.name == "sim":
            continue
        ok, _ = cls.probe()
        if ok:
            return cls
    return SimBackend
