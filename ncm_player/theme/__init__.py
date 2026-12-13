#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主题包。

* ``*.json`` —— 主题文件，**主题列表的唯一来源**（见 ``THEME_DEV.md``）
* ``spec.py`` —— 主题文件的解析与校验
* ``core.py`` —— 主题的加载与渲染

对外的接口与改动前保持一致：``from .theme import Theme`` / ``strip_ansi`` 都还能用。
"""

from __future__ import annotations

from .core import (
                   DEFAULT_PALETTE,
                   Theme,
                   default_spec,
                   fallback_spec,
                   load_theme,
                   scan_themes,
                   strip_ansi,
                   supports_truecolor,
                   theme_dir,
)
from .spec import (
                   ANSI_SLOTS,
                   OPTIONAL_ROLES,
                   REQUIRED_ROLES,
                   Color,
                   ThemeSpec,
                   load_theme_file,
                   parse_color,
                   parse_hex,
                   parse_theme,
                   slot_code,
)

__all__ = [
    "ANSI_SLOTS",
    "Color",
    "DEFAULT_PALETTE",
    "OPTIONAL_ROLES",
    "REQUIRED_ROLES",
    "Theme",
    "ThemeSpec",
    "default_spec",
    "fallback_spec",
    "load_theme",
    "load_theme_file",
    "parse_color",
    "parse_hex",
    "parse_theme",
    "scan_themes",
    "slot_code",
    "strip_ansi",
    "supports_truecolor",
    "theme_dir",
]
