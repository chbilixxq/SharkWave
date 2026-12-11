#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import time
from typing import TYPE_CHECKING, List

from ..ansi import wrap_display
from ..client import ApiError, friendly_code_message
from ..i18n import t
from ..textwidth import slice_disp
from .helpers import _parse_pos, out_width, song_context
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application
    from ..models import Song

def comment_page_lines(app: Application) -> List[str]:
    """把评论页数据渲染成带样式的文本行（每条：标题行 + 折行内容 + 空行）。"""
    theme = app.theme
    width = max(30, app.output_width - 4)
    lines: List[str] = []
    for i, c in enumerate(app.cm_comments):
        user = ((c.get("user") or {}).get("nickname")) or t('匿名')
        liked = int(c.get("likedCount") or 0)
        replies = int(c.get("replyCount") or 0)
        ts = int(c.get("time") or 0)
        try:
            date = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts / 1000)) \
                if ts else ""
        except Exception:
            date = ""
        loc = c.get("ipLocation")
        if isinstance(loc, dict):          # ipLocation 是 {ip, location} 结构
            ip = str(loc.get("location") or "").strip()
        else:
            ip = str(loc or "").strip()
        head = f"{i + 1:>3}. " + theme.paint(slice_disp(user, 24), "cyan", "bold") \
            + theme.paint(f" ♥{liked}", "magenta")
        if replies:
            head += theme.paint(t(' 回复{replies}', replies=replies), "gray")
        if date:
            head += theme.paint(f"  {date}", "gray")
        if ip:
            head += theme.paint(t(' 来自{_slice_disp_ip__10_}', _slice_disp_ip__10_=slice_disp(ip, 10)), "gray")
        lines.append(head)
        content = str(c.get("content") or "")
        for wrapped in wrap_display(content, width - 5):
            lines.append("     " + wrapped if wrapped else "")
        lines.append("")
    return lines


def load_comments(app: Application, reset: bool = False) -> None:
    """加载（或续加载/刷新）评论；reset=True 时热评置顶并重置偏移。"""
    song = app.cm_song
    if not song:
        return
    app.cm_loading = True
    offset = 0 if reset else app.cm_loaded
    try:
        res = app.api.comments(song.id, limit=app.cm_page, offset=offset)
    except ApiError as exc:
        app.cm_loading = False
        app.cm_status = t('加载失败：{_exc_message}', _exc_message=exc.message)
        return
    except Exception as exc:      # noqa: BLE001
        app.cm_loading = False
        app.cm_status = t('加载失败：{exc}', exc=exc)
        return
    items = res.get("comments") or []
    hot = res.get("hotComments") or []
    app.cm_total = int(res.get("total") or 0)
    app.cm_more = bool(res.get("more"))
    if reset:
        app.cm_comments = list(hot) + list(items)
        app.cm_loaded = len(items)
        app.cm_offset = 0
    else:
        app.cm_comments.extend(items)
        app.cm_loaded += len(items)
    app.cm_loading = False
    tail = t('（还有更多，按 l 继续）') if app.cm_more else t('（已到底）')
    app.cm_status = (t('已加载 {_len_app_cm_comments_}/{_app_cm_total} 条{tail}', _len_app_cm_comments_=len(app.cm_comments), _app_cm_total=app.cm_total, tail=tail))


def send_comment(app: Application) -> None:
    """发表当前输入框里的评论（需登录）。"""
    text = app.cm_input.strip()
    app.cm_input = ""
    app.cm_composing = False
    if not text:
        app.cm_status = t('评论内容不能为空（i 重新输入，Esc 取消）')
        return
    if len(text) > 300:
        app.cm_status = t('评论过长（{_len_text_} 字 > 300），请精简后再发', _len_text_=len(text))
        return
    if not app.api.logged_in:
        app.cm_status = t('发表评论需要登录：login qr / login sms / login cookie')
        return
    song = app.cm_song
    if not song:
        app.cm_status = t('没有可评论的歌曲')
        return
    app.cm_status = t('正在发表评论…')

    def work() -> None:
        try:
            res = app.api.post_comment(song.id, text)
        except ApiError as exc:
            app.cm_status = t('发表失败：{_exc_message}', _exc_message=exc.message)
            return
        except Exception as exc:      # noqa: BLE001
            app.cm_status = t('发表失败：{exc}', exc=exc)
            return
        if res.get("code") != 200:
            app.cm_status = t('发表失败：') + friendly_code_message(
                res.get("code"), str(res.get("message") or res.get("msg") or ""))
            return
        app.cm_status = t('已发表 ✓ 正在刷新列表…')
        load_comments(app, reset=True)

    app.run_job(t('发表评论'), work)


def print_comments_plain(app: Application, song: Song) -> None:
    """纯文本模式：直接打印若干条评论。"""
    app.busy = t('加载评论…')
    data = app.api.comments(song.id, limit=15)
    app.busy = ""
    items = list(data.get("hotComments") or []) + list(data.get("comments") or [])
    total = data.get("total", 0)
    app.heading(t('《{_song_name} - {_song_artist}》评论（共 {total} 条）', _song_name=song.name, _song_artist=song.artist, total=total))
    width = out_width(app)
    for i, c in enumerate(items[:12], 1):
        user = ((c.get("user") or {}).get("nickname")) or t('匿名')
        liked = c.get("likedCount") or 0
        text = str(c.get("content") or "").replace("\n", " ")
        app.println(f"{i}. {user} ♥{liked}", "cyan")
        app.println("   " + slice_disp(text, width - 3), "white")
    if not items:
        app.warn(t('暂无评论'))
    else:
        app.println(t('提示：在交互界面输入 cm 可进入全屏评论页（翻页浏览全部 + 发表评论）'), "gray")


@command("comment", t('评论：全屏浏览全部 + 发表'), t('comment [序号]'),
         aliases=("cm", "评论", "comments"),
         params=[
             (t('（省略）'), t('打开当前播放歌曲的评论页')),
             (t('<序号>'), t('打开当前列表中第 N 首的评论页')),
         ],
         detail=[t('进入全屏评论页：热评置顶，其余按时间翻页加载。'),
                 t('页内按键：j/k 翻行 · PgUp/PgDn/空格 翻页 · g/G 首尾 · l 加载下一页 · r 刷新 · q 返回。'),
                 t('按 i 进入输入框，回车发表，Esc 取消；未登录会提示。'),
                 t('管道 / 无 TTY 模式下改为直接打印评论文本。')],
         examples=["cm", "cm 3"],
         notes=[t('发表评论需要先登录（login qr / login sms / login cookie）。'),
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
    app.browse = False
    app.qr_active = False
    app.cm_active = True
    app.run_job(t('加载评论'), lambda: load_comments(app, reset=True))


# -- 账号 ---------------------------------------------------------------
