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

import os
import sys
from typing import List, Optional, Tuple

try:  # ctypes.wintypes 在三大平台上都能导入，这里只是提前准备好
    import ctypes
    from ctypes import wintypes
except Exception:  # pragma: no cover - 理论上不会发生
    ctypes = None  # type: ignore[assignment]
    wintypes = None  # type: ignore[assignment]

IS_WINDOWS = sys.platform == "win32"

# --------------------------------------------------------------------------
# 控制台输入记录（INPUT_RECORD）
# --------------------------------------------------------------------------
# 只用到 EventType 和 bKeyDown 两个字段，但偏移必须和 Windows SDK 一致：
#   INPUT_RECORD  { WORD EventType; KEY_EVENT_RECORD Event; }  → EventType@0, Event@4
#   KEY_EVENT_RECORD { BOOL bKeyDown; WORD wRepeatCount; WORD wVirtualKeyCode;
#                      WORD wVirtualScanCode; union uChar; DWORD dwControlKeyState; }
# EventType == 1 表示 KEY_EVENT。
if ctypes is not None and wintypes is not None:
    class _KeyEventRecord(ctypes.Structure):  # type: ignore[misc]
        # 类型刻意用定宽的 ctypes 类型，而不是 wintypes.BOOL / WORD / DWORD：
        # 后者在 LP64 平台（Linux）上是 8 字节的 c_long，排出来的结构体
        # 偏移和 Windows SDK 里的定义对不上。这里固定成 Windows 侧的大小。
        _fields_ = [
            ("bKeyDown", ctypes.c_int32),      # BOOL
            ("wRepeatCount", ctypes.c_uint16),  # WORD
            ("wVirtualKeyCode", ctypes.c_uint16),
            ("wVirtualScanCode", ctypes.c_uint16),
            ("uChar", ctypes.c_uint16),         # union { WCHAR UnicodeChar; WORD AsciiChar; }
            ("dwControlKeyState", ctypes.c_uint32),   # DWORD
        ]

    class _InputRecord(ctypes.Structure):  # type: ignore[misc]
        _fields_ = [
            ("EventType", ctypes.c_uint16),     # WORD
            ("Event", _KeyEventRecord),
        ]
else:  # pragma: no cover - 防御性分支
    _KeyEventRecord = None  # type: ignore[assignment,misc]
    _InputRecord = None  # type: ignore[assignment,misc]

_KEY_EVENT = 1
_STD_INPUT_HANDLE = -10
_INVALID_HANDLE_VALUE = 0xFFFFFFFFFFFFFFFF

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
    "=": "\x1b[13~",   # F3
    ">": "\x1b[14~",   # F4
}

# msvcrt 的模式常量（不在 msvcrt 里定义，得自己写）
_O_BINARY = 0o00020
_ENABLE_PROCESSED_INPUT = 0x0001
_ENABLE_LINE_INPUT = 0x0002
_ENABLE_ECHO_INPUT = 0x0008
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004

# 控制键状态位（见 Windows SDK 的 CONTROL_KEY_STATE）
_LEFT_CTRL_PRESSED = 0x0008
# 虚拟键码：空格
_VK_SPACE = 0x20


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
        if ctypes is None or wintypes is None:
            return False
        try:
            kernel32 = ctypes.windll.kernel32          # type: ignore[attr-defined]
            kernel32.GetStdHandle.restype = wintypes.HANDLE
            kernel32.GetStdHandle.argtypes = [ctypes.c_uint32]
            kernel32.GetConsoleMode.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(ctypes.c_uint32)]
            kernel32.SetConsoleMode.argtypes = [
                wintypes.HANDLE, ctypes.c_uint32]
            handle = kernel32.GetStdHandle(-11)        # STD_OUTPUT_HANDLE
            if not handle or handle == _INVALID_HANDLE_VALUE:
                return False
            mode = ctypes.c_uint32()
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
    def _pending_key(self) -> bool:
        """输入缓冲区里是否还有待处理的按键。

        优先用自己 Peek 输入记录的实现判断，而不是 ``msvcrt.kbhit()``：
        有的 CRT 实现里 ``kbhit()`` 只统计"带 ASCII 字符"的按键事件，
        而方向键的 INPUT_RECORD 里 UnicodeChar 为 0，会被整条漏掉 ——
        表现就是方向键完全没反应（上下键找不回历史命令）。
        Peek 不消费输入，所以和 ``msvcrt.getwch()`` 可以配合使用。
        """
        pending = self._peek_pending_key()
        if pending is not None:
            return pending
        try:
            import msvcrt
            return bool(msvcrt.kbhit())
        except Exception:
            return False

    def _peek_pending_key(self) -> Optional[bool]:
        """Peek 控制台输入记录，判断是否还有 KEY_EVENT(bKeyDown=True)。

        返回 None 表示"判断不了"（拿不到控制台句柄等），调用方应回退到
        ``msvcrt.kbhit()``。
        """
        events = self._peek_key_events()
        if events is None:
            return None
        return bool(events)

    def _peek_key_events(self) -> Optional[List[Tuple[int, int]]]:
        """Peek 输入缓冲区里还没被读走的按键事件。

        返回 ``[(虚拟键码, 控制键状态), ...]``（只含 bKeyDown 的 KEY_EVENT）；
        **判断不了**（拿不到控制台句柄 / API 失败）时返回 None。

        为什么要 Peek：MSVCRT 的 ``getwch()`` 用 ``'\x00'`` 兼表两种含义 ——
        「特殊键的前缀」和「Ctrl-Space（= Ctrl-@，NUL）」。光看返回值分不开，
        只能回头看输入记录里的**虚拟键码**与**控制键状态**。
        """
        if ctypes is None or wintypes is None or _InputRecord is None:
            return None
        try:
            kernel32 = ctypes.windll.kernel32          # type: ignore[attr-defined]
            kernel32.GetStdHandle.restype = wintypes.HANDLE
            kernel32.GetStdHandle.argtypes = [ctypes.c_uint32]
            kernel32.GetNumberOfConsoleInputEvents.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(ctypes.c_uint32)]
            kernel32.PeekConsoleInputW.argtypes = [
                wintypes.HANDLE, ctypes.c_void_p, ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_uint32)]
            handle = kernel32.GetStdHandle(_STD_INPUT_HANDLE)
            if not handle or handle == _INVALID_HANDLE_VALUE:
                return None
            count = ctypes.c_uint32()
            if not kernel32.GetNumberOfConsoleInputEvents(
                    handle, ctypes.byref(count)):
                return None
            if not count.value:
                return []
            buf = (_InputRecord * int(count.value))()
            read = ctypes.c_uint32()
            if not kernel32.PeekConsoleInputW(
                    handle, ctypes.byref(buf), ctypes.sizeof(buf),
                    ctypes.byref(read)):
                return None
            out: List[Tuple[int, int]] = []
            for i in range(int(read.value)):
                rec = buf[i]
                if rec.EventType == _KEY_EVENT and rec.Event.bKeyDown:
                    out.append((int(rec.Event.wVirtualKeyCode),
                                int(rec.Event.dwControlKeyState)))
            return out
        except Exception:
            return None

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
                # 先 Peek 再 getwch：Ctrl-Space 与「特殊键前缀」在
                # getwch() 的返回值上都是 '\x00'，只有输入记录里分得开。
                peeked = self._peek_key_events()
                if peeked is None:
                    # 判断不了（拿不到控制台句柄等）：退回 kbhit()
                    if not self._pending_key():
                        break
                elif not peeked:
                    break
                ch = msvcrt.getwch()
            except Exception:
                break
            if ch == "\x00" and peeked:
                # Ctrl-Space 在 Windows 控制台里是 NUL（= Ctrl-@），
                # 和「特殊键前缀」撞车。虚拟键码是空格且按住了 Ctrl
                # → 它就是 Ctrl-Space，原样交给 parse_input 判定。
                vk, ctrl_state = peeked[0]
                if vk == _VK_SPACE and (ctrl_state & _LEFT_CTRL_PRESSED):
                    out.append("\x00")
                    continue
            if ch in ("\x00", "\xe0"):
                # 特殊键（方向键等）：紧接着还有一个扫描码。
                #
                # 关键点：扫描码是 MSVCRT 缓存在**自己内部**的，
                # msvcrt.kbhit() 看不到它（kbhit() 只看控制台输入队列）。
                # 所以这里**绝不能**用 kbhit() 判断"还有没有下一个字符"——
                # 一旦判定没有就 break，扫描码被丢掉，这个键就彻底没了
                # （表现：Windows 上上下键找不回历史命令）。
                # 必须无条件把扫描码读出来：MSVCRT 契约保证下一个
                # getwch() 立刻返回它，不会阻塞。
                try:
                    code = msvcrt.getwch()
                except Exception:
                    break
                seq = _ANSI_BY_SCANCODE.get(code)
                if seq:
                    out.append(seq)
                else:
                    # 未收录的扫描码：丢弃，但别像以前那样塞个空串进去
                    # （空串等于静默吞键，排障时完全看不到线索）。
                    self._debug("未识别的扫描码: %r" % (code,))
                continue
            if ch == "\x03":                      # Ctrl-C：当成普通按键交给上层
                out.append("\x03")
                continue
            if ch in ("\r", "\n"):
                out.append("\r")
                continue
            out.append(ch)
        return out

    @staticmethod
    def _debug(msg: str) -> None:
        """调试信息：设了 NCM_DEBUG 才输出。"""
        if os.environ.get("NCM_DEBUG"):
            sys.stderr.write("[winconsole] %s\n" % msg)
            try:
                sys.stderr.flush()
            except Exception:
                pass
