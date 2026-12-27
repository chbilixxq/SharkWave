#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List

from ..i18n import t
from ..textwidth import out_width, slice_disp
from ..ui.comment import load_comments
from .helpers import _parse_pos, song_context
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application
    from ..models import Song

def print_comments_plain(app: Application, song: Song) -> None:
    """纯文本模式：直接打印若干条评论。"""
    app.busy = t('加载评论…')
    try:
        data = app.api.comments(song.id, page_size=15)
    finally:
        # 加载结束（成功或抛异常）都要把“正在…”提示收掉（P2-9）
        app.busy = ""
    items = list(data.get("comments") or [])
    total = data.get("total", 0)
    app.heading(t('《{_song_name} - {_song_artist}》评论（共 {total} 条）', _song_name=song.name, _song_artist=song.artist, total=total))
    width = out_width(app)
    for i, c in enumerate(items[:12], 1):
        user = ((c.get("user") or {}).get("nickname")) or t('匿名')
        liked = c.get("likedCount") or 0
        text = str(c.get("content") or "").replace("\n", " ")
        app.println(f"{i}. {user} ♥{liked}", "info")
        app.println("   " + slice_disp(text, width - 3), "text")
    if not items:
        app.warn(t('暂无评论'))
    else:
        app.println(t('提示：在交互界面输入 cm 可进入全屏评论页（翻页浏览全部 + 发表评论）'), "muted")


@command("comment", t('评论：全屏浏览全部 + 发表'), t('comment [序号]'),
         aliases=("cm", "评论", "comments"),
         params=[
             (t('（省略）'), t('打开当前播放歌曲的评论页')),
             (t('<序号>'), t('打开当前列表中第 N 首的评论页')),
         ],
         detail=[t('进入全屏评论页：按推荐排序翻页加载（点赞高的自然靠前）。'),
                 t('页内按键：j/k/Up/Down 上下条 · PgUp/PgDn/空格 翻页 · g/G 首尾 · l 加载更多 · r 刷新 · q 返回。'),
                 t('s 展开/收起楼中楼 · v 点赞 · i 回复当前条目 · c 发表新评论。'),
                 t('管道 / 无 TTY 模式下改为直接打印评论文本。')],
         examples=["cm", "cm 3"],
         notes=[t('发表评论 / 回复 / 点赞都需要先登录（login qr / login sms / login cookie）。'),
                t('评论接口容易被限流，失败时可用 r 重试。')],
         see_also=["play", "login", "info"])
def cmd_comment(app: Application, args: List[str], raw: str) -> None:
    song = app.engine.current
    if args:
        songs, _ = song_context(app)
        idx = _parse_pos(args[0])
        if songs and idx and 1 <= idx <= len(songs):
            song = songs[idx - 1]
    if not song:
        app.error(t('没有可评论的歌曲（先 search / play 一首）'))
        return
    if not getattr(app, "supports_browse", False):
        print_comments_plain(app, song)
        return
    # TUI：进入全屏评论页
    app.cm_song = song
    app.cm_comments = []
    app.cm_total = 0
    app.cm_loaded = 0
    app.cm_offset = 0
    app.cm_more = False
    app.cm_composing = False
    app.cm_input = ""
    app.cm_status = t('正在加载评论…')
    # 新增的条目光标 / 楼中楼状态：换歌就要全部清掉
    app.cm_sel = 0
    app.cm_cursor = ""
    app.cm_page_no = 1
    app.cm_replies = {}
    app.cm_expanded = set()
    app.cm_reply_to = 0
    app.cm_reply_parent = 0
    app.cm_reply_name = ""
    app.browse = False
    app.qr_active = False
    app.cm_active = True
    app.run_job(t('加载评论'), lambda: load_comments(app, reset=True))


# -- 账号 ---------------------------------------------------------------
