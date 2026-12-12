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
    kind: str                 # kind_char / key
    char: str = ""
    name: str = ""


_CSI_KEYMAP = {
    ("", "A"): "up", ("", "B"): "down", ("", "C"): "right", ("", "D"): "left",
    ("", "H"): "home", ("", "F"): "end", ("1", "~"): "home", ("7", "~"): "home",
    ("4", "~"): "end", ("8", "~"): "end", ("3", "~"): "delete",
    ("5", "~"): "pgup", ("6", "~"): "pgdn", ("2", "~"): "insert",
    ("13", "~"): "f3", ("14", "~"): "f4",
    ("Z", ""): "shift-tab",
}
#: SS3 序列（``ESC O <字母>``）→ 键名。
#:
#: F1–F4 在**应用光标模式**下走 SS3（xterm 系终端在普通模式下也发这一种），
#: 光标键的 CSI 形式（``ESC [ A``）在应用模式下反而会变。
#: 本项目不启用应用光标模式，但老终端（rxvt 等）仍可能发 SS3，
#: 所以这里把 F3 / F4 也认了。
_SS3_KEYMAP = {"R": "f3", "S": "f4"}
#: 控制字符 → Ctrl 键名。
#:
#: 凡是 UI 层要处理的 Ctrl 组合，**必须**在这里有条目 —— 解析层查不到表、
#: 又 ``< 0x20`` 的字节会被「其它控制字符静默丢弃」的分支直接吞掉，
#: 压根不产生按键事件，UI 那边的处理分支就成了永远进不去的死代码。
#: 已知教训见 ``tests/test_keys.py`` 里「UI 键名 ⊆ 解析层键名」的交叉断言。
#:
#: 注意 ``8``（ctrl-h）已被 backspace 占位、``9``（ctrl-i）已被 tab 占位，
#: 不要重复映射；``0x1c``–``0x1f`` 这段在部分终端里与 Alt 组合键冲突，
#: 映射前需确认不会与下面的 Alt 处理（忽略 ESC、后一个字节照常解析）打架。
#:
#: ``0`` 是 **Ctrl-Space**（= Ctrl-@，NUL）：POSIX 终端发过来就是一个 0x00
#: 字节（不是 EOF —— EOF 是 ``read()`` 返回空字节）；Windows 控制台里它同样
#: 是 NUL，靠 ``ui/winconsole.py`` 里对输入记录的 Peek 与「特殊键前缀」
#: 区分开。
_CTRL_KEYS = {
    0: "ctrl-space", 1: "ctrl-a", 2: "ctrl-b", 3: "ctrl-c", 4: "ctrl-d",
    5: "ctrl-e", 12: "ctrl-l", 14: "ctrl-n", 16: "ctrl-p", 19: "ctrl-s",
    21: "ctrl-u", 23: "ctrl-w",
}

#: 孤立 ESC 的判定超时（秒）。
#:
#: ESC 既是一个独立按键，也是 CSI 序列（方向键、功能键）的前缀。终端把
#: 方向键发成 ``\x1b[A`` 这样的一串字节，**通常**是一次写出去的，读取时
#: 不会从中间断开；但「用户按了 Esc 键」发过来的就只有一个字节。
#: 两者在字节层面无法区分，所以约定：缓冲区末尾剩下的孤立 ESC 先挂起，
#: 由调用方等 :data:`ESC_TIMEOUT` 秒；这段时间内没有后续字节就判定成
#: Esc 键（见 :func:`flush_esc`），有后续字节就说明它是某个序列的前缀。
ESC_TIMEOUT = 0.05


def parse_input(buffer: bytes) -> Tuple[List[KeyEvent], bytes]:
    """把原始字节流解析成按键事件，返回 (事件, 未消费的字节)。

    未消费的字节有两种：**没收全的序列**（半个 CSI、多字节 UTF-8 字符）
    和**末尾孤立的 ESC**（见 :data:`ESC_TIMEOUT`）。调用方要把它们攒起来
    跟下一批数据一起再解析一次。
    """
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
            if buffer[i:i + 2] == b"\x1bO":
                # SS3 序列（ESC O <字母>）：F1–F4
                if i + 2 >= n:
                    return events, buffer[i:]          # 序列未收全
                name = _SS3_KEYMAP.get(chr(buffer[i + 2]))
                i += 3
                if name:
                    events.append(KeyEvent("key", name=name))
                continue
            if i + 1 >= n:
                # 缓冲区末尾的孤立 ESC：先挂起，等调用方按 ESC_TIMEOUT 判定
                # 它到底是 Esc 键还是某个序列的前缀（不要在这里丢掉）。
                return events, buffer[i:]
            i += 1                                    # Alt 组合：忽略 ESC，后面的字节照常解析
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


def flush_esc(buffer: bytes) -> Tuple[List[KeyEvent], bytes]:
    """把挂起的孤立 ESC 判定成 Esc 键。

    调用方应当在「等 :data:`ESC_TIMEOUT` 秒之后没有新的字节到达」时调用
    本函数 —— 那就说明这个 ESC 不是某个 CSI 序列的前缀，而是用户按下的
    Esc 键。

    ``buffer`` 不是孤立 ESC 时原样返回，不做任何事。
    """
    if buffer != b"\x1b":
        return [], buffer
    return [KeyEvent("key", name="esc")], b""
