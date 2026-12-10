#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""凭证保护测试（评审第 1 条）。

核心断言：**任何携带凭证的命令都不许进历史记录**。

只要这一条破了，``MUSIC_U`` 就会以明文永久留在磁盘上 ——
泄露它等于账号被接管。
"""
from __future__ import annotations

import io

import pytest

from ncm_player import security

# --------------------------------------------------------------------------
# 敏感命令的判定
# --------------------------------------------------------------------------

@pytest.mark.parametrize("line", [
    "login cookie",
    "login cookie MUSIC_U",
    "login cookies",
    "login token",
    "login 凭证",
    "LOGIN COOKIE",
    "登录 cookie",
    "login    cookie",
    "login cookie abcdef0123456789",
])
def test_sensitive_commands_are_detected(line):
    assert security.is_sensitive_command(line) is True


@pytest.mark.parametrize("line", [
    "",
    "   ",
    "login",
    "login qr",
    "login status",
    "search 海阔天空",
    "play 1",
    "cookie",                       # 只是查看 cookie，不带新凭证
    "list clear",
    "help",
])
def test_normal_commands_are_not_sensitive(line):
    assert security.is_sensitive_command(line) is False


def test_pasted_cookie_header_is_detected():
    """整段 Cookie 粘贴（即使不是 login 命令）也算携带凭证。"""
    line = "MUSIC_U=abcdef0123456789; __csrf=xyz"
    assert security.is_sensitive_command(line) is True


# --------------------------------------------------------------------------
# 脱敏
# --------------------------------------------------------------------------

def test_redact_line_hides_the_secret():
    out = security.redact_line("login cookie abcdef0123456789")
    assert "abcdef0123456789" not in out
    assert security.REDACTED in out


def test_redact_line_keeps_structure():
    out = security.redact_line("login cookie abc")
    assert out.startswith("login cookie")


def test_redact_line_leaves_normal_commands_alone():
    assert security.redact_line("search 海阔天空") == "search 海阔天空"


def test_redact_line_empty():
    assert security.redact_line("") == ""


# --------------------------------------------------------------------------
# 历史记录
# --------------------------------------------------------------------------

def test_sanitize_history_removes_sensitive_lines():
    lines = [
        "search 海阔天空",
        "login cookie abcdef0123456789",
        "play 1",
        "login token sometoken",
    ]
    out = security.sanitize_history(lines)
    assert "login cookie abcdef0123456789" not in out
    assert "login token sometoken" not in out
    assert "search 海阔天空" in out
    assert "play 1" in out


def test_sanitize_history_keeps_order():
    lines = ["a", "login cookie x", "b", "c"]
    assert security.sanitize_history(lines) == ["a", "b", "c"]


def test_sanitize_history_empty():
    assert security.sanitize_history([]) == []


def test_history_file_never_contains_the_secret(tmp_path):
    """端到端：写进 history.txt 的内容里搜不到凭证。"""
    history = tmp_path / "history.txt"
    history.write_text("login cookie abcdef0123456789\n", encoding="utf-8")

    cleaned = security.sanitize_history(
        history.read_text(encoding="utf-8").splitlines())
    history.write_text("\n".join(cleaned), encoding="utf-8")

    content = history.read_text(encoding="utf-8")
    assert "abcdef0123456789" not in content
    assert content.strip() == ""


# --------------------------------------------------------------------------
# 不进历史的输入通道
# --------------------------------------------------------------------------

def test_credential_from_env(monkeypatch):
    monkeypatch.setenv("NCM_MUSIC_U", "env-secret")
    assert security.credential_from_env() == "env-secret"


def test_credential_from_env_missing(monkeypatch):
    monkeypatch.delenv("NCM_MUSIC_U", raising=False)
    assert security.credential_from_env() == ""


def test_credential_from_env_ignores_blank(monkeypatch):
    monkeypatch.setenv("NCM_MUSIC_U", "   ")
    assert security.credential_from_env() == ""


def test_read_credential_line_from_stdin(monkeypatch):
    monkeypatch.setenv("NCM_MUSIC_U", "")
    stream = io.StringIO("stdin-secret\n")
    assert security.read_credential_line(stream) == "stdin-secret"


def test_read_credential_line_empty(monkeypatch):
    monkeypatch.setenv("NCM_MUSIC_U", "")
    stream = io.StringIO("\n")
    assert security.read_credential_line(stream) == ""


def test_read_credential_line_reads_stdin(monkeypatch):
    """``login cookie -`` 走标准输入；环境变量是另一条独立通道。"""
    monkeypatch.setenv("NCM_MUSIC_U", "env-secret")
    stream = io.StringIO("stdin-secret\n")
    assert security.read_credential_line(stream) == "stdin-secret"


def test_credential_env_vars_are_documented():
    assert "NCM_MUSIC_U" in security.CREDENTIAL_ENV_VARS


def test_login_commands_are_documented():
    assert "login" in security.LOGIN_COMMANDS
    assert "cookie" in security.SENSITIVE_SUBCOMMANDS


def test_redacted_placeholder_is_not_the_secret():
    assert security.REDACTED != ""
    assert len(security.REDACTED) < 16
