#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SharkWave —— 程序入口。

一个纯 Python 标准库实现的网易云音乐播放器，
实现全部在 ``ncm_player`` 包内（纯 Python 标准库，无第三方依赖），
本文件只负责解析命令行参数并把控制权交给界面层。

    python3 main.py            # 启动交互界面
    python3 main.py --help     # 查看全部参数
    python3 main.py --plain    # 纯文本模式（管道 / 脚本友好）
    python3 main.py --lang en  # 显式指定界面语言

语言由终端 locale 决定（LC_ALL → LC_MESSAGES → LANG → LANGUAGE），
也可以用 ``--lang`` 或环境变量 ``NCM_LANG`` 强制指定。
"""
from __future__ import annotations

import os
import sys
from typing import Any, List, Optional, Sequence


def _preparse_lang(argv: Optional[Sequence[str]]) -> None:
    """在导入程序包之前确定语言。

    命令与界面文案在模块导入时就会通过 ``i18n.t`` 定型，
    所以 ``--lang`` 必须在导入 ``ncm_player`` 之前写进环境变量。
    """
    args: List[str] = list(argv) if argv is not None else sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--lang" and i + 1 < len(args):
            value = args[i + 1]
            # 下一个是选项（--xxx）时视为缺值，交给 argparse 报标准错误
            if value.startswith("-"):
                return
            os.environ["NCM_LANG"] = value
            return
        if arg.startswith("--lang="):
            os.environ["NCM_LANG"] = arg.split("=", 1)[1]
            return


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

    from ncm_player.constants import APP_NAME, APP_VERSION
    from ncm_player.i18n import t, translated_languages

    langs = ", ".join(f"{code} ({name})"
                      for code, name in translated_languages().items())
    parser = argparse.ArgumentParser(
        prog=os.path.basename(__file__),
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
                        choices=["auto", "mpv", "ffplay", "mpg123", "sim"],
                        help=t("指定播放内核（默认 auto 自动探测）"))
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
    parser.add_argument("--version", action="version",
                        version=f"{APP_NAME} {APP_VERSION}")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _preparse_lang(argv)
    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    from ncm_player.i18n import resolve_language_strict, t

    if args.list_languages:
        print(t('可用语言：'))
        for line in _language_lines():
            print(line)
        return 0

    # --lang 显式指定了语言却不被支持时给出明确反馈，而不是静默回退
    if args.lang:
        if resolve_language_strict(args.lang) is None:
            print(t('未实现该语言，已回退到英语：{lang}', lang=args.lang),
                  file=sys.stderr)
            print(t('可用语言：'), file=sys.stderr)
            for line in _language_lines():
                print(line, file=sys.stderr)

    if args.selftest:
        from ncm_player.selftest import run_selftest
        return run_selftest()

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


if __name__ == "__main__":
    sys.exit(main())
