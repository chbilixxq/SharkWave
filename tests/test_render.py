#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实况面板（正在播放 / 歌词）排版与列表行对齐的回归测试。

背景（见 CHANGELOG「修复」一节）：

* 盒绘字符（``│─╭╮╰╯``）在 CJK Windows 控制台里占 **2 列**，其它终端占 1 列。
  此前面板内容按「整个面板宽度」排版，而盒子里的内容宽度其实要减去边框，
  于是进度条右侧的百分比、队列里的时长都被截成省略号，盒子的上下边框
  又比内容行少一列 —— 右边框参差不齐，看起来就是「列表栏 / 歌词栏排版错乱」。
* 歌词当前行的标记 ``›`` 也是歧义宽度字符：当前行与普通行的前缀列数
  不一样时，歌词文字会一行深一行浅。
* 列表行（搜索结果）在歌名过长、歌手被截断时，整行会少一列，
  时长列跟着上下错开。
"""
from __future__ import annotations

import re

import pytest

from ncm_player.models import LyricSheet, Song
from ncm_player.render import (
    adaptive_layout,
    build_box,
    progress_bar,
    render_lyric_panel,
    render_player_panel,
)
from ncm_player.textwidth import char_width, disp_width, fmt_time, set_ambiguous_width
from ncm_player.theme import Theme

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def plain(line: str) -> str:
    """去掉 ANSI 转义后的可见文本。"""
    return ANSI_RE.sub("", line)


class FakeEngine:
    """够用的假播放引擎。"""

    def __init__(self) -> None:
        self.current = Song(id=1, name="测试歌曲名称很长很长很长",
                            artists=["测试歌手"], artist_ids=[1],
                            album="测试专辑", album_id=2, cover="",
                            duration=245_000, fee=8, mv_id=0, alias="",
                            privilege={}, no=0, reason="")
        self.state = "playing"
        self.mode = "list"
        self.volume = 80
        self.backend_name = "mpv"
        self.duration = 245.0
        self._pos = 61.0
        self.lyric_loading = False
        self.lyric = LyricSheet.build(
            "[00:00.00]第一句歌词\n"
            "[00:30.00]第二句歌词稍微长一点点点点点点点\n"
            "[01:00.00]当前正在唱的第三句\n"
            "[01:30.00]第四句\n",
            "[00:00.00]first line\n[01:00.00]third line\n")

    def status_icon(self) -> str:
        return "▶"

    def position(self) -> float:
        return self._pos

    def progress(self) -> float:
        return self._pos / self.duration

    def upcoming(self, count: int = 5):
        out = []
        for i in range(count):
            out.append((i, Song(id=10 + i, name=f"接下来第{i + 1}首歌曲名称",
                                artists=["某歌手"], artist_ids=[1], album="",
                                album_id=0, cover="", duration=180_000,
                                fee=0, mv_id=0, alias="", privilege={},
                                no=0, reason="")))
        return out


class FakeCfg:
    def get(self, key, default=None):
        return {"translation": True, "roman": False}.get(key, default)


@pytest.fixture(params=[1, 2])
def ambiguous(request):
    """分别按「歧义宽度 = 1 列」与「= 2 列」跑一遍。"""
    old = None
    try:
        from ncm_player import textwidth

        old = textwidth.ambiguous_width()
    except Exception:
        pass
    set_ambiguous_width(request.param)
    try:
        yield request.param
    finally:
        set_ambiguous_width(old)


def widths(lines):
    return [disp_width(plain(ln)) for ln in lines]


# -- 盒子本身 -------------------------------------------------------------

def test_box_lines_have_identical_width(ambiguous):
    """盒子里每一行的列数必须完全一样，右边框才不会参差。"""
    theme = Theme(enabled=False)
    for width in (40, 55, 56, 66, 67, 80, 120):
        lines = build_box("标题", ["内容", "第二行"], width, theme)
        assert len(set(widths(lines))) == 1, (width, widths(lines))


def test_box_never_exceeds_the_given_width(ambiguous):
    theme = Theme(enabled=False)
    for width in (40, 55, 56, 66, 67, 80, 120):
        lines = build_box("标题", ["内容"], width, theme)
        assert max(widths(lines)) <= width, (width, widths(lines))


def test_box_content_is_not_truncated(ambiguous):
    """内容比盒子窄时不该被截成省略号。"""
    theme = Theme(enabled=False)
    lines = build_box("标题", ["0123456789"], 60, theme)
    assert "0123456789" in plain(lines[1])


# -- 实况面板 -------------------------------------------------------------

def test_player_panel_lines_have_identical_width(ambiguous):
    theme = Theme(enabled=True)
    engine = FakeEngine()
    for width in (40, 55, 56, 66, 67, 80, 120):
        lines = render_player_panel(engine, width, 14, theme, FakeCfg())
        assert len(set(widths(lines))) == 1, (width, widths(lines))


def test_lyric_panel_lines_have_identical_width(ambiguous):
    theme = Theme(enabled=True)
    engine = FakeEngine()
    for width in (40, 55, 56, 66, 67, 80, 120):
        lines = render_lyric_panel(engine, width, 14, theme, FakeCfg())
        assert len(set(widths(lines))) == 1, (width, widths(lines))


def test_player_panel_keeps_percentage_and_durations(ambiguous):
    """进度百分比与队列时长不能被挤掉（此前会被截成省略号）。"""
    theme = Theme(enabled=True)
    engine = FakeEngine()
    lines = render_player_panel(engine, 56, 14, theme, FakeCfg())
    text = "\n".join(plain(ln) for ln in lines)
    assert "%" in text, text
    assert "03:00" in text, text


def _text_start_col(text: str):
    """一行里第一个非空白字符所在的显示列。"""
    w = 0
    for ch in text:
        if ch != " ":
            return w
        w += char_width(ch)
    return None


def test_lyric_lines_share_the_same_text_column(ambiguous):
    """当前行与普通行的歌词文字必须左对齐在同一列。"""
    theme = Theme(enabled=True)
    engine = FakeEngine()
    lines = render_lyric_panel(engine, 60, 14, theme, FakeCfg())
    starts = set()
    for line in lines:
        text = plain(line)
        if text.startswith("╭") or text.startswith("╰"):
            continue
        body = text[2:] if text.startswith("│ ") else text
        if body.endswith("│"):
            body = body[:-1]          # 去掉右边框
        offset = 0
        if body.startswith("›"):
            offset = char_width("›")
            body = body[1:]
        col = _text_start_col(body)
        if col is None:
            continue
        starts.add(col + offset)
    assert len(starts) == 1, starts


def test_wide_layout_two_columns_fit_the_screen(ambiguous):
    """双栏布局：两个面板拼起来不能超过终端宽度。"""
    theme = Theme(enabled=True)
    engine = FakeEngine()
    for cols in (96, 100, 120, 140):
        layout = adaptive_layout(cols, 40)
        if layout["mode"] != "wide":
            continue
        left = render_player_panel(engine, layout["left_w"], layout["live_h"],
                                   theme, FakeCfg())
        right = render_lyric_panel(engine, layout["right_w"], layout["live_h"],
                                   theme, FakeCfg())
        for i in range(layout["live_h"]):
            ltxt = plain(left[i] if i < len(left) else "")
            rtxt = plain(right[i] if i < len(right) else "")
            assert disp_width(ltxt) + disp_width(rtxt) <= cols, (cols, i)


def test_progress_bar_width_is_stable(ambiguous):
    """进度条不能随比例变化而抖动，也不能超出预算宽度。"""
    theme = Theme(enabled=True)
    for width in (10, 21, 40):
        sizes = {disp_width(plain(progress_bar(r, width, theme)))
                 for r in (0.0, 0.25, 0.5, 1.0)}
        assert len(sizes) == 1, (width, sizes)
        assert sizes.pop() <= width


# -- 列表行 ---------------------------------------------------------------

def test_song_rows_have_identical_width(ambiguous):
    """搜索结果每一行的列数必须一致，时长列才对得齐。"""
    songs = [
        Song(id=1, name="海阔天空", artists=["Beyond"], artist_ids=[1],
             album="乐与怒", album_id=2, cover="", duration=326_000, fee=8,
             mv_id=0, alias="", privilege={}, no=0, reason=""),
        Song(id=2, name="一个非常非常长的歌曲名字用来测试列对齐是否正确",
             artists=["一个名字很长的歌手"], artist_ids=[1], album="",
             album_id=0, cover="", duration=180_000, fee=0, mv_id=0, alias="",
             privilege={}, no=0, reason=""),
        Song(id=3, name="中文", artists=["歌手"], artist_ids=[1], album="",
             album_id=0, cover="", duration=200_000, fee=0, mv_id=0, alias="",
             privilege={}, no=0, reason=""),
    ]
    for width in (40, 60, 80, 100):
        rows = [s.row(i + 1, width) for i, s in enumerate(songs)]
        assert len(set(widths(rows))) == 1, (width, widths(rows))
        assert max(widths(rows)) <= width


def test_song_rows_duration_column_is_aligned(ambiguous):
    """时长列的起始位置在每一行都相同。"""
    songs = [
        Song(id=1, name="短", artists=["A"], artist_ids=[1], album="",
             album_id=0, cover="", duration=61_000, fee=0, mv_id=0, alias="",
             privilege={}, no=0, reason=""),
        Song(id=2, name="名字很长很长很长很长很长很长很长很长", artists=["B"],
             artist_ids=[1], album="", album_id=0, cover="", duration=62_000,
             fee=0, mv_id=0, alias="", privilege={}, no=0, reason=""),
    ]
    for width in (40, 60, 100):
        cols = set()
        for i, s in enumerate(songs):
            row = plain(s.row(i + 1, width))
            dur = fmt_time(s.duration_s)
            idx = row.rfind(dur)
            assert idx > 0, row
            cols.add(disp_width(row[:idx]))
        assert len(cols) == 1, (width, cols)
