#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上下键找回历史命令的回归测试。

背景（见 CHANGELOG「修复」一节）：

* 长输出会自动切入全屏浏览视图，浏览视图以前把上下键吃掉用来翻行，
  于是用户进入浏览之后就再也按不上键找回历史命令了。
* 现在上下键（含 Ctrl-P / Ctrl-N）在任何界面下都只做一件事：找回历史命令。
  浏览视图里的翻页改用 j/k、PgUp/PgDn、空格、g/G。
* 另外，输入了字符之后历史位置要重置（像 shell 一样），否则打完字再按
  上键会跳到很早之前的历史。
"""
from __future__ import annotations

from ncm_player.keys import KeyEvent


def _make_ui(history=None):
    from ncm_player.app import Application
    from ncm_player.ui.terminal import TerminalUI

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    app = Application(args)
    ui = TerminalUI(app)
    if history is not None:
        ui.history = list(history)
    return app, ui


# -- 提示符下 -------------------------------------------------------------

def test_up_recalls_last_history_command():
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    ui.handle_events([KeyEvent("key", name="up")])
    assert ui.input_text == "play 海阔天空"
    ui.handle_events([KeyEvent("key", name="up")])
    assert ui.input_text == "s 海阔天空"


def test_down_moves_forward_in_history():
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    ui.handle_events([KeyEvent("key", name="up")])
    ui.handle_events([KeyEvent("key", name="up")])
    assert ui.input_text == "s 海阔天空"
    ui.handle_events([KeyEvent("key", name="down")])
    assert ui.input_text == "play 海阔天空"


def test_ctrl_p_and_ctrl_n_recall_history():
    app, ui = _make_ui(["s 海阔天空"])
    ui.handle_events([KeyEvent("key", name="ctrl-p")])
    assert ui.input_text == "s 海阔天空"
    ui.handle_events([KeyEvent("key", name="ctrl-n")])
    assert ui.input_text == ""


def test_typing_resets_history_position():
    """像 shell 一样：打了字之后按上键，从最新的一条历史开始。"""
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    ui.handle_events([KeyEvent("key", name="up")])
    assert ui.input_text == "play 海阔天空"
    ui.handle_events([KeyEvent("kind_char", char="x")])
    assert ui.hist_pos is None, "手输字符后历史位置要清空"
    ui.handle_events([KeyEvent("key", name="up")])
    assert ui.input_text == "play 海阔天空", "上键应回到最新一条历史"


# -- 浏览视图里 ------------------------------------------------------------

def test_up_in_browse_closes_browse_and_recalls_history():
    """核心回归：浏览视图不能把上下键吃掉。"""
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = ["第一行输出", "第二行输出"]

    ui.handle_events([KeyEvent("key", name="up")])

    assert app.browse is False, "上下键应当退出浏览视图"
    assert ui.input_text == "play 海阔天空"


def test_down_in_browse_closes_browse_and_recalls_history():
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = ["第一行输出", "第二行输出"]

    ui.handle_events([KeyEvent("key", name="up")])
    assert ui.input_text == "play 海阔天空"
    ui.handle_events([KeyEvent("key", name="down")])

    assert app.browse is False
    # 往下退过头 = 回到当初输入框里的原文（这里是空）
    assert ui.input_text == ""


def test_browse_still_scrolls_with_j_k():
    """上下键让位之后，浏览视图仍然要能翻行 / 翻页。"""
    app, ui = _make_ui(["s 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = [f"第{i}行输出" for i in range(20)]

    ui.handle_events([KeyEvent("kind_char", char="j")])
    assert app.browse_offset == 1
    ui.handle_events([KeyEvent("kind_char", char="k")])
    assert app.browse_offset == 0
    assert app.browse is True, "j/k 不该退出浏览"


def test_browse_g_goes_to_ends():
    app, ui = _make_ui(["s 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = [f"第{i}行输出" for i in range(500)]

    ui.handle_events([KeyEvent("kind_char", char="G")])
    assert app.browse_offset > 0
    ui.handle_events([KeyEvent("kind_char", char="g")])
    assert app.browse_offset == 0
