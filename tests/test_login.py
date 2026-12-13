#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登录验证处：**网络抖动 ≠ 未登录**（P3-20）。

背景
----
``providers/netease.py::import_cookie()`` 里验证 Cookie 的那段代码以前是::

    try:
        data = self.account()
    except Exception:
        return None

``account()`` 失败时一律返回 ``None`` —— 于是**网络没通**（传输层失败）和
**服务端说凭证无效**（业务错误）被压成了同一个结果。命令层拿到的都是
「没取到 profile」，只能显示::

    Cookie 未生效：请确认复制的是 music.163.com 域下、未过期的 MUSIC_U …

用户读到的是「**你的凭证过期了**」，于是一遍遍重新登录 ——
而真相只是网络抖了一下。**越提示越要重登**正是这个 bug 的危害。

修法：传输层失败用 :class:`ncm_player.client.NetworkError` 单独标出来，
登录流程据此显示「网络错误」并说明「不必重新登录」。

扫码登录是同一类毛病：一次网络抖动会打断整个轮询，用户看到的是
「扫码登录中断」，同样会让他以为二维码废了、重新扫一遍。
"""
from __future__ import annotations

import http.cookiejar
import time
import urllib.error

import pytest

from ncm_player import client
from ncm_player.commands import account as account_cmd
from ncm_player.providers.netease import NeteaseProvider

# --------------------------------------------------------------------------
# 工具
# --------------------------------------------------------------------------

def _provider(tmp_path) -> NeteaseProvider:
    return NeteaseProvider(str(tmp_path))


def _set_music_u(provider: NeteaseProvider, value: str) -> None:
    provider.jar.set_cookie(http.cookiejar.Cookie(
        version=0, name="MUSIC_U", value=value, port=None,
        port_specified=False, domain=".music.163.com",
        domain_specified=True, domain_initial_dot=True, path="/",
        path_specified=True, secure=False, expires=None, discard=True,
        comment=None, comment_url=None, rest={}, rfc2109=False))


def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


def _text(app) -> str:
    return "\n".join(app.messages)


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
# 传输层失败必须单独标出来（client 层）
# --------------------------------------------------------------------------

def test_network_error_is_still_an_api_error():
    """``NetworkError`` 继承 ``ApiError`` —— 既有的 ``except ApiError`` 照旧接得住。"""
    assert issubclass(client.NetworkError, client.ApiError)


def test_a_transport_failure_raises_a_network_error(monkeypatch, tmp_path):
    """网络不通 → NetworkError（而不是笼统的 ApiError）。"""
    inst = client.NetEaseClient(str(tmp_path))
    calls = []

    def boom(req, timeout=None):
        calls.append(req)
        raise urllib.error.URLError("boom")

    monkeypatch.setattr(inst.opener, "open", boom)

    with pytest.raises(client.NetworkError) as excinfo:
        inst.request("/api/test/ping")
    assert "网络请求失败" in excinfo.value.message
    assert len(calls) == 3, "默认重试两次（连同首次共三次）"


def test_a_server_side_business_error_is_not_a_network_error():
    """服务端**给了应答**（未登录 / 凭证无效）→ 普通 ApiError，不是 NetworkError。

    这是整个修复的判据：两种错误必须能被区分开。
    """
    with pytest.raises(client.ApiError) as excinfo:
        client.NetEaseClient.check({"code": 301, "message": "需要登录"})
    assert not isinstance(excinfo.value, client.NetworkError)
    assert excinfo.value.code == 301


def test_an_unparseable_answer_is_a_network_error(monkeypatch, tmp_path):
    """答复看不懂 = 服务端没给出可用应答 → 归到传输层。"""
    inst = client.NetEaseClient(str(tmp_path))

    class _Resp:
        def read(self):
            return b"<html>not json</html>"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(inst.opener, "open", lambda req, timeout=None: _Resp())

    with pytest.raises(client.NetworkError):
        inst.request("/api/test/ping")


# --------------------------------------------------------------------------
# 提供方层：import_cookie 要分清「网络故障」与「凭证无效」
# --------------------------------------------------------------------------

def test_network_failure_is_not_reported_as_an_unusable_cookie(tmp_path, monkeypatch):
    """网络故障 → 往上抛网络错误，**不能**变成「Cookie 未生效」。"""
    provider = _provider(tmp_path)

    def boom():
        raise client.NetworkError("网络请求失败：boom")

    monkeypatch.setattr(provider, "account", boom)

    with pytest.raises(client.NetworkError) as excinfo:
        provider.import_cookie("MUSIC_U=abc")
    assert "Cookie 未生效" not in excinfo.value.message


def test_a_network_failure_keeps_the_previous_login_state(tmp_path, monkeypatch):
    """一次失败的网络抖动不该把用户**已经登录好的状态**顶掉。"""
    provider = _provider(tmp_path)
    _set_music_u(provider, "old-value")

    def boom():
        raise client.NetworkError("网络请求失败：boom")

    monkeypatch.setattr(provider, "account", boom)

    with pytest.raises(client.NetworkError):
        provider.import_cookie("MUSIC_U=new-value")
    assert provider.cookies_dict.get("MUSIC_U") == "old-value"


def test_a_rejected_cookie_is_still_reported_as_an_unusable_cookie(tmp_path, monkeypatch):
    """服务端明确答复「未登录」→ 仍然是「Cookie 未生效」（别改坏原有语义）。"""
    provider = _provider(tmp_path)

    def rejected():
        raise client.ApiError("需要登录后才能使用该功能", 301)

    monkeypatch.setattr(provider, "account", rejected)

    with pytest.raises(client.ApiError) as excinfo:
        provider.import_cookie("MUSIC_U=abc")
    assert "Cookie 未生效" in excinfo.value.message
    assert not isinstance(excinfo.value, client.NetworkError)


def test_a_valid_cookie_still_returns_the_profile(tmp_path, monkeypatch):
    """正常路径不能被改坏。"""
    provider = _provider(tmp_path)

    def ok():
        return {"profile": {"userId": 42, "nickname": "someone"}}

    monkeypatch.setattr(provider, "account", ok)

    profile = provider.import_cookie("MUSIC_U=abc")
    assert profile["userId"] == 42


# --------------------------------------------------------------------------
# 命令层：界面上给的说法要对
# --------------------------------------------------------------------------

def test_cookie_import_reports_a_network_error_rather_than_a_bad_cookie(monkeypatch):
    """界面上必须是「网络错误」，而且**不能**出现「Cookie 未生效」。"""
    app = _make_app()

    def boom(token):
        raise client.NetworkError("网络请求失败：boom")

    monkeypatch.setattr(app.api, "import_cookie", boom)

    account_cmd.import_browser_cookie(app, "MUSIC_U=abc")

    text = _text(app)
    assert "网络错误" in text
    assert "Cookie 未生效" not in text
    assert "不必重新登录" in text, "要明确告诉用户：这是网络问题，不必重新登录"


def test_cookie_import_still_reports_a_rejected_cookie(monkeypatch):
    """真的凭证无效 → 照旧提示「Cookie 未生效」，别被网络分支抢走。"""
    app = _make_app()

    def rejected(token):
        raise client.ApiError(
            "Cookie 未生效：请确认复制的是 music.163.com 域下、未过期的 "
            "MUSIC_U（网页版登录后 F12 → 应用/存储 → Cookie）")

    monkeypatch.setattr(app.api, "import_cookie", rejected)

    account_cmd.import_browser_cookie(app, "MUSIC_U=abc")

    text = _text(app)
    assert "Cookie 未生效" in text
    assert "网络错误" not in text


# --------------------------------------------------------------------------
# 扫码登录：网络抖动不许打断轮询
# --------------------------------------------------------------------------

def test_qr_login_survives_a_network_blip(monkeypatch):
    """一次网络抖动只是跳过这一轮，轮询继续 —— 不能报「扫码登录中断」。"""
    app = _make_app()
    calls = {"n": 0}

    monkeypatch.setattr(app.api, "qr_key", lambda: "unikey")
    monkeypatch.setattr(app.api, "account",
                        lambda: {"profile": {"userId": 1, "nickname": "n"}})

    def fake_check(key):
        calls["n"] += 1
        if calls["n"] == 1:
            raise client.NetworkError("网络请求失败：boom")
        return {"code": 803}

    monkeypatch.setattr(app.api, "qr_check", fake_check)

    account_cmd.start_qr_login(app)

    deadline = time.time() + 20
    while time.time() < deadline:
        if any("登录成功" in line for line in app.messages):
            break
        time.sleep(0.1)

    text = _text(app)
    assert "登录成功" in text, "网络抖动之后扫码登录应当照常完成：%r" % (text,)
    assert "扫码登录中断" not in text
