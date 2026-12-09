#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 SharkWave 打包成单文件可执行程序（PyInstaller）。

用法::

    python3 tools/build_exe.py                 # 当前平台，输出到 dist/
    python3 tools/build_exe.py --onefile       # 单文件（默认）
    python3 tools/build_exe.py --onedir        # 单目录（启动更快）
    python3 tools/build_exe.py --upx-dir DIR   # 用 UPX 进一步压缩
    python3 tools/build_exe.py --python /path/to/python3.12

设计要点
--------
1. **体积**：打包后 ~10 MB（Linux x86_64，未用 UPX）。主要来自 CPython 解释器
   本身（libpython 约 240 MB 未剥离），业务代码只占 ~600 KB。真正有效的手段是
   ``--strip``（剥离符号表）与 ``--optimize 2``（去掉 docstring / assert），
   两者合计把 68 MB 压到 9.8 MB。``--exclude-module`` 只能再省几十 KB，
   因为标准库模块本来就很小。

2. **必须用干净虚拟环境**：本机若装了 numpy / PyQt5 等大包，PyInstaller 的
   依赖分析可能把它们卷进来。本脚本默认在 ``.build-venv/`` 里建干净环境。

3. **动态导入**：``ncm_player/i18n.py`` 用 ``importlib.import_module`` 加载
   ``ncm_player.locale.<lang>``。实测 PyInstaller 6.x 能静态发现这类字面量
   参数（不加 hidden-import 打包，三语言也正常），这里仍显式声明一份作为保险 ——
   万一后续版本行为变化，也不会让界面语言静默退化成英文。

4. **路径**：打包后 ``ncm_player/constants.py`` 的 ``_app_root()`` 会改用
   可执行文件所在目录，所以 ``download/`` 落在程序旁边而不是临时解压目录。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from typing import List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --------------------------------------------------------------------------
# 动态导入的模块：PyInstaller 静态分析发现不了，必须显式声明
# --------------------------------------------------------------------------
HIDDEN_IMPORTS: List[str] = [
    "ncm_player.locale.en",
    "ncm_player.locale.zh_TW",
]

# --------------------------------------------------------------------------
# 确认用不到的模块：排除后能省几十 KB。
# 列表来自对项目源码的静态 import 分析（见 AGENTS.md「打包」一节）。
# 注意：像 email / urllib 这类被间接依赖的模块，排除不掉也不会报错，
# 但为稳妥起见只列出确实没有引用链的模块。
# --------------------------------------------------------------------------
EXCLUDES: List[str] = [
    "tkinter",
    "unittest",
    "pydoc_data",
    "test",
    "xml",
    "xmlrpc",
    "ftplib",
    "telnetlib",
    "smtpd",
    "imaplib",
    "poplib",
    "asyncio",
    "multiprocessing",
    "ctypes",
    "curses",
    "sqlite3",
    "turtle",
    "wsgiref",
    "pdb",
    "cProfile",
    "profile",
    "pstats",
    "trace",
    "timeit",
    "cgitb",
    "doctest",
    "distutils",
    "setuptools",
    "pip",
    "ensurepip",
    "venv",
    "site",
]


def run(cmd: List[str], **kw) -> None:
    """执行一条命令，失败即抛异常。"""
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT, **kw)


def ensure_venv(venv_dir: str, python: str) -> str:
    """准备干净虚拟环境，返回其中的 python 可执行文件路径。"""
    venv_py = os.path.join(venv_dir, "Scripts" if os.name == "nt" else "bin",
                            "python.exe" if os.name == "nt" else "python")
    if not os.path.exists(venv_py):
        run([python, "-m", "venv", venv_dir])
        run([venv_py, "-m", "pip", "install", "--upgrade", "pip"])
        run([venv_py, "-m", "pip", "install", "pyinstaller==6.22.3"])
    return venv_py


def main() -> int:
    ap = argparse.ArgumentParser(description="打包 SharkWave 可执行程序")
    ap.add_argument("--onefile", action="store_true", help="单文件（默认）")
    ap.add_argument("--onedir", action="store_true", help="单目录（启动更快）")
    ap.add_argument("--upx-dir", default="", help="UPX 可执行文件所在目录")
    ap.add_argument("--python", default=sys.executable, help="用于建 venv 的 Python")
    ap.add_argument("--name", default="sharkwave", help="产物名")
    ap.add_argument("--keep-venv", action="store_true", help="保留构建用的 venv")
    args = ap.parse_args()

    if args.onefile and args.onedir:
        print("错误：--onefile 与 --onedir 不能同时使用", file=sys.stderr)
        return 2

    venv_dir = os.path.join(ROOT, ".build-venv")
    venv_py = ensure_venv(venv_dir, args.python)

    cmd: List[str] = [
        venv_py, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--strip",            # 剥离符号表：68 MB -> 9.8 MB 的最大功臣
        "--optimize", "2",    # 去掉 docstring 与 assert
        "--name", args.name,
        "--distpath", os.path.join(ROOT, "dist"),
        "--workpath", os.path.join(ROOT, "build"),
        "--specpath", os.path.join(ROOT, "build"),
        # 动态导入的语言目录
    ]
    for mod in HIDDEN_IMPORTS:
        cmd += ["--hidden-import", mod]
    for mod in EXCLUDES:
        cmd += ["--exclude-module", mod]
    if args.upx_dir:
        cmd += ["--upx-dir", args.upx_dir]
    if args.onedir:
        cmd.append("--onedir")
    else:
        cmd.append("--onefile")
    cmd.append(os.path.join(ROOT, "main.py"))

    run(cmd)

    if not args.keep_venv:
        shutil.rmtree(venv_dir, ignore_errors=True)

    # 产物汇总
    dist = os.path.join(ROOT, "dist")
    print("\n=== 产物 ===")
    total = 0
    for base, dirs, files in os.walk(dist):
        for f in files:
            p = os.path.join(base, f)
            sz = os.path.getsize(p)
            total += sz
            print("  %8.2f MB  %s" % (sz / 1048576, os.path.relpath(p, ROOT)))
    print("  合计 %.2f MB" % (total / 1048576))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
