#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
import sys
import unicodedata
from typing import Any, Optional, Sequence, Tuple

# --------------------------------------------------------------------------
# 终端宽度 / 文本排版工具（正确处理中日韩全角字符）
# --------------------------------------------------------------------------

#: 强制歧义宽度字符按几列渲染：1 或 2。留空则在 Windows 上自动探测。
AMBIGUOUS_WIDTH_ENV = "NCM_AMBIGUOUS_WIDTH"

#: Windows 上按 2 列渲染「歧义宽度」字符的代码页（CJK 系）。
_CJK_CODE_PAGES = frozenset((932, 936, 949, 950, 54936))

#: 惰性探测结果；None 表示还没探测过。
_ambiguous_width: Optional[int] = None


def out_width(app: Any) -> int:
    """应用当前的输出区宽度（列）。

    放在这里而不是 ``commands/helpers.py``：``qrcode/render.py`` 也要用，
    而 ``ui/`` 与 ``qrcode/`` 不该反向依赖 ``commands/``（P2-13）。
    """
    return int(getattr(app, "output_width", 100) or 100)


def ambiguous_width_from_code_page(cp: int,
                                   windows_terminal: bool = False) -> int:
    """按 Windows 控制台代码页判断歧义宽度字符占几列。

    Windows Terminal 走自己的 Unicode 宽度表，歧义宽度一律按 1 列渲染；
    传统 conhost 在 CJK 代码页下按 2 列渲染。取不到代码页时按 1 列。
    """
    if windows_terminal:
        return 1
    return 2 if int(cp or 0) in _CJK_CODE_PAGES else 1


def detect_ambiguous_width() -> int:
    """探测当前终端把 East_Asian_Width=A 的字符画成几列（1 或 2）。

    优先级：``NCM_AMBIGUOUS_WIDTH`` 环境变量 → Windows 控制台代码页 → 1。
    Windows 上没有真正的控制台（mintty / 输出被重定向）时按 1 列处理。
    """
    raw = os.environ.get(AMBIGUOUS_WIDTH_ENV, "").strip()
    if raw in ("1", "2"):
        return int(raw)
    if sys.platform != "win32":
        return 1
    try:
        import ctypes
        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return 1
        kernel32 = windll.kernel32
        try:
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(kernel32.GetStdHandle(-11),
                                           ctypes.byref(mode)):
                return 1
        except Exception:
            pass
        try:
            cp = int(kernel32.GetConsoleOutputCP())
        except Exception:
            cp = 0
        if not cp:
            try:
                cp = int(kernel32.GetACP())
            except Exception:
                cp = 0
        return ambiguous_width_from_code_page(cp,
                                              bool(os.environ.get("WT_SESSION")))
    except Exception:
        return 1


def ambiguous_width() -> int:
    """East_Asian_Width=A 的字符在当前终端占几列（1 或 2）。"""
    global _ambiguous_width
    if _ambiguous_width is None:
        _ambiguous_width = detect_ambiguous_width()
    return _ambiguous_width


def set_ambiguous_width(width: Optional[int]) -> None:
    """覆盖歧义宽度判定；传 ``None`` 恢复自动探测（测试 / 界面配置用）。"""
    global _ambiguous_width
    _ambiguous_width = None if width is None else (2 if int(width) == 2 else 1)


def char_width(ch: str) -> int:
    """单个字符的显示宽度（全角=2，零宽=0，其余=1）。

    盒绘符号（│─╭）、进度条（█░）、状态图标（▶）这类
    East_Asian_Width=A 的字符在多数终端里占 1 列，但在 CJK 区域的
    Windows 控制台里占 2 列 —— 具体按 :func:`ambiguous_width` 的探测结果走。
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
    eaw = unicodedata.east_asian_width(ch)
    if eaw in ("W", "F"):
        return 2
    if eaw == "A":
        return ambiguous_width()
    return 1


def repeat_disp(ch: str, width: int) -> str:
    """把单个字符重复到不超过 ``width`` 列的显示宽度。

    画横线、进度条时不要写 ``ch * n`` —— 盒绘 / 方块字符在 CJK Windows 上
    占 2 列，按字符数重复会溢出整整一倍。用这个函数按**列数**换算。
    """
    if width <= 0:
        return ""
    cw = char_width(ch)
    if cw <= 0:
        return ""
    return ch * (width // cw)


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


def fold_segments(segments: Sequence[Tuple[int, str]], avail: int,
                  sep: str = " · ") -> str:
    """把若干「优先级 / 文本」片段折叠进 ``avail`` 列。

    状态栏上要塞的东西太多、终端又不够宽时，只能砍掉一部分 ——
    但**不能从右边硬切**（那会把「怎么退出」这种最要紧的提示切掉，
    正是 P3-16 的病根）。这里改成**整段丢弃**：

    * ``segments``：``[(优先级, 文本)]``，**按显示顺序**排列；
      优先级数字越小越重要，``0`` 表示**必须保留**（放不下也不丢）。
    * ``avail``：可用的显示列数。
    * ``sep``：片段之间的分隔符（默认 ``" · "``）。

    其它片段按优先级从高到低**整段**塞入（塞不下就整段丢掉，
    绝不切半句）；保留下来的按**原顺序**拼回去。
    返回值的显示宽度不超过 ``avail``（必留片段本身超宽时按列截断）。
    """
    if avail <= 0 or not segments:
        return ""
    texts = [str(text) for _prio, text in segments]
    widths = [disp_width(text) for text in texts]
    sep_w = disp_width(sep)

    def total(idxs: Sequence[int]) -> int:
        if not idxs:
            return 0
        return sum(widths[i] for i in idxs) + sep_w * (len(idxs) - 1)

    # 必留项（优先级 <= 0）先占位，其余按优先级从高到低逐个试塞
    keep = {i for i, (prio, _t) in enumerate(segments) if prio <= 0}
    optional = sorted((i for i in range(len(segments)) if i not in keep),
                       key=lambda i: (segments[i][0], i))
    for i in optional:
        if total(sorted(keep | {i})) <= avail:
            keep.add(i)

    out = sep.join(texts[i] for i in sorted(keep))
    if disp_width(out) > avail:
        # 只有「必留片段本身超宽」才会走到这里（终端窄到离谱）
        out = slice_disp(out, avail)
    return out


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
