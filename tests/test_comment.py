#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""评论页业务逻辑测试（v1.0.9：条目光标 / 点赞 / 楼中楼 / 回复）。

这些用例只碰 ``ncm_player/ui/comment.py`` —— 用一个**假 app + 假音源**，
不发任何网络请求。渲染相关的断言只看**结构**（条目表、行数、字段），
文案一律用 ``t()`` 现取，避免受当前语言影响。
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from ncm_player.client import ApiError
from ncm_player.i18n import t
from ncm_player.ui.comment import (
    comment_view,
    current_entry,
    entry_count,
    load_comments,
    load_more,
    load_replies,
    select_entry,
    send_comment,
    toggle_comment_like,
    toggle_floor,
)

# --------------------------------------------------------------------------
# 假 app / 假音源
# --------------------------------------------------------------------------

class _FakeTheme:
    """不上色的主题：渲染结果里只有纯文本，断言好写。"""

    enabled = False

    def paint(self, text: str, *styles: str) -> str:
        return text


class _FakeApi:
    def __init__(self) -> None:
        self.logged_in = True
        self.calls: List[str] = []
        self.comment_pages: List[Dict[str, Any]] = []
        self.floor_pages: List[Dict[str, Any]] = []
        self.like_error: Any = None
        self.post_reply: Dict[str, Any] = {"code": 200}

    # -- 音源接口 ------------------------------------------------------
    def comments(self, song_id, page_size=20, page_no=1, cursor="0", sort_type=99):
        self.calls.append("comments")
        if not self.comment_pages:
            return {"comments": [], "total": 0, "more": False, "cursor": ""}
        page = self.comment_pages.pop(0)
        if isinstance(page, Exception):
            raise page
        return page

    def comment_floor(self, song_id, parent_comment_id, limit=20, time=-1):
        self.calls.append("floor:%d:%d" % (parent_comment_id, time))
        if not self.floor_pages:
            return {"comments": [], "total": 0, "more": False, "time": 0}
        page = self.floor_pages.pop(0)
        if isinstance(page, Exception):
            raise page
        return page

    def like_comment(self, song_id, comment_id, like=True):
        self.calls.append("like:%d:%s" % (comment_id, like))
        if self.like_error is not None:
            raise self.like_error

    def post_comment(self, song_id, content, reply_to=None):
        self.calls.append("post:%s:%s" % (content, reply_to))
        return self.post_reply


class _FakeApp:
    def __init__(self) -> None:
        self.theme = _FakeTheme()
        self.output_width = 80
        self.api = _FakeApi()
        self.cm_song = SimpleNamespace(id=186016, name="晴天", artist="周杰伦")
        self.cm_comments: List[Dict[str, Any]] = []
        self.cm_total = 0
        self.cm_loaded = 0
        self.cm_more = False
        self.cm_loading = False
        self.cm_offset = 0
        self.cm_page = 20
        self.cm_composing = False
        self.cm_input = ""
        self.cm_status = ""
        self.cm_sel = 0
        self.cm_cursor = ""
        self.cm_page_no = 1
        self.cm_sort = 99
        self.cm_replies: Dict[int, Dict[str, Any]] = {}
        self.cm_expanded = set()
        self.cm_reply_to = 0
        self.cm_reply_parent = 0
        self.cm_reply_name = ""
        self.jobs: List[str] = []

    def run_job(self, name: str, fn) -> None:
        """测试里同步跑完，省掉线程。"""
        self.jobs.append(name)
        fn()


def _comment(cid: int, text: str = "内容", name: str = "甲", **extra):
    c = {"commentId": cid, "content": text, "user": {"nickname": name},
         "likedCount": 3, "liked": False, "replyCount": 0, "time": 0}
    c.update(extra)
    return c


def _reply(cid: int, parent: int, text: str = "回复内容", name: str = "乙",
           replied_to: str = ""):
    c = _comment(cid, text, name, parentCommentId=parent)
    if replied_to:
        c["beReplied"] = [{"user": {"nickname": replied_to}, "content": "被回复的话",
                           "beRepliedCommentId": parent}]
    return c


# --------------------------------------------------------------------------
# 条目光标
# --------------------------------------------------------------------------

def test_the_view_lists_one_entry_per_comment():
    app = _FakeApp()
    app.cm_comments = [_comment(1), _comment(2)]

    lines, entries = comment_view(app)

    assert [e["kind"] for e in entries] == ["comment", "comment"]
    assert entries[0]["start"] == 0
    assert entries[0]["end"] <= entries[1]["start"]
    assert entries[-1]["end"] <= len(lines)
    assert entry_count(app) == 2


def test_the_selected_entry_is_marked_in_the_rendered_lines():
    app = _FakeApp()
    app.cm_comments = [_comment(1), _comment(2)]
    app.cm_sel = 1

    lines, entries = comment_view(app)

    assert "▍" not in lines[entries[0]["start"]]
    assert "▍" in lines[entries[1]["start"]]


def test_moving_the_cursor_keeps_the_selected_entry_in_view():
    app = _FakeApp()
    app.cm_comments = [_comment(i, "很长的一条评论" * 6) for i in range(1, 6)]
    app.cm_sel = 0
    app.cm_offset = 0

    select_entry(app, +3, page_rows=6)
    lines, entries = comment_view(app)
    entry = entries[app.cm_sel]

    assert app.cm_sel == 3
    assert app.cm_offset <= entry["start"], "选中条目不该在视口上方之外"
    assert entry["start"] < app.cm_offset + 6, "选中条目应当落在视口里"


def test_the_cursor_is_clamped_at_both_ends():
    app = _FakeApp()
    app.cm_comments = [_comment(1), _comment(2)]

    select_entry(app, -5, page_rows=10)
    assert app.cm_sel == 0
    select_entry(app, +5, page_rows=10)
    assert app.cm_sel == 1


def test_current_entry_is_none_without_comments():
    app = _FakeApp()
    assert current_entry(app) is None


# --------------------------------------------------------------------------
# 主列表（v2 分页）
# --------------------------------------------------------------------------

def test_loading_more_comments_sends_the_next_page_no_and_cursor():
    app = _FakeApp()
    app.api.comment_pages = [
        {"comments": [_comment(1)], "total": 9, "more": True, "cursor": "c1"},
        {"comments": [_comment(2)], "total": 9, "more": False, "cursor": "c2"},
    ]

    load_comments(app, reset=True)
    assert app.cm_page_no == 1
    assert app.cm_cursor == "c1"
    assert app.cm_more is True

    load_comments(app, reset=False)
    assert app.cm_page_no == 2, "续加载必须递增页号"
    assert app.cm_cursor == "c2"
    assert [c["commentId"] for c in app.cm_comments] == [1, 2]
    assert app.cm_loaded == 2


def test_a_failed_page_keeps_the_status_and_does_not_clear_the_list():
    app = _FakeApp()
    app.cm_comments = [_comment(1)]
    app.api.comment_pages = [ApiError("限流了")]

    load_comments(app, reset=False)

    assert app.cm_status == t('加载失败：{_exc_message}', _exc_message="限流了")
    assert [c["commentId"] for c in app.cm_comments] == [1]
    assert app.cm_loading is False


# --------------------------------------------------------------------------
# 楼中楼（内联展开）
# --------------------------------------------------------------------------

def test_expanding_a_comment_turns_its_replies_into_entries():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=2)]
    app.api.floor_pages = [{
        "comments": [_reply(11, 1, replied_to="甲"), _reply(12, 1)],
        "total": 2, "more": False, "time": 100,
    }]

    toggle_floor(app)

    assert 1 in app.cm_expanded
    lines, entries = comment_view(app)
    assert [e["kind"] for e in entries] == ["comment", "reply", "reply"]
    assert entries[1]["parent"] == 1
    assert entry_count(app) == 3
    head = lines[entries[1]["start"]]
    assert t(' 回复@{name}', name="甲") in head, "被回复者应当标出来：%r" % head


def test_collapsing_hides_the_replies_but_keeps_them_cached():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=1)]
    app.api.floor_pages = [{"comments": [_reply(11, 1)], "total": 1,
                            "more": False, "time": 100}]

    toggle_floor(app)                      # 展开（发一次请求）
    calls_after_expand = list(app.api.calls)
    toggle_floor(app)                      # 收起

    assert app.cm_expanded == set()
    assert entry_count(app) == 1
    assert app.api.calls == calls_after_expand, "收起不该再发请求"

    toggle_floor(app)                      # 再展开：走缓存
    assert entry_count(app) == 2
    assert app.api.calls == calls_after_expand, "有缓存时不该重新请求"


def test_a_comment_without_replies_is_never_requested():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=0)]

    toggle_floor(app)

    assert app.cm_expanded == set()
    assert app.api.calls == [], "没有回复就不该发请求"
    assert app.cm_status == t('这条评论没有回复')


def test_loading_more_replies_uses_the_time_cursor():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=5)]
    app.api.floor_pages = [
        {"comments": [_reply(11, 1)], "total": 5, "more": True, "time": 555},
        {"comments": [_reply(12, 1)], "total": 5, "more": False, "time": 666},
    ]

    toggle_floor(app)                      # 第一页
    app.cm_sel = 1                         # 光标落在回复上
    load_more(app)                         # l → 更多回复

    assert app.api.calls[-1] == "floor:1:555", "第二页必须带上一页的 time 游标"
    assert [r["commentId"] for r in app.cm_replies[1]["items"]] == [11, 12]


def test_l_loads_more_comments_when_the_cursor_is_outside_a_floor():
    app = _FakeApp()
    app.cm_comments = [_comment(1), _comment(2)]
    app.cm_more = True
    app.api.comment_pages = [{"comments": [_comment(3)], "total": 3,
                              "more": False, "cursor": ""}]
    app.cm_sel = 0

    load_more(app)

    assert app.api.calls == ["comments"], "光标不在展开块内 → 加载更多评论"
    assert [c["commentId"] for c in app.cm_comments] == [1, 2, 3]


def test_a_failed_floor_is_not_cached_and_can_be_retried():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=1)]
    app.api.floor_pages = [
        ApiError("限流了"),
        {"comments": [_reply(11, 1)], "total": 1, "more": False, "time": 1},
    ]

    toggle_floor(app)
    assert app.cm_replies[1]["error"] == "限流了"
    assert app.cm_replies[1]["items"] == []
    assert entry_count(app) == 1, "失败的楼中楼不该留下半个条目"

    toggle_floor(app)                      # 收起
    toggle_floor(app)                      # 再展开 = 重试
    assert app.cm_replies[1]["items"], "重试应当真的把回复拉回来"


def test_refreshing_reloads_the_expanded_floors_and_drops_the_rest():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=1), _comment(2, replyCount=1)]
    app.api.floor_pages = [
        {"comments": [_reply(11, 1)], "total": 1, "more": False, "time": 1},
    ]
    toggle_floor(app)                      # 展开 1 号
    app.cm_expanded.add(2)                 # 假装 2 号也展开过但没数据
    app.cm_replies[2] = {"items": [_reply(21, 2)], "more": False, "time": 1,
                         "loading": False, "total": 1, "error": ""}
    app.api.floor_pages = [
        {"comments": [_reply(111, 1)], "total": 1, "more": False, "time": 2},
    ]
    app.api.comment_pages = [
        {"comments": [_comment(1, replyCount=1), _comment(2, replyCount=1)],
         "total": 2, "more": False, "cursor": ""},
    ]

    load_comments(app, reset=True)

    assert app.cm_expanded == {1, 2}, "父评论还在就继续展开"
    assert [r["commentId"] for r in app.cm_replies[1]["items"]] == [111], \
        "展开着的楼中楼应当重载"
    assert app.cm_replies[2]["items"] == [], "没展开过的不该留旧数据"


def test_refreshing_drops_a_floor_whose_parent_is_gone():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=1)]
    app.api.floor_pages = [{"comments": [_reply(11, 1)], "total": 1,
                            "more": False, "time": 1}]
    toggle_floor(app)
    app.api.comment_pages = [{"comments": [_comment(9)], "total": 1,
                              "more": False, "cursor": ""}]

    load_comments(app, reset=True)

    assert app.cm_expanded == set()
    assert app.cm_replies == {}


# --------------------------------------------------------------------------
# 点赞
# --------------------------------------------------------------------------

def test_liking_is_optimistic_and_rolls_back_on_failure():
    app = _FakeApp()
    app.cm_comments = [_comment(1, likedCount=3, liked=False)]
    app.api.like_error = ApiError("需要登录")

    toggle_comment_like(app)

    c = app.cm_comments[0]
    assert c["liked"] is False, "失败必须回滚"
    assert c["likedCount"] == 3, "失败必须回滚"
    assert app.cm_status == t('点赞失败：{msg}', msg="需要登录")


def test_liking_updates_the_local_state_on_success():
    app = _FakeApp()
    app.cm_comments = [_comment(1, likedCount=3, liked=False)]

    toggle_comment_like(app)
    c = app.cm_comments[0]
    assert (c["liked"], c["likedCount"]) == (True, 4)
    assert app.api.calls == ["like:1:True"]

    toggle_comment_like(app)               # 再按一次 = 取消点赞
    assert (c["liked"], c["likedCount"]) == (False, 3)
    assert app.api.calls[-1] == "like:1:False"


def test_liking_never_goes_below_zero():
    app = _FakeApp()
    app.cm_comments = [_comment(1, likedCount=0, liked=True)]

    toggle_comment_like(app)

    assert app.cm_comments[0]["likedCount"] == 0


def test_liking_requires_login_and_sends_nothing():
    app = _FakeApp()
    app.cm_comments = [_comment(1)]
    app.api.logged_in = False

    toggle_comment_like(app)

    assert app.api.calls == [], "未登录不该发请求"
    assert app.cm_status == t('点赞需要登录：login qr / login sms / login cookie')


def test_a_reply_can_be_liked_too():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=1)]
    app.api.floor_pages = [{"comments": [_reply(11, 1)], "total": 1,
                            "more": False, "time": 1}]
    toggle_floor(app)
    app.cm_sel = 1                          # 光标落在回复上

    toggle_comment_like(app)

    assert app.api.calls[-1] == "like:11:True"
    assert app.cm_replies[1]["items"][0]["liked"] is True


# --------------------------------------------------------------------------
# 发表 / 回复
# --------------------------------------------------------------------------

def test_replying_posts_to_the_selected_item_and_reloads_its_floor():
    app = _FakeApp()
    app.cm_comments = [_comment(1, replyCount=1)]
    app.cm_sel = 0
    app.cm_reply_to = 1
    app.cm_reply_parent = 1
    app.cm_composing = True
    app.cm_input = "  回一句  "
    app.api.floor_pages = [{"comments": [_reply(11, 1)], "total": 1,
                            "more": False, "time": 1}]

    send_comment(app)

    assert "post:回一句:1" in app.api.calls
    assert app.cm_composing is False
    assert app.cm_reply_to == 0, "发完要清掉回复目标"
    assert 1 in app.cm_expanded, "回复成功后应当把楼中楼展开"
    assert app.cm_replies[1]["items"], "回复成功后应当重载楼中楼"
    assert app.cm_status == t('已回复 ✓')


def test_posting_a_new_comment_reloads_the_main_list():
    app = _FakeApp()
    app.cm_comments = [_comment(1)]
    app.cm_reply_to = 0
    app.cm_composing = True
    app.cm_input = "新评论"
    app.api.comment_pages = [{"comments": [_comment(2)], "total": 1,
                              "more": False, "cursor": ""}]

    send_comment(app)

    assert "post:新评论:None" in app.api.calls
    assert [c["commentId"] for c in app.cm_comments] == [2]


def test_an_empty_comment_is_rejected_without_a_request():
    app = _FakeApp()
    app.cm_composing = True
    app.cm_input = "   "

    send_comment(app)

    assert app.api.calls == []
    assert app.cm_composing is False


def test_a_too_long_comment_is_rejected_without_a_request():
    app = _FakeApp()
    app.cm_composing = True
    app.cm_input = "字" * 301

    send_comment(app)

    assert app.api.calls == []


def test_posting_requires_login():
    app = _FakeApp()
    app.api.logged_in = False
    app.cm_composing = True
    app.cm_input = "写点啥"

    send_comment(app)

    assert app.api.calls == []


def test_a_rejected_post_reports_the_server_message():
    app = _FakeApp()
    app.cm_composing = True
    app.cm_input = "写点啥"
    app.api.post_reply = {"code": 301, "message": "需要登录"}

    send_comment(app)

    assert app.cm_status.startswith(t('发表失败：'))


# --------------------------------------------------------------------------
# 健壮性：脏数据不许把评论页搞崩
# --------------------------------------------------------------------------

@pytest.mark.parametrize("dirty", [
    {},
    {"commentId": "不是数字", "content": None, "user": None},
    {"commentId": 1, "content": "正文", "beReplied": "不是列表",
     "ipLocation": "不是字典", "time": "不是时间"},
    {"commentId": 2, "content": "正文", "likedCount": "很多", "replyCount": None},
])
def test_the_view_survives_malformed_comments(dirty):
    app = _FakeApp()
    app.cm_comments = [dirty]

    lines, entries = comment_view(app)

    assert len(entries) == 1
    assert isinstance(lines, list)


def test_toggling_a_floor_without_comments_only_reports():
    app = _FakeApp()

    toggle_floor(app)

    assert app.cm_status == t('没有可展开的评论')
    assert app.api.calls == []
