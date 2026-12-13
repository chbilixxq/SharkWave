#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import binascii
import http.cookiejar
import json
import os
import random
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

from .constants import API_HOST, BASE_HEADERS
from .crypto import encode_anon_username, weapi_encrypt
from .i18n import t
from .util import now_ms, safe_json

# --------------------------------------------------------------------------
# HTTP 客户端：Cookie 管理 + api / weapi 双通道
# --------------------------------------------------------------------------

class ApiError(Exception):
    """接口调用错误，message 面向用户展示。"""

    def __init__(self, message: str, code: Optional[int] = None):
        super().__init__(message)
        self.message = message
        self.code = code


class NetworkError(ApiError):
    """**传输层**失败：压根没拿到服务端的应答。

    与 :class:`ApiError` 的区别只有一条，但这条区别在「登录验证」处很要紧：

    * :class:`ApiError` —— **服务端说了话**，只是内容不对
      （比如 ``code=301``「需要登录」：确实是凭证没生效）；
    * :class:`NetworkError` —— **服务端没说话**（网络抖动、超时、证书校验失败、
      答复看不懂）：跟登录状态**毫无关系**。

    以前这两种情况都被 `except Exception` 一起吞掉，于是网络抖一下，
    用户看到的却是「Cookie 未生效 / 需要登录」——他以为凭证坏了，
    就一遍遍重新登录，而真相只是网络抖了（P3-20）。

    继承 :class:`ApiError` 是刻意的：**既有的 ``except ApiError`` 照旧接得住**，
    不用把全项目的异常处理翻一遍。
    """

    def __init__(self, message: str, code: Optional[int] = None):
        super().__init__(message, code)


# --------------------------------------------------------------------------
# SSL 上下文
# --------------------------------------------------------------------------
#
# 为什么不能直接用默认的 opener
# ----------------------
# PyInstaller 打出来的 Linux 单文件程序会把**构建容器里的** libcrypto 一起
# 打进去。libcrypto 找根证书靠的是**编译期写死**的默认路径（Debian 是
# ``/usr/lib/ssl/certs``）+ 同一份 ``openssl.cnf``，而这两样打包时都不会被
# 带上：用户机器上的发行版路径不一样（Fedora 是 ``/etc/pki/tls/certs``、
# Arch 只有 ``/etc/ssl/certs``），默认路径落空 → 一个根证书都加载不到 →
# 登录时直接报 ``CERTIFICATE_VERIFY_FAILED: self-signed certificate in
# certificate chain``。源码版用的是系统 libcrypto，所以完全正常 ——
# 这就是"源码能登录、打包版不能"的原因。
#
# 修法：显式构造 SSL 上下文，把系统里真实存在的 CA 包**再加载一遍**，
# 让打包版和源码版信任同一份根证书。
# ``SSL_CERT_FILE`` / ``SSL_CERT_DIR`` 由 ``create_default_context()`` 自己
# 处理（``set_default_verify_paths()`` 会读这两个环境变量），用户想指定
# 别的 CA 包时不用改代码。
#
# 根证书包路径（按常见发行版排列，找到就停）::

#     /etc/ssl/certs/ca-certificates.crt   Debian / Ubuntu / Alpine / Arch
#     /etc/pki/tls/certs/ca-bundle.crt      RHEL / Fedora / CentOS
#     /etc/ssl/ca-bundle.pem                openSUSE
#     /etc/pki/tls/cacert.pem               一些 RHEL 变体
#     /etc/ssl/cert.pem                     通用
#     /usr/local/share/certs/ca-root-nss.crt FreeBSD
#     /etc/ssl/certs                        CApath 目录形式
_CA_BUNDLE_PATHS = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/ca-bundle.pem",
    "/etc/pki/tls/cacert.pem",
    "/etc/ssl/cert.pem",
    "/usr/local/share/certs/ca-root-nss.crt",
    "/etc/ssl/certs",
)


def build_ssl_context() -> ssl.SSLContext:
    """构造信任系统根证书的 SSL 上下文。

    先用标准库的默认上下文（尊重 ``SSL_CERT_FILE`` / ``SSL_CERT_DIR``），
    再把上面那些常见路径显式加载一遍 —— 这一步是给 PyInstaller 构建版
    兜底的：它自带的 libcrypto 找不到系统根证书。
    """
    ctx = ssl.create_default_context()
    for path in _CA_BUNDLE_PATHS:
        try:
            if os.path.isdir(path):
                ctx.load_verify_locations(capath=path)
            elif os.path.isfile(path):
                ctx.load_verify_locations(cafile=path)
        except OSError:
            # 文件坏了 / 权限不足：跳过，继续试下一个
            continue
    return ctx


_CODE_HINTS = {
    301: t('需要登录后才能使用该功能'),
    404: t('接口不存在'),
    405: t('接口禁止访问'),
    406: t('服务器拒绝了请求'),
    408: t('请求超时'),
    500: t('服务器开小差了'),
    502: t('账号或密码错误'),
    802: t('登录已确认（等待服务器下发凭证）'),
    803: t('登录成功'),
    -460: t('操作过于频繁，被风控拦下了，请稍后再试'),
    -462: t('触发风控，请稍后再试'),
    -100: t('需要登录'),
    -101: t('账号未登录'),
    -110: t('需要开通 VIP 才能收听'),
}


def friendly_code_message(code: Optional[int], raw: str = "") -> str:
    if code in _CODE_HINTS:
        base = _CODE_HINTS[code]
        if raw and raw != base:
            return f"{base}（{raw}）"
        return base
    return raw or t('接口返回异常 code={code}', code=code)


class NetEaseClient:
    """网易云音乐接口客户端（单例式，内部维护 Cookie）。"""

    def __init__(self, cfg_dir: str):
        self.cfg_dir = cfg_dir
        self.cookie_path = os.path.join(cfg_dir, "cookies.txt")
        self.jar = http.cookiejar.MozillaCookieJar(self.cookie_path)
        self._load_cookies()
        self.device: Dict[str, str] = self._load_device()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=build_ssl_context()),
        )
        self.anon_registered = False
        self._lock = threading.Lock()

    # -- 持久化 --------------------------------------------------------
    def _load_cookies(self) -> None:
        try:
            if os.path.exists(self.cookie_path):
                self.jar.load(ignore_discard=True, ignore_expires=True)
        except Exception:
            try:
                os.remove(self.cookie_path)
            except OSError:
                pass

    def save_cookies(self) -> None:
        try:
            self.jar.save(ignore_discard=True, ignore_expires=True)
        except Exception:
            pass

    def _load_device(self) -> Dict[str, str]:
        path = os.path.join(self.cfg_dir, "device.json")
        device: Dict[str, str] = {}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as fh:
                    device = json.load(fh) or {}
            except Exception:
                device = {}
        if not device.get("deviceId"):
            device = {
                "deviceId": binascii.hexlify(os.urandom(26)).decode().upper(),
                "_ntes_nuid": binascii.hexlify(os.urandom(16)).decode(),
                "WNMCID": "%s.%d.01.0" % (
                    "".join(random.choices("abcdefghijklmnopqrstuvwxyz", k=6)),
                    now_ms(),
                ),
                "os": "pc",
                "appver": "3.0.18.203152",
                "osver": "Microsoft-Windows-10-build-22631",
                "channel": "netease",
            }
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(device, fh, ensure_ascii=False, indent=2)
            except OSError:
                pass
        return device

    # -- 状态查询 ------------------------------------------------------
    @property
    def cookies_dict(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for c in self.jar:
            out[c.name] = c.value or ""
        return out

    @property
    def logged_in(self) -> bool:
        return bool(self.cookies_dict.get("MUSIC_U"))

    @property
    def csrf(self) -> str:
        return self.cookies_dict.get("__csrf", "")

    def _extra_cookies(self) -> Dict[str, str]:
        """随请求附带的客户端设备信息 Cookie。"""
        base = {
            "__remember_me": "true",
            "_ntes_nuid": self.device.get("_ntes_nuid", ""),
            "WNMCID": self.device.get("WNMCID", ""),
            "WEVNSM": "1.0.0",
            "os": self.device.get("os", "pc"),
            "osver": self.device.get("osver", ""),
            "deviceId": self.device.get("deviceId", ""),
            "channel": self.device.get("channel", "netease"),
            "appver": self.device.get("appver", ""),
        }
        if not self.logged_in:
            base.setdefault("ntes_kaola_ad", "1")
        return base

    def _cookie_header(self, url: str) -> str:
        """把 cookiejar 中与目标相关的 Cookie 与设备 Cookie 合并。"""
        merged: Dict[str, str] = self._extra_cookies()
        host = urllib.parse.urlparse(url).hostname or ""
        for c in self.jar:
            domain = (c.domain or "").lstrip(".")
            if not domain or host == domain or host.endswith("." + domain):
                merged[c.name] = c.value or ""
        return "; ".join(f"{k}={v}" for k, v in merged.items() if v != "")

    # -- 底层请求 ------------------------------------------------------
    def request(
        self,
        path: str,
        data: Optional[Dict[str, Any]] = None,
        weapi: bool = False,
        method: Optional[str] = None,
        timeout: float = 15.0,
        retries: int = 2,
    ) -> Dict[str, Any]:
        """POST 一个接口。weapi=True 时走加密通道。"""
        data = dict(data or {})
        if weapi:
            data.setdefault("csrf_token", self.csrf)
            params, enc_sec = weapi_encrypt(data)
            url = f"{API_HOST}/weapi/{path[5:] if path.startswith('/api/') else path.lstrip('/')}"
            body = urllib.parse.urlencode({"params": params, "encSecKey": enc_sec})
        else:
            url = f"{API_HOST}{path}"
            body = urllib.parse.urlencode(data)

        headers = dict(BASE_HEADERS)
        headers["Cookie"] = self._cookie_header(url)
        headers["Content-Length"] = str(len(body.encode()))

        last_err: Optional[Exception] = None
        for attempt in range(retries + 1):
            req = urllib.request.Request(
                url, data=body.encode("utf-8"), headers=headers,
                method=method or "POST",
            )
            try:
                with self.opener.open(req, timeout=timeout) as resp:
                    raw = resp.read().decode("utf-8", "replace")
                result = safe_json(raw, None)
                if result is None:
                    # 服务端没给出可解析的应答 —— 属于「没说话」，不是业务错误
                    raise NetworkError(t('服务器返回了无法解析的内容'), None)
                return result
            except ApiError:
                raise
            except urllib.error.HTTPError as exc:
                last_err = exc
                try:
                    payload = exc.read().decode("utf-8", "replace")
                except Exception:
                    payload = ""
                info = safe_json(payload, {}) or {}
                code = info.get("code")
                if exc.code in (405, 406) or code in (405, 406):
                    raise ApiError(friendly_code_message(code or exc.code), code) from exc
            except urllib.error.URLError as exc:
                # 证书校验失败重试没有意义，直接告诉用户怎么办
                reason = getattr(exc, "reason", None)
                if isinstance(reason, ssl.SSLCertVerificationError):
                    raise NetworkError(
                        t('SSL 证书校验失败：{reason}。若系统缺少受信任的根证书，'
                          '可用环境变量 SSL_CERT_FILE 指定 CA 证书包路径后重试。',
                          reason=reason),
                        None,
                    ) from exc
                last_err = exc
            except (TimeoutError, ConnectionError, OSError) as exc:
                last_err = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
        raise NetworkError(t('网络请求失败：{last_err}', last_err=last_err), None)

    def get(self, url: str, timeout: float = 15.0) -> bytes:
        """普通 GET（用于下载音频流等）。"""
        headers = dict(BASE_HEADERS)
        headers.pop("Content-Type", None)
        headers["Cookie"] = self._cookie_header(url)
        req = urllib.request.Request(url, headers=headers, method="GET")
        with self.opener.open(req, timeout=timeout) as resp:
            return resp.read()

    def open_url(self, url: str, timeout: float = 15.0):
        headers = dict(BASE_HEADERS)
        headers.pop("Content-Type", None)
        headers["Cookie"] = self._cookie_header(url)
        req = urllib.request.Request(url, headers=headers, method="GET")
        return self.opener.open(req, timeout=timeout)

    # -- 抽象检查 ------------------------------------------------------
    @staticmethod
    def check(result: Dict[str, Any], tip: str = t('请求失败')) -> Dict[str, Any]:
        code = result.get("code")
        if code is not None and code != 200:
            raise ApiError(friendly_code_message(code, str(result.get("message") or result.get("msg") or "")) or tip, code)
        return result

    # -- 匿名登录 ------------------------------------------------------
    def anonymous_register(self) -> bool:
        """匿名注册，获取游客凭证（失败不影响主流程）。"""
        if self.logged_in or self.anon_registered:
            return False
        try:
            device_id = self.device.get("deviceId", "")
            res = self.request(
                "/api/register/anonimous",
                {"username": encode_anon_username(device_id)},
                weapi=True,
                timeout=8,
                retries=0,
            )
            if res.get("code") == 200:
                self.anon_registered = True
                self.save_cookies()
                return True
        except Exception:
            pass
        return False
