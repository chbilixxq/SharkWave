#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令行入口（参数解析 + 启动流程）。

历史上这些逻辑写在仓库根目录的 ``main.py`` 里，导致：

* 装成 pip 包之后没法 ``python -m ncm_player``（入口在包外）；
* ``[project.scripts]`` 没有可指的目标。

现在实现全部放在包内（本模块），仓库根目录的 ``main.py`` 只剩一行转发，
``ncm_player/__main__.py`` 则让 ``python -m ncm_player`` 与
``pip install`` 后的 ``sharkwave`` 命令共用同一份逻辑。
"""
from __future__ import annotations

import os
import sys
from typing import Any, List, Optional, Sequence


def _preparse_lang(argv: Optional[Sequence[str]] = None) -> None:
    """在导入程序包之前确定语言。

    命令与界面文案在模块导入时就会通过 ``i18n.t`` 定型，
    所以 ``--lang`` 必须在导入 ``ncm_player`` 之前写进环境变量。
    包初始化（``ncm_player/__init__.py``）已经按 ``sys.argv`` 做过一次，
    这里再按调用方给的 ``argv`` 补一次 —— 覆盖 ``cli.main([...])`` 这种
    不经过命令行的调用方式。
    """
    args: List[str] = list(argv) if argv is not None else sys.argv[1:]
    from ncm_player.i18n import apply_language_option

    apply_language_option(args)


def _prog_name() -> str:
    """帮助信息里显示的程序名。"""
    if getattr(sys, "frozen", False):
        return os.path.basename(sys.executable)
    argv0 = (sys.argv or [""])[0]
    base = os.path.basename(argv0) if argv0 else ""
    if base in ("", "-c", "__main__.py", "cli.py", "-m"):
        return "sharkwave"
    return base


def _language_lines() -> List[str]:
    """列出可用语言（显示名按当前语言翻译）。"""
    from ncm_player.i18n import language_locale_examples, translated_languages

    lines = []
    for code, name in translated_languages().items():
        example = language_locale_examples().get(code, code)
        lines.append(f"  {code:<6} {name}  ({example})")
    return lines


def build_arg_parser() -> Any:
    import argparse

    from ncm_player.backends import backend_names
    from ncm_player.constants import APP_NAME, APP_VERSION
    from ncm_player.i18n import t, translated_languages

    langs = ", ".join(f"{code} ({name})"
                      for code, name in translated_languages().items())
    parser = argparse.ArgumentParser(
        prog=_prog_name(),
        description=t('{name} v{ver} —— 一个网易云音乐播放器'
                      '（搜索 / 歌单 / 登录 / 歌词 / 播放）',
                      name=APP_NAME, ver=APP_VERSION),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            t('示例：\n'
              "  python3 main.py\n"
              "  python3 main.py -c 'search 海阔天空' -c play\n"
              "  python3 main.py --backend sim --plain\n"
              "  python3 main.py --lang en\n"
              "  echo help | python3 main.py --plain\n"
              "\n进入界面后输入 help 查看全部命令。")
        ),
    )
    parser.add_argument("-c", "--command", action="append", default=[],
                        metavar="CMD",
                        help=t("启动后先执行的命令（可重复）"))
    parser.add_argument("--plain", action="store_true",
                        help=t("纯文本模式（管道 / 脚本 / 无 TTY 环境）"))
    parser.add_argument("--backend", default=None,
                        choices=backend_names(),
                        help=t("指定播放内核（只对本次运行生效；"
                               "默认 auto 自动探测，回退顺序 mpv → ffmpeg → mpg123 → sim）"))
    parser.add_argument("--mono", action="store_true",
                        help=t("禁用彩色输出"))
    parser.add_argument("--lang", default=None, metavar="LANG",
                        help=t("显式指定界面语言，默认按终端 locale 自动选择；"
                               "已实现：{langs}；无法识别时回退到英语",
                               langs=langs))
    parser.add_argument("--list-languages", action="store_true",
                        dest="list_languages",
                        help=t("列出所有可用语言后退出"))
    parser.add_argument("--selftest", action="store_true",
                        help=t("运行离线自检并退出"))
    parser.add_argument("--conhost", action="store_true",
                        help=t("在 conhost（Windows 传统控制台）下强制启动；"
                               "本程序不支持 conhost，强制启动会先显示一条警告"))
    parser.add_argument("--version", action="version",
                        version=f"{APP_NAME} {APP_VERSION}")
    # 内部使用：NCM 解密子进程的工作模式（不对外展示）
    parser.add_argument("--decrypt-worker", action="store_true",
                        help=argparse.SUPPRESS)
    return parser


def _force_utf8_stdio() -> None:
    """把 stdout / stderr 的编码统一到 UTF-8。

    Windows 的控制台（PEP 528）在 Python 3.6+ 上本来就是 UTF-8，
    但**输出被重定向到文件或管道**时会回落到系统 ANSI 代码页：
    简体中文机器是 cp936，英文机器是 cp1252。这两个代码页编不了本程序
    输出的部分符号（``▶`` ``✓`` ``♪`` ``✗`` 等），于是一句普通的
    ``print`` 就会抛 ``UnicodeEncodeError`` 把整个程序打断。

    这里统一改成 UTF-8，让「重定向到文件」与「重定向到管道」的行为
    和 Linux / macOS 一致（那边始终是 UTF-8）。非 Windows 平台上
    stdout 本来就是 UTF-8，这一步是空操作。

    ``reconfigure`` 是 Python 3.7+ 的 API；本项目要求 3.8+，可用。
    已经读过数据的流不能改编码，遇到这种情况保持原样。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue                        # 被测试框架替换掉了
        encoding = (getattr(stream, "encoding", "") or "").lower()
        if encoding.replace("-", "") in ("utf8", "utf_8"):
            continue                        # 已经是 UTF-8
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            # 流已经读过 / 已经关闭 —— 保持原样，不让程序起不来
            pass


def _is_interactive(args: Any) -> bool:
    """这一次运行会不会渲染交互界面。

    ``--plain``、管道、重定向 → 不渲染界面（PlainUI），也就没有
    conhost 的渲染问题。
    """
    return (not getattr(args, "plain", False)) \
        and sys.stdin.isatty() and sys.stdout.isatty()


def _guard_conhost(args: Any) -> bool:
    """Windows + conhost 的启动守卫。

    在 conhost 上**直接拒绝启动**（返回 True = 已拒绝，调用方应当退出），
    只在用户显式给了 ``--conhost`` 时才放行 —— 放行前先打印一条醒目警告。

    非 Windows、非 conhost、或不打算渲染界面（``--plain``、非 TTY）时一律放行。

    界面**不会**在 conhost 上渲染：拒绝发生在建 Application 之前。
    """
    from ncm_player.i18n import t
    from ncm_player.winhost import is_conhost

    if not is_conhost():
        return False

    # 只有要渲染交互界面时才拦：管道 / 脚本 / 自检都不受 conhost 影响
    if not _is_interactive(args):
        return False

    if getattr(args, "conhost", False):
        # 用户明确要求强制启动 —— 先把话说清楚，再继续
        print("=" * 60)
        print(t('警告：本程序不支持conhost，'
                '使用conhost在前端渲染会有很大的问题。'
                '使用conhost时遇到的任何错误不提供任何支持'))
        print("=" * 60)
        return False

    print(t('检测到当前运行在 conhost（Windows 传统控制台）下。'), file=sys.stderr)
    print(t('本程序不支持conhost，请安装并使用Windows Terminal后再启动。'),
          file=sys.stderr)
    print(t('Windows Terminal 官方下载地址：https://aka.ms/terminal'),
          file=sys.stderr)
    print(t('如果坚持要用conhost，可以加 --conhost 参数强制启动，'
            '但由此产生的任何错误不提供任何支持。'), file=sys.stderr)
    return True


def _guard_vt(args: Any) -> bool:
    """Windows + 开不了 VT 的启动守卫（P3-29）。

    VT（ANSI 转义序列）开不起来时，**以前是静默的** ——
    ``WinConsole._enable_vt()`` 返回 ``False`` 就完事，界面照样渲染，
    出来的是一片转义乱码，用户根本不知道出了什么事。

    现在开不了就**拒绝启动**并说清楚怎么办。返回 True = 已拒绝。

    放行的情况（一个都不能少）：

    * **不是 Windows** —— POSIX 终端一直支持 ANSI；
    * **不打算渲染交互界面**（``--plain`` / 管道 / 重定向）——
      纯文本模式根本不用 ANSI；
    * **判断不了**（mintty / VS Code 集成终端等 stdout 不是控制台的环境）——
      见 :func:`ncm_player.ui.winconsole.vt_state`；
    * 显式给了 ``--conhost`` —— 语义是「我知道这不支持，我自己负责」，
      与既有的 conhost 策略一致：警告 + 放行。

    可测性：``sys.platform`` 与
    ``ncm_player.ui.winconsole.vt_supported`` 都可以被 ``monkeypatch`` 换掉，
    于是**在 Linux 上也能把这条路径完整跑一遍**。
    """
    from ncm_player.i18n import t

    if sys.platform != "win32":
        return False
    if not _is_interactive(args):
        return False

    # 写成模块属性查找（而不是 from ... import），
    # 测试才能用 monkeypatch 换掉它
    from ncm_player.ui import winconsole
    if winconsole.vt_supported():
        return False

    if getattr(args, "conhost", False):
        # 用户明确要求强制启动 —— 先把话说清楚，再继续
        print("=" * 60)
        print(t('警告：当前终端无法启用 VT（ANSI 转义序列），界面会显示成乱码。'))
        print("=" * 60)
        return False

    print(t('当前终端无法启用 VT（ANSI 转义序列），界面无法正常显示。'),
          file=sys.stderr)
    print(t('请改用 Windows Terminal 运行；也可以加 --plain 以纯文本模式运行。'),
          file=sys.stderr)
    return True


def main(argv: Optional[Sequence[str]] = None) -> int:
    # 必须在任何输出之前统一编码：--lang 校验失败时马上要往 stderr 打印
    _force_utf8_stdio()
    _preparse_lang(argv)
    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    from ncm_player.i18n import DEFAULT_LANG, resolve_language_strict, set_language, t

    if args.list_languages:
        print(t('可用语言：'))
        for line in _language_lines():
            print(line)
        return 0

    # --lang 显式指定了语言：这里再落一次实，命令行说了算
    if args.lang:
        resolved = resolve_language_strict(args.lang)
        if resolved is None:
            print(t('未实现该语言，已回退到英语：{lang}', lang=args.lang),
                  file=sys.stderr)
            print(t('可用语言：'), file=sys.stderr)
            for line in _language_lines():
                print(line, file=sys.stderr)
            set_language(DEFAULT_LANG)      # 说回退到英语，就真的回退
        else:
            set_language(resolved)

    if args.decrypt_worker:
        # 内部模式：把 NCM 解密放到独立进程里做（见 ncm_player/decryptor.py）
        from ncm_player.decryptor import run_worker
        return run_worker()

    if args.selftest:
        from ncm_player.selftest import run_selftest
        return run_selftest()

    # Windows + conhost：直接拒绝启动，不渲染界面（--conhost 可强制放行）
    if _guard_conhost(args):
        return 2

    # Windows + 开不了 VT：同样拒绝启动（--conhost 可强制放行）
    if _guard_vt(args):
        return 2

    # -c 里的凭证会留在用户 shell 的历史里 —— 明确提示更安全的用法
    from ncm_player.security import is_sensitive_command
    for cmd in (args.command or []):
        if is_sensitive_command(cmd):
            print(t('提示：-c 里的凭证会被记进 shell 历史。'
                    '建议改用环境变量 NCM_MUSIC_U 或 login cookie 的掩码输入。'),
                  file=sys.stderr)
            break

    # 导入命令包以完成全部命令的注册（COMMANDS / ALIASES）
    import ncm_player.commands  # noqa: F401
    from ncm_player.app import Application
    from ncm_player.ui.plain import PlainUI
    from ncm_player.ui.terminal import TerminalUI

    try:
        app = Application(args)
    except Exception as exc:                # noqa: BLE001
        print(t('初始化失败：{exc}', exc=exc), file=sys.stderr)
        return 1
    interactive = (not args.plain) and sys.stdin.isatty() and sys.stdout.isatty()
    ui: Any = TerminalUI(app) if interactive else PlainUI(app)
    try:
        ui.run()
    except KeyboardInterrupt:
        print("\n" + t('已退出'))
        try:
            app.shutdown()
        except Exception:
            pass
        return 130
    return 0
