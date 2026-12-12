#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""应用层（``app.py``）的回归测试：输出裁剪、退出词、命令补全。

三组问题都在这里钉住：

1. **P2-8 输出区裁剪时不同步浏览视口下标**
   ``messages`` 超过 600 行会从头裁剪，而 ``browse_offset`` /
   ``browse_pending`` 是 ``messages`` 的**裸下标** —— 以前不跟着挪，
   浏览视口会跳到错位置，``browse_pending`` 甚至指向已被删掉的行号。

2. **P2-10 退出词表写了两份**
   ``app.py`` 与 ``ui/terminal.py`` 各写一份，而且终端那份少了 ``bye``。
   现在只有 ``app.EXIT_WORDS`` 一处。

3. **补全所需的命令表通过 ``Application`` 提供**
   以前 ``ui/terminal.py`` 直接 import ``commands.registry``（反向依赖，P2-13）。
"""
from __future__ import annotations

import ast
import os

import pytest

from ncm_player.commands import COMMANDS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


def _fill(app, count, prefix):
    for i in range(count):
        app.println("%s %d" % (prefix, i))


# --------------------------------------------------------------------------
# P2-8 裁剪与浏览视口下标
# --------------------------------------------------------------------------

def test_trimming_keeps_browse_offset_on_the_same_line():
    """裁掉前面的旧输出后，浏览视口要停在**同一行**上。"""
    app = _make_app()
    _fill(app, 500, "旧输出")
    app.browse_offset = 400          # 停在「旧输出 400」
    _fill(app, 200, "新输出")        # 总共 700 行 → 裁掉最前面 100 行

    assert len(app.messages) == app.MAX_MESSAGES
    assert app.browse_offset == 300, "下标必须跟着裁剪前移"
    assert app.messages[app.browse_offset] == "旧输出 400"


def test_trimming_keeps_browse_pending_on_the_same_line():
    app = _make_app()
    _fill(app, 500, "旧输出")
    app.browse_pending = 400
    _fill(app, 200, "新输出")

    assert app.browse_pending == 300


def test_trimming_clamps_browse_index_to_zero():
    """视口本来就在被裁掉的那一段里 → 落到 0，不能变成负数。"""
    app = _make_app()
    _fill(app, 500, "旧输出")
    app.browse_offset = 10
    app.browse_pending = 10
    _fill(app, 200, "新输出")

    assert app.browse_offset == 0
    assert app.browse_pending == 0


def test_execute_points_browse_at_the_start_of_its_own_output(monkeypatch):
    """长输出自动切入浏览时，视口要落在**本次输出**的第一行。"""
    app = _make_app()
    app.supports_browse = True
    app.output_height = 122           # 阈值 = max(8, 120) = 120 行
    _fill(app, 500, "旧输出")

    def fake_cmd(app_, args, raw):
        _fill(app_, 150, "新输出")

    monkeypatch.setitem(COMMANDS, "trimtest", fake_cmd)
    app.execute("trimtest")

    assert len(app.messages) == app.MAX_MESSAGES
    # 本次输出 150 行 > 阈值 120 → 自动浏览；裁掉了 50 行 → 起点前移 50
    assert app.browse_pending == 450
    assert app.messages[app.browse_pending] == "新输出 0"


def test_execute_counts_lines_that_were_trimmed_away(monkeypatch):
    """被裁掉的行也算本次输出 —— 否则长命令会被算短了。

    这里阈值取 120：本次实际输出 150 行（应触发浏览），
    但缓冲里只多出来 100 行（裁掉了 50 行）——
    按旧算法算成 100 行，就**不会**触发浏览。
    """
    app = _make_app()
    app.supports_browse = True
    app.output_height = 122           # 阈值 = max(8, 120) = 120 行
    _fill(app, 500, "旧输出")

    def fake_cmd(app_, args, raw):
        _fill(app_, 150, "新输出")

    monkeypatch.setitem(COMMANDS, "trimtest2", fake_cmd)
    app.execute("trimtest2")

    assert app.browse_pending is not None, "150 行输出应当触发自动浏览"


# --------------------------------------------------------------------------
# P2-10 退出词表只有一份
# --------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["quit", "exit", "q", "bye", "QUIT", "Bye"])
def test_exit_words_stop_the_application(word):
    app = _make_app()
    app.execute(word)
    assert app.running is False


def test_exit_word_list_lives_in_exactly_one_place():
    """全项目只允许有一份退出词表字面量（``app.EXIT_WORDS``）。

    以前 ``ui/terminal.py`` 里另抄了一份，两边内容还不一样（那边少了 ``bye``）。
    """
    offenders = []
    for dirpath, dirs, files in os.walk(os.path.join(ROOT, "ncm_player")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(dirpath, name)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=path)
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Tuple, ast.List)):
                    continue
                items = [e.value for e in node.elts
                         if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                if "exit" in items and "q" in items:
                    offenders.append((os.path.relpath(path, ROOT), node.lineno))
    assert len(offenders) == 1, "退出词表出现了 %d 份：%s" % (len(offenders), offenders)
    rel, _line = offenders[0]
    assert rel == os.path.join("ncm_player", "app.py")


def test_exit_words_contain_bye():
    """终端层以前漏掉的 ``bye`` 现在也在表里。"""
    from ncm_player.app import EXIT_WORDS

    assert "bye" in EXIT_WORDS
    for word in ("quit", "exit", "q"):
        assert word in EXIT_WORDS


def test_terminal_quit_goes_through_the_single_exit_word_list():
    """终端层不再自己判断退出词 —— 交给 ``app.execute``（唯一真值来源）。"""
    from ncm_player.keys import KeyEvent
    from ncm_player.ui.terminal import TerminalUI

    app = _make_app()
    ui = TerminalUI(app)
    ui.input_text = "bye"
    ui.cursor = 3
    ui.handle_events([KeyEvent("key", name="enter")])
    assert app.running is False


# --------------------------------------------------------------------------
# 补全 / 命令解析（供 UI 层用，UI 不再 import commands/）
# --------------------------------------------------------------------------

def test_command_candidates_lists_commands_and_aliases():
    app = _make_app()
    cands = app.command_candidates("pl")
    assert "play" in cands
    assert "pl" in cands


def test_command_candidates_with_empty_prefix_lists_everything():
    app = _make_app()
    cands = app.command_candidates("")
    assert "help" in cands
    assert len(cands) >= len(COMMANDS)


def test_resolve_command_knows_aliases():
    app = _make_app()
    assert app.resolve_command("dl") is COMMANDS["download"]
    assert app.resolve_command("下载") is COMMANDS["download"]
    assert app.resolve_command("PLAY") is COMMANDS["play"]
    assert app.resolve_command("根本没有这条命令") is None
