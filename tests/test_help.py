#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""裸 ``help`` 的命令一览：分组表不许和命令注册表漂移。

背景（见 CHANGELOG v1.0.5 一节）：

``commands/help.py`` 里的分组表是一份**手抄的**命令清单。抄着抄着就和
注册表 ``COMMANDS`` 对不上了：

* **漏**了 ``help`` / ``more`` / ``provider`` 三条已注册的命令
  —— 它们在命令一览里根本看不到；
* **多**了 ``"n"``（其实是 ``next`` 的别名，不是命令）和 ``"quit"``
  （压根没注册，退出词是 ``app.execute()`` 里另写的一份）。

以前渲染时那句 ``if not fn or name in seen: continue`` 会把多出来的条目
**悄悄吞掉**，所以从界面上看不出任何异常 —— 这正是它能一路活下来的原因。

现在分组表只负责「归组」和「顺序」，**内容以注册表为准**：
没注册的条目忽略，注册表里有而表里没写的命令自动落到末尾的「其它命令」组。
下面几条用例把这件事钉死。
"""
from __future__ import annotations

import re

import ncm_player.commands  # noqa: F401  触发命令注册
from ncm_player.commands import COMMANDS
from ncm_player.commands.help import _help_groups, cmd_help
from ncm_player.i18n import t
from ncm_player.theme import strip_ansi


def _listed_names():
    """分组表里列出的全部命令名（按展示顺序）。"""
    return [name for _title, names in _help_groups() for name in names]


def _curated_names():
    """**手工归过组**的命令名（不含末尾兜底的「其它命令」组）。"""
    return [name for title, names in _help_groups()
            if title != t('其它命令') for name in names]


def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


# --------------------------------------------------------------------------
# 分组表 ↔ 注册表
# --------------------------------------------------------------------------

def test_help_groups_cover_every_registered_command():
    """每条注册过的命令都必须出现在命令一览里。"""
    listed = _listed_names()
    missing = sorted(set(COMMANDS) - set(listed))
    assert not missing, "以下命令在命令一览里查不到：%s" % (missing,)
    assert len(listed) == len(set(listed)), "同一条命令不能出现在多个分组里"


def test_help_groups_contain_no_unregistered_command():
    """分组表里不能混进没注册的东西（别名、拼错的命令）。"""
    for title, names in _help_groups():
        for name in names:
            assert name in COMMANDS, (
                "分组 %r 里混进了没注册的命令 %r —— 渲染时会被悄悄吞掉"
                % (title, name)
            )


def test_previously_missing_commands_are_listed():
    """历史上漏掉的三条命令必须**回到分组表里**（而不是掉进兜底组）。"""
    curated = set(_curated_names())
    for name in ("help", "more", "provider"):
        assert name in curated, "%s 没出现在分组表里" % name


def test_no_command_falls_into_the_other_group():
    """当前注册表里的每条命令都必须**手工归过组**。

    这是「分组表不许漂移」的核心断言：一旦有人新增了命令却忘了写进
    分组表，这条用例就会红。（兜底组的作用只是不让新命令**静默消失**，
    不代表可以长期不归组。）
    """
    rest = [name for title, names in _help_groups()
            if title == t('其它命令') for name in names]
    assert not rest, "这些命令没被归进任何分组：%s" % (rest,)


def test_previously_bogus_entries_are_gone():
    """历史上多出来的两个条目不能还在表里。

    ``n`` 是 ``next`` 的别名、``quit`` 压根不是注册的命令 ——
    两条以前都被 ``if not fn: continue`` 吞掉，等于分组表已经漂移了。
    """
    listed = set(_listed_names())
    assert "n" not in listed, "n 是 next 的别名，不是命令"
    assert "quit" not in listed, "quit 不是注册的命令（退出词另有出处）"


def test_new_command_falls_back_to_the_other_group(monkeypatch):
    """新增命令但忘了写进分组表时，它会落到「其它命令」组 —— 不会静默消失。"""
    from ncm_player.commands import help as help_mod

    fake = dict(COMMANDS)
    fake["brandnew"] = lambda app, args, raw: None
    monkeypatch.setattr(help_mod, "COMMANDS", fake)

    groups = help_mod._help_groups()
    assert groups[-1][0] == t('其它命令')
    assert "brandnew" in groups[-1][1]
    # 手工归过的分组不受影响
    assert "brandnew" not in [n for t_, names in groups[:-1] for n in names]


# --------------------------------------------------------------------------
# 真正渲染出来的输出
# --------------------------------------------------------------------------

def test_rendered_overview_mentions_every_registered_command():
    """跑一次真正的裸 help，每条命令都得在输出里占一行。"""
    app = _make_app()
    cmd_help(app, [], "")
    text = strip_ansi("\n".join(app.messages))

    missing = []
    for name in COMMANDS:
        # 命令行的行首是「两个空格 + 命令名（可能带 /别名）」
        if not re.search(r"^  %s(/|\s|$)" % re.escape(name), text, re.M):
            missing.append(name)
    assert not missing, "这些命令没出现在 help 输出里：%s" % (missing,)


# --------------------------------------------------------------------------
# about 页的版权行（v1.0.6 新增）
# --------------------------------------------------------------------------

def _run_about():
    """跑一次 about，返回 (app, 最后一行原文)。"""
    from ncm_player.commands.help import cmd_about
    from ncm_player.theme import Theme

    app = _make_app()
    # 强制开颜色：测试机上若设了 NO_COLOR / mono，标红就看不见了
    app.theme = Theme(enabled=True)
    cmd_about(app, [], "")
    assert app.messages, "about 页没有输出"
    return app, app.messages[-1]


def test_about_page_ends_with_the_copyright_line():
    """about 页的**输出末端**要有版权行。"""
    from ncm_player.constants import APP_NAME, COPYRIGHT_YEAR

    _app, last = _run_about()
    text = strip_ansi(last)
    expected = "%s Copyright (C) %d SharkWave contributors." % (APP_NAME,
                                                                COPYRIGHT_YEAR)
    assert text == expected, "about 页最后一行应当是版权行，实际是 %r" % (text,)


def test_about_copyright_line_is_painted_red():
    """版权行必须**标红**。"""
    _app, last = _run_about()
    assert last.startswith("\x1b[31m"), (
        "版权行应当用红色（ESC[31m）开头，实际是 %r" % (last,)
    )


def test_about_copyright_line_survives_in_every_language():
    """三种界面语言下，版权行都是同一句（法律声明不翻译）。"""
    from ncm_player import i18n
    from ncm_player.commands.help import cmd_about
    from ncm_player.constants import APP_NAME, COPYRIGHT_YEAR
    from ncm_player.theme import Theme

    expected = "%s Copyright (C) %d SharkWave contributors." % (APP_NAME,
                                                                COPYRIGHT_YEAR)
    old = i18n.current_language()
    try:
        for lang in ("zh_CN", "en", "zh_TW"):
            i18n.set_language(lang)
            app = _make_app()
            app.theme = Theme(enabled=True)
            cmd_about(app, [], "")
            assert strip_ansi(app.messages[-1]) == expected, (
                "%s 语言下的版权行不对：%r" % (lang, app.messages[-1])
            )
    finally:
        i18n.set_language(old)
