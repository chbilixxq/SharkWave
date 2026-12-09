#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import getpass
from typing import Callable, TYPE_CHECKING

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

def prompt_secret(app: Application, label: str,
                  callback: Callable[[str], None],
                  secure: bool = True) -> None:
    """请求一次“行内输入”：secure=True 用 ● 掩码（密码），
    secure=False 明文回显（短信验证码）；纯文本模式退化到 getpass/input。"""
    if getattr(app, "supports_secret", False):
        app.secret_active = True
        app.secret_label = label
        app.secret_buf = ""
        app.secret_mask = secure
        app.secret_cb = callback
        return
    try:
        value = getpass.getpass(label) if secure else input(label)
    except Exception:
        try:
            value = input(label)
        except (EOFError, KeyboardInterrupt):
            value = ""
    callback(value)
