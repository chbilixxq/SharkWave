#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTTP 客户端的 SSL 上下文测试。

背景
----
PyInstaller 打出来的 Linux 单文件程序会把构建容器里的 libcrypto 一起打进去，
它找根证书靠的是**编译期写死**的默认路径，落到用户机器上常常一个根证书都
加载不到 —— 登录时直接报::

    CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain

源码版用的是系统 libcrypto，所以完全正常。修法是显式构造 SSL 上下文，把
系统里真实存在的 CA 包再加载一遍（见 :func:`ncm_player.client.build_ssl_context`）。

这里用「把 OpenSSL 的默认路径指到不存在的目录」来模拟构建版的处境。
"""
from __future__ import annotations

import os
import ssl
import urllib.error
import urllib.request

import pytest

from ncm_player import client


def _has_system_ca_bundle() -> bool:
    return any(os.path.exists(p) for p in client._CA_BUNDLE_PATHS)


# --------------------------------------------------------------------------
# SSL 上下文
# --------------------------------------------------------------------------

def test_ssl_context_falls_back_to_system_ca_bundle(monkeypatch, tmp_path):
    """OpenSSL 的默认路径失效时，仍要从系统里找到根证书。"""
    if not _has_system_ca_bundle():
        pytest.skip("本机没有常见的 CA 证书包路径，跳过")

    # 模拟构建版的处境：OpenSSL 编译期写死的默认路径在这台机器上不存在
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "nope.pem"))
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path / "nope-dir"))

    assert not ssl.create_default_context().get_ca_certs(), \
        "前提不成立：OpenSSL 默认路径本机可用，这个用例测不到回退分支"

    ctx = client.build_ssl_context()
    assert ctx.get_ca_certs(), "构建版兜底：必须能从系统路径加载到根证书"
    assert ctx.verify_mode == ssl.CERT_REQUIRED, "绝不能关掉证书校验"
    assert ctx.check_hostname is True, "绝不能关掉主机名校验"


def test_ssl_context_never_disables_verification():
    """安全底线：证书校验和主机名校验必须都开着。"""
    ctx = client.build_ssl_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_client_uses_explicit_ssl_context(tmp_path):
    """客户端必须用我们构造的上下文，而不是 urllib 的默认实现。"""
    inst = client.NetEaseClient(str(tmp_path))
    handlers = [h for h in inst.opener.handlers
                if isinstance(h, urllib.request.HTTPSHandler)]
    assert handlers, "opener 里应当有 HTTPSHandler"
    ctx = handlers[0]._context
    assert ctx is not None, "HTTPSHandler 必须带显式的 SSL 上下文"
    assert ctx.verify_mode == ssl.CERT_REQUIRED


# --------------------------------------------------------------------------
# 证书校验失败时的提示
# --------------------------------------------------------------------------

def test_ssl_verification_failure_is_reported_actionably(monkeypatch, tmp_path):
    """证书校验失败要给出可操作的提示，而且不该重试（重试也没用）。"""
    inst = client.NetEaseClient(str(tmp_path))
    calls = []

    def boom(req, timeout=None):
        calls.append(req)
        raise urllib.error.URLError(
            ssl.SSLCertVerificationError("certificate verify failed"))

    monkeypatch.setattr(inst.opener, "open", boom)

    with pytest.raises(client.ApiError) as excinfo:
        inst.request("/api/test/ping")
    msg = excinfo.value.message
    assert "SSL" in msg
    assert "SSL_CERT_FILE" in msg, "提示里要告诉用户怎么指定 CA 证书包"
    assert len(calls) == 1, "证书错误不该重试"


def test_ssl_context_is_built_without_network(tmp_path):
    """构造上下文不该有任何网络行为。"""
    ctx = client.build_ssl_context()
    assert isinstance(ctx, ssl.SSLContext)
