#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命令行入口测试（评审第 5、6 条：版本号单一来源 + python -m 入口）。"""
from __future__ import annotations

import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ncm_player.cli import build_arg_parser, main  # noqa: E402
from ncm_player.version import APP_VERSION, __version__  # noqa: E402

# --------------------------------------------------------------------------
# 版本号
# --------------------------------------------------------------------------

def test_version_is_the_expected_one():
    """版本号**不硬编码** —— 每次发版都要改一遍测试，漏改就会红。

    这里只保证两件事：格式是合法的版本串；各处报的是同一个值。
    「这个版本到底该是多少」是人的决定，由 ``tools/check_version.py``
    与 CI 把关，不该由一条单元测试来钉死。
    """
    assert re.match(r"^\d+\.\d+\.\d+", __version__)
    assert __version__ == APP_VERSION


def test_version_is_the_single_source():
    """constants.py 里的 APP_VERSION 必须转发过来，不能各写一份。"""
    from ncm_player import constants

    assert __version__ == constants.APP_VERSION


def test_package_exports_version():
    import ncm_player

    assert ncm_player.__version__ == __version__


def _project_table(text):
    """取出 pyproject.toml 的 ``[project]`` 表（到下一个表头为止）。"""
    lines = []
    in_project = False
    for line in text.splitlines():
        if line.startswith("["):
            in_project = (line.strip() == "[project]")
            continue
        if in_project:
            lines.append(line)
    return "\n".join(lines)


def test_pyproject_reads_version_dynamically():
    """pyproject.toml 不能硬编码版本号。"""
    text = open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
    assert 'dynamic = ["version"]' in text
    assert 'version = { attr = "ncm_player.version.__version__" }' in text
    # [project] 表里根本不该出现 version 键 —— 版本走 dynamic。
    # 不写死具体版本号：那样每发一版都会失效一次，白白制造红灯
    assert not re.search(r"^version\s*=", _project_table(text), re.M)


def test_check_version_tool_passes():
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "check_version.py")],
        capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr


# --------------------------------------------------------------------------
# 参数解析
# --------------------------------------------------------------------------

def test_parser_defaults():
    args = build_arg_parser().parse_args([])
    assert args.command == []
    assert args.plain is False
    assert args.mono is False
    assert args.backend is None
    assert args.lang is None
    assert args.selftest is False
    assert args.decrypt_worker is False


def test_parser_repeated_command():
    args = build_arg_parser().parse_args(["-c", "search a", "-c", "play"])
    assert args.command == ["search a", "play"]


def test_parser_backend_choices():
    for name in ("auto", "mpv", "ffplay", "ffmpeg", "mpg123", "sim"):
        assert build_arg_parser().parse_args(["--backend", name]).backend == name


def test_parser_rejects_unknown_backend():
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args(["--backend", "nope"])


def test_parser_decrypt_worker_is_hidden():
    """--decrypt-worker 是内部参数，不能出现在 --help 里。"""
    parser = build_arg_parser()
    help_text = parser.format_help()
    assert "--decrypt-worker" not in help_text
    assert parser.parse_args(["--decrypt-worker"]).decrypt_worker is True


# --------------------------------------------------------------------------
# 三种启动方式
# --------------------------------------------------------------------------

def _run(args, **kwargs):
    env = dict(os.environ)
    env.setdefault("NCM_LANG", "zh_CN")
    env.update(kwargs.pop("env", {}))
    return subprocess.run(args, capture_output=True, text=True,
                          cwd=ROOT, env=env, **kwargs)


def test_main_py_version():
    """main.py --version"""
    proc = _run([sys.executable, "main.py", "--version"])
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_module_entry_version():
    """python -m ncm_player --version"""
    proc = _run([sys.executable, "-m", "ncm_player", "--version"])
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_module_entry_exists():
    """必须有 __main__.py，python -m 才能工作。"""
    assert os.path.isfile(os.path.join(ROOT, "ncm_player", "__main__.py"))


def test_cli_script_version():
    """打包后安装的 sharkwave 命令。"""
    proc = _run([sys.executable, "-c",
                 "import sys; from ncm_player.cli import main; sys.argv=['sharkwave','--version']; main()"])
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_version_output_format():
    proc = _run([sys.executable, "main.py", "--version"])
    assert re.search(r"\d+\.\d+\.\d+", proc.stdout)


# --------------------------------------------------------------------------
# 其它
# --------------------------------------------------------------------------

def test_list_languages():
    proc = _run([sys.executable, "main.py", "--list-languages"])
    assert proc.returncode == 0
    assert "zh_CN" in proc.stdout
    assert "en" in proc.stdout


def test_selftest_entry():
    proc = _run([sys.executable, "main.py", "--selftest"])
    assert proc.returncode == 0
    assert "自检完成" in proc.stdout


# --------------------------------------------------------------------------
# --lang：显式指定界面语言
# --------------------------------------------------------------------------

def test_lang_option_switches_interface_language():
    """--lang 必须真的换掉界面语言。

    回归点：包初始化时就会导入 constants，而 constants 在导入期调用
    ``i18n.t()`` —— 语言一旦在那时定型，--lang 就再也推不动了。
    """
    zh = _run([sys.executable, "main.py", "--lang", "zh_CN", "--help"])
    en = _run([sys.executable, "main.py", "--lang", "en", "--help"])
    assert zh.returncode == 0 and en.returncode == 0
    assert "纯文本模式" in zh.stdout
    assert "纯文本模式" not in en.stdout
    assert "plain text mode" in en.stdout


def test_lang_option_accepts_equals_form():
    proc = _run([sys.executable, "main.py", "--lang=zh_CN", "--help"])
    assert proc.returncode == 0
    assert "纯文本模式" in proc.stdout


def test_module_entry_honours_lang_option():
    """python -m ncm_player 也要认 --lang（走的是同一条引导路径）。"""
    proc = _run([sys.executable, "-m", "ncm_player", "--lang", "zh_CN", "--help"])
    assert proc.returncode == 0
    assert "纯文本模式" in proc.stdout


def test_lang_option_reports_unsupported_language():
    """指定了没实现的语言要明确说，而不是悄悄按别的语言跑。"""
    proc = _run([sys.executable, "main.py", "--lang", "ja_JP", "--selftest"])
    assert proc.returncode == 0
    assert "ja_JP" in proc.stderr


# --------------------------------------------------------------------------
# --backend：只对本次运行生效
# --------------------------------------------------------------------------

def test_credential_in_command_warns(monkeypatch, capsys):
    """-c 里带凭证要提示更安全的用法。"""
    main(["-c", "login cookie abcdef0123456789", "--plain"])
    err = capsys.readouterr().err
    assert "NCM_MUSIC_U" in err


def test_main_returns_int():
    assert isinstance(main(["--list-languages"]), int)
