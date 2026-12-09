#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import List

from .textwidth import char_width, disp_width

# --------------------------------------------------------------------------
# 带 ANSI 的文本度量 / 排版
# --------------------------------------------------------------------------

_CSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\x1b[=>]")


def ansi_width(text: str) -> int:
    """忽略 ANSI 转义后的显示宽度。"""
    return disp_width(_CSI_RE.sub("", text))


def ansi_cut(text: str, max_w: int) -> str:
    """按显示宽度截断（保留转义序列）。"""
    if max_w <= 0:
        return ""
    if ansi_width(text) <= max_w:
        return text
    out: List[str] = []
    w = 0
    i = 0
    n = len(text)
    ell = "…"
    ell_w = disp_width(ell)
    while i < n:
        m = _CSI_RE.match(text, i)
        if m:
            out.append(m.group(0))
            i = m.end()
            continue
        ch = text[i]
        cw = char_width(ch)
        if w + cw > max_w - ell_w:
            break
        out.append(ch)
        w += cw
        i += 1
    out.append(ell)
    if "\x1b[" in text:
        out.append("\x1b[0m")     # 截断后补一次复位，避免颜色串到行尾
    return "".join(out)


def ansi_rpad(text: str, width: int) -> str:
    """右侧补空格到指定显示宽度。"""
    w = ansi_width(text)
    if w > width:
        return ansi_cut(text, width)
    if w < width:
        return text + " " * (width - w)
    return text


def fit_line(text: str, width: int) -> str:
    """截断或补空格，使行恰好占 width 列。"""
    return ansi_rpad(text, width)

def wrap_display(text: str, width: int) -> List[str]:
    """按显示宽度折行（全角字符占 2 列），保留原有换行。"""
    width = max(4, width)
    out: List[str] = []
    for para in str(text).split("\n"):
        para = para.rstrip()
        if not para:
            out.append("")
            continue
        line, w = "", 0
        for ch in para:
            cw = char_width(ch)
            if w + cw > width:
                out.append(line)
                line, w = ch, cw
            else:
                line += ch
                w += cw
        out.append(line)
    return out or [""]


def center_ansi(text: str, cols: int) -> str:
    """按显示宽度居中一行（保留 ANSI 颜色）。"""
    w = ansi_width(text)
    if w >= cols:
        return ansi_cut(text, cols)
    pad = (cols - w) // 2
    return " " * pad + text
