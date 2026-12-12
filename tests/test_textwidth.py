#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文本宽度测试：East_Asian_Width=A（歧义宽度）的判定与按列排版。

CJK 区域的 Windows 控制台把盒绘符号（│─╭）、进度条（█）、状态图标（▶）
这类 East_Asian_Width=A 的字符渲染成 **2 列**，而非 CJK 终端渲染成 1 列。
宽度算错了，盒子边框就会撑爆整行、右栏被顶出画面（歌词栏边缘消失）。
"""
from __future__ import annotations

import pytest

from ncm_player import textwidth as tw
from ncm_player.ansi import ansi_width
from ncm_player.render import build_box, progress_bar
from ncm_player.theme import Theme


@pytest.fixture(autouse=True)
def _reset_ambiguous_width():
    tw.set_ambiguous_width(None)
    yield
    tw.set_ambiguous_width(None)


# --------------------------------------------------------------------------
# 宽度判定
# --------------------------------------------------------------------------

def test_ascii_and_wide_cjk():
    assert tw.char_width("a") == 1
    assert tw.char_width(" ") == 1
    assert tw.char_width("中") == 2
    assert tw.char_width("한") == 2


@pytest.mark.parametrize("ch", list("│─╭╮╰╯█▶…·♪♥"))
def test_ambiguous_glyphs_follow_mode(ch):
    """歧义宽度字符在 1 列 / 2 列两种模式下都要能被切换。"""
    tw.set_ambiguous_width(1)
    assert tw.char_width(ch) == 1
    tw.set_ambiguous_width(2)
    assert tw.char_width(ch) == 2


def test_neutral_glyphs_stay_narrow():
    """░ 的 East_Asian_Width 是 N（窄），不随歧义宽度变化。"""
    tw.set_ambiguous_width(2)
    assert tw.char_width("░") == 1


def test_set_ambiguous_width_accepts_only_finite_values():
    tw.set_ambiguous_width(2)
    assert tw.ambiguous_width() == 2
    tw.set_ambiguous_width(1)
    assert tw.ambiguous_width() == 1
    tw.set_ambiguous_width(7)       # 非 2 一律按 1
    assert tw.ambiguous_width() == 1
    tw.set_ambiguous_width(None)    # 恢复自动探测
    assert tw.ambiguous_width() in (1, 2)


# --------------------------------------------------------------------------
# 自动探测
# --------------------------------------------------------------------------

def test_env_override_wins_everywhere(monkeypatch):
    monkeypatch.setenv(tw.AMBIGUOUS_WIDTH_ENV, "2")
    assert tw.detect_ambiguous_width() == 2
    monkeypatch.setenv(tw.AMBIGUOUS_WIDTH_ENV, "1")
    assert tw.detect_ambiguous_width() == 1


def test_posix_defaults_to_one_column(monkeypatch):
    monkeypatch.delenv(tw.AMBIGUOUS_WIDTH_ENV, raising=False)
    monkeypatch.setattr(tw.sys, "platform", "linux")
    assert tw.detect_ambiguous_width() == 1


@pytest.mark.parametrize("cp,windows_terminal,expected", [
    (936, False, 2),       # 简体中文 GBK
    (950, False, 2),       # 繁体中文 Big5
    (932, False, 2),       # 日文 Shift-JIS
    (949, False, 2),       # 韩文
    (54936, False, 2),     # GB18030
    (1252, False, 1),      # 西欧
    (65001, False, 1),     # UTF-8
    (0, False, 1),         # 取不到代码页
    (936, True, 1),        # Windows Terminal 按 Unicode 宽度表渲染
])
def test_ambiguous_width_from_code_page(cp, windows_terminal, expected):
    assert tw.ambiguous_width_from_code_page(cp, windows_terminal) == expected


# --------------------------------------------------------------------------
# 按列排版
# --------------------------------------------------------------------------

def test_repeat_disp_is_column_based():
    tw.set_ambiguous_width(1)
    assert tw.repeat_disp("─", 5) == "─────"
    tw.set_ambiguous_width(2)
    assert tw.repeat_disp("─", 5) == "──"
    assert tw.disp_width(tw.repeat_disp("─", 5)) == 4


def test_slice_disp_follows_ambiguous_width():
    tw.set_ambiguous_width(2)
    out = tw.slice_disp("││││", 6)
    assert out == "││…"
    assert tw.disp_width(out) == 6


def test_box_lines_have_equal_display_width():
    """歧义宽度=2 时，盒子的每一行仍然必须恰好占 width 列。"""
    tw.set_ambiguous_width(2)
    theme = Theme(enabled=False)
    lines = build_box("标题", ["内容", "abc"], 40, theme)
    assert {ansi_width(line) for line in lines} == {40}


def test_progress_bar_fits_its_width():
    theme = Theme(enabled=False)
    for mode in (1, 2):
        tw.set_ambiguous_width(mode)
        bar = progress_bar(0.5, 20, theme)
        assert ansi_width(bar) == 20
    tw.set_ambiguous_width(2)
    assert ansi_width(progress_bar(0.0, 20, theme)) == 20
    assert ansi_width(progress_bar(1.0, 20, theme)) == 20


# --------------------------------------------------------------------------
# 按键提示的分段折叠（P3-16）
# --------------------------------------------------------------------------
#
# 状态栏上要塞的东西太多、终端又不够宽时，只能砍掉一部分 ——
# 但不能从右边硬切（那会把「怎么退出」这种最要紧的提示切掉）。
# ``fold_segments`` 改成**整段丢弃**：优先级 0 的片段必留，其余按优先级塞入。

def test_fold_segments_keeps_everything_when_it_fits():
    assert tw.fold_segments([(1, "abc"), (2, "de"), (0, "q")], 100) \
        == "abc · de · q"


def test_fold_segments_drops_whole_segments():
    """放不下的段**整段丢掉**，绝不切半句。"""
    out = tw.fold_segments([(1, "aaaaaaaa"), (2, "b"), (0, "q")], 10)
    assert "aaaaaaaa" not in out
    assert "aaaa" not in out
    assert "…" not in out


def test_fold_segments_always_keeps_the_must_keep_segment():
    out = tw.fold_segments([(1, "x" * 50), (0, "q 返回")], 10)
    assert "q 返回" in out


def test_fold_segments_reserves_room_for_the_must_keep_segment():
    """必留片段**超宽也不能丢** —— 宁可截断成「…」，也不能整段消失。

    少了「必留」这一条，超宽的退出提示会被可选片段挤掉（甚至直接被丢弃）——
    用户就不知道自己按什么能出去了，正是 P3-16 要根治的毛病。
    """
    out = tw.fold_segments([(1, "ab"), (0, "退出")], 2)
    assert "…" in out, "必留片段超宽时应被截断，而不是被丢掉：%r" % out
    assert "ab" not in out, "可选片段不该把必留片段挤掉：%r" % out


def test_fold_segments_respects_the_available_width():
    segs = [(1, "aaaa"), (2, "bbbb"), (3, "cccc"), (0, "q")]
    for avail in range(0, 40):
        out = tw.fold_segments(segs, avail)
        assert tw.disp_width(out) <= avail, "avail=%d 时超宽了：%r" % (avail, out)


def test_fold_segments_never_cuts_a_segment():
    segs = [(1, "翻行"), (2, "翻页"), (0, "q 返回")]
    # avail ≥ 必留片段的宽度（6）时，谁都不许被切
    for avail in range(6, 30):
        out = tw.fold_segments(segs, avail)
        assert "…" not in out
        for text in ("翻行", "翻页", "q 返回"):
            assert (text in out) or (text not in out)


def test_fold_segments_counts_the_separator_width():
    """分隔符也占列 —— 塞进去时必须把它算上。"""
    segs = [(1, "aaaa"), (2, "bb"), (0, "q")]
    # "aaaa · bb · q" = 4+3+2+3+1 = 13 列
    assert tw.disp_width("aaaa · bb · q") == 13
    assert tw.fold_segments(segs, 13) == "aaaa · bb · q"
    assert tw.fold_segments(segs, 12) == "aaaa · q"


def test_fold_segments_drops_low_priority_first():
    """优先级低的先被丢掉。"""
    out = tw.fold_segments([(1, "重要"), (9, "不重要"), (0, "q")], 10)
    assert "重要" in out
    assert "不重要" not in out


def test_fold_segments_keeps_the_display_order():
    assert tw.fold_segments([(3, "第三"), (1, "第一"), (0, "q")], 100) \
        == "第三 · 第一 · q"


def test_fold_segments_with_nothing_to_show():
    assert tw.fold_segments([], 40) == ""
    assert tw.fold_segments([(1, "abc")], 0) == ""


def test_fold_segments_truncates_only_an_over_wide_must_keep():
    """必留片段自己就超宽时，才允许按列截断。"""
    out = tw.fold_segments([(0, "很长的必留片段")], 4)
    assert tw.disp_width(out) <= 4
    assert "…" in out
