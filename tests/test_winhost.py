#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 终端宿主判定 + conhost 启动守卫的测试。

覆盖：

* :mod:`ncm_player.winhost` 的判定逻辑（Windows Terminal / conhost / 其它）；
* :func:`ncm_player.cli._guard_conhost` 的行为：conhost 上拒绝启动、
  ``--conhost`` 放行并先打警告、非 conhost 一律放行、非交互模式放行；
* :func:`ncm_player.cli._is_interactive` 的判定。
"""
from __future__ import annotations

import io
import os
import sys

import pytest

from ncm_player import cli
from ncm_player.winhost import (
    HOST_CONHOST,
    HOST_OTHER,
    HOST_WINDOWS_TERMINAL,
    detect_host,
    is_conhost,
    is_windows_terminal,
)

# --------------------------------------------------------------------------
# 判定逻辑
# --------------------------------------------------------------------------


def test_non_windows_is_never_conhost():
    assert detect_host({}, platform="linux") == HOST_OTHER
    assert detect_host({}, platform="darwin") == HOST_OTHER
    assert not is_conhost({}, platform="linux")


def test_windows_terminal_is_detected_by_wt_session():
    assert detect_host({"WT_SESSION": "abc"}, platform="win32") == HOST_WINDOWS_TERMINAL
    assert is_windows_terminal({"WT_SESSION": "abc"}, platform="win32")


def test_windows_terminal_is_detected_by_term_program():
    env = {"TERM_PROGRAM": "Windows_Terminal"}
    assert detect_host(env, platform="win32") == HOST_WINDOWS_TERMINAL


def test_plain_windows_is_conhost():
    assert detect_host({}, platform="win32") == HOST_CONHOST
    assert is_conhost({}, platform="win32")


def test_mintty_and_vscode_are_not_conhost():
    assert detect_host({"MSYSTEM": "MINGW64"}, platform="win32") == HOST_OTHER
    assert detect_host({"TERM_PROGRAM": "vscode"}, platform="win32") == HOST_OTHER


def test_detect_host_defaults_to_the_real_environment():
    assert detect_host() in (HOST_WINDOWS_TERMINAL, HOST_CONHOST, HOST_OTHER)


# --------------------------------------------------------------------------
# 启动守卫
# --------------------------------------------------------------------------


class _Args(object):
    """只带守卫要看的两个字段。"""

    def __init__(self, plain=False, conhost=False):
        self.plain = plain
        self.conhost = conhost


@pytest.fixture
def on_conhost(monkeypatch):
    """让守卫以为自己在 Windows 的 conhost 上，并且要渲染交互界面。"""
    monkeypatch.setattr("ncm_player.winhost.is_conhost",
                        lambda *a, **k: True)
    monkeypatch.setattr(cli, "_is_interactive", lambda args: True)


@pytest.fixture
def not_conhost(monkeypatch):
    monkeypatch.setattr("ncm_player.winhost.is_conhost",
                        lambda *a, **k: False)


def test_conhost_is_refused(on_conhost, capsys):
    assert cli._guard_conhost(_Args()) is True
    err = capsys.readouterr().err
    assert "conhost" in err
    assert "Windows Terminal" in err


def test_refusal_exits_with_a_nonzero_code(on_conhost, capsys):
    """被拒绝时 main() 返回非 0，且**不渲染界面**。"""
    code = cli.main([])
    assert code != 0
    out = capsys.readouterr().out
    # 没有进入 TUI：不会打印应用启动横幅之类的东西
    assert "SharkWave" not in out


def test_conhost_flag_forces_startup_with_a_warning(on_conhost, capsys):
    assert cli._guard_conhost(_Args(conhost=True)) is False
    out = capsys.readouterr().out
    # 界面语言不固定（测试环境可能跑在英语 locale 上），断言不依赖具体措辞
    assert "conhost" in out
    assert ("警告" in out) or ("Warning" in out)


def test_non_conhost_is_always_allowed(not_conhost, capsys):
    assert cli._guard_conhost(_Args()) is False
    assert cli._guard_conhost(_Args(conhost=True)) is False


def test_plain_mode_is_allowed_even_on_conhost(monkeypatch):
    """--plain（管道 / 脚本）不渲染界面，不该被拦。"""
    monkeypatch.setattr("ncm_player.winhost.is_conhost",
                        lambda *a, **k: True)
    monkeypatch.setattr(cli, "_is_interactive", lambda args: False)
    assert cli._guard_conhost(_Args(plain=True)) is False


def test_non_tty_is_allowed_even_on_conhost(monkeypatch):
    """管道 / 重定向时不是 TTY，不该被拦。"""
    monkeypatch.setattr("ncm_player.winhost.is_conhost",
                        lambda *a, **k: True)
    monkeypatch.setattr(cli, "_is_interactive", lambda args: False)
    assert cli._guard_conhost(_Args()) is False


def test_is_interactive_follows_plain_and_tty(monkeypatch):
    class _Fake(object):
        def __init__(self, tty):
            self._tty = tty

        def isatty(self):
            return self._tty

    monkeypatch.setattr(sys, "stdin", _Fake(True))
    monkeypatch.setattr(sys, "stdout", _Fake(True))
    assert cli._is_interactive(_Args()) is True
    assert cli._is_interactive(_Args(plain=True)) is False

    monkeypatch.setattr(sys, "stdout", _Fake(False))
    assert cli._is_interactive(_Args()) is False


def test_conhost_option_exists_in_the_parser():
    parser = cli.build_arg_parser()
    args = parser.parse_args(["--conhost"])
    assert args.conhost is True
    args = parser.parse_args([])
    assert args.conhost is False


def test_conhost_guard_is_wired_into_main():
    """守卫必须真的接在 main() 的启动路径上（而不是一个没人调用的函数）。"""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "ncm_player", "cli.py")
    with io.open(path, encoding="utf-8") as fh:
        src = fh.read()
    assert "_guard_conhost(args)" in src
