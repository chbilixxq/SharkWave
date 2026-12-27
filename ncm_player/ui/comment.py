#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评论页的业务逻辑（全屏评论页：加载 / 渲染 / 点赞 / 楼中楼 / 发表与回复）。

**为什么放在 ``ui/`` 而不是 ``commands/``**：这些逻辑**命令层和终端层都要用**
—— ``cm`` 命令用它进入评论页，``ui/terminal.py`` 用它渲染全屏评论页与处理按键。
以前它们住在 ``commands/comment.py`` 里，``ui/terminal.py`` 只能反向 import
``commands/``（P2-13）。

现在这一层只依赖叶子模块（``ansi`` / ``client`` / ``i18n`` / ``textwidth``），
``commands/`` 与 ``ui/`` 都可以依赖它，谁也不欠谁。

**「条目」是什么**：一条评论，或它展开后的每一条回复。
评论页的光标（``app.cm_sel``）是**条目下标**，不是行号 ——
点赞和楼中楼都必须能回答「操作的是哪一条」，靠「视口第一行属于谁」去猜是猜不准的
（一条长评论折成七八行）。
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from ..ansi import wrap_display
from ..client import ApiError, friendly_code_message
from ..i18n import t
from ..textwidth import slice_disp

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

#: 楼中楼每页取多少条回复
FLOOR_PAGE = 20


# --------------------------------------------------------------------------
# 小工具：把评论对象里的字段取成能直接显示的样子
# --------------------------------------------------------------------------

def _int(value: Any, default: int = 0) -> int:
    """把接口给的「数字」取成 int；脏数据（字符串 / None / 列表）一律回落到默认值。

    评论接口是**别人的服务端**，字段类型不保证 —— 渲染层不许因为一个 ``"很多"`` 崩掉。
    """
    try:
        return int(value)          # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _nickname(c: Dict[str, Any]) -> str:
    return str(((c.get("user") or {}).get("nickname")) or t('匿名'))


def _ip_location(c: Dict[str, Any]) -> str:
    loc = c.get("ipLocation")
    if isinstance(loc, dict):          # ipLocation 是 {ip, location} 结构
        return str(loc.get("location") or "").strip()
    return str(loc or "").strip()


def _date(c: Dict[str, Any]) -> str:
    ts = _int(c.get("time"))
    if not ts:
        return ""
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts / 1000))
    except Exception:      # noqa: BLE001
        return ""


def _replied_to(c: Dict[str, Any]) -> str:
    """这条回复是回给谁的（昵称）；不是回复就返回空串。

    实测 ``beReplied`` 是**列表**，元素里是 ``user.nickname`` / ``content`` /
    ``beRepliedCommentId``（没有 ``commentId``）。
    """
    replied = c.get("beReplied")
    if not isinstance(replied, list) or not replied:
        return ""
    first = replied[0]
    if not isinstance(first, dict):
        return ""
    return str(((first.get("user") or {}).get("nickname")) or "").strip()


def _comment_id(c: Dict[str, Any]) -> int:
    return _int(c.get("commentId"))


# --------------------------------------------------------------------------
# 渲染
# --------------------------------------------------------------------------

def _block(app: Application, c: Dict[str, Any], *, number: int, width: int,
           indent: int, selected: bool, is_reply: bool) -> List[str]:
    """渲染一条评论（或一条回复）：标题行 + 折行内容 + 空行。"""
    theme = app.theme
    liked_count = _int(c.get("likedCount"))
    replies = _int(c.get("replyCount"))
    cid = _comment_id(c)

    marker = theme.paint("▍", "accent", "bold") if selected else " "
    if is_reply:
        head = marker + " " * indent + "└ " \
            + theme.paint(slice_disp(_nickname(c), 20), "info", "bold")
    else:
        head = marker + f"{number:>3}. " \
            + theme.paint(slice_disp(_nickname(c), 24), "info", "bold")

    # 已点赞的爱心换主题色：一眼能看出「这条我点过」
    heart_style = ("accent", "bold") if c.get("liked") else ("label",)
    head += theme.paint(f" ♥{liked_count}", *heart_style)

    if is_reply:
        who = _replied_to(c)
        if who:
            head += theme.paint(t(' 回复@{name}', name=slice_disp(who, 16)), "muted")
    elif replies:
        head += theme.paint(t(' 回复{replies}', replies=replies), "muted")
        if cid in app.cm_expanded:
            head += theme.paint(t('（s 收起）'), "muted")

    date = _date(c)
    if date:
        head += theme.paint(f"  {date}", "muted")
    ip = _ip_location(c)
    if ip:
        head += theme.paint(
            t(' 来自{_slice_disp_ip__10_}', _slice_disp_ip__10_=slice_disp(ip, 10)),
            "muted")

    lines = [head]
    pad = " " * (indent + 5)
    for wrapped in wrap_display(str(c.get("content") or ""), max(10, width - indent - 5)):
        lines.append(pad + wrapped if wrapped else "")
    lines.append("")
    return lines


def _floor_tail(app: Application, st: Dict[str, Any], indent: int) -> List[str]:
    """展开的楼中楼末尾那一行：加载中 / 失败 / 还有更多 / 已到底。"""
    pad = " " * (indent + 5)
    items = st.get("items") or []
    total = _int(st.get("total"))
    if st.get("loading"):
        return [pad + t('加载回复中…'), ""]
    if st.get("error"):
        return [pad + t('回复加载失败，按 s 重试'), ""]
    if st.get("more"):
        rest = max(1, total - len(items)) if total else 1
        return [pad + t('还有 {n} 条回复，按 l 继续', n=rest), ""]
    return [pad + t('已显示全部 {n} 条回复', n=len(items)), ""]


def comment_view(app: Application) -> Tuple[List[str], List[Dict[str, Any]]]:
    """把评论页渲染成行，并给出**条目表**。

    返回 ``(lines, entries)``，``entries`` 里每一项是::

        {"comment": 评论对象, "parent": 父评论 id（顶层评论为 0）,
         "start": 起始行, "end": 结束行, "kind": "comment" | "reply",
         "index": 条目下标}

    展开后的每条回复**也是一个条目** —— 光标能落上去，于是回复也能点赞、也能被回复。
    """
    width = max(30, app.output_width - 4)
    lines: List[str] = []
    entries: List[Dict[str, Any]] = []
    index = 0
    for i, c in enumerate(app.cm_comments):
        cid = _comment_id(c)
        start = len(lines)
        lines.extend(_block(app, c, number=i + 1, width=width, indent=0,
                            selected=(index == app.cm_sel), is_reply=False))
        entries.append({"comment": c, "parent": 0, "start": start,
                        "end": len(lines), "kind": "comment", "index": index})
        index += 1
        if cid and cid in app.cm_expanded:
            st = app.cm_replies.get(cid) or {}
            for r in (st.get("items") or []):
                start = len(lines)
                lines.extend(_block(app, r, number=0, width=width, indent=4,
                                    selected=(index == app.cm_sel), is_reply=True))
                entries.append({"comment": r, "parent": cid, "start": start,
                                "end": len(lines), "kind": "reply", "index": index})
                index += 1
            lines.extend(_floor_tail(app, st, 4))
    return lines, entries


def comment_page_lines(app: Application) -> List[str]:
    """只要渲染好的行（兼容旧调用）。"""
    return comment_view(app)[0]


# --------------------------------------------------------------------------
# 光标
# --------------------------------------------------------------------------

def entry_count(app: Application) -> int:
    """条目总数（评论 + 已展开的回复），**不渲染**。

    渲染前得先把 ``cm_sel`` 夹回合法范围，而渲染本身又依赖 ``cm_sel`` ——
    用这个便宜的计数先夹一次，就不必为了夹范围多渲染一遍。
    """
    total = len(app.cm_comments)
    for c in app.cm_comments:
        cid = _comment_id(c)
        if cid and cid in app.cm_expanded:
            total += len((app.cm_replies.get(cid) or {}).get("items") or [])
    return total


def current_entry(app: Application) -> Optional[Dict[str, Any]]:
    """当前选中的条目；没有评论时返回 ``None``。"""
    _lines, entries = comment_view(app)
    if not entries:
        return None
    idx = max(0, min(len(entries) - 1, int(app.cm_sel or 0)))
    app.cm_sel = idx
    return entries[idx]


def select_entry(app: Application, delta: int, page_rows: int) -> None:
    """把光标挪 ``delta`` 个条目，并让选中条目滚进视口。"""
    lines, entries = comment_view(app)
    if not entries:
        app.cm_sel = 0
        return
    app.cm_sel = max(0, min(len(entries) - 1, int(app.cm_sel or 0) + delta))
    entry = entries[app.cm_sel]
    start, end = int(entry["start"]), int(entry["end"])
    offset = int(app.cm_offset or 0)
    if start < offset:
        offset = start
    elif end > offset + page_rows:
        offset = max(0, end - page_rows)
    app.cm_offset = max(0, min(offset, max(0, len(lines) - 1)))


def _find_comment(app: Application, comment_id: int) -> Optional[Dict[str, Any]]:
    for c in app.cm_comments:
        if _comment_id(c) == comment_id:
            return c
    return None


# --------------------------------------------------------------------------
# 加载
# --------------------------------------------------------------------------

def load_replies(app: Application, parent_id: int, reset: bool = False) -> None:
    """加载（或续加载）某条评论的楼中楼回复。"""
    song = app.cm_song
    if not song:
        return
    st = app.cm_replies.setdefault(parent_id, {
        "items": [], "more": False, "time": -1, "loading": False,
        "total": 0, "error": "",
    })
    if st.get("loading"):
        return
    st["loading"] = True
    st["error"] = ""
    try:
        res = app.api.comment_floor(
            song.id, parent_id, limit=FLOOR_PAGE,
            time=-1 if reset else int(st.get("time") or -1))
    except ApiError as exc:
        st["loading"] = False
        st["error"] = exc.message
        app.cm_status = t('加载回复失败：{msg}', msg=exc.message)
        return
    except Exception as exc:      # noqa: BLE001
        st["loading"] = False
        st["error"] = str(exc)
        app.cm_status = t('加载回复失败：{exc}', exc=exc)
        return
    items = list(res.get("comments") or [])
    st["total"] = _int(res.get("total"))
    st["more"] = bool(res.get("more"))
    st["time"] = _int(res.get("time"))
    if reset:
        st["items"] = items
    else:
        known = {_comment_id(x) for x in (st.get("items") or [])}
        st["items"] = list(st.get("items") or []) + [
            x for x in items if _comment_id(x) not in known]
    st["loading"] = False
    app.cm_status = t('已显示全部 {n} 条回复', n=len(st["items"]))


def load_comments(app: Application, reset: bool = False) -> None:
    """加载（或续加载 / 刷新）评论。

    v2 接口的分页**不是 offset**：必须 ``page_no`` 递增 **并** 传上一页的 ``cursor``。
    ``reset=True`` 时从头再来，并把**当前展开着的楼中楼一起重载**（未展开的不请求）。
    """
    song = app.cm_song
    if not song:
        return
    app.cm_loading = True
    page_no = 1 if reset else int(app.cm_page_no or 1) + 1
    cursor = "0" if reset else str(app.cm_cursor or "0")
    try:
        res = app.api.comments(song.id, page_size=app.cm_page, page_no=page_no,
                               cursor=cursor, sort_type=app.cm_sort)
    except ApiError as exc:
        app.cm_loading = False
        app.cm_status = t('加载失败：{_exc_message}', _exc_message=exc.message)
        return
    except Exception as exc:      # noqa: BLE001
        app.cm_loading = False
        app.cm_status = t('加载失败：{exc}', exc=exc)
        return
    items = list(res.get("comments") or [])
    app.cm_total = _int(res.get("total"))
    app.cm_more = bool(res.get("more"))
    app.cm_cursor = str(res.get("cursor") or "")
    app.cm_page_no = page_no

    if reset:
        app.cm_comments = items
        app.cm_sel = 0
        app.cm_offset = 0
        # 刷新：把之前展开着的楼中楼重新拉一遍（父评论还在才拉）
        expanded = set(app.cm_expanded)
        app.cm_replies = {}
        app.cm_expanded = set()
        alive = {_comment_id(c) for c in items}
        for pid in sorted(expanded):
            if pid in alive:
                app.cm_expanded.add(pid)
                load_replies(app, pid, reset=True)
    else:
        app.cm_comments.extend(items)
    app.cm_loaded = len(app.cm_comments)
    app.cm_loading = False
    tail = t('（还有更多，按 l 继续）') if app.cm_more else t('（已到底）')
    app.cm_status = (t('已加载 {_len_app_cm_comments_}/{_app_cm_total} 条{tail}', _len_app_cm_comments_=len(app.cm_comments), _app_cm_total=app.cm_total, tail=tail))


# --------------------------------------------------------------------------
# 楼中楼（内联展开 / 收起）
# --------------------------------------------------------------------------

def toggle_floor(app: Application) -> None:
    """``s``：展开 / 收起当前条目所属的楼中楼。"""
    entry = current_entry(app)
    if not entry:
        app.cm_status = t('没有可展开的评论')
        return
    c = entry["comment"]
    parent_id = int(entry["parent"] or _comment_id(c))
    parent = _find_comment(app, parent_id)
    if parent is None:
        app.cm_status = t('没有可展开的评论')
        return

    if parent_id in app.cm_expanded:
        app.cm_expanded.discard(parent_id)
        app.cm_status = t('已收起回复')
        current_entry(app)          # 光标可能落在被收起的回复上 → 夹回父评论
        return

    st = app.cm_replies.get(parent_id) or {}
    if int(parent.get("replyCount") or 0) <= 0 and not (st.get("items") or []):
        app.cm_status = t('这条评论没有回复')
        return

    app.cm_expanded.add(parent_id)
    if not (st.get("items") or []) and not st.get("loading"):
        app.cm_status = t('正在加载回复…')
        app.run_job(t('加载回复'), lambda: load_replies(app, parent_id, reset=True))
    else:
        app.cm_status = t('已展开 {n} 条回复', n=len(st.get("items") or []))


def load_more_comments(app: Application) -> None:
    """加载更多**评论**（``Enter`` 永远是它，语义不变）。"""
    if app.cm_loading:
        app.cm_status = t('正在加载评论…')
        return
    if not app.cm_more:
        app.cm_status = t('已到底了（r 可刷新）')
        return
    app.cm_status = t('正在加载更多评论…')
    app.run_job(t('加载评论'), lambda: load_comments(app, reset=False))


def load_more(app: Application) -> None:
    """``l``：加载更多 —— 光标在展开块内加载更多**回复**，否则加载更多**评论**。"""
    entry = current_entry(app)
    parent_id = 0
    if entry:
        if entry["kind"] == "reply":
            parent_id = int(entry["parent"] or 0)
        else:
            cid = _comment_id(entry["comment"])
            if cid and cid in app.cm_expanded:
                parent_id = cid

    if parent_id:
        st = app.cm_replies.get(parent_id) or {}
        if st.get("loading"):
            app.cm_status = t('正在加载回复…')
            return
        if not st.get("more"):
            app.cm_status = t('这层楼中楼已到底（s 收起）')
            return
        app.cm_status = t('正在加载更多回复…')
        app.run_job(t('加载回复'), lambda: load_replies(app, parent_id, reset=False))
        return

    load_more_comments(app)


# --------------------------------------------------------------------------
# 点赞
# --------------------------------------------------------------------------

def _rollback_like(c: Dict[str, Any], liked: bool, count: int) -> None:
    c["liked"] = liked
    c["likedCount"] = count


def toggle_comment_like(app: Application) -> None:
    """``v``：给当前条目点赞 / 取消点赞（需登录）。

    **乐观更新**：先在本地翻转 ``liked`` / ``likedCount``，失败再回滚 ——
    评论接口不便宜，不值得为了一个爱心整页刷新（还会丢滚动位置与展开状态）。
    """
    entry = current_entry(app)
    if not entry:
        app.cm_status = t('没有可点赞的评论')
        return
    c = entry["comment"]
    cid = _comment_id(c)
    if not cid:
        app.cm_status = t('没有可点赞的评论')
        return
    if not app.api.logged_in:
        app.cm_status = t('点赞需要登录：login qr / login sms / login cookie')
        return
    song = app.cm_song
    if not song:
        return

    before_liked = bool(c.get("liked"))
    before_count = _int(c.get("likedCount"))
    target = not before_liked
    c["liked"] = target
    c["likedCount"] = max(0, before_count + (1 if target else -1))
    app.cm_status = t('正在点赞…') if target else t('正在取消点赞…')

    def work() -> None:
        try:
            app.api.like_comment(song.id, cid, like=target)
        except ApiError as exc:
            _rollback_like(c, before_liked, before_count)
            app.cm_status = t('点赞失败：{msg}', msg=exc.message)
            return
        except Exception as exc:      # noqa: BLE001
            _rollback_like(c, before_liked, before_count)
            app.cm_status = t('点赞失败：{exc}', exc=exc)
            return
        app.cm_status = t('已点赞 ✓') if target else t('已取消点赞 ✓')

    app.run_job(t('点赞评论'), work)


# --------------------------------------------------------------------------
# 发表 / 回复
# --------------------------------------------------------------------------

def send_comment(app: Application) -> None:
    """发表当前输入框里的内容（``cm_reply_to`` 非 0 时是回复）。"""
    text = app.cm_input.strip()
    reply_to = int(app.cm_reply_to or 0)
    reply_parent = int(app.cm_reply_parent or 0)
    app.cm_input = ""
    app.cm_composing = False
    app.cm_reply_to = 0
    app.cm_reply_parent = 0
    app.cm_reply_name = ""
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
    app.cm_status = t('正在回复…') if reply_to else t('正在发表评论…')

    def work() -> None:
        try:
            res = app.api.post_comment(song.id, text, reply_to=reply_to or None)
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
        if reply_to:
            # 回复成功后把所属楼中楼展开并重载，新回复才看得见
            parent_id = reply_parent or reply_to
            app.cm_expanded.add(parent_id)
            load_replies(app, parent_id, reset=True)
            app.cm_status = t('已回复 ✓')
            return
        app.cm_status = t('已发表 ✓ 正在刷新列表…')
        load_comments(app, reset=True)

    app.run_job(t('发表评论'), work)
