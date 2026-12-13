#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List, Sequence, Tuple

from ..i18n import list_sep, t
from .helpers import print_playlists, print_songs
from .registry import _KIND_CN, SONG_KINDS, command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

# search 的类型可选值（与 -t / --type 搭配）
SEARCH_KINDS = ("song", "artist", "album", "playlist", "lyric")

# -t / --type 额外接受的中文别名（值别名，不是参数名）
_SEARCH_KIND_CN = {
    "单曲": "song", "歌曲": "song",
    "歌手": "artist", "艺人": "artist",
    "专辑": "album",
    "歌单": "playlist",
    "歌词": "lyric",
}

_SEARCH_USAGE = (
    t('search <关键词> [-t <类型>] [-p <页码>]\n  类型：song（默认）· artist · album · playlist · lyric\n  简写：--song / --artist / --album / --playlist / --lyric'))


def _search_kind(token: str) -> str:
    """把 -t 的取值规范成 SEARCH_KINDS 之一；无法识别返回空串。"""
    low = str(token or "").strip().lower()
    if low in SEARCH_KINDS:
        return low
    return _SEARCH_KIND_CN.get(low, "")


def parse_search_args(args: Sequence[str]) -> Tuple[str, str, int]:
    """解析 search 的参数，返回 (关键词, 类型, 页码)。

    选项：-t/--type <类型>、-p/--page <页码>，以及 --song/--artist/--album/
    --playlist/--lyric 简写开关。其余 token 全部拼成关键词。
    """
    kind = "song"
    page = 1
    words: List[str] = []
    i = 0
    while i < len(args):
        tok = args[i]
        low = tok.lower()
        if low in ("-t", "--type"):
            if i + 1 < len(args):
                kind = _search_kind(args[i + 1])
                i += 2
                continue
            kind = ""
            i += 1
            continue
        if low.startswith("--type="):
            kind = _search_kind(low.split("=", 1)[1])
            i += 1
            continue
        if low.startswith("--") and low[2:] in SEARCH_KINDS:
            kind = low[2:]
            i += 1
            continue
        if low in ("-p", "--page"):
            if i + 1 < len(args):
                try:
                    page = max(1, int(args[i + 1]))
                except ValueError:
                    page = 0
                i += 2
                continue
            page = 0
            i += 1
            continue
        if low.startswith("--page="):
            try:
                page = max(1, int(low.split("=", 1)[1]))
            except ValueError:
                page = 0
            i += 1
            continue
        words.append(tok)
        i += 1
    return " ".join(words).strip(), kind, page


@command("search", t('搜索（默认单曲，可用 -t 指定歌手/专辑/歌单/歌词）'),
         _SEARCH_USAGE,
         aliases=("s", "搜索"),
         subcmds=["song", "artist", "album", "playlist", "lyric"],
         params=[
             (t('<关键词>'), t('必填。多个词用空格分隔，整体作为一个关键词')),
             (t('-t, --type <类型>'), t('搜索类型：song（默认）/ artist / album / playlist / lyric')),
             (t('-p, --page <页码>'), t('从第几页开始看，默认 1（每页条数见 page_size 配置）')),
             ("--song / --artist / --album / --playlist / --lyric",
              t('类型简写开关，等价于 -t <对应类型>')),
         ],
         detail=[
             t('默认搜单曲；其它类型必须用 -t / --type 或简写开关显式指定。'),
             t('结果会记为“当前列表”，后续 play <序号>、download <序号> 都基于它。'),
             t('结果页数较多时按 l 加载更多。'),
             t('搜索歌单后用 pl <序号> 打开，歌手用 artist <序号>，专辑用 album <序号>。'),
         ],
         examples=[
             t('search 海阔天空'),
             t('search 周杰伦 -t artist'),
             t('search 稻香 --album'),
             t('search 纯音乐 -t playlist -p 2'),
             t('search 周杰伦 --lyric'),
         ],
         notes=[
             t('关键词里出现数字、类型词都不会被误当成选项（例：search 50、search 歌手）。'),
             t('搜索类型只接受上面列出的 5 个值，其它值会报错。'),
             t('按 l 加载更多只在界面模式里有效；纯文本模式请用 -p <页码> 直接翻页。'),
         ],
         see_also=["play", "pl", "artist", "album", "download"])
def cmd_search(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.error(t('用法：') + _SEARCH_USAGE)
        return
    keyword, kind, page = parse_search_args(args)
    if not keyword:
        app.error(t('关键词不能为空'))
        return
    if kind not in SEARCH_KINDS:
        app.error(t('未知搜索类型'))
        app.println(t('    可选：') + list_sep().join(SEARCH_KINDS), "muted")
        return
    if page < 1:
        app.error(t('页码应为正整数'))
        return
    limit = int(app.cfg.get("page_size", 30))
    app.busy = t('搜索「{keyword}」…', keyword=keyword)
    try:
        res = app.api.search(keyword, kind, limit=limit, offset=(page - 1) * limit)
    finally:
        # 搜索结束（成功或抛异常）都要把“正在…”提示收掉 ——
        # 以前这里只写不清，提示会一直挂在界面上（P2-9）
        app.busy = ""
    app.results = res
    if not res.items:
        app.warn(t('没有找到与「{keyword}」相关的内容', keyword=keyword))
        return
    if res.kind in SONG_KINDS:
        print_songs(app, res.items, 1,
                    header=t('搜索「{keyword}」· 单曲 · 第 {_res_page} 页（共 {_res_total} 条）', keyword=keyword, _res_page=res.page, _res_total=res.total),
                    footer=t('play <序号> 播放 · play all 播放全部 · l 加载更多'))
    else:
        opener = {"artist": "artist", "album": "album"}.get(res.kind, "pl")
        print_playlists(app, res.items,
                        header=t('搜索「{keyword}」· {__KIND_CN_get_res_kind__res_kind_} · 第 {_res_page} 页（共 {_res_total} 条）', keyword=keyword, __KIND_CN_get_res_kind__res_kind_=_KIND_CN.get(res.kind, res.kind), _res_page=res.page, _res_total=res.total),
                        footer=t('{opener} <序号> 打开 · l 加载更多', opener=opener))


# 「翻到下一页」不再是一条命令（more / nextpage 已移除）：
# 搜索结果页**按 l** 就能加载更多 —— 和评论页的 l 是同一个手势，
# 不用记命令、也不用先聚焦到命令行（见 ui/terminal.py 的 _load_more_results）。
# 真正想跳到第 N 页仍然可以用 search <关键词> -p <页码>。


# -- 播放控制 -----------------------------------------------------------
