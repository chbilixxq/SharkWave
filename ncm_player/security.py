#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""凭证保护：识别敏感命令、脱敏历史记录、给凭证找一条不进历史的输入通道。

背景
----
``login cookie <MUSIC_U>`` 把**长期有效的会话凭证**当成命令参数敲在终端里，
而 TUI 的 ``_save_history()`` 会把整行原样追加进 ``history.txt``，
于是凭证以明文永久留在磁盘上；用 ``-c "login cookie xxx"`` 启动还会额外
落进用户 shell 自己的历史文件。``MUSIC_U`` 泄露等于账号被接管。

本模块提供三件事：

1. :func:`is_sensitive_command` —— 判断一行命令是否携带凭证；
2. :func:`redact_line` —— 把凭证替换成占位符（用于展示，不用于回显原文）；
3. :func:`credential_from_env` / :func:`read_credential_line`
   —— 让凭证可以**完全不经过命令行**，从环境变量或标准输入进来。

历史记录的策略是「敏感命令整行不落盘」，而不是「脱敏后落盘」：
脱敏后的 ``login cookie ***`` 回车执行必然失败，留着只会误导用户；
真正想重复执行时，重新敲一次 ``login cookie`` 走掩码输入即可。
"""
from __future__ import annotations

import os
import sys
from typing import List, Optional, Tuple

# --------------------------------------------------------------------------
# 敏感命令的判定
# --------------------------------------------------------------------------

#: 会携带凭证的子命令（与 ``commands/account.py`` 里 login 的分支保持一致）
SENSITIVE_SUBCOMMANDS = ("cookie", "cookies", "token", "凭证")

#: 会被判定为「登录类」的命令名（含中文别名）
LOGIN_COMMANDS = ("login", "登录")

#: 环境变量：从这里读凭证，**不会**进 shell 历史
CREDENTIAL_ENV_VARS = ("NCM_MUSIC_U",)

#: 脱敏后显示的占位符
REDACTED = "***"

#: 凭证里可能出现的键名（用于兜底识别整段 Cookie）
CREDENTIAL_KEYS = ("MUSIC_U", "__csrf")


def _split(line: str) -> List[str]:
    return str(line or "").strip().split()


def is_sensitive_command(line: str) -> bool:
    """这行命令是否携带凭证。

    判定规则：

    * ``login cookie`` / ``login token`` 及其别名 —— 必然携带凭证；
    * 任何含有 ``MUSIC_U=`` 的行 —— 整段 Cookie 粘贴，按携带凭证处理。
    """
    parts = _split(line)
    if not parts:
        return False
    cmd = parts[0].lower()
    if cmd in LOGIN_COMMANDS:
        sub = parts[1].lower() if len(parts) > 1 else ""
        if sub in SENSITIVE_SUBCOMMANDS:
            return True
    return "MUSIC_U=" in str(line or "")


def redact_line(line: str) -> str:
    """把一行命令里的凭证替换成占位符（其余部分原样保留）。"""
    parts = _split(line)
    if not parts:
        return str(line or "")
    cmd = parts[0].lower()
    if cmd in LOGIN_COMMANDS:
        sub = parts[1].lower() if len(parts) > 1 else ""
        if sub in SENSITIVE_SUBCOMMANDS:
            return " ".join(parts[:2] + [REDACTED])
    if "MUSIC_U=" in str(line or ""):
        return REDACTED
    return str(line)


def sanitize_history(lines: List[str]) -> List[str]:
    """清理历史记录：带凭证的行整行丢弃，其余原样保留。

    用于升级时清掉**已经落盘**的旧凭证 —— 老版本留下的明文不会因为升级
    而自动消失。
    """
    out: List[str] = []
    for line in lines:
        text = str(line or "").rstrip("\n")
        if not text.strip():
            continue
        if is_sensitive_command(text):
            continue
        out.append(text)
    return out


def credential_from_env() -> str:
    """从环境变量读凭证（``NCM_MUSIC_U``），没有则返回空串。

    这是**不进 shell 历史**的推荐通道：
    ``NCM_MUSIC_U='...' sharkwave`` 不会把凭证写进 ``~/.zsh_history``。
    """
    for name in CREDENTIAL_ENV_VARS:
        value = str(os.environ.get(name, "") or "").strip()
        if value:
            return value
    return ""


def parse_cookie_token(token: str) -> Tuple[str, str]:
    """从「MUSIC_U 值」或「整段 Cookie 串」里提取 ``(MUSIC_U, __csrf)``。

    放在这里而不是命令层：凭证的**解析**属于安全模块，
    命令层与音源提供方都要用它，不该互相 import。
    """
    text = str(token or "").strip().strip('"').strip("'")
    music_u, csrf = text, ""
    if "=" in text and "MUSIC_U" in text:         # 允许直接粘贴整段 Cookie
        pairs = {}
        for part in text.split(";"):              # 注意分号后常带空格
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            pairs[k.strip()] = v.strip()
        music_u = (pairs.get("MUSIC_U", "") or "").strip().strip('"').strip("'")
        csrf = (pairs.get("__csrf", "") or "").strip().strip('"').strip("'")
    return music_u, csrf


def read_credential_line(stream: Optional[object] = None) -> str:
    """从标准输入读一行凭证（``login cookie -`` 用）。

    适合从密码管理器 / ``pass show`` / 管道里喂进来，同样不进 shell 历史。
    """
    src = stream if stream is not None else sys.stdin
    try:
        line = src.readline()      # type: ignore[union-attr]
    except Exception:
        return ""
    return str(line or "").strip()
