#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放内核的登记、探测与挑选。

自动探测的**回退顺序**固定为 :data:`FALLBACK_PATH`::

    mpv → ffmpeg → mpg123 → sim

* ``mpv`` —— 能力最全（暂停 / 跳转 / 音量 / 精确进度），走 IPC 控制；
* ``ffmpeg`` —— ffmpeg 家族：有 ffplay 就用 ffplay，没有就用 ffmpeg；
* ``mpg123`` —— 轻量后备；
* ``sim`` —— 什么都不出声的模拟内核（无声环境 / 自动化测试）。

显式指定（``--backend`` / ``backend`` 命令）时找不到对应可执行程序，
不会闷声不响地换成 ``sim``，而是把原因说出来并退回自动探测。
"""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

from ..i18n import t
from .ffplay import FfplayBackend
from .mpg123 import Mpg123Backend
from .mpv import MpvBackend
from .sim import SimBackend

#: 内核登记表（顺序即回退顺序）
BACKEND_CLASSES: List[Any] = [MpvBackend, FfplayBackend, Mpg123Backend, SimBackend]

#: 自动探测的回退顺序（对外展示用的名字）
FALLBACK_PATH: Tuple[str, ...] = ("mpv", "ffmpeg", "mpg123", "sim")


def available_backends() -> List[Any]:
    """本机找得到可执行文件的内核（按回退顺序）。"""
    return [cls for cls in BACKEND_CLASSES if cls.available()]


def backend_names() -> List[str]:
    """命令行里可用的内核名（含别名）。"""
    names = ["auto"]
    for cls in BACKEND_CLASSES:
        names.append(cls.name)
        names.extend(cls.aliases)
    return names


def detect_backend(preference: str = "auto") -> Tuple[Optional[Any], str]:
    """挑选后端类，返回 ``(内核类, 原因)``。

    ``preference`` 为 ``auto`` 时按 :data:`FALLBACK_PATH` 的顺序逐个探测，
    第一个能真正出声的内核胜出；显式指定但本机没有对应可执行程序时
    返回 ``(None, 原因)`` —— 由调用方决定是报错还是退回自动探测。
    """
    pref = str(preference or "auto").strip().lower()
    pool = available_backends()
    if pref and pref != "auto":
        for cls in pool:
            if pref == cls.name or pref in cls.aliases:
                return cls, ""
        return None, t('未找到 {name} 可执行程序', name=pref)
    for cls in pool:
        if cls.name == "sim":
            continue
        ok, reason = cls.probe()
        if ok:
            return cls, reason
    return SimBackend, ""


def select_backend(preference: str = "auto") -> Optional[Any]:
    """按偏好与可用性挑选后端类（只要类，不要原因）。"""
    return detect_backend(preference)[0]
