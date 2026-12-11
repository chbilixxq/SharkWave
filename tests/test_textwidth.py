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
