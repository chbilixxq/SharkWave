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

**平台筛选**（P3-28）：自动探测只考虑**当前系统支持**的内核 ——
mpv / mpg123 仅 Linux / macOS，Windows 上走 ffplay。
依据是 :data:`BACKEND_OS_SUPPORT`（真正参与筛选），
而 :data:`BACKEND_PLATFORMS` 只是给用户看的文字说明。
"""
from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional, Tuple

from ..i18n import t
from .ffplay import FfplayBackend
from .mpg123 import Mpg123Backend
from .mpv import MpvBackend
from .sim import SimBackend

#: 内核登记表（顺序即回退顺序）
BACKEND_CLASSES: List[Any] = [MpvBackend, FfplayBackend, Mpg123Backend, SimBackend]

#: 自动探测的回退顺序（对外展示用的名字）
FALLBACK_PATH: Tuple[str, ...] = ("mpv", "ffmpeg", "mpg123", "sim")

#: 各内核适配的平台（**静态**说明，不随机器实际环境变化）
#:
#: 这张表回答的是「这个内核在哪些平台上能用」，不是「当前这台机器行不行」。
#: 用户切换内核时提示一行，避免在 Windows 上选到只适配 Unix 的内核。
BACKEND_PLATFORMS: Dict[str, str] = {
    "mpv": "Linux / macOS",
    "ffplay": "Linux / macOS / Windows",
    "mpg123": "Linux / macOS",
    "sim": t('全平台'),
}

#: 各内核**支持哪些系统**（``sys.platform`` 的值）—— 参与实际筛选（P3-28）。
#:
#: :data:`BACKEND_PLATFORMS` 只是给用户看的**说明**；这张表才是**筛选依据**。
#: 改前自动探测只看「本机找不找得到可执行文件」，于是在 Windows 上装了 mpv
#: 就会被选中 —— 而 mpv 在 Windows 上的 IPC 控制不是本程序适配过的路径。
#:
#: ``"*"`` 表示任何系统都行（模拟内核）。
#: ``cygwin`` / ``msys``（Git Bash / MSYS2）算在 ffplay 的支持范围内 ——
#: 那里的 ffplay 确实能用。
BACKEND_OS_SUPPORT: Dict[str, Tuple[str, ...]] = {
    "mpv": ("linux", "darwin"),
    "ffplay": ("linux", "darwin", "win32", "cygwin", "msys"),
    "mpg123": ("linux", "darwin"),
    "sim": ("*",),
}


def backend_platforms(name: str) -> str:
    """某个内核适配的平台说明（按内核名或别名查）。

    这是**静态**提示：只说明该内核在哪些平台上可用，
    不检测当前机器是什么系统，也不做任何可用性判断。
    ``auto`` 与未知名字返回空串（没有可提示的内容）。
    """
    key = str(name or "").strip().lower()
    if not key or key == "auto":
        return ""
    for cls in BACKEND_CLASSES:
        aliases = tuple(getattr(cls, "aliases", ()) or ())
        if key == cls.name or key in aliases:
            return BACKEND_PLATFORMS.get(cls.name, "")
    return ""


def backend_os_supported(name: str, platform: Optional[str] = None) -> bool:
    """某个内核在当前系统上**能不能用**（P3-28）。

    与 :func:`backend_platforms` 的区别：那个只回答「它适配哪些平台」（给人看），
    这个才真正参与**筛选** —— Windows 上 mpv / mpg123 会被排除在自动探测之外。

    ``platform`` 可注入（测试用），默认 ``sys.platform``。
    认不出来内核名时**放行**（返回 True）：宁可多试一次，也别把
    第三方 / 未来的内核莫名其妙挡掉。
    """
    key = str(name or "").strip().lower()
    if not key or key == "auto":
        return True
    for cls in BACKEND_CLASSES:
        aliases = tuple(getattr(cls, "aliases", ()) or ())
        if key == cls.name or key in aliases:
            supported = BACKEND_OS_SUPPORT.get(cls.name, ("*",))
            if "*" in supported:
                return True
            plat = sys.platform if platform is None else str(platform)
            return plat in supported
    return True


def available_backends(platform: Optional[str] = None) -> List[Any]:
    """本机找得到可执行文件、**且当前系统支持**的内核（按回退顺序）。"""
    return [cls for cls in BACKEND_CLASSES
            if backend_os_supported(cls.name, platform) and cls.available()]


def backend_names() -> List[str]:
    """命令行里可用的内核名（含别名）。"""
    names = ["auto"]
    for cls in BACKEND_CLASSES:
        names.append(cls.name)
        names.extend(cls.aliases)
    return names


def detect_backend(preference: str = "auto",
                   platform: Optional[str] = None) -> Tuple[Optional[Any], str]:
    """挑选后端类，返回 ``(内核类, 原因)``。

    ``preference`` 为 ``auto`` 时按 :data:`FALLBACK_PATH` 的顺序逐个探测，
    第一个能真正出声的内核胜出；显式指定但本机没有对应可执行程序时
    返回 ``(None, 原因)`` —— 由调用方决定是报错还是退回自动探测。

    **只考虑当前系统支持的内核**（P3-28）：Windows 上 mpv / mpg123 不会入选，
    显式指定它们时原因会直接说「不支持当前系统」。

    ``platform`` 可注入（测试用），默认 ``sys.platform``。
    """
    pref = str(preference or "auto").strip().lower()
    pool = available_backends(platform)
    if pref and pref != "auto":
        for cls in pool:
            if pref == cls.name or pref in cls.aliases:
                return cls, ""
        # 显式指定的内核在当前系统上**根本不支持** → 把真话说出来（P3-28），
        # 而不是含糊地报「未找到可执行文件」（装了也不给用才是真相）。
        if not backend_os_supported(pref, platform):
            note = backend_platforms(pref) or "?"
            return None, t('{name} 不支持当前系统（仅支持 {platform}）',
                           name=pref, platform=note)
        return None, t('未找到 {name} 可执行程序', name=pref)
    for cls in pool:
        if cls.name == "sim":
            continue
        ok, reason = cls.probe()
        if ok:
            return cls, reason
    return SimBackend, ""


def select_backend(preference: str = "auto",
                   platform: Optional[str] = None) -> Optional[Any]:
    """按偏好与可用性挑选后端类（只要类，不要原因）。"""
    return detect_backend(preference, platform)[0]
