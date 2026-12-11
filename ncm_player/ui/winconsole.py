#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 平台的控制台支持（msvcrt）。

POSIX 上原始模式靠 ``termios`` / ``tty``，Windows 上没有这两个模块，
需要改用 ``msvcrt`` + ``ctypes``：

1. **原始模式**：``msvcrt.setmode`` 把行缓冲关掉，按键才能一个个读出来；
   同时打开 ``ENABLE_VIRTUAL_TERMINAL_PROCESSING``，让 ANSI 转义序列
   （备用屏幕、光标定位、颜色）生效 —— 不开的话界面会全是乱码。

2. **按键读取**：``msvcrt.getwch()`` 一次返回一个字符。方向键等特殊键
   返回的是 ``\\x00`` 或 ``\\xe0`` 开头的两字节序列，这里翻译成标准的
   ANSI 序列后交给 :func:`ncm_player.keys.parse_input`，这样按键处理逻辑
   在两个平台上完全一致。

本模块只在 Windows 上被使用；其它平台导入它也只是定义常量，不会有副作用。
"""
from __future__ import annotations

import sys
from typing import List, Optional

IS_WINDOWS = sys.platform == "win32"

# --------------------------------------------------------------------------
# 特殊键 → ANSI 序列
# --------------------------------------------------------------------------
# msvcrt.getwch() 返回 '\x00' + c 或 '\xe0' + c 表示一个特殊键
_ANSI_BY_SCANCODE = {
    "H": "\x1b[A",     # 上
    "P": "\x1b[B",     # 下
    "M": "\x1b[C",     # 右
    "K": "\x1b[D",     # 左
    "G": "\x1b[H",     # Home
    "O": "\x1b[F",     # End
    "R": "\x1b[2~",    # Insert
    "S": "\x1b[3~",    # Delete
    "I": "\x1b[5~",    # PageUp
    "Q": "\x1b[6~",    # PageDown
}

# msvcrt 的模式常量（不在 msvcrt 里定义，得自己写）
_O_BINARY = 0o00020
_ENABLE_PROCESSED_INPUT = 0x0001
_ENABLE_LINE_INPUT = 0x0002
_ENABLE_ECHO_INPUT = 0x0008
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004


class WinConsole:
    """Windows 控制台状态管理。

    非 Windows 平台上本类不会被实例化，所有方法都安全地什么都不做。
    """

    def __init__(self) -> None:
        self._fd = 0
        self._orig_mode: Optional[int] = None
        self._raw = False
        self._vt_enabled = False

    # -- 原始模式 --------------------------------------------------------
    def enter_raw(self) -> bool:
        """进入原始模式，返回是否成功。"""
        if not IS_WINDOWS:
            return False
        try:
            import msvcrt
        except ImportError:
            return False
        try:
            # msvcrt 的 getmode/setmode 作用于文件描述符（int），不是 HANDLE
            self._fd = 0
            self._orig_mode = msvcrt.getmode(self._fd)
            # 关掉行缓冲(ENABLE_LINE_INPUT)与回显(ENABLE_ECHO_INPUT)：
            # 否则按一个键要等回车才被读到。
            # 再关掉 ENABLE_PROCESSED_INPUT：否则 Ctrl-C 由系统截获成
            # CTRL_C_EVENT，不会进输入缓冲区，也就读不成一个按键 ——
            # POSIX 的 raw 模式同样清了 ISIG，两边行为保持一致。
            msvcrt.setmode(self._fd, self._orig_mode & ~_ENABLE_LINE_INPUT
                           & ~_ENABLE_ECHO_INPUT & ~_ENABLE_PROCESSED_INPUT)
            self._raw = True
        except Exception:
            self._raw = False
        self._vt_enabled = self._enable_vt()
        return self._raw

    def leave_raw(self) -> None:
        """恢复原始模式。"""
        if not IS_WINDOWS or not self._raw:
            return
        try:
            import msvcrt
            if self._orig_mode is not None:
                msvcrt.setmode(self._fd, self._orig_mode)
        except Exception:
            pass
        self._raw = False

    def _enable_vt(self) -> bool:
        """打开 ENABLE_VIRTUAL_TERMINAL_PROCESSING，让 ANSI 序列生效。"""
        try:
            import ctypes
            from ctypes import wintypes
        except Exception:
            return False
        try:
            kernel32 = ctypes.windll.kernel32          # type: ignore[attr-defined]
            handle = kernel32.GetStdHandle(-11)        # STD_OUTPUT_HANDLE
            mode = wintypes.DWORD()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                return False
            new_mode = mode.value | _ENABLE_VIRTUAL_TERMINAL_PROCESSING
            if not kernel32.SetConsoleMode(handle, new_mode):
                return False
            self._vt_enabled = True
            return True
        except Exception:
            return False

    # -- 按键读取 --------------------------------------------------------
    def read_keys(self) -> List[str]:
        """读取当前可用的按键，返回 ANSI 序列 / 普通字符的字符串列表。

        没有按键可读时返回空列表（不阻塞）。
        """
        if not IS_WINDOWS:
            return []
        try:
            import msvcrt
        except ImportError:
            return []
        out: List[str] = []
        while True:
            try:
                if not msvcrt.kbhit():
                    break
                ch = msvcrt.getwch()
            except Exception:
                break
            if ch in ("\x00", "\xe0"):
                # 特殊键：后面跟一个扫描码
                try:
                    if not msvcrt.kbhit():
                        break
                    code = msvcrt.getwch()
                except Exception:
                    break
                out.append(_ANSI_BY_SCANCODE.get(code, ""))
                continue
            if ch == "\x03":                      # Ctrl-C：当成普通按键交给上层
                out.append("\x03")
                continue
            if ch in ("\r", "\n"):
                out.append("\r")
                continue
            out.append(ch)
        return out
