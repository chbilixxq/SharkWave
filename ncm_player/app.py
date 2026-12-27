#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import queue
import threading
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .audio import configured_download_dir
from .backends import backend_platforms
from .client import ApiError, NetworkError
from .commands.registry import ALIASES, COMMANDS
from .config import Config
from .constants import APP_NAME, APP_VERSION
from .engine import PlayerEngine
from .i18n import list_sep, t
from .metacache import MetaCache, MetaPrefetcher
from .models import LyricSheet, ResultSet, Song
from .providers import get_provider
from .textwidth import fmt_time
from .theme import Theme, fallback_spec, load_theme, scan_themes
from .util import config_home, config_home_notice

# --------------------------------------------------------------------------
# 应用核心：消息缓冲 / 事件 / 任务队列
# --------------------------------------------------------------------------

#: 退出命令：这些词直接结束程序（它们**不是**注册命令，不进命令表）。
#:
#: **唯一真值来源** —— 以前 ``ui/terminal.py`` 里另抄了一份，两边内容还不一样
#: （那边少了 ``bye``）。两份真相迟早分叉（P2-10）。
EXIT_WORDS = ("quit", "exit", "q", "bye")


class Application:
    """命令与状态的中枢（与具体终端形式解耦）。"""

    MAX_MESSAGES = 600

    def __init__(self, args: Any):
        self.args = args
        self.cfg_dir = config_home()
        self.cfg_notice = config_home_notice()
        self.cfg = Config(self.cfg_dir)
        # 启动参数 --backend 只对本次运行生效：写进配置就再也回不到「自动探测」
        self.backend_override = str(getattr(args, "backend", "") or "")
        if getattr(args, "mono", False):
            self.cfg.set("theme", "mono", save=True)
        # 主题：启动时扫描 ncm_player/theme 目录，主题列表的**唯一来源**就是这个目录
        self.themes, self.theme_errors = scan_themes()
        self.theme_id = str(self.cfg.get("theme", "color") or "color")
        spec, reason = load_theme(self.theme_id)
        self.theme_notice = ""
        if spec is None:
            # 用户选的主题读不出来 → 回退到代码里保留的基础单色主题，程序照常启动
            spec = fallback_spec()
            self.theme_notice = t('主题 {name} 用不了（{reason}），已回退到单色主题',
                                  name=self.theme_id, reason=reason)
        self.theme = Theme(spec, enabled=not os.environ.get("NO_COLOR"))
        self.api = get_provider(str(self.cfg.get("provider", "") or ""), self.cfg_dir)
        # 歌曲附加信息（发布日期 / bpm / 曲风 / 播放次数）的预取 + 缓存（P3-27）：
        # 开始播放一首歌时就在后台取回来，`info` 命中缓存时一个请求都不发；
        # 未命中也只最多等 5 秒（见 ncm_player/metacache.py）。
        self.meta_cache = MetaCache()
        self.meta_prefetch = MetaPrefetcher(self._fetch_song_meta_bg,
                                            cache=self.meta_cache)
        self.engine = PlayerEngine(self.api, self.cfg, self.cfg_dir,
                                   backend=self.backend_override)

        self.messages: List[str] = []
        self._dropped_lines: int = 0    # 累计被裁掉的旧输出行数（见 _trim_messages）
        self.scroll: int = 0            # 0=贴底；>0 向上翻的行数
        self.results: Optional[ResultSet] = None
        self.user: Dict[str, Any] = {}
        self.running: bool = True
        # 状态栏上的“正在…”提示（P2-9）：
        #   写入口有二十多处（命令层 + 后台任务线程），读入口只有界面一处。
        #   统一收进 property：加锁 + 值变化时通知界面，界面才画得出来。
        self._busy: str = ""
        self._busy_lock = threading.Lock()
        self._busy_listener: Optional[Callable[[str], None]] = None
        self.output_width = int(os.environ.get("COLUMNS") or 100)
        self.output_height = int(os.environ.get("LINES") or 30)
        # 安全输入（密码）交互：TUI 会在命令行上以 ● 回显
        self.supports_secret = False
        self.secret_active = False
        self.secret_label = ""
        self.secret_buf = ""
        self.secret_mask = True            # False=明文回显（如短信验证码）
        self.secret_cb: Optional[Callable[[str], None]] = None
        # 全屏浏览模式（PgUp / Ctrl-B 进入，j/k/Up/Down 翻行、q 返回）
        self.supports_browse = False       # TUI 才开启
        self.browse_pending: Optional[int] = None   # 长输出自动切入浏览
        self.browse = False
        self.browse_offset: Optional[int] = None   # 浏览模式首行下标（None=自动到底部）
        # 扫码登录：全屏二维码视图（二维码比普通输出高得多，必须独占整屏）
        self.qr_poll_id = 0              # 轮询代次：新的 login qr 取代旧轮询
        self.qr_active = False
        self.qr_lines: List[str] = []
        self.qr_url = ""
        self.qr_status = ""
        self.qr_need_rows = 0
        self.screen_rows = int(os.environ.get("LINES") or 30)
        # 评论页：全屏浏览全部评论 + 发表评论
        self.cm_active = False
        self.cm_song: Optional[Song] = None
        self.cm_comments: List[Dict[str, Any]] = []
        self.cm_total = 0
        self.cm_loaded = 0            # 已加载条数（v2 首页可能多于 cm_page）
        self.cm_more = False
        self.cm_loading = False
        self.cm_offset = 0            # 视口首行（按渲染后的行号）
        self.cm_page = 20
        self.cm_composing = False
        self.cm_input = ""
        self.cm_status = ""
        # 评论页的「当前条目」：条目 = 一条评论，或它展开后的每条回复。
        # 以前只有行级 cm_offset，点赞 / 楼中楼没法知道「操作的是哪一条」。
        self.cm_sel = 0               # 当前选中的条目下标
        self.cm_cursor = ""           # v2 主列表下一页要传的游标
        self.cm_page_no = 1           # v2 主列表页号（必须与 cursor 一起递增）
        self.cm_sort = 99             # 99 = 按推荐排序
        # 楼中楼：父评论 id → {"items", "more", "time", "loading", "total"}
        self.cm_replies: Dict[int, Dict[str, Any]] = {}
        self.cm_expanded: Set[int] = set()          # 已展开的父评论 id
        self.cm_reply_to = 0          # 正在回复的条目 commentId（0 = 对歌曲发表）
        self.cm_reply_parent = 0      # 正在回复的条目所属的父评论 id（回复成功后重载它）
        self.cm_reply_name = ""       # 正在回复的昵称（给输入行显示）
        # 启动参数里预置的命令（-c），在 startup 时统一执行
        self.pending_commands: List[str] = list(
            getattr(args, "command", None) or [])
        self._jobs: "queue.Queue[Tuple[str, Callable[[], Any]]]" = queue.Queue()
        self._jobs_pending: int = 0
        self._jobs_lock = threading.Lock()
        self._job_thread = threading.Thread(target=self._job_worker, daemon=True)
        self._job_thread.start()
        # 当前打开的歌单 / 专辑（id, name, 封面地址），供 download pl / al 使用
        self.pl_meta: Optional[Tuple[int, str, str]] = None
        self.al_meta: Optional[Tuple[int, str, str]] = None

    @property
    def download_dir(self) -> str:
        """当前下载目录（默认用户数据目录下的 download/）。"""
        return configured_download_dir(self.cfg)

    # -- 输出缓冲 ------------------------------------------------------
    def println(self, text: str = "", *styles: str) -> None:
        for i, line in enumerate(str(text).split("\n")):
            painted = self.theme.paint(line, *styles) if styles else line
            if i == 0 and self.messages and self.messages[-1] == "" and not text:
                continue
            self.messages.append(painted)
        self._trim_messages()
        self.scroll = 0

    def _trim_messages(self) -> None:
        """裁掉超出上限的旧输出，并**同步浏览视口下标**。

        ``browse_offset`` / ``browse_pending`` 是 ``messages`` 的**裸下标**：
        前面被裁掉的行必须从这两个下标里扣掉，否则浏览视口会跳到错位置，
        ``browse_pending`` 甚至可能指向已经被删掉的行号（P2-8）。
        """
        drop = len(self.messages) - self.MAX_MESSAGES
        if drop <= 0:
            return
        del self.messages[:drop]
        self._dropped_lines += drop
        if self.browse_offset is not None:
            self.browse_offset = max(0, self.browse_offset - drop)
        if self.browse_pending is not None:
            self.browse_pending = max(0, self.browse_pending - drop)

    def info(self, text: str) -> None:
        self.println(text, "info")

    def ok(self, text: str) -> None:
        self.println(text, "success")

    def warn(self, text: str) -> None:
        self.println(text, "warning")

    def error(self, text: str) -> None:
        self.println(f"✗ {text}", "error")

    def blank(self) -> None:
        self.println("")

    def heading(self, text: str) -> None:
        self.println(text, "bold", "heading")

    def table(self, rows: List[str], header: Optional[str] = None,
              footer: Optional[str] = None) -> None:
        if header:
            self.println(header, "bold", "info")
        for row in rows:
            self.println(row)
        if footer:
            self.println(footer, "muted")

    # -- 搜索结果翻页 --------------------------------------------------
    def load_more_results(self) -> List[Any]:
        """把当前搜索结果的下一页**追加**到当前列表，返回新追加的条目。

        没有可翻的结果（没搜过 / 已经到底）时返回空列表。

        追加而不是替换：序号连续，``play <序号>`` 能播到后面加载出来的歌。
        """
        res = self.results
        if res is None or not res.has_more:
            return []
        nxt = self.api.search(res.query, res.search_kind, limit=res.page_size,
                              offset=res.offset + len(res.items))
        nxt.query = res.query
        if not nxt.items:
            # 这一页是空的 —— 后面也不会再有，直接标记成到底
            res.total = res.offset + len(res.items)
            return []
        res.items.extend(nxt.items)
        res.total = nxt.total
        res.page = nxt.page
        return nxt.items

    # -- 「正在…」提示（P2-9）-----------------------------------------
    @property
    def busy(self) -> str:
        """状态栏上的“正在…”提示。

        写入口散落在命令层（同步命令）与后台任务线程里，读入口只有界面一处。
        统一收进 property：加锁保证跨线程读写一致，值变化时通知界面，
        用户才看得到程序“正在做什么”（P2-9：以前写了二十多处，没人读）。
        """
        with self._busy_lock:
            return self._busy

    @busy.setter
    def busy(self, value: str) -> None:
        text = str(value or "")
        with self._busy_lock:
            if text == self._busy:
                return                      # 没变就不通知：界面不必重画
            self._busy = text
        # 通知放在锁外：监听器可能会反过来读 app.busy（Lock 不可重入）
        listener = self._busy_listener
        if listener is not None:
            try:
                listener(text)
            except Exception:              # noqa: BLE001 —— 界面出错不许带崩命令
                pass

    def set_busy_listener(self, listener: Optional[Callable[[str], None]]) -> None:
        """登记“正在…”提示的变化回调（界面层用，传 None 表示取消）。

        回调在**写 busy 的那个线程**上被调用 —— 界面层要自己判断能不能直接
        重画（后台任务线程里重画会和主线程的输出交错，把画面写花）。
        """
        self._busy_listener = listener

    # -- 后台任务 ------------------------------------------------------
    def run_job(self, name: str, fn: Callable[[], Any]) -> None:
        with self._jobs_lock:
            self._jobs_pending += 1
        self._jobs.put((name, fn))

    def has_pending_jobs(self) -> bool:
        with self._jobs_lock:
            return self._jobs_pending > 0

    def _job_worker(self) -> None:
        while True:
            name, fn = self._jobs.get()
            try:
                fn()
            except ApiError as exc:
                self.error(f"{name}：{exc.message}")
            except Exception as exc:      # 网络 / 解析异常兜底
                self.error(f"{name}：{exc}")
            finally:
                with self._jobs_lock:
                    self._jobs_pending = max(0, self._jobs_pending - 1)
                    more = self._jobs_pending > 0
                # 队列里还排着别的任务时不要清空提示 —— 否则排队的那个任务的
                # “正在…”提示会被上一个任务的收尾顺手清掉（提示会闪一下就没）
                if not more:
                    self.busy = ""

    # -- 事件泵 --------------------------------------------------------
    def pump_events(self) -> List[str]:
        """处理引擎事件，返回需要立刻刷新的原因说明。"""
        reasons: List[str] = []
        for ev in self.engine.drain():
            kind = ev[0]
            if kind == "log":
                _, level, text = ev
                if level == "error":
                    self.error(text)
                elif level == "warn":
                    self.warn(text)
                elif level == "info":
                    self.info(text)
                else:
                    self.println(text)
                reasons.append("message")
            elif kind == "track":
                song: Song = ev[1]
                self.println(
                    self.theme.paint("▶ ", "success", "bold")
                    + f"{song.name} - {song.artist} "
                    + self.theme.paint(f"({fmt_time(song.duration_s)})", "muted"))
                # 后台预取这一首的附加信息（P3-27）。
                # **不走 run_job**：那是一条单 worker 的任务队列，
                # 一个十几秒的元数据请求会把下载 / 解密任务全堵在后面。
                # 这里起的是独立的 daemon 线程，缓存命中时直接返回、不发请求。
                self.meta_prefetch.request(song.id)
                reasons.append("track")
            elif kind == "lyric":
                sheet: LyricSheet = ev[1]
                if sheet.has_translation and self.cfg.get("translation", True):
                    reasons.append("lyric")
            elif kind == "backend_end":
                reasons.append("end")
                self.engine.handle_backend_end(ev[1])
            elif kind == "backend_error":
                reasons.append("error")
                self.engine.handle_backend_error(ev[1])
        return reasons

    # -- 歌曲附加信息（P3-27）-------------------------------------------
    def _fetch_song_meta_bg(self, song_id: int, budget: float = 0.0) -> Any:
        """真正发请求的回调，交给 :class:`MetaPrefetcher` 在后台线程里调。

        ``budget`` 是这次查询的总时限（秒），``<= 0`` 表示用音源的默认值。
        异常**交给预取器吞掉** —— 附加信息取不到只是显示 ``--``，
        不该让播放或界面受影响。
        """
        return self.api.song_meta(song_id, budget)

    # -- 命令分发 ------------------------------------------------------
    def resolve_command(self, word: str) -> Optional[Callable[..., None]]:
        """把用户输入的命令词解析成命令函数（认别名）；没有则返回 None。

        UI 层要补全 / 判断命令是否存在时用这个 —— 这样 ``ui/`` 就不必
        直接 import ``commands.registry``（P2-13）。
        """
        key = str(word or "").strip().lower()
        fn = COMMANDS.get(key)
        if fn is None:
            alias = ALIASES.get(key)
            fn = COMMANDS.get(alias) if alias else None
        return fn

    def command_candidates(self, prefix: str) -> List[str]:
        """Tab 补全候选：命令名 + 别名，按前缀过滤（已排序）。"""
        key = str(prefix or "").lower()
        return sorted({c for c in list(COMMANDS) + list(ALIASES)
                       if c.startswith(key)})

    def execute(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        parts = line.split()
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in EXIT_WORDS or cmd == t('退出'):
            self.running = False
            return
        handler = self.resolve_command(cmd)
        if handler is None:
            self.error(t('未知命令：{cmd}（输入 help 查看帮助）', cmd=cmd))
            suggestion = [name for name in COMMANDS if name.startswith(cmd[:2])]
            if suggestion:
                self.info(t('你是不是想输入：') + list_sep().join(suggestion[:5]))
            return
        before = len(self.messages)
        dropped_before = self._dropped_lines
        try:
            handler(self, args, line)
        except ApiError as exc:
            self.error(exc.message)
        except KeyboardInterrupt:
            self.warn(t('已取消'))
        except Exception as exc:      # 命令级兜底，避免整个界面崩溃
            self.error(t('命令执行出错：{exc}', exc=exc))
            if os.environ.get("NCM_DEBUG"):
                import traceback
                self.println(traceback.format_exc(), "muted")
        # 本次输出行数 = 缓冲里多出来的 + 期间被裁掉的（裁掉的是本次输出也
        # 算 —— 否则一条打印上千行的命令会被算成 600 行）
        dropped = self._dropped_lines - dropped_before
        emitted = (len(self.messages) - before) + dropped
        if self.supports_browse and emitted > max(8, (self.output_height or 20) - 2):
            # 输出比窗口高：自动切入全屏浏览，从本次输出的开头看起（q 返回）
            self.browse_pending = max(0, before - dropped)

    # -- 启动流程 ------------------------------------------------------
    def startup(self) -> None:
        self.println(
            self.theme.paint(f" {APP_NAME} ", "bold", "accent")
            + self.theme.paint(f"v{APP_VERSION}", "muted")
            + "   "
            + self.theme.paint(t('help 查看命令 · PgUp/Ctrl-B 回看输出 · quit 退出'),
                               "muted"))
        if self.cfg_notice:
            # 配置目录退回到程序目录（便携模式）时必须让用户看见
            self.warn(self.cfg_notice)
        if self.theme_notice:
            # 主题读不出来时已经回退到单色主题，必须让用户看见
            self.warn(self.theme_notice)
        # 播放内核探测
        chosen = type(self.engine.backend) if self.engine.backend else None
        if chosen and chosen.name == "sim":
            self.warn(t('未找到可用的音频播放程序（mpv / ffmpeg / mpg123），已切换到“模拟播放”模式：进度与歌词仍可用，但不会出声'))
            self.info(t('安装任意一个即可恢复真实出声：apt install mpv / ffmpeg / mpg123'))
        # 启动参数 --backend：用户显式指定了内核，提示该内核适配的平台
        # （静态说明，不检测当前系统是什么）
        if self.backend_override:
            platforms = backend_platforms(self.backend_override)
            if platforms:
                self.warn(t('内核 {name} 适配的平台：{platforms}',
                            name=self.backend_override, platforms=platforms))
        # 登录状态
        if self.api.logged_in:
            # 启动时读账号：**失败必须让用户看见**（report=True）——
            # 以前这里是静默的 `except Exception: pass`，失败被吞掉，
            # 界面上一个字都没有，用户根本不知道程序读不到账号（P3-21）。
            self.run_job(t('读取账号'),
                         lambda: self._load_profile_quiet(report=True))
        else:
            # 没登录也要有字：告诉用户怎么登录。
            # 「app.user 为空时界面必须有字」——不能只有一片空白（P3-21）。
            self.println(self.theme.paint(
                t('未登录：可执行 login qr 扫码登录后使用 mine / likes / daily / fm'),
                "muted"))
        self.pump_events()          # 先消化启动阶段的引擎事件（播放内核提示等）
        # 启动参数 -c 预置的命令
        while self.pending_commands:
            cmd_line = self.pending_commands.pop(0)
            self.println(self.theme.paint(f"> {cmd_line}", "success", "bold"))
            self.execute(cmd_line)

    def _load_profile_quiet(self, report: bool = False) -> None:
        """读取账号信息，填进 ``self.user``。

        ``report=False``（登录成功后调用）：保持安静，只填 ``self.user``。
        ``report=True``（启动时调用）：读取失败**必须让用户看见** ——
        以前这里是 ``except Exception: pass``，失败被**静默吞掉**，
        界面上一个字都没有，用户根本不知道程序读不到账号（P3-21）。

        失败分三种，分别说清楚：
        * 网络故障（NetworkError）：网络抖了，不是账号的问题，不必重新登录；
        * 业务错误（ApiError）：服务端说读不到账号（凭证可能过期）；
        * 其它异常：一律兜住，但也要让用户知道。
        """
        try:
            data = self.api.account()
        except NetworkError as exc:
            if report:
                self.warn(t('读取账号失败：网络请求失败：{_exc_message}',
                            _exc_message=exc.message))
                self.println(t('    提示：这是网络抖动，不是账号的问题 —— 网络恢复后重试即可，不必重新登录'), "muted")
            return
        except ApiError as exc:
            if report:
                self.warn(t('读取账号失败：{_exc_message}', _exc_message=exc.message))
                self.println(t('    提示：可以执行 login cookie 重新登录，或 login qr 扫码登录'), "muted")
            return
        except Exception as exc:      # noqa: BLE001
            if report:
                self.warn(t('读取账号失败：{exc}', exc=exc))
            return
        profile = (data.get("profile") or {}) if isinstance(data, dict) else {}
        if profile:
            self.user = profile
            if report:
                self.println(self.theme.paint(
                    t('账号：{_profile_get__nickname__}（UID {_profile_get__userId__}）',
                      _profile_get__nickname__=profile.get('nickname'),
                      _profile_get__userId__=profile.get('userId')),
                    "muted"))

    def shutdown(self) -> None:
        try:
            self.engine.stop()
        except Exception:
            pass
        self.api.save_cookies()
        self.cfg.save()
