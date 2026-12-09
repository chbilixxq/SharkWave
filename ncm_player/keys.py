#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


# --------------------------------------------------------------------------
# 按键解析（原始终端）
# --------------------------------------------------------------------------

@dataclass
class KeyEvent:
    kind: str                 # char / key
    char: str = ""
    name: str = ""


_CSI_KEYMAP = {
    ("", "A"): "up", ("", "B"): "down", ("", "C"): "right", ("", "D"): "left",
    ("", "H"): "home", ("", "F"): "end", ("1", "~"): "home", ("7", "~"): "home",
    ("4", "~"): "end", ("8", "~"): "end", ("3", "~"): "delete",
    ("5", "~"): "pgup", ("6", "~"): "pgdn", ("2", "~"): "insert",
    ("Z", ""): "shift-tab",
}
_CTRL_KEYS = {
    1: "ctrl-a", 3: "ctrl-c", 4: "ctrl-d", 5: "ctrl-e", 12: "ctrl-l",
    14: "ctrl-n", 16: "ctrl-p", 21: "ctrl-u", 23: "ctrl-w",
}


def parse_input(buffer: bytes) -> Tuple[List[KeyEvent], bytes]:
    """把原始字节流解析成按键事件，返回 (事件, 未消费的字节)。"""
    events: List[KeyEvent] = []
    i = 0
    n = len(buffer)
    while i < n:
        b = buffer[i]
        if b == 0x1B:
            if buffer[i:i + 2] == b"\x1b[":
                j = i + 2
                while j < n and (0x30 <= buffer[j] <= 0x3F or 0x20 <= buffer[j] <= 0x2F):
                    j += 1
                if j >= n:
                    return events, buffer[i:]          # 序列未收全
                params = buffer[i + 2:j].decode("ascii", "replace")
                final = chr(buffer[j])
                i = j + 1
                name = _CSI_KEYMAP.get((params, final))
                if name:
                    events.append(KeyEvent("key", name=name))
                continue
            i += 1                                    # 单独 ESC / Alt 组合：忽略
            continue
        if b in (13, 10):
            events.append(KeyEvent("key", name="enter"))
            i += 1
            continue
        if b in (127, 8):
            events.append(KeyEvent("key", name="backspace"))
            i += 1
            continue
        if b == 9:
            events.append(KeyEvent("key", name="tab"))
            i += 1
            continue
        if b in _CTRL_KEYS:
            events.append(KeyEvent("key", name=_CTRL_KEYS[b]))
            i += 1
            continue
        if b < 0x20:
            i += 1
            continue
        # UTF-8 多字节
        if b < 0x80:
            need = 1
        elif b >> 5 == 0b110:
            need = 2
        elif b >> 4 == 0b1110:
            need = 3
        elif b >> 3 == 0b11110:
            need = 4
        else:
            i += 1
            continue
        if i + need > n:
            return events, buffer[i:]                  # 多字节未收全
        raw = buffer[i:i + need]
        try:
            ch = raw.decode("utf-8")
        except UnicodeDecodeError:
            i += 1
            continue
        events.append(KeyEvent("kind_char", char=ch))
        i += need
    return events, b""
