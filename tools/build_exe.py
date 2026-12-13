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

5. **主题文件**：``ncm_player/theme/*.json`` 不是 Python 模块，静态分析发现不了，
   必须用 ``--add-data`` 原样带进产物 —— 主题目录是「主题列表的唯一来源」，
   少了它打包版就一个主题都看不到。

6. **CPU 指令集**：必须用 **baseline 指令集**（``-march=x86-64``）编译的 Python。
   PyInstaller 会把构建时的 ``libpython`` 原封不动塞进产物，若该 Python 是用
   x86-64-v3（AVX2 / BMI2 / FMA）编译的，产物在老 CPU 上会在 Python 初始化
   瞬间 SIGILL（退出码 132）。Ubuntu / Debian 官方构建的 Python 是 baseline，
   安全；``actions/setup-python`` 提供的预编译 CPython **不是**（见 AGENTS.md §12.5）。
   打包后脚本会自动用 ``objdump`` 扫描产物并告警。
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

# --------------------------------------------------------------------------
# 主题文件（ncm_player/theme/*.json）：主题目录是「主题列表的唯一来源」，
# 打包时必须原样带进产物，否则打包版启动时找不到任何主题。
# --------------------------------------------------------------------------
THEME_DIR = os.path.join(ROOT, "ncm_player", "theme")


def run(cmd: List[str], **kw) -> None:
    """执行一条命令，失败即抛异常。"""
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT, **kw)


def check_isa(binary: str) -> int:
    """静态扫描产物是否含 x86-64-v3 专属指令。

    返回：0 = 干净；1 = 发现问题（仅告警，不阻断打包）。

    **必须解包后再扫。** PyInstaller 把 libpython 与各扩展模块 zlib 压缩后
    存进产物（TOC 里 flag=1），直接 ``objdump -d <产物>`` 扫的是压缩数据，
    里面没有可反汇编的指令流 —— 那样检查永远绿灯，是道假检查。
    正确做法是用 CArchiveReader 解包出内嵌的 .so 再逐个反汇编。
    """
    if not sys.platform.startswith("linux"):
        return 0
    if shutil.which("objdump") is None:
        print("  （跳过指令集检查：objdump 不可用，"
              "Linux 上请安装 binutils）")
        return 0

    try:
        from check_isa import scan
    except ImportError:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        try:
            from check_isa import scan
        except ImportError:
            print("  （跳过指令集检查：找不到 tools/check_isa.py）")
            return 0

    try:
        scanned, py_bad, sys_bad = scan(binary)
    except Exception as exc:  # noqa: BLE001 - 检查失败不应阻断打包
        print("  （跳过指令集检查：%s）" % exc)
        return 0

    if scanned == 0:
        print("  ⚠ 没有扫到任何共享库 —— 检查可能无效")
        return 0

    print("  已扫描内嵌共享库 %d 个" % scanned)
    if sys_bad:
        print("  ℹ 系统库副本含 x86-64-v3 指令（运行时 CPU 检测会绕开，仅提示）")
        for name, ymm, v3 in sys_bad[:5]:
            print("      %s: ymm=%d v3类=%d" % (name, ymm, v3))
    if py_bad:
        print("  ⚠ 警告：Python 运行时含 x86-64-v3 指令，"
              "老 CPU 上会 SIGILL（退出码 132）")
        for name, ymm, v3 in py_bad[:10]:
            print("      %s: ymm=%d v3类=%d" % (name, ymm, v3))
        print("      换用系统 Python（Ubuntu/Debian 官方构建是 baseline）重新打包")
        return 1
    print("  ✓ 指令集检查通过：Python 运行时不含 AVX2/BMI2/FMA，老 CPU 可运行")
    return 0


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
        # 主题文件（非 Python 模块，静态分析发现不了，必须显式带数据）
        "--add-data", "%s%s%s" % (THEME_DIR, os.pathsep, "ncm_player/theme"),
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
    binaries: List[str] = []
    for base, _dirs, files in os.walk(dist):
        for f in files:
            p = os.path.join(base, f)
            sz = os.path.getsize(p)
            total += sz
            print("  %8.2f MB  %s" % (sz / 1048576, os.path.relpath(p, ROOT)))
            if not args.onedir and os.access(p, os.X_OK) and not f.endswith((".spec",)):
                binaries.append(p)
    print("  合计 %.2f MB" % (total / 1048576))

    # 指令集兼容性自检（详见 AGENTS.md §12.5）
    for b in binaries:
        print("\n=== 指令集检查：%s ===" % os.path.relpath(b, ROOT))
        check_isa(b)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
