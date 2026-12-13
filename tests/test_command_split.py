#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""``cmd_download`` / ``cmd_login`` 拆成小函数之后：**接口没变，行为没变**。

这一轮把两个「太胖」的命令按功能拆开了（选项解析、目录准备、每种目标
各一个函数；每种登录方式各一个函数）。拆分的红线是：

* **接口不动** —— 命令名、别名、用法串、``@command`` 元数据、参数语法
  一律照旧；
* **行为不动** —— 界面上说的话、提交的后台任务、调用过的接口
  全部与拆分前逐字一致。

下面的用例就是钉这两条红线的。

> ⚠️ 用法串是**导入期**定型的（``@command`` 装饰器在 import 时求值），
> 那时的语言由进程环境决定 —— 所以断言只看**结构**（有哪些子命令、
> 有哪些选项），不看具体文案。
"""
from __future__ import annotations

import inspect

import pytest

from ncm_player.commands import account as account_cmd
from ncm_player.commands import download as download_cmd
from ncm_player.commands.registry import ALIASES, COMMANDS

# --------------------------------------------------------------------------
# 工具
# --------------------------------------------------------------------------

def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


def _text(app) -> str:
    return "\n".join(app.messages)


def _body_of(fn) -> str:
    """取函数本体（去掉装饰器）。"""
    lines = inspect.getsource(fn).splitlines()
    for i, line in enumerate(lines):
        if line.startswith("def "):
            return "\n".join(lines[i:])
    return "\n".join(lines)


@pytest.fixture(autouse=True)
def _simplified_chinese():
    """界面语言钉成简体中文。

    界面语言在**第一次 ``t()``** 时就定死了，而导入期的 ``t()`` 早于
    ``conftest.py`` 的夹具跑 —— 所以这里显式切一次（``test_help.py`` 同款做法）。
    """
    from ncm_player import i18n

    old = i18n.current_language()
    try:
        i18n.set_language("zh_CN")
        yield
    finally:
        i18n.set_language(old)


# --------------------------------------------------------------------------
# 接口没变
# --------------------------------------------------------------------------

def test_download_is_still_the_same_command():
    """命令名、别名、子命令清单照旧。"""
    assert "download" in COMMANDS
    assert ALIASES["dl"] == "download"
    assert ALIASES["下载"] == "download"
    assert COMMANDS["download"].subcmds == ["current", "all", "pl", "al", "dir"]


def test_download_usage_still_lists_the_same_targets():
    """用法串的结构照旧（help download 直接展示它）。"""
    usage = COMMANDS["download"].usage
    assert usage.startswith("download [")
    for token in ("-q", "-l", "--no-cover", "all", "pl ", "al ", "dir "):
        assert token in usage, token


def test_download_metadata_is_unchanged():
    """``@command`` 的参数表规模照旧（help 里逐字展示）。"""
    cmd = COMMANDS["download"]
    assert cmd.desc
    assert len(cmd.params) == 12
    assert len(cmd.examples) == 9
    assert cmd.see_also == ["quality", "play", "pl", "album", "list"]


def test_login_is_still_the_same_command():
    """命令名、别名、子命令清单照旧。"""
    assert "login" in COMMANDS
    assert ALIASES["登录"] == "login"
    assert COMMANDS["login"].subcmds == ["qr", "sms", "pass", "email", "cookie"]


def test_login_usage_still_lists_the_same_subcommands():
    usage = COMMANDS["login"].usage
    assert usage.startswith("login [")
    for token in ("qr", "sms", "pass", "email", "cookie"):
        assert token in usage, token


def test_login_metadata_is_unchanged():
    cmd = COMMANDS["login"]
    assert cmd.desc
    assert len(cmd.params) == 6
    assert len(cmd.examples) == 6
    assert cmd.see_also == ["logout", "me", "mine", "likes"]


def test_the_two_commands_stay_thin():
    """拆分之后命令本身只该做「分发」，不该再塞一堆实现。

    这是防回退的：以后谁又往命令里塞实现，这里会红。
    """
    for fn in (download_cmd.cmd_download, account_cmd.cmd_login):
        body = _body_of(fn)
        assert len(body.splitlines()) <= 60, fn.__name__
        # 也不再自己定义闭包（嵌套 def）
        assert "\n        def " not in body, fn.__name__


# --------------------------------------------------------------------------
# download：选项解析与分发
# --------------------------------------------------------------------------

def test_download_without_a_quality_value_explains_the_usage():
    app = _make_app()
    download_cmd.cmd_download(app, ["-q"], "download -q")
    text = _text(app)
    assert "用法：download ... -q <音质>" in text
    assert "lower" in text and "lossless" in text


def test_download_rejects_an_unknown_quality():
    app = _make_app()
    download_cmd.cmd_download(app, ["-q", "nope"], "download -q nope")
    text = _text(app)
    assert "未知音质：nope" in text


def test_download_reports_an_out_of_range_index():
    from ncm_player.models import ResultSet, Song

    app = _make_app()
    app.results = ResultSet(kind="tracks", items=[Song(id=1, name="甲",
                                                     artists=["乙"],
                                                     album="丙", duration=1)],
                            total=1, query="q")
    download_cmd.cmd_download(app, ["9"], "download 9")
    assert "序号超出范围" in _text(app)


def test_download_says_so_when_there_is_no_current_song():
    app = _make_app()
    download_cmd.cmd_download(app, [], "download")
    assert "当前没有正在播放的歌曲" in _text(app)


def test_download_current_is_the_same_as_download_without_a_target():
    """显式写 current 与省略目标走的是同一条路。"""
    app1 = _make_app()
    download_cmd.cmd_download(app1, [], "download")
    app2 = _make_app()
    download_cmd.cmd_download(app2, ["current"], "download current")
    assert _text(app1) == _text(app2)


def test_download_dir_shows_the_current_directory():
    app = _make_app()
    download_cmd.cmd_download(app, ["dir"], "download dir")
    text = _text(app)
    assert "下载目录：" in text
    assert "download dir default" in text


# --------------------------------------------------------------------------
# login：子命令分发与参数校验
# --------------------------------------------------------------------------

def test_login_rejects_an_unknown_subcommand():
    app = _make_app()
    account_cmd.cmd_login(app, ["wat"], "login wat")
    text = _text(app)
    assert "用法：login [qr|sms" in text
    assert "详情见 help login" in text


def test_login_sms_without_a_phone_number_explains_the_usage():
    app = _make_app()
    account_cmd.cmd_login(app, ["sms"], "login sms")
    text = _text(app)
    assert "用法：login sms <手机号> [验证码]" in text


def test_login_sms_rejects_a_non_numeric_phone_number():
    app = _make_app()
    account_cmd.cmd_login(app, ["sms", "abc"], "login sms abc")
    assert "手机号格式不对" in _text(app)


def test_login_sms_rejects_an_unknown_country_code():
    app = _make_app()
    account_cmd.cmd_login(app, ["sms", "+"], "login sms +")
    assert "无法识别国家码" in _text(app)


def test_login_pass_without_a_phone_number_explains_the_usage():
    app = _make_app()
    account_cmd.cmd_login(app, ["pass"], "login pass")
    assert "用法：login pass <手机号>" in _text(app)


def test_login_email_without_an_address_explains_the_usage():
    app = _make_app()
    account_cmd.cmd_login(app, ["email"], "login email")
    assert "用法：login email <邮箱>" in _text(app)


def test_login_already_logged_in_only_warns_when_no_subcommand(monkeypatch):
    """已登录时不给参数 → 只提示，不动别的。"""
    from ncm_player.providers.netease import NeteaseProvider

    monkeypatch.setattr(NeteaseProvider, "logged_in",
                        property(lambda _self: True))
    app = _make_app()
    account_cmd.cmd_login(app, [], "login")
    assert "已经登录过了" in _text(app)
