#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

from ..client import ApiError
from ..i18n import list_sep, t
from .registry import SONG_KINDS

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application
    from ..models import Playlist, Song

def out_width(app: Application) -> int:
    return int(getattr(app, "output_width", 100) or 100)


def reject_extra_args(app: Application, args: Sequence[str],
                      usage: str = "") -> bool:
    """不接受参数的命令被带了参数时给出提示。返回是否应当继续执行。"""
    if not args:
        return True
    app.error(t('这条命令不接受参数（收到：{_____join_args_}）', _____join_args_=' '.join(args)))
    if usage:
        app.println(t('    用法：') + usage, "gray")
    return False


def reject_unknown_value(app: Application, token: str,
                         allowed: Sequence[str], what: str = t('取值')) -> bool:
    """子命令取值不在允许列表里时报错。返回是否应当继续执行。"""
    if str(token) in allowed:
        return True
    app.error(t('未知{what}：{token}', what=what, token=token))
    app.println(t('    可选：') + list_sep().join(allowed), "gray")
    return False


def song_context(app: Application) -> Tuple[List[Song], bool]:
    """可播放上下文：优先搜索/歌单结果，其次播放队列。"""
    res = app.results
    if res is not None and res.kind in SONG_KINDS and res.items:
        return list(res.items), True
    return list(app.engine.queue), False


def print_songs(app: Application, songs: List[Song], start_index: int = 1,
                header: str = "", footer: str = "", limit: int = 0) -> None:
    """列出歌曲（默认全部；超出窗口时界面会自动切入全屏浏览）。"""
    width = out_width(app)
    if header:
        app.heading(header)
    shown = songs if limit <= 0 else songs[:limit]
    rows = [s.row(i + start_index, width) for i, s in enumerate(shown)]
    app.table(rows, footer=footer)


def print_playlists(app: Application, items: List[Playlist], header: str = "",
                    footer: str = "") -> None:
    """列出歌单（默认全部；超出窗口时界面会自动切入全屏浏览）。"""
    width = out_width(app)
    if header:
        app.heading(header)
    rows = [p.row(i + 1, width) for i, p in enumerate(items)]
    app.table(rows, footer=footer)


def _parse_pos(token: str) -> Optional[int]:
    token = token.strip().rstrip(".")
    if token.isdigit():
        return int(token)
    return None


def _big_id(token: str) -> bool:
    return token.isdigit() and int(token) > 100000


def resolve_playlist_id(app: Application, token: str) -> int:
    """把“结果序号 / 歌单 ID”解析成歌单 id。"""
    if _big_id(token):
        return int(token)
    idx = _parse_pos(token)
    res = app.results
    if idx is not None and res is not None and res.kind == "playlist" \
            and 1 <= idx <= len(res.items):
        return int(res.items[idx - 1].id)
    if idx is not None and not _big_id(token) and len(token) >= 5:
        return int(token)
    raise ApiError(t('无法识别歌单：{token}（可用 pl <序号> 或 pl <歌单ID>）', token=token))


def resolve_artist_id(app: Application, token: str) -> int:
    if _big_id(token):
        return int(token)
    idx = _parse_pos(token)
    res = app.results
    if idx is not None and res is not None and res.kind == "artist" \
            and 1 <= idx <= len(res.items):
        return int(res.items[idx - 1].id)
    if idx is not None and len(token) >= 4:
        return int(token)
    raise ApiError(t('无法识别歌手：{token}', token=token))


def resolve_album_id(app: Application, token: str) -> int:
    if _big_id(token):
        return int(token)
    idx = _parse_pos(token)
    res = app.results
    if idx is not None and res is not None and res.kind == "album" \
            and 1 <= idx <= len(res.items):
        return int(res.items[idx - 1].id)
    if idx is not None and len(token) >= 4:
        return int(token)
    raise ApiError(t('无法识别专辑：{token}', token=token))
