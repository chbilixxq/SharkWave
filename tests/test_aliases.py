#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令别名测试。

别名是「给机器看的」标识，必须用字面量（不能过 ``t()``）并以小写注册。
以前的写法是 ``aliases=(t('排行榜'),)`` —— 英文界面下别名被翻译成
``Charts`` / ``Play mode`` 这类大写开头的译文，而 ``app.execute()`` 会把
用户输入小写成 ``charts`` / ``play``，于是 9 个别名彻底查不到、2 个还落到
了错误的命令上。
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

import ncm_player.commands  # noqa: F401  触发命令注册
from ncm_player.commands import ALIASES, COMMANDS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _command_name(line):
    """模拟 app.execute() 的命令词解析：小写查命令名，再查别名。"""
    word = line.split()[0].lower()
    if word in COMMANDS:
        return word
    return ALIASES.get(word)


# --------------------------------------------------------------------------
# 注册表本身的约束
# --------------------------------------------------------------------------

def test_aliases_are_lowercase_and_single_token():
    for alias in ALIASES:
        assert alias == alias.lower(), "别名必须小写：%r" % alias
        assert not any(ch.isspace() for ch in alias), "别名不能含空格：%r" % alias


def test_every_alias_points_to_a_registered_command():
    for alias, target in ALIASES.items():
        assert target in COMMANDS, "别名 %r 指向不存在的命令 %r" % (alias, target)


def test_alias_does_not_shadow_a_different_command():
    for alias, target in ALIASES.items():
        if alias in COMMANDS:
            assert alias == target, "别名 %r 覆盖了命令 %r" % (alias, alias)


# --------------------------------------------------------------------------
# 以前在英文界面下失效的别名
# --------------------------------------------------------------------------

@pytest.mark.parametrize("alias,expected", [
    ("charts", "top"),
    ("account", "me"),
    ("browse", "view"),
    ("comments", "comment"),
    ("lyrics", "lyric"),
    ("recommended", "rec"),
    ("space", "pause"),
])
def test_previously_broken_english_aliases(alias, expected):
    assert _command_name(alias) == expected


@pytest.mark.parametrize("typed", ["charts", "Charts", "CHARTS"])
def test_alias_lookup_is_case_insensitive(typed):
    assert _command_name(typed) == "top"


@pytest.mark.parametrize("alias,expected", [
    ("排行榜", "top"),
    ("歌单", "pl"),
    ("歌词", "lyric"),
    ("播放", "play"),
    ("搜索", "search"),
    ("登录", "login"),
    ("下载", "download"),
    ("内核", "backend"),
])
def test_chinese_aliases_are_language_independent(alias, expected):
    """中文别名是字面量，不再随界面语言变来变去。"""
    assert _command_name(alias) == expected


def test_aliases_work_in_english_ui():
    """英文界面下别名集合与解析结果不变（回归测试）。"""
    code = (
        "from ncm_player.commands import ALIASES, COMMANDS\n"
        "pairs = {'charts': 'top', 'account': 'me', 'browse': 'view',\n"
        "         'comments': 'comment', 'lyrics': 'lyric',\n"
        "         'recommended': 'rec', 'space': 'pause', '歌单': 'pl'}\n"
        "for alias, target in pairs.items():\n"
        "    got = COMMANDS.get(alias) or COMMANDS.get(ALIASES.get(alias, ''))\n"
        "    assert got is COMMANDS[target], (alias, target)\n"
    )
    env = dict(os.environ, NCM_LANG="en", PYTHONPATH=ROOT,
               PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
