#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import queue
import shutil
import signal
import sys
import threading
import time
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

# termios / tty 只在 POSIX 存在；Windows 上没有这两个模块，
# 直接顶层 import 会让整个包在 Windows 上 ImportError（打包后的 exe 起不来）。
# 这里做成可选依赖：拿不到就退化为「非 raw 模式」运行，功能不缺失。
try:
    import termios
    import tty
except ImportError:            # Windows / 无 termios 的环境
    termios = None            # type: ignore[assignment]
    tty = None                # type: ignore[assignment]

# select 在 Windows 上只能用于 socket，不能拿来等标准输入；
# 那边靠 winconsole 的轮询实现等价逻辑（见 _reader_windows）。
try:
    import select
except ImportError:            # 理论上没有 select 的平台
    select = None             # type: ignore[assignment]

# SIGWINCH 同样是 POSIX 专有（Windows 上没有窗口尺寸变化信号），
# 尺寸变化靠下面每帧轮询 os.get_terminal_size() 兜底。
_HAS_SIGWINCH = hasattr(signal, "SIGWINCH")

from ..ansi import ansi_cut, ansi_width, center_ansi, fit_line
from ..constants import APP_NAME
from ..i18n import list_sep, t
from ..keys import ESC_TIMEOUT, KeyEvent, flush_esc, parse_input
from ..render import (
    adaptive_layout,
    progress_bar,
    render_lyric_panel,
    render_player_panel,
)
from ..security import is_sensitive_command, sanitize_history
from ..textwidth import disp_width, fmt_time, fold_segments, out_width, slice_disp
from ..util import clamp
from .comment import (
    comment_view,
    current_entry,
    entry_count,
    load_comments,
    load_more,
    load_more_comments,
    select_entry,
    send_comment,
    toggle_comment_like,
    toggle_floor,
)
from .winconsole import IS_WINDOWS as _IS_WINDOWS
from .winconsole import WinConsole

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

#: 输入行为空时的**音量快捷键** → 实际执行的命令。
#:
#: 注册四个符号而不是只有 ``+`` / ``-``：没有小键盘的机器上，
#: ``+`` 要按 Shift+``=``、``-`` 要按 Shift+``_``，终端送过来的是
#: ``=`` / ``_`` —— 只认 ``+`` / ``-`` 的话，这类键盘根本按不到音量快捷键。
#:
#: ``=`` 与 ``+`` 同义（音量+），``_`` 与 ``-`` 同义（音量-）。
#: 这四个符号**只在输入行为空时**才是快捷键（不能作为命令的开头），
#: 否则 ``vol +5`` / ``seek -30`` 这类命令就再也打不出来了。
_VOLUME_KEYS = {
    "+": "vol +5",
    "=": "vol +5",
    "-": "vol -5",
    "_": "vol -5",
}


def _fold_hint(cols: int, groups: List[Tuple[int, str]]) -> str:
    """把全屏视图底部的按键提示折叠进 ``cols`` 列（P3-16）。

    以前提示是**一整条消息**，宽度不够时只能从右边硬切 ——
    而最右边的「q 返回」（怎么退出）恰好最先被切掉，
    窄终端用户根本不知道自己按什么能出去。

    现在改成**整段丢弃**：

    * 优先级 ``0`` 的片段（怎么退出）**永远保留**；
    * 其余片段按优先级从高到低整段塞入，塞不下就整段丢掉（绝不切半句）；
    * 窄到连「q 返回」都放不下时，退化成只剩一个键名 ``q``。
    """
    avail = max(0, cols - 1)          # 开头留一个空格，别贴着行首
    must = [text for prio, text in groups if prio <= 0]
    if must and disp_width(must[0]) > avail:
        return (" q")[:max(0, cols)]
    return " " + fold_segments(groups, avail)


# --------------------------------------------------------------------------
# 交互式终端界面（全屏 TUI：输出区 + 实况面板 + 命令行）
# --------------------------------------------------------------------------

class TerminalUI:
    TICK = 0.28                      # 刷新周期（秒）
    BUSY_ICON = "⟳ "                 # “正在…”提示前缀（EAW=N，恒占 1 列）
    BUSY_MIN_COLS = 8                # 提示至少要占的列数（太窄就不显示）

    def __init__(self, app: Application):
        self.app = app
        self.theme = app.theme
        self.input_text = ""
        self.cursor = 0
        self.history: List[str] = self._load_history()
        self.hist_pos: Optional[int] = None
        self.hist_stash = ""
        self.prev_frame: List[str] = []
        self._pending = b""
        self._raw = False
        self._saved_termios: Optional[Any] = None
        self._resized = True
        self._quit_hint = False
        # 上一个 l 被「加载更多」吃掉了（见 _handle_char）：
        # 如果紧接着的字符能拼出某个命令的前缀，就把 l 还回去，
        # 否则 list / login / logout / lyric 这些命令就输不出来了。
        self._swallowed_l = False
        self._cursor_row = 1                # 光标所在的行（1 起算，见 build_frame）
        self.key_queue: "queue.Queue[List[KeyEvent]]" = queue.Queue()
        self._win = WinConsole()
        self.cols, self.rows = self._terminal_size()
        self.app.supports_secret = True      # TUI 支持“● 掩码”安全输入
        self.app.supports_browse = True      # TUI 支持全屏回看输出
        # “正在…”提示一变就重画（P2-9）
        self.app.set_busy_listener(self._on_busy_changed)

    # -- 终端管理 ------------------------------------------------------
    def _terminal_size(self) -> Tuple[int, int]:
        try:
            ts = os.get_terminal_size(0)
            return max(20, ts.columns), max(6, ts.lines)
        except OSError:
            pass
        return shutil.get_terminal_size((80, 24)).columns, \
            shutil.get_terminal_size((80, 24)).lines

    def _write(self, text: str) -> None:
        try:
            sys.stdout.write(text)
            sys.stdout.flush()
        except (BrokenPipeError, ValueError):
            self.app.running = False

    def _enter(self) -> None:
        if sys.stdin.isatty() and sys.stdout.isatty():
            # raw 模式需要 termios；Windows 上没有，走 msvcrt 路径
            if termios is not None and tty is not None:
                try:
                    self._saved_termios = termios.tcgetattr(0)
                    tty.setraw(0)
                    self._raw = True
                except (termios.error, OSError):
                    self._raw = False
            else:
                self._raw = self._win.enter_raw()
            self._write("\x1b[?1049h")        # 切换备用屏幕
            self._write("\x1b[?25l")          # 隐藏光标（渲染时临时显示）
        if _HAS_SIGWINCH:
            try:
                signal.signal(signal.SIGWINCH, self._on_winch)
            except (ValueError, OSError, RuntimeError):
                # 非主线程 / 不支持该信号时忽略：尺寸变化有轮询兜底
                pass

    def _leave(self) -> None:
        self._write("\x1b[?25h")
        if self._raw:
            self._write("\x1b[?1049l")
            if self._saved_termios is not None and termios is not None:
                try:
                    termios.tcsetattr(0, termios.TCSADRAIN, self._saved_termios)
                except (termios.error, OSError):
                    pass
            else:
                self._win.leave_raw()
        else:
            self._write("\n")

    def _on_winch(self, *_args: Any) -> None:
        self._resized = True
        if os.environ.get("NCM_DEBUG"):
            try:
                sys.stderr.write("[debug] SIGWINCH\n")
                sys.stderr.flush()
            except Exception:
                pass

    def _reader(self) -> None:
        """后台线程：读取标准输入原始字节。"""
        if _IS_WINDOWS:
            self._reader_windows()
            return
        while self.app.running:
            try:
                data = os.read(0, 4096)
            except (OSError, ValueError):
                break
            if not data:
                self.key_queue.put([KeyEvent("key", name="eof")])
                break
            events, self._pending = parse_input(self._pending + data)
            if events:
                self.key_queue.put(events)
            if self._pending == b"\x1b":
                # 挂着一个孤立 ESC：再等一小会儿，看它是 Esc 键还是序列前缀
                extra = self._read_more(ESC_TIMEOUT)
                if extra:
                    events, self._pending = parse_input(self._pending + extra)
                    if events:
                        self.key_queue.put(events)
                else:
                    events, self._pending = flush_esc(self._pending)
                    if events:
                        self.key_queue.put(events)
        self.app.running = False

    def _read_more(self, timeout: float) -> bytes:
        """在 ``timeout`` 秒内再读一点输入；超时或出错返回空串。

        只在 POSIX 上用（Windows 的标准输入不走 select，见 _reader_windows）。
        """
        if select is None:
            return b""
        try:
            ready, _, _ = select.select([0], [], [], timeout)
        except (OSError, ValueError):
            return b""
        if not ready:
            return b""
        try:
            return os.read(0, 4096)
        except (OSError, ValueError):
            return b""

    def _reader_windows(self) -> None:
        """Windows 上用 msvcrt 读键：os.read(0) 在控制台上不可靠。"""
        while self.app.running:
            chunks = self._win.read_keys()
            if not chunks:
                time.sleep(0.05)
                continue
            data = "".join(chunks).encode("utf-8", "replace")
            events, self._pending = parse_input(self._pending + data)
            if events:
                self.key_queue.put(events)
            if self._pending == b"\x1b":
                # Windows 控制台发不出半个序列：方向键是按扫描码合成出来的
                # 完整 ANSI 串，getwch() 返回的孤立 '\x1b' 只可能是 Esc 键，
                # 所以这里不用等超时，直接判定。
                events, self._pending = flush_esc(self._pending)
                if events:
                    self.key_queue.put(events)
        self.app.running = False

    # -- 历史记录 ------------------------------------------------------
    def _history_path(self) -> str:
        return os.path.join(self.app.cfg_dir, "history.txt")

    def _load_history(self) -> List[str]:
        """读历史记录，并把**已经落盘**的凭证行清掉。

        老版本会把 ``login cookie <MUSIC_U>`` 原样写进 ``history.txt``，
        升级程序并不会让那些明文凭证自己消失 —— 这里读的时候顺手清理一次，
        并把清理后的内容写回磁盘。
        """
        path = self._history_path()
        try:
            with open(path, encoding="utf-8") as fh:
                lines = [ln.rstrip("\n") for ln in fh if ln.strip()]
        except OSError:
            return []
        clean = sanitize_history(lines)
        if len(clean) != len(lines):
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    for ln in clean[-200:]:
                        fh.write(ln + "\n")
            except OSError:
                pass
        return clean[-200:]

    def _save_history(self, line: str) -> None:
        if not line.strip():
            return
        if is_sensitive_command(line):
            # 凭证类命令**整行不落盘**，也不进内存历史（上箭头翻不到它）。
            # 脱敏后写盘（login cookie ***）没有意义：回车执行必然失败。
            return
        if self.history and self.history[-1] == line:
            return
        self.history.append(line)
        self.history = self.history[-200:]
        try:
            with open(self._history_path(), "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass

    # -- 输入处理 ------------------------------------------------------
    def handle_events(self, events: List[KeyEvent]) -> None:
        if self.app.qr_active:
            for ev in events:
                self._handle_qr_event(ev)
            return
        if self.app.cm_active:
            for ev in events:
                self._handle_cm_event(ev)
            return
        if self.app.browse:
            for ev in events:
                self._handle_browse_event(ev)
            return
        if self.app.secret_active:
            for ev in events:
                if not self._handle_secret(ev):
                    return
            return
        for ev in events:
            if ev.kind == "key":
                if not self._handle_key(ev.name):
                    return
            elif ev.kind == "kind_char":
                self._handle_char(ev.char)

    # -- 全屏二维码视图（扫码登录） -------------------------------------
    def _close_qr(self) -> None:
        app = self.app
        if not app.qr_active:
            return
        app.qr_active = False
        if app.qr_url and app.qr_status and t('过期') not in app.qr_status \
                and t('成功') not in app.qr_status:
            app.println(t('（二维码视图已关闭，后台仍会继续等待扫码；输入 login qr 可重新打开视图）'), "muted")
            app.println(t('备用：在手机浏览器/App 打开 {_app_qr_url} 完成确认；若在电脑浏览器打开，会登录网页版（登录态留在浏览器），可用 login cookie <MUSIC_U> 导入程序', _app_qr_url=app.qr_url), "muted")

    def _handle_qr_event(self, ev: KeyEvent) -> None:
        # 二维码视图只负责“看”：q / Esc / Enter 返回，其余忽略
        if ev.kind == "kind_char":
            if ev.char in ("q", "Q"):
                self._close_qr()
            return
        name = ev.name
        if name in ("q", "esc", "enter", "ctrl-c", "ctrl-b", "backspace"):
            self._close_qr()
        elif name == "ctrl-l":
            self._resized = True
        elif name == "eof":
            self.app.running = False

    def _build_qr_frame(self, cols: int, rows: int) -> List[str]:
        """整屏显示二维码 + 链接 + 状态；行数不够时给出明确提示而非残缺二维码。"""
        app = self.app
        frame = [""] * rows
        lines = app.qr_lines
        need = app.qr_need_rows or (len(lines) + 3)
        header = self.theme.paint(center_ansi(
            t(' {APP_NAME} · 扫码登录 ', APP_NAME=APP_NAME), cols), "bold", "accent")
        status = (
            self.theme.paint(" ", "bold")
            + self.theme.paint(app.qr_status or t('等待扫码…'), "warning", "bold")
            + self.theme.paint(t('\u3000· 约 3 分钟有效 · q 返回（后台继续等待）'), "muted")
        )
        avail_qr = rows - 3          # 表头 + 链接 + 状态
        if len(lines) > avail_qr:
            # 中途被缩小窗口：宁可显示“放不下”的说明，也不给半截二维码
            frame[0] = header
            warn = self.theme.paint(
                t(' 终端行数不足：二维码需约 {need} 行，当前 {rows} 行，显示不完整将无法扫描。请放大终端后重新 login qr', need=need, rows=rows), "error")
            frame[1] = center_ansi(ansi_cut(warn, cols - 2), cols)
            frame[2] = center_ansi(self.theme.paint(app.qr_url, "info"), cols)
            frame[rows - 1] = fit_line(status, cols)
            return frame
        frame[0] = header
        for i, ln in enumerate(lines):
            frame[1 + i] = center_ansi(ln, cols)
        url_row = 1 + len(lines)
        if url_row < rows - 1:
            frame[url_row] = center_ansi(
                self.theme.paint(app.qr_url, "dim"), cols)
        frame[rows - 1] = fit_line(status, cols)
        return frame

    # -- 全屏评论页 ----------------------------------------------------
    def _close_cm(self) -> None:
        app = self.app
        if not app.cm_active:
            return
        app.cm_active = False
        app.cm_composing = False
        app.cm_reply_to = 0
        app.cm_reply_parent = 0
        app.cm_reply_name = ""
        song = app.cm_song
        if song:
            app.println(t('（评论页已关闭：《{_song_name} - {_song_artist}》共 {_app_cm_total} 条，输入 cm 可再次打开）', _song_name=song.name, _song_artist=song.artist, _app_cm_total=app.cm_total), "muted")

    def _cm_page_rows(self) -> int:
        return max(1, self.rows - 3)

    def _handle_cm_event(self, ev: KeyEvent) -> None:
        """评论页按键。

        光标是**条目级**的（一条评论，或它展开后的每条回复）：
        ``j/k/Up/Down`` 挪条目并让视口跟着走；``PgUp/PgDn/空格`` 仍按**行**翻页。

        ``s`` 展开 / 收起楼中楼，``v`` 点赞，``i`` 回复当前条目，``c`` 发表新评论，
        ``l`` 按光标所在位置加载更多（展开块内 → 更多回复），``Enter`` 永远加载更多评论。
        """
        app = self.app
        if app.cm_composing:                     # 正在写评论 / 回复
            if ev.kind == "kind_char":
                if ev.char.isprintable() and len(app.cm_input) < 300:
                    app.cm_input += ev.char
                return
            name = ev.name
            if name == "enter":
                send_comment(app)
            elif name == "backspace":
                app.cm_input = app.cm_input[:-1]
            elif name in ("esc", "ctrl-c"):
                app.cm_input = ""
                app.cm_composing = False
                app.cm_reply_to = 0
                app.cm_reply_parent = 0
                app.cm_reply_name = ""
                app.cm_status = t('已取消输入')
            elif name == "eof":
                app.running = False
            return

        page = self._cm_page_rows()
        lines, entries = comment_view(app)
        total_rows = len(lines)

        def scroll(delta: int) -> None:
            app.cm_offset = int(clamp((app.cm_offset or 0) + delta,
                                      0, max(0, total_rows - 1)))

        def jump(to_last: bool) -> None:
            """跳到首条 / 末条：光标跟着走。"""
            app.cm_sel = (len(entries) - 1) if (to_last and entries) else 0
            app.cm_offset = max(0, total_rows - page) if to_last else 0

        def start_reply() -> None:
            entry = current_entry(app)
            if not entry:
                app.cm_status = t('没有可回复的评论')
                return
            c = entry["comment"]
            cid = int(c.get("commentId") or 0)
            if not cid:
                app.cm_status = t('没有可回复的评论')
                return
            app.cm_reply_to = cid
            app.cm_reply_parent = int(entry["parent"] or cid)
            app.cm_reply_name = str(((c.get("user") or {}).get("nickname")) or t('匿名'))
            app.cm_composing = True
            app.cm_input = ""
            app.cm_status = t('输入内容后回车回复（Esc 取消）')

        def start_new() -> None:
            app.cm_reply_to = 0
            app.cm_reply_parent = 0
            app.cm_reply_name = ""
            app.cm_composing = True
            app.cm_input = ""
            app.cm_status = t('输入内容后回车发表（Esc 取消）')

        if ev.kind == "kind_char":
            ch = ev.char
            if ch in ("q", "Q"):
                self._close_cm()
            elif ch == "j":
                select_entry(app, +1, page)
            elif ch == "k":
                select_entry(app, -1, page)
            elif ch == " ":
                scroll(+page)
            elif ch == "g":
                jump(False)
            elif ch == "G":
                jump(True)
            elif ch == "l":
                load_more(app)
            elif ch in ("r", "R"):
                app.cm_status = t('正在刷新…')
                app.run_job(t('加载评论'), lambda: load_comments(app, reset=True))
            elif ch == "s":
                toggle_floor(app)
            elif ch == "v":
                toggle_comment_like(app)
            elif ch in ("i", "I"):
                start_reply()
            elif ch in ("c", "C"):
                start_new()
            return

        name = ev.name
        if name in ("q", "esc", "ctrl-b", "ctrl-c"):
            self._close_cm()
        elif name in ("pgdn",):
            scroll(+page)
        elif name == "pgup":
            scroll(-page)
        elif name == "down":
            select_entry(app, +1, page)
        elif name == "up":
            select_entry(app, -1, page)
        elif name == "home":
            jump(False)
        elif name == "end":
            jump(True)
        elif name == "enter":
            load_more_comments(app)
        elif name == "ctrl-l":
            self._resized = True
        elif name == "eof":
            app.running = False

    def _build_cm_frame(self, cols: int, rows: int) -> List[str]:
        """整屏评论页：表头 + 评论窗口 + 状态行 + 输入/提示行。"""
        app = self.app
        theme = self.theme
        frame = [""] * rows
        song = app.cm_song
        title = t(' 评论 · {_song_name_if_song_else___} - {_song_artist_if_song_else___} ', _song_name_if_song_else___=song.name if song else '', _song_artist_if_song_else___=song.artist if song else '')
        if app.cm_loading and not app.cm_comments:
            meta = t('加载中…')
        else:
            meta = t('共 {_app_cm_total} 条 · 已加载 {_len_app_cm_comments_}', _app_cm_total=app.cm_total, _len_app_cm_comments_=len(app.cm_comments))
            if app.cm_loading:
                meta += t(' · 加载中…')
        header = (theme.paint(slice_disp(title, max(12, cols // 2)), "bold", "heading")
                  + theme.paint(slice_disp("· " + meta, cols // 2), "muted"))
        frame[0] = fit_line(header, cols)

        avail = max(1, rows - 3)
        # 先把光标夹回合法范围（渲染要靠它上色），再渲染
        total_entries = entry_count(app)
        if total_entries:
            app.cm_sel = int(clamp(app.cm_sel or 0, 0, total_entries - 1))
        else:
            app.cm_sel = 0
        lines, _entries = comment_view(app)
        app.cm_offset = int(clamp(app.cm_offset or 0, 0, max(0, len(lines) - 1)))
        window = lines[app.cm_offset:app.cm_offset + avail]
        for i in range(avail):
            frame[1 + i] = fit_line(window[i] if i < len(window) else "", cols)

        status = (theme.paint(" ", "muted")
                  + theme.paint(app.cm_status or " ", "warning"))
        frame[rows - 2] = fit_line(status, cols)
        if app.cm_composing:
            label = (t(' 回复@{name} > ', name=app.cm_reply_name) if app.cm_reply_to
                     else t(' 发表评论 > '))
            compose = (theme.paint(label, "success", "bold")
                       + app.cm_input)
            frame[rows - 1] = fit_line(ansi_cut(compose, cols - 1)
                                       if ansi_width(compose) >= cols else compose,
                                       cols)
        else:
            hint = _fold_hint(cols, [
                (1, t('j/k 上下条')),
                (2, t('v 点赞')),
                (3, t('s 楼中楼')),
                (4, t('i 回复')),
                (5, t('c 发表评论')),
                (6, t('l 更多')),
                (7, t('r 刷新')),
                (0, t('q 返回')),
            ])
            frame[rows - 1] = fit_line(theme.paint(hint, "muted"), cols)
        return frame

    # -- 全屏浏览（翻页） ----------------------------------------------
    def _page_rows(self) -> int:
        """浏览模式一屏能显示的行数（底部两行是状态行 + 按键提示行）。"""
        return max(1, self.rows - 2)

    def _open_browse(self, move: int = 0) -> None:
        """进入全屏浏览；move 为相对屏幕底部内容的行偏移。"""
        app = self.app
        page = self._page_rows()
        total = len(app.messages)
        if app.browse and app.browse_offset is not None:
            base = app.browse_offset
        else:
            base = max(0, total - page) + app.scroll
        app.browse = True
        app.browse_offset = int(clamp(base + move, 0, max(0, total - 1)))

    def _close_browse(self) -> None:
        self.app.browse = False
        self.app.browse_offset = None

    def _browse_page(self, delta_pages: int) -> None:
        app = self.app
        page = self._page_rows()
        total = len(app.messages)
        base = app.browse_offset if app.browse_offset is not None else 0
        app.browse_offset = int(clamp(base + delta_pages * page,
                                      0, max(0, total - 1)))

    def _browse_move(self, delta: int) -> None:
        """浏览视图里上下移动**一行**（j/k 与方向键共用）。"""
        app = self.app
        total = len(app.messages)
        app.browse_offset = int(clamp(
            (app.browse_offset or 0) + delta, 0, max(0, total - 1)))

    def _handle_browse_event(self, ev: KeyEvent) -> None:
        """浏览模式按键：j/k/Up/Down 翻行、PgUp/PgDn/空格 翻页、g/G 首尾、q 返回。

        **上下键在浏览视图里用来上下翻一行**（和 j/k 一样）——
        进来看输出时最顺手的就是逐行滚动；翻页仍然用 PgUp / PgDn / 空格。
        找回历史命令在浏览视图里改用 Ctrl-P / Ctrl-N —— 这两个键在任何
        界面下都只做这一件事，不会被浏览视图吃掉（v1.0.3.1 的那条修复
        依然成立：浏览视图里也能直接回填历史命令）。
        提示符下（不在浏览视图里）上下键照旧是找回历史命令。
        """
        app = self.app
        total = len(app.messages)
        if ev.kind == "kind_char":
            ch = ev.char
            if ch in ("q", "Q"):
                self._close_browse()
            elif ch == "j":
                self._browse_move(+1)
            elif ch == "k":
                self._browse_move(-1)
            elif ch == " ":
                self._browse_page(+1)
            elif ch == "g":
                app.browse_offset = 0
            elif ch == "G":
                app.browse_offset = max(0, total - self._page_rows())
            elif ch == "l":
                # 浏览输出时也能加载更多的搜索结果（和评论页同一个手势）
                self._load_more_results()
            return
        name = ev.name
        if name in ("q", "esc", "ctrl-b", "ctrl-c", "enter", "backspace"):
            self._close_browse()
        elif name == "up":
            self._browse_move(-1)
        elif name == "down":
            self._browse_move(+1)
        elif name == "ctrl-p":
            self._close_browse()
            self._history_move(-1)
        elif name == "ctrl-n":
            self._close_browse()
            self._history_move(+1)
        elif name == "pgdn":
            self._browse_page(+1)
        elif name == "pgup":
            self._browse_page(-1)
        elif name == "home":
            app.browse_offset = 0
        elif name == "end":
            app.browse_offset = max(0, total - self._page_rows())
        elif name == "ctrl-l":
            self._resized = True
        elif name == "eof":
            app.running = False

    def _handle_secret(self, ev: KeyEvent) -> bool:
        """密码等安全输入：只回显 ●，不写入历史。"""
        app = self.app
        if ev.kind == "kind_char":
            if ev.char.isprintable():
                app.secret_buf += ev.char
            return True
        name = ev.name
        if name == "enter":
            cb, buf = app.secret_cb, app.secret_buf
            app.secret_active = False
            app.secret_buf = ""
            app.secret_cb = None
            if cb:
                cb(buf)
            return True
        if name == "backspace":
            app.secret_buf = app.secret_buf[:-1]
        elif name in ("ctrl-c", "ctrl-d", "esc"):
            cb = app.secret_cb
            app.secret_active = False
            app.secret_buf = ""
            app.secret_cb = None
            app.warn(t('已取消输入'))
            if cb:
                cb("")
        elif name == "eof":
            app.running = False
            return False
        return True

    def _handle_key(self, name: str) -> bool:
        """返回 False 表示请求退出循环。"""
        app = self.app
        self._swallowed_l = False          # 非字符键：被吃掉的 l 不再补回
        if name == "enter":
            line = self.input_text
            self.input_text = ""
            self.cursor = 0
            self.hist_pos = None
            self._save_history(line)
            self.render(force=True)          # 先回显命令行
            # 退出词表只有一份（app.EXIT_WORDS），终端层不再另抄一份 ——
            # 以前这里抄的那份少了 "bye"，两边迟早分叉（P2-10）。
            app.execute(line)
            return not app.running
        if name == "backspace":
            if self.cursor > 0:
                self.input_text = (self.input_text[:self.cursor - 1]
                                   + self.input_text[self.cursor:])
                self.cursor -= 1
            return True
        if name == "delete":
            if self.cursor < len(self.input_text):
                self.input_text = (self.input_text[:self.cursor]
                                   + self.input_text[self.cursor + 1:])
            return True
        if name == "left":
            self.cursor = max(0, self.cursor - 1)
        elif name == "right":
            self.cursor = min(len(self.input_text), self.cursor + 1)
        elif name == "home":
            self.cursor = 0
        elif name == "end":
            self.cursor = len(self.input_text)
        elif name == "up":
            self._history_move(-1)
        elif name == "down":
            self._history_move(+1)
        elif name == "pgup":
            self._open_browse(-max(3, (self.rows - 2) // 2))
        elif name == "pgdn":
            self._open_browse(max(3, (self.rows - 2) // 2))
        elif name == "ctrl-b":
            self._open_browse(0)
        elif name == "tab":
            self._complete()
        elif name == "ctrl-c":
            if self.input_text:
                self.input_text = ""
                self.cursor = 0
            else:
                self.app.info(t('（输入 quit 退出，help 查看帮助）'))
            self.hist_pos = None
        elif name == "ctrl-d":
            if not self.input_text:
                app.running = False
                return False
        elif name == "ctrl-l":
            self._resized = True
        elif name == "ctrl-u":
            self.input_text = self.input_text[self.cursor:]
            self.cursor = 0
        elif name == "ctrl-w":
            head = self.input_text[:self.cursor].rstrip()
            if head:
                idx = max(head.rfind(" "), head.rfind("，"))
                head = head[:idx + 1] if idx >= 0 else ""
            self.input_text = head + self.input_text[self.cursor:]
            self.cursor = len(head)
        elif name == "ctrl-a":
            self.cursor = 0
        elif name == "ctrl-e":
            self.cursor = len(self.input_text)
        elif name == "ctrl-p":
            self._history_move(-1)
        elif name == "ctrl-n":
            self._history_move(+1)
        elif name == "ctrl-s":
            # 预填搜索命令：光标停在末尾，接着敲关键词回车即可
            self.input_text = "search "
            self.cursor = len(self.input_text)
            self.hist_pos = None
        elif name == "ctrl-space":
            app.execute("pause")
        elif name == "f3":
            app.execute("prev")
        elif name == "f4":
            app.execute("next")
        elif name == "eof":
            app.running = False
            return False
        return True

    def _history_move(self, delta: int) -> None:
        if not self.history:
            return
        if self.hist_pos is None:
            if delta > 0:
                return
            self.hist_stash = self.input_text
            self.hist_pos = len(self.history)
        self.hist_pos += delta
        if self.hist_pos >= len(self.history):
            self.hist_pos = None
            self.input_text = self.hist_stash
            self.cursor = len(self.input_text)
            return
        self.hist_pos = max(0, self.hist_pos)
        self.input_text = self.history[self.hist_pos]
        self.cursor = len(self.input_text)

    def _insert(self, char: str) -> None:
        if char.isprintable():
            self.input_text = (self.input_text[:self.cursor] + char
                               + self.input_text[self.cursor:])
            self.cursor += len(char)
            # 手输过内容后，上箭头重新从最新一条历史开始（和 shell 一致）
            self.hist_pos = None

    def _handle_char(self, char: str) -> None:
        """普通字符：输入行为空时，``+`` / ``-`` 用来调音量。

        **只有输入行为空时**才拦这些键 —— 否则 ``vol +5`` / ``seek -30``
        这类命令就再也打不出来了（``+`` / ``-`` 会被音量键吃掉）。
        没有哪条命令以这些符号开头，所以这个取舍是安全的。

        注册的是**四个**符号 ``+ - = _``，而不是只有 ``+`` / ``-``：
        没有小键盘的机器上，``+`` 要按 Shift+``=``、``-`` 要按 Shift+``_``，
        终端发过来的是 ``=`` / ``_`` —— 不把它们一并注册上，
        用户就根本按不到音量快捷键了。``=`` 与 ``+`` 同义（音量+），
        ``_`` 与 ``-`` 同义（音量-）。
        """
        if self._swallowed_l:
            # 上一个 l 被「加载更多」吃掉了。如果它加上这个字符正好是某个
            # 命令的前缀（li / ll / ly…），说明用户其实想输命令
            # （list / login / logout / lyric）—— 把 l 还回去。
            self._swallowed_l = False
            if self.app.command_candidates("l" + char):
                self._insert("l")
                self._insert(char)
                return
        if not self.input_text and char in _VOLUME_KEYS:
            self.app.execute(_VOLUME_KEYS[char])
            return
        if not self.input_text and char == "l" and self._load_more_results():
            # 有搜索结果而且还有下一页时，l 是「加载更多」（和评论页同一个手势）
            self._swallowed_l = True
            return
        self._insert(char)

    # -- 搜索结果：按 l 加载更多 ---------------------------------------
    def _load_more_results(self) -> bool:
        """按 ``l`` 加载下一页搜索结果。

        返回 True 表示「l 被当成加载更多」；返回 False 表示当前**没有**可加载的
        搜索结果 —— 这时 ``l`` 应当照常是字符（否则就输不出以 l 开头的命令了，
        比如 login）。

        以前这一步是一条命令（``more``），用户得先记住命令名、再去敲它；
        现在和评论页一样，搜索结果页直接按 ``l`` 就加载更多。
        """
        app = self.app
        res = app.results
        if res is None or not res.has_more:
            return False
        app.busy = t('正在加载更多结果…')
        app.run_job(t('加载更多'), self._load_more_results_job)
        return True

    def _load_more_results_job(self) -> None:
        """后台线程里跑：请求下一页并追加打印。"""
        app = self.app
        items = app.load_more_results()
        if not items:
            app.warn(t('没有更多结果了'))
            return
        self._print_results_page(items)

    def _print_results_page(self, items: List[Any]) -> None:
        """把新加载的一页结果**追加**打印到输出区。"""
        app = self.app
        res = app.results
        if res is None:
            return
        width = out_width(app)
        # 追加之后 items 的序号是连续的：接着上一段的序号往下排
        start = len(res.items) - len(items) + 1
        rows = [item.row(start + i, width) for i, item in enumerate(items)]
        header = t('「{_nxt_query}」第 {_nxt_page} 页（共 {_nxt_total} 条）',
                   _nxt_query=res.query, _nxt_page=res.page, _nxt_total=res.total)
        if res.is_song_kind:
            footer = t('play <序号> 播放 · l 加载更多')
        else:
            opener = {"artist": "artist", "album": "album"}.get(res.kind, "pl")
            footer = t('{opener} <序号> 打开 · l 加载更多', opener=opener)
        app.table(rows, header=header, footer=footer)

    def _complete(self) -> None:
        """Tab 补全：命令名 / 常用子命令。"""
        text = self.input_text
        parts = text.split(" ")
        if len(parts) == 1:
            prefix = parts[0].lower()
            if not prefix:
                return
            cands = self.app.command_candidates(prefix)
            if len(cands) == 1:
                self.input_text = cands[0] + " "
                self.cursor = len(self.input_text)
            elif cands:
                self.app.info(t('可补全：') + list_sep().join(cands[:8]))
            return
        cmd = self.app.resolve_command(parts[0])
        subcmds = getattr(cmd, "subcmds", None) if cmd else None
        if subcmds:
            prefix = parts[-1]
            cands = sorted(c for c in subcmds if c.startswith(prefix))
            if len(cands) == 1:
                parts[-1] = cands[0]
                self.input_text = " ".join(parts)
                self.cursor = len(self.input_text)
            elif cands:
                self.app.info(t('可补全：') + list_sep().join(cands[:8]))

    # -- 「正在…」提示（P2-9）-----------------------------------------
    def _on_busy_changed(self, text: str) -> None:
        """``app.busy`` 变化时的回调（界面层唯一的 busy 读入口）。

        * **主线程**（同步命令里写 busy）：立刻重画 —— 命令接下来就要去
          阻塞式请求网络，这一帧是用户在等待期间唯一能看到的反馈。
        * **其它线程**（后台任务 / 下载进度）：不能直接重画 —— 那会和主
          线程的输出交错，把终端画面写花。交给主循环的下一次重画即可
          （``TICK`` 0.28 秒一次）。
        """
        if threading.current_thread() is not threading.main_thread():
            return
        try:
            # allow_browse_pending=False：这条路径只补一帧“正在…”提示，
            # 不该顺手把“输出过长自动进全屏浏览”提前触发
            self.render(allow_browse_pending=False)
        except Exception:                  # noqa: BLE001 —— 界面出错不许带崩命令
            pass

    # -- 渲染 ----------------------------------------------------------
    def build_frame(self) -> List[str]:
        app, engine, cfg = self.app, self.app.engine, self.app.cfg
        # 尺寸检测：优先响应 SIGWINCH，同时每帧轮询一次 ioctl 作为兜底
        # （有些终端复用器 / 容器环境不会投递 SIGWINCH）
        cols_now, rows_now = self._terminal_size()
        if (cols_now, rows_now) != (self.cols, self.rows):
            self.cols, self.rows = cols_now, rows_now
            self._resized = True
        if self._resized:
            self._resized = False
            self.prev_frame = []
            self._write("\x1b[2J")
        # 底部快捷键栏：整栏放得下才留两行（命令行 + 快捷键栏），
        # 放不下就只留命令行那一行 —— 多出来的那行还给输出 / 实况区。
        show_bar = self._shortcut_bar_fits(self.cols)
        layout = adaptive_layout(self.cols, self.rows,
                                 bottom_rows=2 if show_bar else 1)
        cols, rows = layout["cols"], layout["rows"]
        # 光标默认落在最后一行（二维码页 / 评论页 / 浏览页）；
        # 主页面底部有「命令行 + 快捷键栏」两行，光标要挪到命令行那行。
        self._cursor_row = rows
        if os.environ.get("NCM_DEBUG"):
            try:
                sys.stderr.write(f"[debug] resize -> {cols}x{rows}\n")
                sys.stderr.flush()
            except Exception:
                pass
        out_h, live_h = layout["out_h"], layout["live_h"]
        app.output_width = cols                      # 供命令排版使用
        app.output_height = out_h
        app.screen_rows = rows

        # 0a) 全屏二维码视图（扫码登录）优先级最高
        if app.qr_active:
            return self._build_qr_frame(cols, rows)

        # 0b) 全屏评论页（浏览全部 + 发表）
        if app.cm_active:
            return self._build_cm_frame(cols, rows)

        # 0) 全屏浏览模式：整屏显示输出历史 + 底部状态行
        if app.browse:
            return self._build_browse_frame(cols, rows)

        frame: List[str] = [""] * rows

        # 1) 输出区（自上而下滚动缓冲）
        msgs = app.messages
        if app.scroll <= 0:
            shown = msgs[-out_h:] if out_h else []
        else:
            end = max(out_h, len(msgs) - app.scroll)
            shown = msgs[max(0, end - out_h):end]
        out_lines = [""] * (out_h - len(shown)) + list(shown)
        for i in range(out_h):
            frame[i] = fit_line(out_lines[i] if i < len(out_lines) else "", cols)

        # 2) 实况区
        start = out_h
        mode = layout["mode"]
        if mode == "wide":
            left_w, right_w = layout["left_w"], layout["right_w"]
            left = render_player_panel(engine, left_w, live_h, self.theme, cfg)
            right = render_lyric_panel(engine, right_w, live_h, self.theme, cfg)
            for i in range(live_h):
                left_line = fit_line(left[i] if i < len(left) else "", left_w)
                right_line = fit_line(right[i] if i < len(right) else "", right_w)
                frame[start + i] = left_line + right_line
        elif mode == "stack" and live_h >= 8:
            player_h = max(5, live_h * 2 // 5)
            lyric_h = live_h - player_h
            top = render_player_panel(engine, cols, player_h, self.theme, cfg)
            bottom = render_lyric_panel(engine, cols, lyric_h, self.theme, cfg)
            for i in range(player_h):
                frame[start + i] = fit_line(top[i] if i < len(top) else "", cols)
            for i in range(lyric_h):
                frame[start + player_h + i] = fit_line(
                    bottom[i] if i < len(bottom) else "", cols)
        else:   # mini：极简两行状态 + 歌词行
            for i in range(live_h):
                frame[start + i] = fit_line(self._mini_line(i, cols, live_h), cols)

        # 3) 输入行（倒数第二行）+ 快捷键栏（最后一行）；
        #    放不下时没有快捷键栏，命令行就是最后一行。
        if show_bar:
            self._cursor_row = rows - 1
            frame[rows - 2] = self._prompt_line(cols)
            frame[rows - 1] = fit_line(self._shortcut_line(cols), cols)
        else:
            self._cursor_row = rows
            frame[rows - 1] = self._prompt_line(cols)
        return frame

    def _build_browse_frame(self, cols: int, rows: int) -> List[str]:
        """全屏浏览：输出缓冲区 + 状态行（页码）+ 按键提示行。"""
        app = self.app
        page = max(1, rows - 2)
        total = len(app.messages)
        offset = app.browse_offset
        if offset is None:
            offset = max(0, total - page)
        offset = int(clamp(offset, 0, max(0, total - 1)))
        app.browse_offset = offset
        window = app.messages[offset:offset + page]
        frame: List[str] = [""] * rows
        for i in range(page):
            frame[i] = fit_line(window[i] if i < len(window) else "", cols)
        first = offset + 1 if total else 0
        last = offset + len(window)
        status = (
            self.theme.paint(t(' 浏览 '), "bold", "heading")
            + self.theme.paint(t('{first}-{last}/{total} 行', first=first, last=last, total=total), "bold")
        )
        frame[rows - 2] = fit_line(status, cols)
        hint = _fold_hint(cols, [
            (1, t('j/k/Up/Down 翻行')),
            (2, t('PgUp/PgDn/空格 翻页')),
            (3, t('g/G 首尾')),
            (4, t('Ctrl-P/Ctrl-N 历史')),
            (0, t('q 返回')),
        ])
        frame[rows - 1] = fit_line(self.theme.paint(hint, "muted"), cols)
        return frame

    def _mini_line(self, idx: int, cols: int, live_h: int) -> str:
        engine = self.app.engine
        if idx == 0:
            song = engine.current
            if not song:
                return self.theme.paint(t('未在播放 · help 查看命令'), "muted")
            icon = engine.status_icon()
            return (self.theme.paint(icon, "success", "bold")
                    + f" {slice_disp(song.name, max(4, cols - 12))} - "
                    + slice_disp(song.artist, max(4, cols // 3)))
        if idx == 1:
            pos, dur = engine.position(), engine.duration
            # 进度条**后面不挂数字**（P3-17）。
            #
            # 原来那里挂的是**音量**（`engine.volume`）—— 一个播放期间**恒定不变**
            # 的常量，紧跟在进度条后面，看着就像「进度一直卡在 100%」。
            # 用户要的是「进度后面别挂数字」，所以整段去掉；
            # 音量在宽屏面板里本来就有（`♪ 音量 80%`），窄屏极简模式下省掉不亏。
            #
            # 进度条宽度改成**按实际时间文本算**，把腾出来的列数还给进度条 ——
            # 极简模式每一列都金贵。（写死 `cols - 20` 是为了给那个数字留位。）
            time_txt = f"{fmt_time(pos)}/{fmt_time(dur)}"
            bar_w = max(8, cols - disp_width(time_txt) - 2)
            bar = progress_bar(engine.progress(), bar_w, self.theme)
            return (self.theme.paint(time_txt, "value") + " " + bar)
        sheet = engine.lyric
        n = idx - 2
        if sheet and not sheet.empty():
            i = sheet.index_at(engine.position())
            li = i + n - (live_h - 3) // 2 if i >= 0 else n
            if 0 <= li < len(sheet.lines):
                cur = (li == i)
                # 「›」是歧义宽度字符（CJK Windows 上占 2 列）：当前行与普通行
                # 的前缀必须占同样的列数，否则歌词会一行深一行浅。
                marker = "›"
                marker_w = disp_width(marker)
                text = slice_disp(sheet.lines[li].main or "…",
                                  max(4, cols - marker_w - 1))
                if cur:
                    return self.theme.paint(marker + " " + text, "warning", "bold")
                return self.theme.paint(" " * marker_w + " " + text, "muted")
        return ""

    def _shortcut_segments(self) -> List[Tuple[int, str]]:
        """快捷键栏的六段（顺序 = 显示顺序，数字 = 折叠优先级）。"""
        return [
            (4, t('Ctrl-S 搜索')),
            (1, t('Ctrl-Space 播放/暂停')),
            (2, t('F3 上一首')),
            (2, t('F4 下一首')),
            (3, t('+ 音量+')),
            (3, t('- 音量-')),
        ]

    def _shortcut_bar_fits(self, cols: int) -> bool:
        """六段**整栏**放得下吗（含行首那个空格）。

        放不下就**整栏不画**：以前是按优先级折叠，窄到最后那一行是空的
        却仍然占着一行 —— 内容区白少一行。半截栏也不如没有。
        宽度按**当前语言的实际显示列宽**算（CJK 算 2 列），并且**每帧重算** ——
        终端随时会 resize。
        """
        full = " " + " | ".join(text for _prio, text in self._shortcut_segments())
        return disp_width(full) <= cols

    def _shortcut_line(self, cols: int) -> str:
        """主页面底部（命令行**下面**）的快捷键栏。

        调用方已经用 :meth:`_shortcut_bar_fits` 判定过「放得下才画」，
        这里的折叠只是**保险**（万一整栏刚好差一列，也不会硬切）。
        """
        avail = max(0, cols - 1)          # 开头留一个空格，别贴着行首
        return self.theme.paint(
            " " + fold_segments(self._shortcut_segments(), avail, sep=" | "),
            "muted")

    def _prompt_line(self, cols: int) -> str:
        if self.app.secret_active:
            label = self.app.secret_label or t('请输入：')
            if self.app.secret_mask:
                echo = "●" * len(self.app.secret_buf)
            else:
                echo = self.app.secret_buf
            line = self.theme.paint(label, "warning") + echo
        else:
            prompt = self.theme.paint("> ", "success", "bold")
            text = self.input_text
            before, at, after = text[:self.cursor], text[self.cursor:self.cursor + 1], text[self.cursor + 1:]
            # 光标：反显（SGR 7）。光标**落在已有字符上**时反显那个字符；
            # 光标在**行尾**（最常见的情况：命令行还是空的）时反显一个空格 ——
            # 否则没有字符可反显，光标等于没画（P3-25）。
            cursor = self.theme.paint(at or " ", "reverse")
            body = before + cursor + after
            line = prompt + body
        # 右端贴“正在…”提示（P2-9）：用户终于看得到程序在忙什么
        line = self._with_busy(line, cols)
        # 保留行末一个空格，避免光标换行
        if ansi_width(line) >= cols:
            line = ansi_cut(line, cols - 1)
        return line

    def _with_busy(self, line: str, cols: int) -> str:
        """把“正在…”提示贴到命令行右端（放不下就不贴）。

        提示用 ``slice_disp`` 按**显示列宽**截断，不能用 ``str`` 切片 ——
        中文是全角字符，按字符数截会溢出（CJK Windows 上更糟）。
        """
        busy = self.app.busy
        if not busy:
            return line
        used = ansi_width(line)
        # 至少留 1 列空隙 + 行末 1 列（避免光标换行）
        avail = cols - used - 2
        if avail < self.BUSY_MIN_COLS:
            return line                     # 太窄就别贴，把命令行让给用户
        # “⟳”是 East_Asian_Width=N 的字符，任何终端都占 1 列
        prefix = self.BUSY_ICON
        text = slice_disp(busy, avail - disp_width(prefix))
        badge = self.theme.paint(prefix + text, "warning")
        gap = cols - 1 - used - ansi_width(badge)
        if gap < 1:
            return line
        return line + " " * gap + badge

    def _cursor_col(self) -> int:
        if self.app.secret_active:
            label = self.app.secret_label or t('请输入：')
            return min(self.cols, disp_width(label) + len(self.app.secret_buf) + 1)
        base = 2 + disp_width(self.input_text[:self.cursor])
        return min(self.cols, base + 1)

    def render(self, force: bool = False, allow_browse_pending: bool = True) -> None:
        if not self.app.running:
            return
        app = self.app
        if allow_browse_pending and (app.browse_pending is not None
                                     and not app.qr_active and not app.cm_active):
            # 有超长输出待展示：进入全屏浏览并定位到该次输出的开头
            offset = int(clamp(app.browse_pending or 0, 0,
                               max(0, len(app.messages) - 1)))
            app.browse_pending = None
            app.browse = True
            app.browse_offset = offset
        try:
            frame = self.build_frame()
        except (OSError, ValueError):
            self.app.running = False
            return
        if force or frame != self.prev_frame:
            out: List[str] = []
            full = force or not self.prev_frame or len(frame) != len(self.prev_frame)
            if full:
                out.append("\x1b[2J")
                for i, line in enumerate(frame):
                    out.append(f"\x1b[{i + 1};1H\x1b[2K{line}")
            else:
                for i, (new, old) in enumerate(zip(frame, self.prev_frame)):
                    if new != old:
                        out.append(f"\x1b[{i + 1};1H\x1b[2K{new}")
            out.append(f"\x1b[{self._cursor_row};{self._cursor_col()}H\x1b[?25h")
            self._write("".join(out))
            self.prev_frame = frame

    # -- 主循环 --------------------------------------------------------
    def run(self) -> None:
        self._enter()
        reader = threading.Thread(target=self._reader, daemon=True)
        reader.start()
        try:
            self.app.startup()
            self.render(force=True)
            while self.app.running:
                events: List[KeyEvent] = []
                try:
                    events = self.key_queue.get(timeout=self.TICK)
                except queue.Empty:
                    pass
                while True:                     # 一次循环内清空按键队列
                    try:
                        events += self.key_queue.get_nowait()
                    except queue.Empty:
                        break
                if events:
                    self.handle_events(events)
                    if not self.app.running:
                        break
                self.app.pump_events()
                self.render()
        except KeyboardInterrupt:
            self.app.info(t('（Ctrl-C）输入 quit 退出'))
        finally:
            try:
                self.app.shutdown()
            finally:
                self._leave()
