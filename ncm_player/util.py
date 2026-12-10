#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import tempfile
import time
from typing import Any, List

from .constants import APP_ROOT
from .i18n import t

# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def ensure_dir(path: str) -> str:
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def now_ms() -> int:
    return int(time.time() * 1000)


def safe_json(text: Any, default: Any = None) -> Any:
    try:
        return json.loads(text)
    except Exception:
        return default


def is_writable_dir(path: str) -> bool:
    """目录存在（或能创建）且可写。"""
    if not path:
        return False
    probe = ""
    try:
        os.makedirs(path, exist_ok=True)
        # 用唯一文件名做探针：并发调用（多进程）时不会互相覆盖，
        # 也不会在目录里留下同名垃圾文件
        fd, probe = tempfile.mkstemp(prefix=".probe-", dir=path)
        try:
            os.write(fd, b"ok")
        finally:
            os.close(fd)
        return True
    except OSError:
        return False
    finally:
        if probe:
            try:
                os.remove(probe)
            except OSError:
                pass


class ConfigDirError(RuntimeError):
    """找不到任何可写的配置目录。"""


# 最近一次 config_home() 的提示（需要让用户看见，所以不能只写日志）
_LAST_NOTICE: str = ""


def config_home() -> str:
    """配置目录。

    解析顺序（取第一个可写的）::

        $NCM_CONFIG_DIR
        $XDG_CONFIG_HOME/ncm-player
        ~/.config/ncm-player
        <程序目录>/.ncm-player        # 便携模式

    **候选链里没有临时目录**。以前最后一档是 ``$TMPDIR/ncm-player``，
    系统清理临时目录后配置、Cookie、设备标识会全部消失，用户只看到
    「突然退出登录、设置全没了」，而且无处可查。宁可启动失败并给出
    明确指引，也不要静默丢数据。
    """
    global _LAST_NOTICE
    _LAST_NOTICE = ""
    candidates: List[str] = []
    custom = os.environ.get("NCM_CONFIG_DIR")
    if custom:
        candidates.append(custom)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        candidates.append(os.path.join(xdg, "ncm-player"))
    home = os.path.expanduser("~")
    if home and home != "~":
        candidates.append(os.path.join(home, ".config", "ncm-player"))
    portable = os.path.join(APP_ROOT, ".ncm-player")
    candidates.append(portable)

    for path in candidates:
        if not path:
            continue
        if is_writable_dir(path):
            if path == portable:
                _LAST_NOTICE = t(
                    '配置目录不可写，已退回到程序目录下的便携模式：{path}'
                    '（卸载即丢失，建议设置 NCM_CONFIG_DIR）',
                    path=path)
            return path
    raise ConfigDirError(t(
        '找不到可写的配置目录（已尝试：{paths}）。'
        '请设置环境变量 NCM_CONFIG_DIR 指向一个可写目录后重试。',
        paths=("、".join(c for c in candidates if c))))


def config_home_notice() -> str:
    """最近一次 :func:`config_home` 产生的用户可见提示（没有则为空串）。"""
    return _LAST_NOTICE


def data_home(app_name: str = "sharkwave") -> str:
    """用户数据目录（XDG 规范）：``$XDG_DATA_HOME/<app_name>``。

    下载目录默认落在这里，而不是程序目录 —— 程序目录可能是只读的
    （``/Applications``、``/usr/local/bin``），打包成单文件运行时还可能是
    PyInstaller / Nuitka 的临时解压目录。
    """
    base = str(os.environ.get("XDG_DATA_HOME", "") or "").strip()
    if not base:
        home = os.path.expanduser("~")
        if home and home != "~":
            base = os.path.join(home, ".local", "share")
    if not base:
        return ""
    return os.path.join(base, app_name)
