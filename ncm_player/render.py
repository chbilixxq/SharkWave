#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Tuple

from .ansi import ansi_width, fit_line
from .constants import PLAY_MODE_NAMES
from .i18n import t
from .textwidth import char_width, disp_width, fmt_time, repeat_disp, slice_disp
from .util import clamp

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from .config import Config
    from .engine import PlayerEngine
    from .theme import Theme

# --------------------------------------------------------------------------
# 渲染部件
# --------------------------------------------------------------------------

def build_box(title: str, content: List[str], width: int, theme: "Theme",
              style: str = "cyan", height: int = 0,
              border: bool = True) -> List[str]:
    """圆角边框盒子；content 会被补齐/截断到 height 行。"""
    if width < 10 or not border:
        lines = []
        if title:
            lines.append(theme.paint(f"[{title}]", style, "bold"))
        for row in content:
            lines.append(fit_line(row, width))
        if height:
            while len(lines) < height:
                lines.append(" " * width)
            lines = lines[:height]
        return lines

    border_w = char_width("│")      # 盒绘字符在 CJK Windows 上占 2 列
    inner = width - 2 * border_w - 2
    if height:
        while len(content) < height - 2:
            content.append("")
        content = content[:max(0, height - 2)]

    out: List[str] = []
    if title:
        t = theme.paint(f" {title} ", style, "bold")
        t_w = ansi_width(t)
        # 总宽 = border_w(╭) + t_w + dash + border_w(╮)
        dash = max(0, width - 2 * border_w - t_w)
        out.append(theme.paint("╭", style) + t
                   + theme.paint(repeat_disp("─", dash) + "╮", style))
    else:
        out.append(theme.paint("╭" + repeat_disp("─", width - 2 * border_w) + "╮", style))
    for row in content:
        body = fit_line(row, inner)
        out.append(theme.paint("│ ", style) + body + theme.paint(" │", style))
    out.append(theme.paint("╰" + repeat_disp("─", width - 2 * border_w) + "╯", style))
    return out


def progress_bar(ratio: float, width: int, theme: "Theme",
                 style: str = "green") -> str:
    """[████░░░░] 形式的进度条（宽度含方括号，按显示列数换算）。"""
    width = max(3, width)
    inner_cols = max(0, width - 2)
    ratio = clamp(ratio, 0.0, 1.0)
    filled_cols = min(inner_cols, max(0, int(round(inner_cols * ratio))))
    # █ 是歧义宽度（CJK Windows 上 2 列），░ 是窄字符，两边分别按列数重复
    filled = repeat_disp("█", filled_cols)
    empty = repeat_disp("░", inner_cols - disp_width(filled))
    return "[" + theme.paint(filled, style) + theme.paint(empty, "gray") + "]"


def render_player_panel(engine: PlayerEngine, width: int, height: int,
                        theme: "Theme", cfg: Config) -> List[str]:
    """正在播放面板（含进度与接下来队列）。"""
    content: List[str] = []
    song = engine.current
    if not song:
        content.append(theme.paint(t('未在播放'), "gray"))
        content.append(theme.paint(t('输入 help 查看命令，s <关键词> 搜索歌曲'), "gray"))
    else:
        icon = engine.status_icon()
        style = {"playing": "bgreen", "paused": "byellow",
                 "loading": "bcyan"}.get(engine.state, "gray")
        title = theme.paint(f"{icon} ", style, "bold") + theme.paint(
            slice_disp(song.name, max(6, width - 8)), "bold")
        artist = theme.paint(f" - {song.artist}", "cyan")
        content.append(title + artist)
        flag = song.playable_flag
        meta_bits = []
        if flag:
            meta_bits.append(theme.paint(f"[{flag}]", "byellow"))
        if song.album:
            meta_bits.append(theme.paint(t('专辑 {_slice_disp_song_album__14_}', _slice_disp_song_album__14_=slice_disp(song.album, 14)), "gray"))
        if meta_bits:
            content.append(" ".join(meta_bits))

        pos, dur = engine.position(), engine.duration
        pct = int(engine.progress() * 100)
        time_txt = f"{fmt_time(pos)} / {fmt_time(dur)}"
        bar_w = max(8, width - len(time_txt) - 6)
        bar = progress_bar(engine.progress(), bar_w, theme)
        content.append(f"{theme.paint(time_txt, 'yellow')} {bar} "
                       f"{theme.paint(f'{pct:>3}%', 'gray')}")

        vol = t('♪ 音量 {_engine_volume}%', _engine_volume=engine.volume)
        mode = t('模式 {_PLAY_MODE_NAMES_get_engine_mode__engine_mode_}', _PLAY_MODE_NAMES_get_engine_mode__engine_mode_=PLAY_MODE_NAMES.get(engine.mode, engine.mode))
        back = t('内核 {_engine_backend_name}', _engine_backend_name=engine.backend_name)
        info_line = f"{theme.paint(vol, 'cyan')}  {theme.paint(mode, 'magenta')}  " \
                    f"{theme.paint(back, 'gray')}"
        content.append(info_line)

    # 接下来
    upcoming = engine.upcoming(4 if height >= 14 else 2)
    if upcoming and height >= 10:
        content.append(theme.paint(repeat_disp("─", max(0, width)), "gray"))
        for idx, item in upcoming:
            num = theme.paint(f"{idx + 1:>3}.", "gray")
            txt = slice_disp(item.name, max(4, width - disp_width(f"{idx + 1:>3}. ")
                                            - len(fmt_time(item.duration_s)) - 3))
            line = f"{num} {txt}"
            line += " " * max(1, width - ansi_width(line) - len(fmt_time(item.duration_s)))
            line += theme.paint(fmt_time(item.duration_s), "gray")
            content.append(line)

    box = build_box(t('正在播放'), content, width, theme, "cyan", height=height)
    return box


def render_lyric_panel(engine: PlayerEngine, width: int, height: int,
                       theme: "Theme", cfg: Config) -> List[str]:
    """歌词面板。"""
    sheet = engine.lyric
    content: List[str] = []
    inner = (width - 2 * char_width("│") - 2) if width >= 10 else width
    if sheet is None or sheet.empty():
        content.append(theme.paint(t('（暂无歌词）'), "gray"))
        if engine.lyric_loading:
            content.append(theme.paint(t('歌词加载中…'), "gray"))
        if engine.current:
            content.append(theme.paint(t('纯音乐或暂无歌词的歌曲'), "gray"))
    else:
        idx = sheet.index_at(engine.position())
        show_trans = bool(cfg.get("translation", True)) and sheet.has_translation
        show_roman = bool(cfg.get("roman", False)) and sheet.has_roman
        rows: List[Tuple[str, bool]] = []      # (text, is_current)
        window = max(1, (height - 2) // (2 if show_trans else 1))
        start = idx - window // 2
        start = max(0, start)
        end = min(len(sheet.lines), start + window)
        if idx < 0:
            start, end = 0, min(len(sheet.lines), window)
        for i in range(start, end):
            ln = sheet.lines[i]
            cur = (i == idx)
            text = ln.main if ln.main else "…"
            rows.append((text, cur))
            if show_trans and ln.trans:
                rows.append((ln.trans, False))
            if show_roman and ln.rom:
                rows.append((ln.rom, False))
        rows = rows[:max(1, height - 2)]
        for text, cur in rows:
            cut = inner - (2 if width >= 10 else 0)
            body = slice_disp(text, max(4, cut))
            if cur:
                content.append(theme.paint(f"› {body}", "byellow", "bold"))
            else:
                content.append(theme.paint(f"  {body}", "gray"))
        if idx < 0 and sheet.lines:
            content = content[:max(1, height - 2)]

    title = t('歌词')
    if sheet is not None and sheet.has_translation and cfg.get("translation", True):
        title = t('歌词 · 双语')
    return build_box(title, content, width, theme, "magenta", height=height)


def adaptive_layout(cols: int, rows: int) -> Dict[str, Any]:
    """按终端尺寸给出布局参数（宽屏双栏 / 中屏堆叠 / 窄屏极简）。"""
    layout: Dict[str, Any] = {"cols": cols, "rows": rows, "prompt_rows": 1}
    if rows >= 30:
        live_h = 17
    elif rows >= 24:
        live_h = 14
    elif rows >= 18:
        live_h = 10
    elif rows >= 13:
        live_h = 7
    else:
        live_h = 4
    # 输出区至少保留 3 行
    avail = rows - 1
    live_h = min(live_h, max(3, avail - 3))
    out_h = avail - live_h
    layout["live_h"] = live_h
    layout["out_h"] = max(0, out_h)
    if cols >= 96:
        left = int(cols * 0.56)
        left = max(40, left)
        layout["mode"] = "wide"
        layout["left_w"] = left
        layout["right_w"] = cols - left
    elif cols >= 64:
        layout["mode"] = "stack"
        layout["left_w"] = cols
        layout["right_w"] = cols
    else:
        layout["mode"] = "mini"
        layout["left_w"] = cols
        layout["right_w"] = cols
    return layout
