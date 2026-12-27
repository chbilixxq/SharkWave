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

   ``'\\x00'`` 本身有**两种**含义：「特殊键的前缀」和「Ctrl-Space
   （= Ctrl-@，NUL）」，光看返回值分不开 —— 得回头看控制台输入记录里的
   虚拟键码。而且**不能只看第一条记录**：MSVCRT 读键时会跳过修饰键
   （Shift / Ctrl / Alt）的按下事件，所以 Ctrl+Space 的第一条记录其实是
   Ctrl 自己的按下事件。详见 :meth:`WinConsole._target_key`。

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
_RIGHT_CTRL_PRESSED = 0x0004
#: 「Ctrl 被按住」的两种状态位（右 Ctrl / 左 Ctrl）
_CTRL_MASK = _LEFT_CTRL_PRESSED | _RIGHT_CTRL_PRESSED
# 虚拟键码：空格
_VK_SPACE = 0x20

#: 修饰键的虚拟键码 —— **MSVCRT 读键时会跳过它们**（不产生字符）。
#:
#: Shift=0x10、Ctrl=0x11、Alt=0x12、左 Win=0x5B、右 Win=0x5C；
#: CapsLock=0x14、NumLock=0x90、ScrollLock=0x91 是状态键，一并算上。
_MODIFIER_VKS = frozenset((0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, 0x90, 0x91))


# --------------------------------------------------------------------------
# VT（ANSI 转义序列）能力判定
# --------------------------------------------------------------------------

def vt_state() -> Optional[bool]:
    """当前终端能不能用 ANSI 转义序列（VT）。

    三态，而不是两态 —— **「判断不了」和「明确不支持」必须分开**：

    * ``True``  —— 能开 VT（POSIX 终端一直支持；Windows 上成功打开）；
    * ``False`` —— **拿得到控制台，但开不了 VT**（老 conhost 之类）；
    * ``None``  —— **判断不了**：拿不到控制台句柄
      （输出被重定向 / 管道 / mintty / VS Code 集成终端）。

    为什么「判断不了」不能当成「不支持」：Git Bash / MSYS2 的 mintty 与
    VS Code 的集成终端里 stdout **不是** Windows 控制台，
    ``GetConsoleMode`` 必然失败 —— 但那些终端**完全支持 ANSI**。
    把它们当成「不支持」会把一大票正常用户挡在门外。

    非 Windows 平台一律返回 ``True``（POSIX 终端一直支持 ANSI）。
    """
    if not IS_WINDOWS:
        return True
    if ctypes is None or wintypes is None:
        return None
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
            return None                            # 拿不到控制台 → 判断不了
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return None                            # 不是控制台 → 判断不了
        new_mode = mode.value | _ENABLE_VIRTUAL_TERMINAL_PROCESSING
        # 是控制台，但开不了 VT → False；开得了 → True
        return bool(kernel32.SetConsoleMode(handle, new_mode))
    except Exception:
        return None


def vt_supported() -> bool:
    """当前终端**能不能正常渲染**界面（给启动守卫用）。

    只有**明确开不了 VT**（:func:`vt_state` 返回 ``False``）才算不支持；
    「判断不了」按支持处理 —— 见 :func:`vt_state` 的说明。
    """
    return vt_state() is not False

#: **特殊键**的虚拟键码 —— 这些键在控制台里没有字符（UnicodeChar 为 0），
#: MSVCRT 用 ``'\\x00'`` / ``'\\xe0'`` + 扫描码两字节来表示它们。
#:
#: 覆盖：PgUp / PgDn / End / Home / ← ↑ → ↓ / Insert / Delete、
#: F1–F12、小键盘的运算键与小键盘数字（NumLock 关掉时）。
#: 判定「是不是特殊键」必须看这张表：只有表里的键才会带扫描码，
#: 表外的键带 ``'\\x00'`` 一定是控制字符（如 Ctrl+@），
#: 把它当扫描码去读就会**吃掉用户接下来按的键**。
_EXTENDED_VKS = frozenset(
    (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,   # PgUp PgDn End Home ← ↑ → ↓
     0x2D, 0x2E,                                        # Insert Delete
     0x6A, 0x6B, 0x6C, 0x6D, 0x6E, 0x6F)                 # 小键盘 * + 分隔 - . /
    + tuple(range(0x60, 0x6A))                           # 小键盘 0-9
    + tuple(range(0x70, 0x7C))                           # F1-F12
)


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
        """打开 ENABLE_VIRTUAL_TERMINAL_PROCESSING，让 ANSI 序列生效。

        实际逻辑收在模块级的 :func:`vt_state` 里（启动守卫也要用同一套判定，
        两份判定迟早会分叉）。这里只负责把结果记到 ``self._vt_enabled``。
        """
        self._vt_enabled = vt_state() is True
        return self._vt_enabled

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

    @staticmethod
    def _target_key(peeked: List[Tuple[int, int]]) -> Optional[Tuple[int, int]]:
        """从待读记录里找出**真正对应当前这个字符**的那一条。

        MSVCRT 读键时会**跳过修饰键**（Shift / Ctrl / Alt / Win）的按下
        事件 —— 它们不产生字符。所以「输入缓冲区里的第一条记录」未必是
        当前这个字符的来源：Ctrl+Space 时第一条是 **Ctrl 自己的按下事件**，
        真正对应该字符的是**空格**那一条。

        拿第一条去判断会把 Ctrl-Space 误当成「特殊键前缀」，
        于是去读扫描码 —— 把用户接下来按的那个键当扫描码吃掉。
        表现就是：Windows 上按 Ctrl-Space **毫无反应**。

        返回 ``(虚拟键码, 控制键状态)``；全是修饰键时返回 None
        （说明当前没有真正待读的字符）。
        """
        for vk, ctrl_state in peeked:
            if vk in _MODIFIER_VKS:
                continue
            return vk, ctrl_state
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
            target: Optional[Tuple[int, int]] = None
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
                else:
                    target = self._target_key(peeked)
                    if target is None:
                        # 输入缓冲区里只有修饰键的按下事件。MSVCRT 会跳过
                        # 它们、不产生字符 —— 现在就 getwch() 会在 CRT 里
                        # **阻塞**（一直等下一个真字符），白白吃掉用户接下来
                        # 按的那个键。所以这里不读，直接返回，等下一轮再看。
                        break
                ch = msvcrt.getwch()
            except Exception:
                break
            if ch == "\x00" and target is not None:
                # Ctrl-Space 在 Windows 控制台里是 NUL（= Ctrl-@），
                # 和「特殊键前缀」撞车。虚拟键码是空格且按住了 Ctrl
                # → 它就是 Ctrl-Space，原样交给 parse_input 判定。
                vk, ctrl_state = target
                if vk == _VK_SPACE and (ctrl_state & _CTRL_MASK):
                    out.append("\x00")
                    continue
                if vk not in _EXTENDED_VKS:
                    # 既不是 Ctrl-Space，也不是特殊键前缀 —— 是别的控制字符
                    # （Ctrl+@ 之类）。丢掉即可，**不能**去读扫描码，
                    # 否则会吃掉用户接下来按的键。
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
