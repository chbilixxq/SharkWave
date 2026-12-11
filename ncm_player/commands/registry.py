#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Callable, Dict, Sequence, Tuple

from ..i18n import t

# --------------------------------------------------------------------------
# 命令系统
# --------------------------------------------------------------------------

COMMANDS: Dict[str, Callable[..., None]] = {}
ALIASES: Dict[str, str] = {}


def command(name: str, desc: str, usage: str = "", aliases: Sequence[str] = (),
            subcmds: Sequence[str] = (),
            params: Sequence[Tuple[str, str]] = (),
            detail: Sequence[str] = (),
            examples: Sequence[str] = (),
            notes: Sequence[str] = (),
            see_also: Sequence[str] = ()):
    """注册一条交互命令。

    detail / params / examples / notes / see_also 只影响 `help <命令>`，
    不影响裸 `help` 的命令一览。
    """
    def deco(fn: Callable[..., None]) -> Callable[..., None]:
        fn.desc = desc            # type: ignore[attr-defined]
        fn.usage = usage          # type: ignore[attr-defined]
        fn.subcmds = list(subcmds)  # type: ignore[attr-defined]
        fn.params = list(params)    # type: ignore[attr-defined]
        fn.detail = list(detail)    # type: ignore[attr-defined]
        fn.examples = list(examples)  # type: ignore[attr-defined]
        fn.notes = list(notes)      # type: ignore[attr-defined]
        fn.see_also = list(see_also)  # type: ignore[attr-defined]
        COMMANDS[name] = fn
        for a in aliases:
            # 别名是「给机器看的」标识：统一小写注册，用户输入时也按小写查。
            # 别名本身必须用字面量（不要过 t()），否则英文界面下会变成大写
            # 开头的译文而查不到。
            key = str(a).strip().lower()
            if key:
                ALIASES[key] = name
        return fn
    return deco


SONG_KINDS = {"song", "tracks", "lyric"}
_KIND_CN = {"song": t('单曲'), "tracks": t('曲目'), "artist": t('歌手'),
            "album": t('专辑'), "playlist": t('歌单')}
_KIND_ALIAS = {
    "song": "song", "单曲": "song", "s": "song",
    "artist": "artist", "歌手": "artist", "艺人": "artist",
    "album": "album", "专辑": "album",
    "playlist": "playlist", "歌单": "playlist",
    "lyric": "lyric", "歌词": "lyric",
}
