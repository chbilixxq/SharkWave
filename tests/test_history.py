#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上下键的回归测试：提示符下找回历史命令，浏览视图里翻页。

背景（见 CHANGELOG「修复」一节）：

* 长输出会自动切入全屏浏览视图，浏览视图以前把上下键吃掉用来翻行，
  于是用户进入浏览之后就再也按不上键找回历史命令了。
* v1.0.3.1 起：浏览视图里的上下键会**退出浏览并回填历史命令**，
  翻页改用 j/k、PgUp/PgDn、空格、g/G。
* 现在（v1.0.6）：**浏览视图里的上下键用来上下滚一行**（和 j/k 一样），
  翻页仍然用 PgUp / PgDn / 空格；找回历史命令在浏览视图里改用
  **Ctrl-P / Ctrl-N** —— 这两个键在任何界面下都只做这一件事，
  不会被浏览视图吃掉。提示符下（不在浏览视图里）上下键照旧是找回历史命令。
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

def test_down_in_browse_scrolls_one_line_and_stays():
    """浏览视图里的下键往下滚一行（不是翻一页，也不退出浏览）。"""
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = [f"第{i}行输出" for i in range(200)]

    ui.handle_events([KeyEvent("key", name="down")])

    assert app.browse is True, "上下键不该退出浏览视图"
    assert app.browse_offset == 1, "下键应当往下滚**一行**"
    assert ui.input_text == "", "上下键不该回填历史命令"


def test_up_in_browse_scrolls_one_line_and_stays():
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    app.browse = True
    app.browse_offset = 3
    app.messages = [f"第{i}行输出" for i in range(200)]

    ui.handle_events([KeyEvent("key", name="up")])

    assert app.browse is True
    assert app.browse_offset == 2, "上键应当往上滚**一行**"


def test_browse_scroll_keys_do_not_go_past_the_ends():
    """滚到头 / 尾时停在原地，不能越界。"""
    app, ui = _make_ui(["s 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    page = ui._page_rows()
    app.messages = [f"第{i}行输出" for i in range(page * 3 + 10)]

    ui.handle_events([KeyEvent("key", name="up")])
    assert app.browse_offset == 0, "已经在顶部，上键不该越界"

    for _ in range(page + 5):
        ui.handle_events([KeyEvent("key", name="down")])
    assert app.browse_offset <= len(app.messages) - 1, "滚到底也不能越界"


def test_browse_page_keys_still_page():
    """翻页仍然用 PgUp / PgDn（上下键只滚一行）。"""
    app, ui = _make_ui(["s 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    page = ui._page_rows()
    app.messages = [f"第{i}行输出" for i in range(page * 3 + 10)]

    ui.handle_events([KeyEvent("key", name="pgdn")])
    assert app.browse_offset == page, "PgDn 应当翻一整页"
    ui.handle_events([KeyEvent("key", name="pgup")])
    assert app.browse_offset == 0, "PgUp 应当翻回上一页"


def test_ctrl_p_in_browse_closes_browse_and_recalls_history():
    """上下键让位给翻页之后，找回历史命令改用 Ctrl-P / Ctrl-N。"""
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = ["第一行输出", "第二行输出"]

    ui.handle_events([KeyEvent("key", name="ctrl-p")])

    assert app.browse is False, "Ctrl-P 应当退出浏览视图"
    assert ui.input_text == "play 海阔天空"


def test_ctrl_n_in_browse_closes_browse_and_recalls_history():
    app, ui = _make_ui(["s 海阔天空", "play 海阔天空"])
    app.browse = True
    app.browse_offset = 0
    app.messages = ["第一行输出", "第二行输出"]

    ui.handle_events([KeyEvent("key", name="ctrl-p")])
    assert ui.input_text == "play 海阔天空"
    ui.handle_events([KeyEvent("key", name="ctrl-n")])

    assert app.browse is False
    # 往下退过头 = 回到当初输入框里的原文（这里是空）
    assert ui.input_text == ""


def test_browse_still_scrolls_with_j_k():
    """上下键用来翻页之后，浏览视图仍然要能逐行翻。"""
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
