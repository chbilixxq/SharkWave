#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Tuple

from .ansi import ansi_cut, fit_line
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

def clip_cols(text: str, max_cols: int) -> str:
    """按**列宽**截断（超出时以省略号结尾），结果列数不超过 max_cols。

    不用 ``slice_disp``：省略号「…」是歧义宽度字符（CJK Windows 上占 2 列），
    切片时很难把结果对齐到指定的列数。这里逐字符按列宽裁剪，宽度可控。
    """
    if max_cols <= 0:
        return ""
    if disp_width(text) <= max_cols:
        return text
    ell = "…"
    ell_w = char_width(ell)
    out: List[str] = []
    w = 0
    budget = max_cols - ell_w
    if budget <= 0:
        # 连省略号都放不下：直接按列宽截断
        for ch in text:
            cw = char_width(ch)
            if w + cw > max_cols:
                break
            out.append(ch)
            w += cw
        return "".join(out)
    for ch in text:
        cw = char_width(ch)
        if w + cw > budget:
            break
        out.append(ch)
        w += cw
    return "".join(out) + ell


def box_metrics(width: int) -> Tuple[int, int, int]:
    """盒子的列宽预算：``(边框字符列宽, 盒子总列数, 内容可用列数)``。

    盒绘字符（``│─╭╮╰╯``）在 CJK Windows 控制台里占 2 列，其它终端占 1 列。
    两个边框之间能画横线的列数必须是「边框字符宽」的整数倍 —— 否则最后一格
    画不满，上下边框会比内容行少一列，盒子的右边缘参差不齐（看起来就是
    「列表栏 / 歌词栏排版错乱」）。

    所以这里把盒子总宽**向下取整**到能画满的宽度，并保证盒子里每一行
    （上边框、内容行、下边框）的列数完全一致。
    """
    border_w = char_width("│")
    total = max(0, int(width))
    inner_cols = total - 2 * border_w
    if inner_cols < border_w:
        return border_w, total, 0
    rem = inner_cols % border_w
    if rem:
        total -= rem
        inner_cols -= rem
    return border_w, total, max(0, inner_cols - 2)


def _head_text(title: str, avail: int, border_w: int) -> str:
    """盒子标题文本（两侧各留一个空格），列数对齐到 ``border_w`` 的整数倍。

    标题后面要接横线，横线只能占 ``border_w`` 的整数倍列，所以标题的列数
    必须与「可用列数 - 横线列数」同余，否则横线画不满、盒子右边框错位。
    """
    text = " " + str(title) + " "
    limit = avail - border_w              # 至少给一格横线
    if limit < border_w:
        return ""
    if disp_width(text) > limit:
        text = clip_cols(text, limit)
    w = disp_width(text)
    rem = w % border_w
    if rem:
        pad = border_w - rem
        if w + pad <= limit:
            text += " " * pad
        else:
            text = clip_cols(text, w - rem)
            w = disp_width(text)
            if w % border_w:
                text += " " * (border_w - w % border_w)
    return text


def build_box(title: str, content: List[str], width: int, theme: "Theme",
              style: str = "border", height: int = 0,
              border: bool = True) -> List[str]:
    """圆角边框盒子；content 会被补齐/截断到 height 行。

    盒子里的每一行列数完全一致（上下边框与内容行对齐），右边框不会参差。
    """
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

    border_w, total, inner = box_metrics(width)
    inner_cols = total - 2 * border_w      # 两个边框之间的列数
    if height:
        while len(content) < height - 2:
            content.append("")
        content = content[:max(0, height - 2)]

    out: List[str] = []
    if title:
        head = _head_text(title, inner_cols, border_w)
        dash_cols = inner_cols - disp_width(head)
        out.append(theme.paint("╭", style)
                   + theme.paint(head, style, "bold")
                   + theme.paint(repeat_disp("─", dash_cols) + "╮", style))
    else:
        out.append(theme.paint("╭" + repeat_disp("─", inner_cols) + "╮", style))
    for row in content:
        body = fit_line(row, inner)
        out.append(theme.paint("│ ", style) + body + theme.paint(" │", style))
    out.append(theme.paint("╰" + repeat_disp("─", inner_cols) + "╯", style))
    return out


def progress_bar(ratio: float, width: int, theme: "Theme",
                 style: str = "progress") -> str:
    """[████░░░░] 形式的进度条（宽度含方括号，按显示列数换算）。

    █ 与 ░ 都是歧义宽度字符（CJK Windows 上占 2 列），按**字符个数**分配，
    保证进度条整体宽度稳定，不会随比例变化而抖动。
    """
    width = max(3, int(width))
    inner_cols = max(0, width - 2)
    ratio = clamp(ratio, 0.0, 1.0)
    cw = char_width("█")                  # █ 与 ░ 的列宽相同
    if cw <= 0:
        cw = 1
    cells = inner_cols // cw
    filled_cells = int(round(cells * ratio))
    filled_cells = max(0, min(cells, filled_cells))
    filled = repeat_disp("█", filled_cells * cw)
    empty = repeat_disp("░", (cells - filled_cells) * cw)
    return "[" + theme.paint(filled, style) + theme.paint(empty, "faint") + "]"


def render_player_panel(engine: PlayerEngine, width: int, height: int,
                        theme: "Theme", cfg: Config) -> List[str]:
    """正在播放面板（含进度与接下来队列）。"""
    border_w, total, inner = box_metrics(width)
    content: List[str] = []
    song = engine.current
    if not song:
        content.append(theme.paint(t('未在播放'), "muted"))
        content.append(theme.paint(t('输入 help 查看命令，s <关键词> 搜索歌曲'), "muted"))
    else:
        icon = engine.status_icon()
        style = {"playing": "success", "paused": "warning",
                 "loading": "info"}.get(engine.state, "muted")
        # 歌名与歌手共用盒子的 inner 列：按比例裁剪，谁都不把对方挤出去
        head_w = disp_width(icon) + 1
        sep_w = 3                                   # " - "
        budget = max(8, inner - head_w - sep_w)
        name_max = max(4, (budget * 2) // 3)
        artist_max = max(0, budget - name_max)
        title = (theme.paint(f"{icon} ", style, "bold")
                 + theme.paint(slice_disp(song.name, name_max), "bold")
                 + theme.paint(" - ", "symbol")
                 + theme.paint(slice_disp(song.artist, artist_max), "symbol"))
        content.append(title)
        flag = song.playable_flag
        meta_bits = []
        if flag:
            meta_bits.append(theme.paint(f"[{flag}]", "warning"))
        if song.album:
            meta_bits.append(theme.paint(t('专辑 {_slice_disp_song_album__14_}', _slice_disp_song_album__14_=slice_disp(song.album, 14)), "muted"))
        if meta_bits:
            content.append(" ".join(meta_bits))

        pos, dur = engine.position(), engine.duration
        pct = int(engine.progress() * 100)
        time_txt = f"{fmt_time(pos)} / {fmt_time(dur)}"
        pct_txt = f"{pct:>3}%"
        bar_w = max(8, inner - disp_width(time_txt) - disp_width(pct_txt) - 2)
        bar = progress_bar(engine.progress(), bar_w, theme)
        content.append(f"{theme.paint(time_txt, 'value')} {bar} "
                       f"{theme.paint(pct_txt, 'muted')}")

        vol = t('♪ 音量 {_engine_volume}%', _engine_volume=engine.volume)
        mode = t('模式 {_PLAY_MODE_NAMES_get_engine_mode__engine_mode_}', _PLAY_MODE_NAMES_get_engine_mode__engine_mode_=PLAY_MODE_NAMES.get(engine.mode, engine.mode))
        back = t('内核 {_engine_backend_name}', _engine_backend_name=engine.backend_name)
        info_line = f"{theme.paint(vol, 'value')}  {theme.paint(mode, 'label')}  " \
                    f"{theme.paint(back, 'muted')}"
        content.append(ansi_cut(info_line, inner))

    # 接下来
    upcoming = engine.upcoming(4 if height >= 14 else 2)
    if upcoming and height >= 10:
        content.append(theme.paint(repeat_disp("─", inner), "border"))
        for idx, item in upcoming:
            num = f"{idx + 1:>3}. "
            dur_txt = fmt_time(item.duration_s)
            name_max = max(4, inner - disp_width(num) - disp_width(dur_txt) - 1)
            txt = slice_disp(item.name, name_max)
            line = theme.paint(num, "muted") + txt
            gap = inner - disp_width(line) - disp_width(dur_txt)
            line += " " * max(1, gap) + theme.paint(dur_txt, "muted")
            content.append(line)

    box = build_box(t('正在播放'), content, width, theme, "border", height=height)
    return box


def render_lyric_panel(engine: PlayerEngine, width: int, height: int,
                       theme: "Theme", cfg: Config) -> List[str]:
    """歌词面板。"""
    border_w, total, inner = box_metrics(width)
    sheet = engine.lyric
    content: List[str] = []
    # 「›」是歧义宽度字符（CJK Windows 上占 2 列）：当前行与普通行的前缀
    # 必须占同样的列数，否则歌词文字会一行深一行浅。
    marker = "› "
    marker_w = disp_width(marker)
    if sheet is None or sheet.empty():
        content.append(theme.paint(t('（暂无歌词）'), "muted"))
        if engine.lyric_loading:
            content.append(theme.paint(t('歌词加载中…'), "muted"))
        if engine.current:
            content.append(theme.paint(t('纯音乐或暂无歌词的歌曲'), "muted"))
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
            cut = max(4, inner - marker_w)
            body = slice_disp(text, cut)
            if cur:
                content.append(theme.paint(marker + body, "warning", "bold"))
            else:
                content.append(theme.paint(" " * marker_w + body, "muted"))
        if idx < 0 and sheet.lines:
            content = content[:max(1, height - 2)]

    title = t('歌词')
    if sheet is not None and sheet.has_translation and cfg.get("translation", True):
        title = t('歌词 · 双语')
    return build_box(title, content, width, theme, "border", height=height)


def adaptive_layout(cols: int, rows: int, bottom_rows: int = 1) -> Dict[str, Any]:
    """按终端尺寸给出布局参数（宽屏双栏 / 中屏堆叠 / 窄屏极简）。

    ``bottom_rows`` = 底部留给「命令行（+ 快捷键栏）」的行数：
    默认 1（只有命令行）；主页面底部多一栏快捷键时传 2。
    """
    bottom_rows = max(1, int(bottom_rows))
    layout: Dict[str, Any] = {"cols": cols, "rows": rows,
                              "prompt_rows": bottom_rows}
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
    avail = rows - bottom_rows
    live_h = min(live_h, max(3, avail - 3))
    out_h = avail - live_h
    layout["live_h"] = live_h
    layout["out_h"] = max(0, out_h)
    if cols >= 96:
        left = int(cols * 0.56)
        left = max(40, left)
        # 盒绘边框在 CJK Windows 上占 2 列：宽度取偶数，盒子才能画满，
        # 两个面板之间不会多出一道缝（奇数宽度必然差一列）。
        if left % 2:
            left -= 1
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
