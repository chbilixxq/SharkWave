#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, Callable, List, Sequence, Tuple

from ..constants import API_HOST, APP_NAME, APP_VERSION, COPYRIGHT_YEAR
from ..i18n import current_language, list_sep, t
from ..textwidth import disp_width, out_width, repeat_disp
from .helpers import reject_extra_args
from .registry import ALIASES, COMMANDS, command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application


def _visible_aliases(name: str) -> List[str]:
    """某条命令在**当前界面语言**下该展示的别名。

    别名是**固定字面量**（不随界面语言变化 —— 见 ``registry.py`` 的约定：
    别名一律小写字面量、不过 ``t()``）。于是中文别名永远是**简体原文**：
    在英文界面里它是外语，在繁体界面里它的**字形也不对**（该是「歌詞」，
    不是「歌词」）。

    所以**非简体中文界面下只展示 ASCII（英文）别名** ——
    英文界面里 ``stop/停止`` 变成 ``stop``；
    简体中文界面保持原样（中文别名照样显示，那是给中文用户的）。

    注意：这只影响**展示**。中文别名在**任何**界面语言下都照常可用
    （``registry.py`` 里就是这么注册的）。
    """
    aliases = [a for a, target in ALIASES.items() if target == name]
    if current_language() == "zh_CN":
        return aliases
    return [a for a in aliases if a.isascii()]

# -- 帮助 ---------------------------------------------------------------

def _help_section(app: Application, title: str) -> None:
    head = f"── {title} "
    app.println(head + repeat_disp("─", max(0, out_width(app) - disp_width(head))),
                "muted")


def _help_wrap(text: str, width: int) -> List[str]:
    """按显示宽度折行；连续的 ASCII 词尽量不拆开。"""
    width = max(8, width)
    out: List[str] = []
    for para in str(text).split("\n"):
        if not para:
            out.append("")
            continue
        # 切成「不可拆的 ASCII 片段」与「单字」
        tokens: List[str] = []
        buf = ""
        for ch in para:
            if ord(ch) < 0x2E80 and ch != " ":
                buf += ch
            else:
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
        if buf:
            tokens.append(buf)
        line, w = "", 0
        for tok in tokens:
            tw = disp_width(tok)
            if line and w + tw > width:
                out.append(line.rstrip())
                line, w = ("" if tok == " " else tok), (0 if tok == " " else tw)
            else:
                line += tok
                w += tw
        out.append(line.rstrip())
    return out or [""]


def _help_lines(app: Application, lines: Sequence[str], style: str,
                indent: str = "  ") -> None:
    """按输出宽度折行后逐行打印（续行与首行同样缩进）。"""
    width = max(20, out_width(app) - disp_width(indent))
    for line in lines:
        for part in _help_wrap(str(line), width):
            app.println(indent + part, style)


def _help_one(app: Application, name: str, fn: Callable[..., None]) -> None:
    """输出单条命令的详细帮助。"""
    app.heading(f"{name} — {getattr(fn, 'desc', '')}")

    alias = _visible_aliases(name)
    if alias:
        app.println(t('别名：') + list_sep().join(alias), "muted")

    usage = getattr(fn, "usage", "")
    if usage:
        _help_section(app, t('用法'))
        _help_lines(app, str(usage).split("\n"), "info")

    subcmds = getattr(fn, "subcmds", [])
    if subcmds:
        _help_section(app, t('子命令'))
        _help_lines(app, [list_sep().join(subcmds)], "text")

    params = getattr(fn, "params", [])
    if params:
        _help_section(app, t('参数'))
        # 参数名列最多占 26 列，超长的名字独占一行
        key_w = min(26, max(disp_width(str(k)) for k, _ in params))
        body = max(20, out_width(app) - 2 - key_w - 2)
        for key, text in params:
            kw = disp_width(str(key))
            if kw > key_w:
                app.println(f"  {key}", "info")
                for part in _help_wrap(str(text), max(20, out_width(app) - 4)):
                    app.println("    " + part, "text")
                continue
            head = f"  {key}{' ' * (key_w - kw)}  "
            parts = _help_wrap(str(text), body)
            app.println(head + parts[0], "text")
            for extra in parts[1:]:
                app.println(" " * disp_width(head) + extra, "text")

    detail = getattr(fn, "detail", [])
    if detail:
        _help_section(app, t('说明'))
        _help_lines(app, detail, "text")

    examples = getattr(fn, "examples", [])
    if examples:
        _help_section(app, t('示例'))
        _help_lines(app, examples, "success")

    notes = getattr(fn, "notes", [])
    if notes:
        _help_section(app, t('注意'))
        _help_lines(app, notes, "warning")

    see_also = getattr(fn, "see_also", [])
    if see_also:
        _help_section(app, t('相关命令'))
        _help_lines(app, [list_sep().join(see_also)], "muted")

    if not any([usage, subcmds, params, detail, examples, notes, see_also]):
        app.println(t('（这条命令没有更多细节）'), "muted")


def _help_groups() -> List[Tuple[str, List[str]]]:
    """算出裸 ``help`` 的分组：返回 [(分组标题, 命令名列表), ...]。

    分组表**只决定「哪条命令归哪一组」和「组内展示顺序」**，**内容以注册表
    ``COMMANDS`` 为准**：

    * 表里写了、但注册表里没有的条目直接忽略 —— 历史上这张表混进过
      ``"n"``（其实是 ``next`` 的别名）和 ``"quit"``（压根没注册的命令），
      渲染时被 ``if not fn: continue`` 悄悄吞掉，看起来「没问题」，
      实际已经和注册表漂移了；
    * 注册表里有、但表里没写的命令，自动落到末尾的「其它命令」组 ——
      **新增命令绝不会在帮助里静默消失**。

    这样一来，分组表与命令注册表就**不可能再漂移**；
    ``tests/test_help.py`` 里另有一条断言把这件事钉死。

    标题在这里才过 :func:`t` —— 不能提到模块级，否则导入期就把语言定死了
    （语言必须在导入任何调用 ``t()`` 的模块之前定下来）。
    """
    table: List[Tuple[str, List[str]]] = [
        (t('播放控制'), [
            "search", "play", "pause", "next", "prev", "stop",
            "seek", "vol", "mode", "retry", "list",
        ]),
        (t('发现音乐'), ["top", "pl", "artist", "album", "daily", "fm", "rec",
                    "mine", "likes", "add"]),
        (t('歌词与信息'), ["info", "lyric", "comment"]),
        (t('下载'), ["download"]),
        (t('账号'), ["login", "logout", "me"]),
        (t('界面与其它'), ["clear", "view", "theme", "backend", "provider",
                    "quality", "about", "help"]),
    ]
    groups: List[Tuple[str, List[str]]] = []
    seen = set()
    for title, names in table:
        # 去重 + 过滤掉没注册的条目（dict 保序）
        real = [n for n in dict.fromkeys(names) if n in COMMANDS]
        groups.append((title, real))
        seen.update(real)
    rest = [n for n in COMMANDS if n not in seen]
    if rest:
        groups.append((t('其它命令'), rest))
    return groups


@command("help", t('显示帮助'), t('help [命令]'),
         aliases=("h", "?", "帮助"),
         params=[(t('[命令]'), t('省略则显示命令一览；给出命令名则显示该命令的详细帮助'))],
         detail=[t('不带参数时按功能分组列出全部命令及一句话简介。'),
                 t('带命令名时输出该命令的用法、参数、说明、示例与注意事项。'),
                 t('命令名也可以用别名（例：help dl 等价于 help download）。')],
         examples=["help", "help download", "help search", "help dl"],
         notes=[t('命令一览页保持精简；需要细节时用 help <命令>。')],
         see_also=["about"])
def cmd_help(app: Application, args: List[str], raw: str) -> None:
    if args:
        name = args[0].lower()
        name = ALIASES.get(name, name)
        fn = COMMANDS.get(name)
        if not fn:
            app.error(t('没有这条命令：{_args_0_}', _args_0_=args[0]))
            hint = [n for n in COMMANDS if n.startswith(args[0].lower()[:2])]
            if hint:
                app.info(t('你是不是想输入：') + list_sep().join(hint[:5]))
            return
        _help_one(app, name, fn)
        return

    groups = _help_groups()
    app.heading(t('{APP_NAME} v{APP_VERSION} · 命令一览', APP_NAME=APP_NAME, APP_VERSION=APP_VERSION))
    for title, names in groups:
        head = f"── {title} "
        app.println(head + repeat_disp("─", max(0, out_width(app) - disp_width(head))),
                    "muted")
        rows: List[Tuple[str, str]] = []
        for name in names:
            fn = COMMANDS.get(name)
            if not fn:
                continue
            alias = _visible_aliases(name)
            left = name + (f"/{alias[0]}" if alias else "")
            rows.append((left, str(getattr(fn, "desc", ""))))
        if not rows:
            continue
        # 按**显示列宽**对齐（P3-30）：原来是 `{left:<14}` —— 按字符个数补齐，
        # 而中文别名一个字占 2 个显示列，于是说明列被顶得参差不齐。
        # 这里用 disp_width() 算真实的显示列数，组内每行的说明都从同一列开始。
        col = max(disp_width(left) for left, _ in rows) + 2
        for left, desc in rows:
            pad = " " * max(1, col - disp_width(left))
            app.println("  " + left + pad + desc, "text")
    app.blank()
    app.println(t('  细节：help <命令>；补全：Tab；PgUp/Ctrl-B 全屏回看输出（q 返回）；退出：quit'), "muted")
    app.println(t('  例：search 海阔天空 → play 2 → lyric → list'), "muted")


@command("about", t('关于本程序'), "about", aliases=("version",),
         detail=[t('显示程序名称、版本号，以及当前生效的关键路径与播放内核。')],
         examples=["about"],
         notes=[t('配置目录可用环境变量 NCM_CONFIG_DIR 覆盖。')],
         see_also=["help", "backend", "quality"])
def cmd_about(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "about"):
        return
    app.heading(f"{APP_NAME} v{APP_VERSION}")
    app.println(t('一个网易云音乐播放器'), "text")
    # 新年祝福：跨年时的问候语（三种界面语言都有译文）
    app.println(t('新年快乐'), "text")
    app.println(t('配置文件：{_app_cfg_path}', _app_cfg_path=app.cfg.path), "muted")
    app.println(t('下载目录：{_app_download_dir}', _app_download_dir=app.download_dir), "muted")
    app.println(t('播放内核：{_app_engine_backend_info__}', _app_engine_backend_info__=app.engine.backend_info()), "muted")
    app.println(t('接口地址：{API_HOST}', API_HOST=API_HOST), "muted")
    # 版权行：输出末端单独一行，标红
    app.println(t('{APP_NAME} Copyright (C) {COPYRIGHT_YEAR} SharkWave contributors.',
                   APP_NAME=APP_NAME, COPYRIGHT_YEAR=COPYRIGHT_YEAR), "copyright")


# -- 搜索 ---------------------------------------------------------------
