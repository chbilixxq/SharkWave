#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Dict

from .constants import ESC

# --------------------------------------------------------------------------
# 主题 / ANSI 颜色
# --------------------------------------------------------------------------

class Theme:
    """终端配色，支持 NO_COLOR 与单色模式。"""

    _CODES = {
        "reset": "0", "bold": "1", "dim": "2", "underline": "4",
        "red": "31", "green": "32", "yellow": "33", "blue": "34",
        "magenta": "35", "cyan": "36", "white": "37",
        "bred": "91", "bgreen": "92", "byellow": "93", "bblue": "94",
        "bmagenta": "95", "bcyan": "96", "bwhite": "97",
        "gray": "90",
    }

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._cache: Dict[str, str] = {}

    def enable(self, value: bool = True) -> None:
        self.enabled = value
        self._cache.clear()

    def __getattr__(self, name: str) -> str:
        if name.startswith("_"):
            raise AttributeError(name)
        if not self.enabled or name not in self._CODES:
            return ""
        if name not in self._cache:
            self._cache[name] = f"{ESC}{self._CODES[name]}m"
        return self._cache[name]

    def paint(self, text: str, *styles: str) -> str:
        if not self.enabled or not styles:
            return text
        prefix = "".join(getattr(self, s) for s in styles if s)
        if not prefix:
            return text
        return f"{prefix}{text}{self.reset}"


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
