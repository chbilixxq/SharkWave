#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评论页的业务逻辑（全屏评论页：加载 / 渲染 / 发表）。

**为什么放在 ``ui/`` 而不是 ``commands/``**：这三段逻辑**命令层和终端层都要用**
—— ``cm`` 命令用它进入评论页，``ui/terminal.py`` 用它渲染全屏评论页与处理
「发表 / 加载更多」按键。以前它们住在 ``commands/comment.py`` 里，
``ui/terminal.py`` 只能反向 import ``commands/``（P2-13）。

现在这一层只依赖叶子模块（``ansi`` / ``client`` / ``i18n`` / ``textwidth``），
``commands/`` 与 ``ui/`` 都可以依赖它，谁也不欠谁。
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, List

from ..ansi import wrap_display
from ..client import ApiError, friendly_code_message
from ..i18n import t
from ..textwidth import slice_disp

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application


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
        head = f"{i + 1:>3}. " + theme.paint(slice_disp(user, 24), "info", "bold") \
            + theme.paint(f" ♥{liked}", "label")
        if replies:
            head += theme.paint(t(' 回复{replies}', replies=replies), "muted")
        if date:
            head += theme.paint(f"  {date}", "muted")
        if ip:
            head += theme.paint(t(' 来自{_slice_disp_ip__10_}', _slice_disp_ip__10_=slice_disp(ip, 10)), "muted")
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
