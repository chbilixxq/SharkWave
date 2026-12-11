#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按键解析与「评论页退不出输入评论」的回归测试。

背景（见 CHANGELOG「修复」一节）：

* 孤立的 ESC 字节以前被 :func:`ncm_player.keys.parse_input` 直接丢掉，
  于是「按 Esc 取消」这类提示从来没生效过 —— 评论页进了发表输入态就退不出来；
* Windows 上 Ctrl-C 是在读键线程里 ``raise KeyboardInterrupt`` 抛出去的，
  线程一死整个程序就退出了。

这两条都在这里钉住。
"""
from __future__ import annotations

import sys
import types

import pytest

from ncm_player.keys import KeyEvent, flush_esc, parse_input

# -- parse_input ---------------------------------------------------------

def test_plain_char():
    events, rest = parse_input(b"a")
    assert [(e.kind, e.char) for e in events] == [("kind_char", "a")]
    assert rest == b""


def test_ctrl_c_is_a_key_event():
    """0x03 必须变成 ctrl-c 按键，而不是异常。"""
    events, rest = parse_input(b"\x03")
    assert [(e.kind, e.name) for e in events] == [("key", "ctrl-c")]
    assert rest == b""


def test_csi_arrow_up():
    events, rest = parse_input(b"\x1b[A")
    assert [(e.kind, e.name) for e in events] == [("key", "up")]
    assert rest == b""


def test_csi_arrow_down():
    events, rest = parse_input(b"\x1b[B")
    assert [(e.kind, e.name) for e in events] == [("key", "down")]
    assert rest == b""


def test_lone_esc_is_kept_pending():
    """末尾的孤立 ESC 不能被丢掉 —— 得留给上层按超时判定。"""
    events, rest = parse_input(b"\x1b")
    assert events == []
    assert rest == b"\x1b"


def test_lone_esc_after_other_keys_is_kept_pending():
    events, rest = parse_input(b"a\x1b")
    assert [(e.kind, e.char) for e in events] == [("kind_char", "a")]
    assert rest == b"\x1b"


def test_incomplete_csi_stays_pending():
    """半个 CSI 序列要留着跟下一批数据拼起来。"""
    events, rest = parse_input(b"\x1b[")
    assert events == []
    assert rest == b"\x1b["


def test_alt_combination_drops_only_the_esc():
    """Alt+x：ESC 被忽略，后面的字符照常进来（保持原有行为）。"""
    events, rest = parse_input(b"\x1bx")
    assert [(e.kind, e.char) for e in events] == [("kind_char", "x")]
    assert rest == b""


def test_multibyte_char_split_across_buffers():
    """半个 UTF-8 字符要留着等下一批。"""
    events, rest = parse_input("歌".encode("utf-8")[:2])
    assert events == []
    assert len(rest) == 2
    events, rest = parse_input(rest + "歌".encode("utf-8")[2:])
    assert [(e.kind, e.char) for e in events] == [("kind_char", "歌")]
    assert rest == b""


# -- flush_esc -----------------------------------------------------------

def test_flush_esc_turns_pending_esc_into_a_key():
    events, rest = flush_esc(b"\x1b")
    assert [(e.kind, e.name) for e in events] == [("key", "esc")]
    assert rest == b""


def test_flush_esc_ignores_other_buffers():
    events, rest = flush_esc(b"")
    assert events == []
    assert rest == b""

    events, rest = flush_esc(b"\x1b[")
    assert events == []
    assert rest == b"\x1b["


def test_esc_then_sequence_is_not_mistaken_for_the_esc_key():
    """超时之前来的后续字节说明那个 ESC 是序列前缀，不是 Esc 键。"""
    events, pending = parse_input(b"\x1b")
    assert pending == b"\x1b"
    events, pending = parse_input(pending + b"[A")
    assert [(e.kind, e.name) for e in events] == [("key", "up")]
    assert pending == b""


# -- Windows 控制台 -------------------------------------------------------

def _fake_msvcrt(monkeypatch, script):
    """装一个假的 msvcrt，按 script 依次吐出 getwch 的返回值。"""
    fake = types.ModuleType("msvcrt")
    state = {"i": 0}

    def kbhit():
        state["i"] += 1
        return state["i"] <= len(script)

    def getwch():
        return script[state["i"] - 1]

    fake.kbhit = kbhit
    fake.getwch = getwch
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    return fake


def test_winconsole_ctrl_c_is_a_chunk_not_an_exception(monkeypatch):
    """Windows 上 Ctrl-C 必须变成一个按键，不能在读键线程里抛异常。"""
    from ncm_player.ui import winconsole

    _fake_msvcrt(monkeypatch, ["\x03"])
    monkeypatch.setattr(winconsole, "IS_WINDOWS", True)

    chunks = winconsole.WinConsole().read_keys()
    assert chunks == ["\x03"]

    events, rest = parse_input("".join(chunks).encode("utf-8"))
    assert [(e.kind, e.name) for e in events] == [("key", "ctrl-c")]
    assert rest == b""


def test_winconsole_raw_mode_disables_processed_input(monkeypatch):
    """raw 模式要清掉 ENABLE_PROCESSED_INPUT，Ctrl-C 才会进输入缓冲区。"""
    from ncm_player.ui import winconsole

    modes = []
    fake = _fake_msvcrt(monkeypatch, [])
    fake.getmode = lambda fd: 0x0001 | 0x0002 | 0x0008   # PROCESSED|LINE|ECHO
    fake.setmode = lambda fd, mode: modes.append(mode)
    monkeypatch.setattr(winconsole, "IS_WINDOWS", True)

    assert winconsole.WinConsole().enter_raw() is True
    assert modes, "enter_raw 应当设置过控制台模式"
    assert modes[-1] & 0x0001 == 0, "ENABLE_PROCESSED_INPUT 必须被清掉"


# -- Windows 方向键：扫描码不能被吞 ----------------------------------------
#
# MSVCRT 读特殊键（方向键等）时先返回 '\x00' 或 '\xe0'，扫描码由**下一次**
# getwch() 给出 —— 它缓存在 CRT 内部，并不排在控制台输入队列里，所以
# msvcrt.kbhit() 看不到它。以前这里用 kbhit() 判断"还有没有下一个字符"，
# 一旦判定没有就 break，扫描码连同整个方向键被丢掉，表现就是
# "Windows 上上下键找不回历史命令"。

def _fake_msvcrt_split(monkeypatch, queue, buffered):
    """模拟真实 MSVCRT：控制台队列里是前缀字节，扫描码在 CRT 内部缓冲。

    ``kbhit()`` 只看得到 ``queue`` —— 和真机一致，看不到 ``buffered``。
    """
    fake = types.ModuleType("msvcrt")
    q = list(queue)
    buf = list(buffered)

    def kbhit():
        return bool(q)

    def getwch():
        if q:
            return q.pop(0)
        if buf:
            return buf.pop(0)
        raise OSError("no key available")

    fake.kbhit = kbhit
    fake.getwch = getwch
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    return fake


def test_winconsole_arrow_up_survives_crt_internal_scan_code(monkeypatch):
    """方向键的扫描码在 CRT 内部缓冲里，必须无条件读出来。"""
    from ncm_player.ui import winconsole

    _fake_msvcrt_split(monkeypatch, ["\xe0"], ["H"])   # H = 上
    monkeypatch.setattr(winconsole, "IS_WINDOWS", True)

    chunks = winconsole.WinConsole().read_keys()
    assert chunks == ["\x1b[A"]

    events, rest = parse_input("".join(chunks).encode("utf-8"))
    assert [(e.kind, e.name) for e in events] == [("key", "up")]
    assert rest == b""


def test_winconsole_arrow_down_survives_crt_internal_scan_code(monkeypatch):
    """下方向键同理 —— 它是"找回历史命令"里最常用的那个。"""
    from ncm_player.ui import winconsole

    _fake_msvcrt_split(monkeypatch, ["\xe0"], ["P"])   # P = 下
    monkeypatch.setattr(winconsole, "IS_WINDOWS", True)

    chunks = winconsole.WinConsole().read_keys()
    assert chunks == ["\x1b[B"]

    events, rest = parse_input("".join(chunks).encode("utf-8"))
    assert [(e.kind, e.name) for e in events] == [("key", "down")]
    assert rest == b""


def test_winconsole_unknown_scan_code_is_dropped_not_emptied(monkeypatch):
    """没收录的扫描码直接丢掉，但不许塞空串（空串等于静默吞键）。"""
    from ncm_player.ui import winconsole

    _fake_msvcrt_split(monkeypatch, ["\xe0"], ["\x01"])
    monkeypatch.setattr(winconsole, "IS_WINDOWS", True)

    chunks = winconsole.WinConsole().read_keys()
    assert chunks == []
    assert "" not in chunks


def test_winconsole_normal_char_still_works(monkeypatch):
    """普通字符不受影响。"""
    from ncm_player.ui import winconsole

    _fake_msvcrt_split(monkeypatch, ["a", "b"], [])
    monkeypatch.setattr(winconsole, "IS_WINDOWS", True)

    assert winconsole.WinConsole().read_keys() == ["a", "b"]


def test_winconsole_input_record_layout_matches_windows_sdk():
    """INPUT_RECORD / KEY_EVENT_RECORD 的内存布局必须与 Windows SDK 一致。

    字段类型必须用定宽的 ctypes 类型：``wintypes.BOOL`` / ``DWORD`` 在
    LP64 平台（Linux）上是 8 字节的 ``c_long``，排出来的偏移和 Windows
    那边对不上，``PeekConsoleInput`` 读出来的就是乱码。
    """
    import ctypes

    from ncm_player.ui import winconsole

    assert ctypes.sizeof(winconsole._InputRecord) == 20
    assert winconsole._InputRecord.Event.offset == 4
    assert ctypes.sizeof(winconsole._KeyEventRecord) == 16
    assert winconsole._InputRecord.EventType.offset == 0
    assert winconsole._KeyEventRecord.bKeyDown.offset == 0


# -- 评论页：进了发表输入态要能退出来 --------------------------------------

def _make_ui():
    from ncm_player.app import Application
    from ncm_player.ui.terminal import TerminalUI

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    app = Application(args)
    return app, TerminalUI(app)


def test_comment_compose_can_be_cancelled_with_esc():
    """评论页按 Esc 取消输入 —— 这正是原来退不出来的那个洞。"""
    app, ui = _make_ui()
    app.cm_active = True
    app.cm_composing = True
    app.cm_input = "写了一半"

    ui.handle_events([KeyEvent("kind_char", char="写")])
    assert app.cm_input == "写了一半写"

    ui.handle_events([KeyEvent("key", name="esc")])
    assert app.cm_composing is False
    assert app.cm_input == ""


def test_comment_compose_can_be_cancelled_with_ctrl_c():
    app, ui = _make_ui()
    app.cm_active = True
    app.cm_composing = True
    app.cm_input = "写了一半"

    ui.handle_events([KeyEvent("key", name="ctrl-c")])
    assert app.cm_composing is False
    assert app.cm_input == ""


def test_comment_compose_keeps_typing_normal_text():
    """字母 q 是评论正文的一部分，不能被当成「退出」。"""
    app, ui = _make_ui()
    app.cm_active = True
    app.cm_composing = True
    app.cm_input = ""

    for ch in "quality":
        ui.handle_events([KeyEvent("kind_char", char=ch)])
    assert app.cm_input == "quality"
    assert app.cm_composing is True


@pytest.mark.parametrize("name", ["esc", "ctrl-c"])
def test_other_fullscreen_views_accept_esc(name):
    """浏览模式 / 二维码视图 / 密码输入本来就写了要认 esc，现在真的认了。"""
    app, ui = _make_ui()

    app.browse = True
    ui.handle_events([KeyEvent("key", name=name)])
    assert app.browse is False

    app.qr_active = True
    ui.handle_events([KeyEvent("key", name=name)])
    assert app.qr_active is False

    app.secret_active = True
    app.secret_buf = "abc"
    ui.handle_events([KeyEvent("key", name=name)])
    assert app.secret_active is False
    assert app.secret_buf == ""
