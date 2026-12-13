#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主题文件（JSON）的解析与校验。

一个主题就是一个 JSON 文件，放在 ``ncm_player/theme/`` 目录下。
**主题列表的唯一来源就是这个目录** —— 代码里不再有任何硬编码的主题表。

文件格式（完整说明见同目录下的 ``THEME_DEV.md``）::

    {
      "schema": 1,
      "id": "amethyst",              # 必须等于文件名主干
      "name": "💎 Amethyst",
      "description": "双性恋配色",
      "appearance": "dark",          # dark | light
      "mono": false,
      "terminal": {"background": "#14121E", "surface": "#1C1929"},
      "palette": {"black": "#14121E", ...},     # ANSI 16 槽位 → hex
      "roles": {"text": "#EDE6F2", ...}         # 语义角色 → 颜色
    }

颜色值有三种写法：

* ``"#RRGGBB"`` —— 真彩（``ESC[38;2;r;g;bm``）
* ``"ansi:5"`` / ``"ansi:magenta"`` —— ANSI 16 槽位，跟随终端自己的调色板
* ``"none"`` —— 不着色
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

#: ANSI 16 槽位名 → 槽位号（0-7 普通色，8-15 亮色）
ANSI_SLOTS: Dict[str, int] = {
    "black": 0, "red": 1, "green": 2, "yellow": 3,
    "blue": 4, "magenta": 5, "cyan": 6, "white": 7,
    "bright_black": 8, "bright_red": 9, "bright_green": 10,
    "bright_yellow": 11, "bright_blue": 12, "bright_magenta": 13,
    "bright_cyan": 14, "bright_white": 15,
}

#: 必需角色：少一个就算坏文件（宁可不加载，也不要半残的主题）
REQUIRED_ROLES: Tuple[str, ...] = (
    "text", "heading", "muted", "faint", "border", "focus", "accent",
    "selection", "success", "error", "warning", "info", "label",
    "symbol", "progress", "value",
)

#: 选填角色 → 回落到的角色（界面上还没有对应元素时用不到）
OPTIONAL_ROLES: Dict[str, str] = {
    "directory": "info",
    "executable": "success",
    "diff_add": "success",
    "diff_del": "error",
    "copyright": "error",
}

#: 槽位号 → SGR 前景码
_SLOT_CODES: Tuple[str, ...] = (
    "30", "31", "32", "33", "34", "35", "36", "37",
    "90", "91", "92", "93", "94", "95", "96", "97",
)

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_ANSI_RE = re.compile(r"^ansi:([0-9]|1[0-5]|[a-z_]+)$")


def slot_code(slot: int) -> str:
    """槽位号 → SGR 前景码（"31" 这种）。"""
    return _SLOT_CODES[slot % 16]


@dataclass(frozen=True)
class Color:
    """一个颜色值。

    ``kind`` 取值：``"none"``（不着色）/ ``"ansi"``（16 色槽位）/ ``"rgb"``（真彩）。
    """

    kind: str = "none"
    slot: int = 7
    rgb: Tuple[int, int, int] = (0, 0, 0)

    @property
    def is_none(self) -> bool:
        return self.kind == "none"

    def as_text(self) -> str:
        """回写成 JSON 里的写法（给开发说明与调试用）。"""
        if self.kind == "ansi":
            return "ansi:%d" % self.slot
        if self.kind == "rgb":
            return "#%02X%02X%02X" % self.rgb
        return "none"


def parse_color(value: Any) -> Color:
    """解析一个颜色值；不合法就抛 ``ValueError``（消息面向用户）。"""
    if not isinstance(value, str):
        raise ValueError("颜色必须是字符串")
    text = value.strip()
    if not text or text.lower() == "none":
        return Color()
    if _HEX_RE.match(text):
        hexed = text[1:]
        if len(hexed) == 3:
            hexed = "".join(ch * 2 for ch in hexed)
        return Color(kind="rgb",
                     rgb=(int(hexed[0:2], 16), int(hexed[2:4], 16), int(hexed[4:6], 16)))
    matched = _ANSI_RE.match(text.lower())
    if matched:
        token = matched.group(1)
        if token.isdigit():
            return Color(kind="ansi", slot=int(token))
        if token in ANSI_SLOTS:
            return Color(kind="ansi", slot=ANSI_SLOTS[token])
        raise ValueError("未知的 ANSI 槽位：%s" % token)
    raise ValueError("颜色写法不对：%s" % value)


def parse_hex(value: Any) -> Optional[Tuple[int, int, int]]:
    """解析 hex（不带 # 的三/六位）；不合法返回 None。"""
    try:
        color = parse_color("#" + str(value).strip().lstrip("#"))
    except ValueError:
        return None
    return color.rgb if color.kind == "rgb" else None


@dataclass
class ThemeSpec:
    """一个主题的完整描述。"""

    id: str
    name: str
    roles: Dict[str, Color] = field(default_factory=dict)
    description: str = ""
    author: str = ""
    version: str = ""
    appearance: str = "dark"
    mono: bool = False
    palette: Dict[str, Tuple[int, int, int]] = field(default_factory=dict)
    terminal: Dict[str, str] = field(default_factory=dict)
    source: str = ""

    @property
    def is_light(self) -> bool:
        """浅色终端主题（正文是深色，需要浅底）。"""
        return self.appearance == "light"

    def role(self, name: str) -> Optional[Color]:
        """取某个角色的颜色；选填角色缺失时按回落链找。"""
        color = self.roles.get(name)
        if color is not None:
            return color
        fallback = OPTIONAL_ROLES.get(name)
        if fallback:
            return self.roles.get(fallback)
        return None

    def label(self) -> str:
        """一行展示名：``💎 Amethyst · 双性恋配色``。"""
        parts = [self.name]
        if self.description:
            parts.append(self.description)
        if self.is_light:
            parts.append("浅色终端")
        return " · ".join(parts)


def parse_theme(data: Any, fallback_id: str = "") -> ThemeSpec:
    """把 JSON 解析后的字典变成 ``ThemeSpec``；不合法就抛 ``ValueError``。"""
    if not isinstance(data, dict):
        raise ValueError("主题文件必须是一个 JSON 对象")

    theme_id = data.get("id")
    if not isinstance(theme_id, str) or not theme_id.strip():
        raise ValueError("缺少 id")
    theme_id = theme_id.strip()
    if fallback_id and theme_id != fallback_id:
        raise ValueError("id（%s）与文件名（%s）对不上" % (theme_id, fallback_id))

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("缺少 name")
    name = name.strip()

    raw_roles = data.get("roles")
    if not isinstance(raw_roles, dict):
        raise ValueError("缺少 roles")
    roles: Dict[str, Color] = {}
    for role in REQUIRED_ROLES:
        if role not in raw_roles:
            raise ValueError("缺少角色：%s" % role)
    for role, value in raw_roles.items():
        if role not in REQUIRED_ROLES and role not in OPTIONAL_ROLES:
            continue                       # 认不出的角色直接忽略（留给以后用）
        roles[role] = parse_color(value)

    appearance = data.get("appearance", "dark")
    if appearance not in ("dark", "light"):
        appearance = "dark"

    palette: Dict[str, Tuple[int, int, int]] = {}
    raw_palette = data.get("palette")
    if isinstance(raw_palette, dict):
        for slot_name, value in raw_palette.items():
            rgb = parse_hex(value)
            if rgb is not None:
                palette[slot_name] = rgb

    terminal: Dict[str, str] = {}
    raw_terminal = data.get("terminal")
    if isinstance(raw_terminal, dict):
        for key, value in raw_terminal.items():
            if isinstance(value, str):
                terminal[key] = value

    return ThemeSpec(
        id=theme_id,
        name=name,
        roles=roles,
        description=str(data.get("description", "") or ""),
        author=str(data.get("author", "") or ""),
        version=str(data.get("version", "") or ""),
        appearance=appearance,
        mono=bool(data.get("mono", False)),
        palette=palette,
        terminal=terminal,
    )


def load_theme_file(path: Path) -> ThemeSpec:
    """读一个主题文件；出错就抛 ``ValueError``（消息面向用户）。"""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError("读取失败：%s" % exc) from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ValueError("JSON 格式不对：%s" % exc) from exc
    spec = parse_theme(data, path.stem)
    spec.source = path.name
    return spec
