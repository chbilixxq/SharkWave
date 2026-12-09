#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional


# --------------------------------------------------------------------------
# 终端宽度 / 文本排版工具（正确处理中日韩全角字符）
# --------------------------------------------------------------------------

def char_width(ch: str) -> int:
    """单个字符的显示宽度（全角=2，零宽=0，其余=1）。

    注意：盒绘符号（│─╭）、进度条（█░）、状态图标（▶）这类
    East_Asian_Width=A 的符号在终端里占 1 列，不能按 2 处理。
    """
    if ch == "\t":
        return 4
    o = ord(ch)
    if o < 32:
        return 0
    # 变体选择符 / 零宽连接符 / 格式字符都是零宽
    if ch in ("\ufe0f", "\u200d", "\u200b", "\u2060", "\ufeff"):
        return 0
    if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def disp_width(text: str) -> int:
    """字符串的显示宽度。"""
    return sum(char_width(c) for c in text)


def slice_disp(text: str, max_w: int, ellipsis: str = "…") -> str:
    """按显示宽度截断字符串。"""
    if max_w <= 0:
        return ""
    if disp_width(text) <= max_w:
        return text
    elli_w = disp_width(ellipsis)
    if max_w <= elli_w:
        return ellipsis[:max_w]
    out = []
    w = 0
    for ch in text:
        cw = char_width(ch)
        if w + cw > max_w - elli_w:
            break
        out.append(ch)
        w += cw
    return "".join(out) + ellipsis


def pad_disp(text: str, width: int, align: str = "left", fill: str = " ") -> str:
    """按显示宽度补齐 / 截断字符串。"""
    text = slice_disp(text, width) if disp_width(text) > width else text
    gap = width - disp_width(text)
    if gap <= 0:
        return text
    if align == "right":
        return fill * gap + text
    if align == "center":
        left = gap // 2
        return fill * left + text + fill * (gap - left)
    return text + fill * gap


def center_disp(text: str, width: int) -> str:
    return pad_disp(text, width, "center")


def fmt_time(seconds: float) -> str:
    """秒 -> mm:ss（超过 1 小时显示 h:mm:ss）。"""
    if seconds is None or seconds < 0 or seconds != seconds:
        return "--:--"
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def human_size(num: Optional[float]) -> str:
    if not num:
        return "-"
    num = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024:
            return f"{num:.0f}{unit}" if unit == "B" else f"{num:.1f}{unit}"
        num /= 1024
    return f"{num:.1f}TB"


_CONTROL_RE = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ufeff\u200b-\u200f\u2028\u2029]")


def clean_text(text: Any) -> str:
    """去掉零宽 / 控制字符（歌名里偶发的 BOM、软换行等），只保留可读文本。"""
    return _CONTROL_RE.sub("", str(text or "")).replace("\t", " ").strip()
