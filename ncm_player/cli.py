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
    parser.add_argument("--version", action="version",
                        version=f"{APP_NAME} {APP_VERSION}")
    # 内部使用：NCM 解密子进程的工作模式（不对外展示）
    parser.add_argument("--decrypt-worker", action="store_true",
                        help=argparse.SUPPRESS)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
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
