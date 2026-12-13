#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主题：加载、解析、渲染。

主题文件放在 ``ncm_player/theme/`` 目录下的 ``*.json``，
**主题列表的唯一来源就是这个目录**（见同目录的 ``THEME_DEV.md``）。

这里还保留着一套**写死在代码里的基础单色主题** ——
它是最后一道保险：主题目录整个坏掉、用户选的文件丢失或损坏时，
程序照样能启动（只是没有颜色）。
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ..constants import ESC
from ..i18n import t
from .spec import (
    ANSI_SLOTS,
    OPTIONAL_ROLES,
    REQUIRED_ROLES,
    Color,
    ThemeSpec,
    load_theme_file,
    slot_code,
)

#: 终端不支持真彩时，拿来兜底的 ANSI 16 调色板（xterm 默认值）
#: —— 只在主题文件没写 ``palette`` 时用来做「最近色」匹配。
DEFAULT_PALETTE: Dict[str, Tuple[int, int, int]] = {
    "black": (0, 0, 0), "red": (205, 49, 49), "green": (13, 188, 121),
    "yellow": (229, 229, 16), "blue": (36, 114, 200), "magenta": (188, 63, 188),
    "cyan": (17, 168, 205), "white": (229, 229, 229),
    "bright_black": (102, 102, 102), "bright_red": (241, 76, 76),
    "bright_green": (35, 209, 139), "bright_yellow": (245, 245, 67),
    "bright_blue": (59, 142, 234), "bright_magenta": (214, 112, 214),
    "bright_cyan": (41, 184, 219), "bright_white": (255, 255, 255),
}

def theme_dir() -> Path:
    """主题目录（就在本包旁边）。"""
    return Path(__file__).resolve().parent


def supports_truecolor() -> bool:
    """终端支不支持 24 位真彩。"""
    colorterm = os.environ.get("COLORTERM", "").lower()
    if colorterm in ("truecolor", "24bit"):
        return True
    if os.environ.get("WT_SESSION"):
        return True                       # Windows Terminal
    term = os.environ.get("TERM", "").lower()
    return "truecolor" in term or "direct" in term


def fallback_spec() -> ThemeSpec:
    """代码里保留的基础单色主题 —— 主题目录坏掉时的最后一道保险。

    所有角色都是 ``none``（不着色），因此无论终端支不支持颜色，
    用它渲染出来的结果都和「单色模式」一致。
    """
    roles = {name: Color() for name in REQUIRED_ROLES}
    for name in OPTIONAL_ROLES:
        roles[name] = Color()
    return ThemeSpec(id="mono", name=t('基础单色'), roles=roles, mono=True)


def default_spec() -> ThemeSpec:
    """默认主题：目录里的 ``color.json``；读不到就用基础单色主题。"""
    path = theme_dir() / "color.json"
    try:
        return load_theme_file(path)
    except ValueError:
        return fallback_spec()


def scan_themes() -> Tuple[Dict[str, ThemeSpec], List[str]]:
    """扫描主题目录。

    返回 ``(主题表, 错误信息列表)``：

    * 主题表按 ``id`` 索引（``id`` 必须等于文件名主干）；
    * 坏文件只记一条错误，**不会影响其它主题，也不会让程序起不来**。
    """
    themes: Dict[str, ThemeSpec] = {}
    errors: List[str] = []
    directory = theme_dir()
    try:
        files = sorted(directory.glob("*.json"))
    except OSError as exc:
        errors.append(t('主题目录读取失败：{exc}', exc=exc))
        return themes, errors
    for path in files:
        try:
            spec = load_theme_file(path)
        except ValueError as exc:
            errors.append(t('主题文件 {file} 有问题：{reason}', file=path.name, reason=exc))
            continue
        themes[spec.id] = spec
    return themes, errors


def load_theme(theme_id: str) -> Tuple[Optional[ThemeSpec], str]:
    """按 id 装载主题。

    返回 ``(主题, 错误信息)``：主题读不到时返回 ``(None, 原因)``，
    由调用方决定回退到基础单色主题。
    """
    if not theme_id or not theme_id.replace("-", "").replace("_", "").isalnum():
        return None, t('主题名不合法：{name}', name=theme_id)
    path = theme_dir() / ("%s.json" % theme_id)
    if not path.is_file():
        return None, t('主题文件不存在：{file}', file=path.name)
    try:
        return load_theme_file(path), ""
    except ValueError as exc:
        return None, t('主题文件 {file} 有问题：{reason}', file=path.name, reason=exc)


class Theme:
    """终端配色。

    颜色来自主题文件（``ThemeSpec``）；``bold`` / ``dim`` / ``underline``
    这类**属性**是 ANSI 标准，不归主题管（``reverse`` 暂未支持，见 P3-25）。

    兼容旧用法：``Theme(enabled=True)`` 仍然可用 —— 此时用的是目录里的
    默认主题（``color.json``），行为与改动前一致。
    """

    #: ANSI 属性码（不属于主题配色，是终端标准）
    _ATTRS: Dict[str, str] = {
        "reset": "0", "bold": "1", "dim": "2", "underline": "4",
        # 注意：**没有 "reverse"**（SGR 7）。输入光标的反显
        # （ui/terminal.py 里的 paint(at, "reverse")）因此一直不生效 ——
        # 这是改前就有的老问题，本轮**只登记不修**（见 1.0.6 已知问题清单 P3-25）。
        # 修法：在这一行加上 "reverse": "7" 即可（单独一行改动，等另行决定）。
    }

    def __init__(self, spec: Optional[ThemeSpec] = None, enabled: bool = True,
                 truecolor: Optional[bool] = None):
        self._spec = spec
        self._base_enabled = bool(enabled)
        self._truecolor = supports_truecolor() if truecolor is None else bool(truecolor)
        self._cache: Dict[str, str] = {}

    # -- 开关 ----------------------------------------------------------
    @property
    def enabled(self) -> bool:
        """要不要上色。

        单色主题（``mono: true``）自己就会把颜色关掉，
        所以这里除了用户开关，还要看主题本身。

        注意这里取的是 ``self.spec``（会把主题解析出来并缓存），
        **不是** ``self._spec`` —— 用 ``_spec`` 的话，
        「还没解析主题」与「主题就是单色」这两种情况分不开：
        刚构造出来时 ``_spec`` 是 ``None``，``enabled`` 会返回 ``True``；
        等到别处访问过 ``spec`` 之后它又变成 ``False`` ——
        同一个对象前后给出不一样的答案，下游（比如二维码渲染）
        就会先按「有颜色」画、再按「没颜色」把颜色剥掉，画出自相矛盾的东西。
        """
        spec = self.spec
        if spec.mono:
            return False
        return self._base_enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._base_enabled = bool(value)
        self._cache.clear()

    def enable(self, value: bool = True) -> None:
        """开关颜色（旧接口，保留）。"""
        self.enabled = value

    # -- 主题 ----------------------------------------------------------
    @property
    def spec(self) -> ThemeSpec:
        """当前主题（没给就取目录里的默认主题）。"""
        if self._spec is None:
            self._spec = default_spec()
        return self._spec

    def set_spec(self, spec: ThemeSpec) -> None:
        """换主题（立即生效）。"""
        self._spec = spec
        self._cache.clear()

    @property
    def theme_id(self) -> str:
        return self.spec.id

    @property
    def truecolor(self) -> bool:
        return self._truecolor

    # -- 渲染 ----------------------------------------------------------
    def _slot_of(self, color: Color) -> int:
        """真彩降级：找最接近的 ANSI 槽位。"""
        palette = self.spec.palette or DEFAULT_PALETTE
        best_slot = 7
        best_dist = -1.0
        for name, rgb in palette.items():
            slot = ANSI_SLOTS.get(name)
            if slot is None:
                continue
            dist = ((rgb[0] - color.rgb[0]) ** 2
                    + (rgb[1] - color.rgb[1]) ** 2
                    + (rgb[2] - color.rgb[2]) ** 2)
            if best_dist < 0 or dist < best_dist:
                best_dist = dist
                best_slot = slot
        return best_slot

    def _escape(self, color: Optional[Color]) -> str:
        if color is None or color.is_none:
            return ""
        if color.kind == "ansi":
            return "%s%sm" % (ESC, slot_code(color.slot))
        if self._truecolor:
            return "%s38;2;%d;%d;%dm" % (ESC, color.rgb[0], color.rgb[1], color.rgb[2])
        return "%s%sm" % (ESC, slot_code(self._slot_of(color)))

    def _style(self, name: str) -> str:
        """样式名 → ANSI 序列；不认识的名字返回空串。"""
        if name in self._cache:
            return self._cache[name]
        if name in self._ATTRS:
            value = "%s%sm" % (ESC, self._ATTRS[name])
        else:
            value = self._escape(self.spec.role(name))
        self._cache[name] = value
        return value

    def paint(self, text: str, *styles: str) -> str:
        """给文字上色；``styles`` 里可以混角色名与属性名。"""
        if not self.enabled or not styles:
            return text
        prefix = "".join(self._style(s) for s in styles if s)
        if not prefix:
            return text
        return "%s%s%s" % (prefix, text, self._style("reset"))

    def __getattr__(self, name: str) -> str:
        """``theme.text`` 之类：返回该角色的 ANSI 序列。"""
        if name.startswith("_"):
            raise AttributeError(name)
        return self._style(name)


def strip_ansi(text: str) -> str:
    """去掉 ANSI 转义序列。"""
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
