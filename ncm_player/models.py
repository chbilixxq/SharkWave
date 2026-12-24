#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .i18n import t
from .textwidth import clean_text, disp_width, fmt_time, slice_disp

# --------------------------------------------------------------------------
# 数据模型
# --------------------------------------------------------------------------

#: 网易云的 ``publishTime`` 是**北京时间零点**对应的时间戳，
#: 这里固定按 UTC+8 换算 —— 用户机器在哪个时区，显示出来的日期都一样。
PUBLISH_TZ_OFFSET = 8 * 3600


def format_publish_date(publish_ms: int) -> str:
    """把接口返回的发布时间戳（毫秒）格式化成 ``YYYY-MM-DD``。

    拿不到 / 不合法时返回空串（由调用方决定显示成什么）。
    """
    try:
        ms = int(publish_ms or 0)
    except (TypeError, ValueError):
        return ""
    if ms <= 0:
        return ""
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000 + PUBLISH_TZ_OFFSET))
    except (OverflowError, OSError, ValueError):
        return ""


#: 这些 kind 的结果条目是**歌曲**（可以 ``play <序号>`` 直接播放）。
#:
#: 定义放在模型层而不是命令层：界面层（``ui/terminal.py``）也要用，
#: 而界面层不许 import 命令层（依赖单向，见 AGENTS.md §5）。
SONG_KINDS = {"song", "tracks", "lyric"}


@dataclass
class Song:
    """一首歌的统一表示（兼容新旧两套字段命名）。"""
    id: int
    name: str
    artists: List[str] = field(default_factory=list)
    artist_ids: List[int] = field(default_factory=list)
    album: str = ""
    album_id: int = 0
    cover: str = ""               # 专辑封面图片地址（可能为空）
    duration: int = 0            # 毫秒
    fee: int = 0                 # 0 免费 1 VIP 4 专辑 8 低品免费 付费
    mv_id: int = 0
    alias: List[str] = field(default_factory=list)
    privilege: Optional[int] = None   # 0=可播放
    no: int = 0
    reason: str = ""             # 不可播放原因

    @classmethod
    def from_api(cls, raw: Dict[str, Any]) -> "Song":
        artists_raw = raw.get("artists") or raw.get("ar") or []
        album_raw = raw.get("album") or raw.get("al") or {}
        privilege = raw.get("privilege") or {}
        return cls(
            id=int(raw.get("id") or 0),
            name=clean_text(raw.get("name")),
            artists=[clean_text(a.get("name")) for a in artists_raw],
            artist_ids=[int(a.get("id") or 0) for a in artists_raw],
            album=clean_text(album_raw.get("name")),
            album_id=int(album_raw.get("id") or 0),
            cover=str(album_raw.get("picUrl") or raw.get("picUrl") or "").strip(),
            duration=int(raw.get("duration") or raw.get("dt") or 0),
            fee=int(raw.get("fee") or 0),
            mv_id=int(raw.get("mvid") or raw.get("mv") or 0),
            alias=[clean_text(a) for a in (raw.get("alias") or raw.get("alia") or [])],
            privilege=privilege.get("code") if privilege else None,
            no=int(raw.get("no") or 0),
            reason=str(raw.get("reason") or ""),
        )

    @property
    def artist(self) -> str:
        return " / ".join(a for a in self.artists if a) or t('未知歌手')

    @property
    def album_name(self) -> str:
        return self.album or t('未知专辑')

    @property
    def duration_s(self) -> float:
        return self.duration / 1000.0

    @property
    def playable_flag(self) -> str:
        if self.privilege is not None and self.privilege != 0:
            return "×"
        if self.fee == 1:
            return "VIP"
        if self.fee == 4:
            return "EP"
        if self.fee == 8:
            return t('低品')
        return ""

    def display(self) -> str:
        base = f"{self.name} - {self.artist}"
        flag = self.playable_flag
        if flag:
            base += f" [{flag}]"
        return base

    def row(self, index: int, width: int) -> str:
        """列表中的一行：序号 / 歌名 / 歌手 / 时长。

        列宽全部按**显示列数**算（全角字符占 2 列），并且每一行的总列数
        完全一样 —— 否则歌名一长，歌手列和时长列就会整体错开一格。
        """
        num = f"{index:>3}."
        dur = fmt_time(self.duration_s)
        # 歌手列右对齐在时长前面：先截断歌手，再按实际列数给歌名留位置
        artist_max = max(0, min(width - 18, width // 3))
        right = slice_disp(self.artist, artist_max) if self.artist else ""
        right_w = disp_width(right)
        name_max = max(4, width - 14 - right_w)
        left = slice_disp(self.name, name_max)
        line = f"{num} {left}"
        if right:
            gap = max(1, (width - 8) - disp_width(line) - right_w)
            line += " " * gap + right
        line += " " + dur
        return line


@dataclass
class SongMeta:
    """歌曲的**附加信息**（发布日期 / bpm / 曲风 / 播放次数等）。

    这些字段**不在搜索结果里**，得另外调接口取；
    哪一项取不到就留空 —— 界面上显示 ``--``，不报错、不转圈。

    播放次数来自网易云的「回忆坐标」，是**当前账号自己**的累计播放次数，
    不是全站播放量（网易云没有对外公开全站播放量这个数）。
    """
    publish_time: int = 0          # 歌曲首发时间（毫秒）
    album_publish_time: int = 0    # 所属专辑的发行时间（毫秒）
    publish_from_album: bool = False   # 首发时间缺失、日期取自专辑
    bpm: int = 0
    genres: List[str] = field(default_factory=list)
    language: str = ""
    tags: List[str] = field(default_factory=list)
    play_count: int = 0            # 当前账号自己的累计播放次数
    first_listen: str = ""         # 第一次收听时间（回忆坐标）

    @property
    def publish_date(self) -> str:
        """发布日期（``YYYY-MM-DD``）；两处都取不到时返回空串。"""
        if self.publish_time:
            return format_publish_date(self.publish_time)
        if self.album_publish_time:
            return format_publish_date(self.album_publish_time)
        return ""

    @property
    def genre_text(self) -> str:
        """曲风（多个用「、」连接）；没有时返回空串。"""
        return "、".join(g for g in self.genres if g)

    @property
    def tag_text(self) -> str:
        """推荐标签（多个用「、」连接）；没有时返回空串。"""
        return "、".join(x for x in self.tags if x)


@dataclass
class Playlist:
    id: int
    name: str
    creator: str = ""
    track_count: int = 0
    play_count: int = 0
    update_frequency: str = ""
    description: str = ""
    tags: List[str] = field(default_factory=list)
    kind: str = "playlist"

    @classmethod
    def from_api(cls, raw: Dict[str, Any]) -> "Playlist":
        creator = raw.get("creator") or {}
        return cls(
            id=int(raw.get("id") or 0),
            name=clean_text(raw.get("name")),
            creator=clean_text(creator.get("nickname")),
            track_count=int(raw.get("trackCount") or raw.get("trackNumberUpdateTime") and 0 or 0)
            or int(raw.get("trackCount") or 0),
            play_count=int(raw.get("playCount") or 0),
            update_frequency=str(raw.get("updateFrequency") or ""),
            description=str(raw.get("description") or ""),
            tags=[str(t) for t in (raw.get("tags") or [])],
        )

    def row(self, index: int, width: int) -> str:
        num = f"{index:>3}."
        meta = self.update_frequency or (
            t('{_self_track_count} 首', _self_track_count=self.track_count) if self.track_count else ""
        )
        right = meta
        left_max = width - disp_width(num) - disp_width(right) - 3
        left = slice_disp(self.name, max(4, left_max))
        line = f"{num} {left}"
        pad = width - disp_width(line) - disp_width(right)
        if pad > 0:
            line += " " * pad + right
        else:
            line = slice_disp(line + " " + right, width)
        return line


@dataclass
class Artist:
    id: int
    name: str
    music_size: int = 0
    album_size: int = 0
    brief: str = ""
    fans_count: int = 0
    kind: str = "artist"

    @classmethod
    def from_api(cls, raw: Dict[str, Any]) -> "Artist":
        return cls(
            id=int(raw.get("id") or 0),
            name=clean_text(raw.get("name")),
            music_size=int(raw.get("musicSize") or 0),
            album_size=int(raw.get("albumSize") or 0),
            brief=str(raw.get("briefDesc") or raw.get("briefDesc") or ""),
            fans_count=int(raw.get("fansCount") or 0),
        )

    def row(self, index: int, width: int) -> str:
        num = f"{index:>3}."
        right = t('{_self_music_size} 首 · {_self_album_size} 专', _self_music_size=self.music_size, _self_album_size=self.album_size)
        left = slice_disp(self.name, max(4, width - disp_width(num) - disp_width(right) - 3))
        line = f"{num} {left}"
        pad = width - disp_width(line) - disp_width(right)
        if pad > 0:
            line += " " * pad + right
        else:
            line = slice_disp(line + " " + right, width)
        return line


@dataclass
class Album:
    id: int
    name: str
    artist: str = ""
    artist_id: int = 0
    size: int = 0
    publish: str = ""
    kind: str = "album"

    @classmethod
    def from_api(cls, raw: Dict[str, Any]) -> "Album":
        artist = raw.get("artist") or {}
        if isinstance(raw.get("artists"), list) and raw["artists"]:
            artist = raw["artists"][0]
        publish = raw.get("publishTime") or 0
        publish_s = format_publish_date(publish)
        return cls(
            id=int(raw.get("id") or 0),
            name=clean_text(raw.get("name")),
            artist=clean_text(artist.get("name")),
            artist_id=int(artist.get("id") or 0),
            size=int(raw.get("size") or raw.get("albumSize") or 0),
            publish=publish_s,
        )

    def row(self, index: int, width: int) -> str:
        num = f"{index:>3}."
        right = t('{_self_publish_or___} {_self_size} 首', _self_publish_or___=self.publish or '', _self_size=self.size).strip()
        left = slice_disp(self.name, max(4, width - disp_width(num) - disp_width(right) - 3))
        line = f"{num} {left}"
        pad = width - disp_width(line) - disp_width(right)
        if pad > 0:
            line += " " * pad + right
        else:
            line = slice_disp(line + " " + right, width)
        return line


@dataclass
class ResultSet:
    """一次查询的结果（支持翻页）。"""
    kind: str                      # song / artist / album / playlist / lyric / tracks
    items: List[Any]
    total: int = 0
    page: int = 1
    page_size: int = 30
    query: str = ""
    offset: int = 0

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total

    @property
    def is_song_kind(self) -> bool:
        """结果条目是不是歌曲（song / tracks / lyric）。"""
        return self.kind in SONG_KINDS

    @property
    def search_kind(self) -> str:
        """用 search 接口翻页时该传的类型。

        ``tracks``（歌单曲目）没有对应的搜索类型，翻页时按单曲搜。
        """
        return "song" if self.kind in SONG_KINDS else self.kind

    def kind_cn(self) -> str:
        return {
            "song": t('单曲'), "artist": t('歌手'), "album": t('专辑'),
            "playlist": t('歌单'), "lyric": t('歌词'), "tracks": t('歌单曲目'),
        }.get(self.kind, self.kind)


@dataclass
class LyricLine:
    time: float                    # 秒
    main: str = ""
    trans: str = ""
    rom: str = ""


class LyricSheet:
    """LRC 歌词表（含翻译与罗马音合并）。"""

    def __init__(self) -> None:
        self.lines: List[LyricLine] = []
        self.offset: float = 0.0     # 秒
        self.meta: Dict[str, str] = {}
        self.has_translation = False
        self.has_roman = False

    # -- 解析 ----------------------------------------------------------
    _TAG_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
    _TAG_META = re.compile(r"\[([a-zA-Z#]+):([^\]]*)\]")

    @classmethod
    def parse_lrc(cls, text: str) -> Tuple[List[LyricLine], Dict[str, str], float]:
        lines: List[LyricLine] = []
        meta: Dict[str, str] = {}
        offset = 0.0
        if not text:
            return lines, meta, offset
        for raw in text.splitlines():
            raw = raw.strip()
            if not raw:
                continue
            m_meta = cls._TAG_META.match(raw)
            times = cls._TAG_TIME.findall(raw)
            if not times:
                if m_meta:
                    key = m_meta.group(1).lower()
                    meta[key] = m_meta.group(2).strip()
                    if key == "offset":
                        try:
                            offset = float(meta[key]) / 1000.0
                        except ValueError:
                            pass
                continue
            content = cls._TAG_TIME.sub("", raw).strip()
            for mm, ss, frac in times:
                secs: float = int(mm) * 60 + int(ss)
                if frac:
                    secs += float("0." + frac)
                lines.append(LyricLine(time=secs, main=content))
        lines.sort(key=lambda ln: ln.time)
        return lines, meta, offset

    @classmethod
    def build(cls, lrc: str = "", tlyrc: str = "", romalrc: str = "") -> "LyricSheet":
        sheet = cls()
        main, meta, offset = cls.parse_lrc(lrc)
        sheet.lines = main
        sheet.meta = meta
        sheet.offset = offset
        if tlyrc:
            trans, _, _ = cls.parse_lrc(tlyrc)
            index = {round(ln.time, 2): ln for ln in main}
            for ln in trans:
                target = index.get(round(ln.time, 2))
                if target is not None and ln.main:
                    target.trans = ln.main
                    sheet.has_translation = True
            if not sheet.has_translation and trans:
                # 时间戳不完全一致时退化为按顺序对齐
                for i, ln in enumerate(trans[:len(main)]):
                    if ln.main and not main[i].trans:
                        main[i].trans = ln.main
                        sheet.has_translation = True
        if romalrc:
            roms, _, _ = cls.parse_lrc(romalrc)
            index = {round(ln.time, 2): ln for ln in main}
            for ln in roms:
                target = index.get(round(ln.time, 2))
                if target is not None and ln.main:
                    target.rom = ln.main
                    sheet.has_roman = True
        return sheet

    # -- 查询 ----------------------------------------------------------
    def empty(self) -> bool:
        return not any(ln.main for ln in self.lines)

    def index_at(self, t: float) -> int:
        """当前时间所处的歌词行下标（-1 表示尚未开始）。"""
        pos = t + self.offset
        idx = -1
        for i, ln in enumerate(self.lines):
            if ln.time <= pos + 0.001:
                idx = i
            else:
                break
        return idx

    def text_at(self, t: float) -> str:
        idx = self.index_at(t)
        if idx < 0:
            return ""
        return self.lines[idx].main
