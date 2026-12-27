#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「正在…」提示（P2-9）的回归测试。

背景：``app.busy`` 被写了二十多处（命令层 + 后台任务线程），
却**没有任何界面读它** —— 用户搜索 / 下载 / 读歌单时完全看不到程序在忙什么。

这一轮把它真正接上：

* ``app.busy`` 收进 property（加锁 + 值变化时通知界面）；
* TUI 把提示贴在命令行右端（``⟳ 下载「…」…``）；
* 同步命令（search / pl / comment）结束或抛异常都要把提示收掉，
  不许留下「永远在忙」的假提示；
* 后台任务收尾时，只有队列里**没有别的任务**了才清提示。
"""
from __future__ import annotations

import threading
import time

import pytest

from ncm_player.ansi import ansi_width
from ncm_player.models import ResultSet, Song
from ncm_player.theme import strip_ansi


def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


def _make_ui():
    from ncm_player.ui.terminal import TerminalUI

    app = _make_app()
    return app, TerminalUI(app)


def _wait_until(predicate, timeout=5.0):
    """等条件成立（后台任务收尾是异步的）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class _FakeApi:
    """只实现本组用例用到的接口。"""

    def __init__(self, fail=False):
        self.fail = fail

    def search(self, keyword, kind, limit=30, offset=0):
        if self.fail:
            raise RuntimeError("网络炸了")
        return ResultSet(kind="song", items=[], total=0, page=1, query=keyword)

    def playlist_tracks(self, pid):
        if self.fail:
            raise RuntimeError("网络炸了")
        return {"name": "假歌单"}, []

    def comments(self, song_id, page_size=20, page_no=1, cursor="0", sort_type=99):
        if self.fail:
            raise RuntimeError("网络炸了")
        return {"comments": [], "total": 0, "more": False, "cursor": ""}


# --------------------------------------------------------------------------
# 属性本身
# --------------------------------------------------------------------------

def test_busy_can_be_written_and_read():
    app = _make_app()
    assert app.busy == ""
    app.busy = "下载中"
    assert app.busy == "下载中"
    app.busy = ""
    assert app.busy == ""


def test_listener_is_notified_when_busy_changes():
    app = _make_app()
    seen = []
    app.set_busy_listener(seen.append)
    app.busy = "搜索中"
    app.busy = ""
    assert seen == ["搜索中", ""]


def test_listener_is_not_called_when_text_does_not_change():
    """值没变就不通知：界面不必为同一个提示重画一遍。"""
    app = _make_app()
    seen = []
    app.set_busy_listener(seen.append)
    app.busy = "同一个"
    app.busy = "同一个"
    assert seen == ["同一个"]


# --------------------------------------------------------------------------
# 界面：提示真的画出来了（P2-9 的正身）
# --------------------------------------------------------------------------

def test_prompt_line_shows_busy_hint():
    app, ui = _make_ui()
    assert "⟳" not in strip_ansi(ui._prompt_line(80))

    app.busy = "下载「稻香」…"
    line = ui._prompt_line(80)
    assert "⟳" in strip_ansi(line)
    assert "下载「稻香」…" in strip_ansi(line)


def test_busy_hint_is_truncated_by_display_width():
    """中文是全角字符：提示必须按**列宽**截断，不能按字符数截。"""
    app, ui = _make_ui()
    app.busy = "下载中" * 40
    line = ui._prompt_line(40)
    assert ansi_width(line) <= 39, "提示超出终端宽度会把命令行顶出画面"


def test_busy_hint_is_dropped_when_the_terminal_is_too_narrow():
    """太窄就不显示提示 —— 不能把命令行挤没。"""
    app, ui = _make_ui()
    app.busy = "下载中"
    line = ui._prompt_line(8)
    assert "⟳" not in strip_ansi(line)
    assert ansi_width(line) <= 7


def test_tui_repaints_right_away_when_busy_changes():
    """提示一变，界面立刻重画 —— 同步命令接下来的阻塞请求期间，
    那一帧是用户唯一能看到的反馈。"""
    app, ui = _make_ui()
    ui.render(force=True)
    # 提示贴在**命令行**那一行（倒数第二行；最后一行是快捷键栏）
    assert "⟳" not in strip_ansi(ui.prev_frame[-2])

    app.busy = "搜索「稻香」…"
    assert "搜索「稻香」…" in strip_ansi(ui.prev_frame[-2])


def test_frame_carries_the_busy_hint():
    app, ui = _make_ui()
    app.busy = "下载中"
    frame = ui.build_frame()
    assert "下载中" in strip_ansi(frame[-2])


# --------------------------------------------------------------------------
# 后台任务：提示的生命周期
# --------------------------------------------------------------------------

def test_background_job_clears_busy_when_it_finishes():
    app = _make_app()
    ran = threading.Event()

    def job():
        app.busy = "下载中"
        ran.set()

    app.run_job("下载", job)
    assert ran.wait(5)
    assert _wait_until(lambda: app.busy == ""), "任务结束后提示必须收掉"


def test_an_earlier_job_must_not_clear_the_hint_of_a_pending_one():
    """队列里还排着任务时，先完成的那个不许把提示顺手清掉。"""
    app = _make_app()
    first_started = threading.Event()
    release_first = threading.Event()
    second_started = threading.Event()
    release_second = threading.Event()

    def first():
        app.busy = "第一个任务"
        first_started.set()
        release_first.wait(5)

    def second():
        second_started.set()
        release_second.wait(5)

    app.run_job("一", first)
    assert first_started.wait(5)
    app.run_job("二", second)

    release_first.set()
    assert second_started.wait(5)
    assert app.busy == "第一个任务", "后面还有任务在排队，提示不该被清掉"

    release_second.set()
    assert _wait_until(lambda: app.busy == "")


# --------------------------------------------------------------------------
# 同步命令：结束 / 抛异常都要把提示收掉
# --------------------------------------------------------------------------

def test_search_clears_busy_afterwards():
    from ncm_player.commands.search import cmd_search

    app = _make_app()
    app.api = _FakeApi()
    cmd_search(app, ["稻香"], "search 稻香")
    assert app.busy == "", "搜索结束后提示必须收掉，否则界面永远显示「正在搜索」"


def test_search_clears_busy_when_the_api_fails():
    from ncm_player.commands.search import cmd_search

    app = _make_app()
    app.api = _FakeApi(fail=True)
    with pytest.raises(RuntimeError):
        cmd_search(app, ["稻香"], "search 稻香")
    assert app.busy == "", "请求失败也要把提示收掉"


def test_open_playlist_clears_busy_afterwards():
    from ncm_player.commands.discover import cmd_pl

    app = _make_app()
    app.api = _FakeApi()
    cmd_pl(app, ["123456789"], "pl 123456789")
    assert app.busy == "", "读歌单结束后提示必须收掉"


def test_open_playlist_clears_busy_when_the_api_fails():
    from ncm_player.commands.discover import cmd_pl

    app = _make_app()
    app.api = _FakeApi(fail=True)
    with pytest.raises(RuntimeError):
        cmd_pl(app, ["123456789"], "pl 123456789")
    assert app.busy == ""


def test_plain_comment_loading_clears_busy_afterwards():
    from ncm_player.commands.comment import print_comments_plain

    app = _make_app()
    app.api = _FakeApi()
    song = Song(id=1, name="稻香", artists=["周杰伦"])
    print_comments_plain(app, song)
    assert app.busy == "", "评论加载结束后提示必须收掉"
