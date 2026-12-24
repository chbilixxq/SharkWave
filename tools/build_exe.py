#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 SharkWave 打包成单文件可执行程序（PyInstaller）。

用法::

    python3 tools/build_exe.py                 # 当前平台，输出到 dist/
    python3 tools/build_exe.py --onefile       # 单文件（默认）
    python3 tools/build_exe.py --onedir        # 单目录（启动更快）
    python3 tools/build_exe.py --upx-dir DIR   # 用 UPX 进一步压缩
    python3 tools/build_exe.py --python /path/to/python3.12
    python3 tools/build_exe.py --venv-dir /tmp/venv   # venv 放到仓库外
    python3 tools/build_exe.py --no-strip      # 不剥离符号表（会显著变大）

**本脚本是打包参数的**唯一真值来源**（P3-26）**

以前打包命令有**两份**：本脚本一份，``.github/workflows/release.yml`` 里
又抄了一份（Linux / macOS / Windows 三处）。两份各写各的，参数很容易对不上 ——
v1.0.6 的 Linux 构建就因为 CI 那份漏了 ``--add-data`` 而让主题 JSON 没进产物，
打包版**静默**退化成单色模式（程序照常启动，只是没有颜色），CI 与用户都不会立刻发现。

现在 **CI 直接调用本脚本**，仓库里只剩**一处** PyInstaller 命令。
``tests/test_packaging.py`` 用 AST / 文本扫描盯着这件事：``--add-data`` /
``--exclude-module`` / ``--hidden-import`` / ``-m PyInstaller`` 这些字样
**只允许出现在本文件里**，出现在别处一律报错。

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

7. **指令集检查必须用 venv 里的 python 跑**：``tools/check_isa.py`` 需要
   ``import PyInstaller`` 才能解包产物，而 PyInstaller 只装在 venv 里 ——
   用系统 python 跑会永远「跳过检查」（**假绿灯**）。
   所以本脚本用 ``[venv_python, tools/check_isa.py, <产物>]`` 起子进程，
   并且**在删掉 venv 之前**做。

8. **Windows 不加 ``--strip``**：PE 文件用不了 strip，加上去只会在日志里刷一堆
   "Failed to run strip" 警告，减不了体积。Windows 档走 ``--onedir``，
   本来就不需要 ``strip`` / ``objcopy``。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from typing import List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: PyInstaller 的版本 —— 本地与 CI 必须一致，否则产物行为可能不一样
PYINSTALLER_VERSION = "6.22.3"

#: 打包参数的唯一真值来源（见模块 docstring 第 7 条）
WINDOWS = sys.platform.startswith("win")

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
    "smtd",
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

#: 主题目录在产物里的位置（源码目录 → 产物内路径）
THEME_TARGET = "ncm_player/theme"


def run(cmd: List[str], **kw) -> None:
    """执行一条命令，失败即抛异常。"""
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT, **kw)


def strip_default() -> bool:
    """默认要不要加 ``--strip``。

    **Windows 上不加**：PE 文件用不了 strip，加上去只会在日志里刷警告，
    减不了体积（见 AGENTS.md §12.3 第 8 条）。
    """
    return not WINDOWS


def pyinstaller_args(root: str = ROOT, name: str = "sharkwave",
                     onefile: bool = True, strip: Optional[bool] = None,
                     upx_dir: str = "", distpath: str = "",
                     workpath: str = "") -> List[str]:
    """生成 PyInstaller 的**完整参数列表** —— 打包参数的唯一真值来源。

    本地打包与 CI（``.github/workflows/release.yml``）**都调本脚本**，
    因此 PyInstaller 的参数只在这里写一遍，不会各写各的（P3-26）。

    这是一个**纯函数**（不碰文件系统、不执行命令），所以
    ``tests/test_packaging.py`` 可以直接断言它的输出，不必真打包。

    :param root: 项目根目录（决定主题目录与入口脚本的位置）
    :param name: 产物名
    :param onefile: True = 单文件；False = 单目录（Windows 档用）
    :param strip: 是否加 ``--strip``；None = 按平台自动判断
    :param upx_dir: UPX 可执行文件所在目录；空 = 不用 UPX
    :param distpath: 产物目录；空 = ``<root>/dist``
    :param workpath: 中间文件目录；空 = ``<root>/build``
    """
    if strip is None:
        strip = strip_default()
    dist = distpath or os.path.join(root, "dist")
    work = workpath or os.path.join(root, "build")
    theme_dir = os.path.join(root, "ncm_player", "theme")
    cmd: List[str] = [
        "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--optimize", "2",       # 去掉 docstring 与 assert
        "--name", name,
        "--distpath", dist,
        "--workpath", work,
        "--specpath", work,
        # 主题文件（非 Python 模块，静态分析发现不了，必须显式带数据）
        # 源路径必须写**绝对路径**：PyInstaller 把相对源路径按「spec 所在目录」
        # 解析，写相对路径会报 "Unable to find build/ncm_player/theme"。
        "--add-data", "%s%s%s" % (theme_dir, os.pathsep, THEME_TARGET),
    ]
    if strip:
        cmd.append("--strip")     # 剥离符号表：68 MB -> 9.8 MB 的最大功臣
    for mod in HIDDEN_IMPORTS:
        cmd += ["--hidden-import", mod]
    for mod in EXCLUDES:
        cmd += ["--exclude-module", mod]
    if upx_dir:
        cmd += ["--upx-dir", upx_dir]
    cmd.append("--onefile" if onefile else "--onedir")
    cmd.append(os.path.join(root, "main.py"))
    return cmd


def _has_pyinstaller(venv_py: str) -> bool:
    """venv 里有没有装 PyInstaller。"""
    try:
        subprocess.run([venv_py, "-c", "import PyInstaller"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def ensure_venv(venv_dir: str, python: str) -> str:
    """准备干净虚拟环境，返回其中的 python 可执行文件路径。

    venv **可能已经存在**（CI 会预建），但里面**未必装了 PyInstaller** ——
    只看「python 在不在」是不够的：那种情况下打包会在
    ``venv_py -m PyInstaller`` 处直接失败。所以这里检查的是
    **「PyInstaller 装没装」**，缺了就补装。
    """
    venv_py = os.path.join(venv_dir, "Scripts" if WINDOWS else "bin",
                            "python.exe" if WINDOWS else "python")
    if not os.path.exists(venv_py):
        run([python, "-m", "venv", venv_dir])
        run([venv_py, "-m", "pip", "install", "--upgrade", "pip"])
    if not _has_pyinstaller(venv_py):
        run([venv_py, "-m", "pip", "install",
             "pyinstaller==" + PYINSTALLER_VERSION])
    return venv_py


def check_isa(binary: str, venv_py: str) -> int:
    """扫描产物是否含 x86-64-v3 专属指令。

    返回：0 = 干净（或跳过）；1 = 发现问题。

    **必须用 venv 里的 python 跑** ``tools/check_isa.py``：
    那个脚本要 ``import PyInstaller`` 才能解包产物，而 PyInstaller 只装在
    venv 里 —— 用系统 python 跑，它会永远「跳过检查」，那是一道**假绿灯**。
    以前本脚本就是在删掉 venv 之后用 ``from check_isa import scan`` 在当前
    解释器里 import 的，等于永远走 except 分支，**本地打包其实从没做过
    指令集检查**。现在改成子进程调用，且**在删 venv 之前**做。
    """
    if not sys.platform.startswith("linux"):
        return 0
    if shutil.which("objdump") is None:
        print("  （跳过指令集检查：objdump 不可用，"
              "Linux 上请安装 binutils）")
        return 0

    script = os.path.join(ROOT, "tools", "check_isa.py")
    if not os.path.exists(script):
        print("  （跳过指令集检查：找不到 tools/check_isa.py）")
        return 0

    try:
        proc = subprocess.run([venv_py, script, binary])
    except (OSError, subprocess.SubprocessError) as exc:
        print("  （跳过指令集检查：%s）" % exc)
        return 0
    if proc.returncode == 1:
        print("  ⚠ 指令集检查未通过：Python 运行时含 x86-64-v3 指令，"
              "老 CPU 上会 SIGILL（退出码 132）")
        print("      换用 baseline 指令集的 Python 重新打包"
              "（见 AGENTS.md §12.5）")
    return proc.returncode


def chmod_executable(path: str) -> None:
    """给产物加可执行权限。

    **必须在拥有该文件的身份下执行** —— CI 的 Linux 档在容器里以 root 打包，
    宿主 runner 用户对它 chmod 会 EPERM（属主不是自己）。
    """
    if WINDOWS:
        return
    try:
        os.chmod(path, 0o755)
    except OSError as exc:
        print("  （警告：chmod %s 失败：%s）" % (path, exc))


def main() -> int:
    ap = argparse.ArgumentParser(description="打包 SharkWave 可执行程序")
    ap.add_argument("--onefile", action="store_true", help="单文件（默认）")
    ap.add_argument("--onedir", action="store_true", help="单目录（启动更快）")
    ap.add_argument("--upx-dir", default="", help="UPX 可执行文件所在目录")
    ap.add_argument("--python", default=sys.executable, help="用于建 venv 的 Python")
    ap.add_argument("--name", default="sharkwave", help="产物名")
    ap.add_argument("--keep-venv", action="store_true", help="保留构建用的 venv")
    ap.add_argument("--venv-dir", default=os.path.join(ROOT, ".build-venv"),
                    help="构建用的 venv 目录（建议放到仓库外，CI 用 /tmp/venv）")
    ap.add_argument("--distpath", default="", help="产物目录（默认 <仓库根>/dist）")
    ap.add_argument("--workpath", default="", help="中间文件目录（默认 <仓库根>/build）")
    ap.add_argument("--no-strip", action="store_true",
                    help="不加 --strip（不剥离符号表，产物体积会显著变大）")
    ap.add_argument("--skip-isa", action="store_true", help="跳过产物指令集检查")
    args = ap.parse_args()

    if args.onefile and args.onedir:
        print("错误：--onefile 与 --onedir 不能同时使用", file=sys.stderr)
        return 2

    venv_dir = args.venv_dir
    venv_py = ensure_venv(venv_dir, args.python)

    cmd: List[str] = [venv_py]
    cmd += pyinstaller_args(
        root=ROOT,
        name=args.name,
        onefile=not args.onedir,
        strip=False if args.no_strip else None,
        upx_dir=args.upx_dir,
        distpath=args.distpath,
        workpath=args.workpath,
    )
    run(cmd)

    # 产物汇总
    dist = args.distpath or os.path.join(ROOT, "dist")
    print("\n=== 产物 ===", flush=True)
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

    # 可执行权限（Linux 档在容器里打包时属主是 root，必须在这里 chmod）
    for b in binaries:
        chmod_executable(b)

    # 指令集兼容性自检（详见 AGENTS.md §12.5）。
    # 必须**在删 venv 之前**做：check_isa.py 要 import PyInstaller，
    # 而 PyInstaller 只装在 venv 里。
    # 检查不通过 → 以非零退出码结束（CI 的 job 随之失败）——
    # 产出的东西在老 CPU 上会 SIGILL，发布它比构建失败更糟。
    isa_failed = False
    if not args.skip_isa:
        for b in binaries:
            print("\n=== 指令集检查：%s ===" % os.path.relpath(b, ROOT),
                  flush=True)
            if check_isa(b, venv_py) != 0:
                isa_failed = True

    if not args.keep_venv:
        shutil.rmtree(venv_dir, ignore_errors=True)

    if isa_failed:
        print("\n构建失败：产物的 Python 运行时含 x86-64-v3 指令，"
              "在老 CPU 上会 SIGILL（退出码 132）。")
        print("换用 baseline 指令集的 Python 重新构建"
              "（见 AGENTS.md §12.5），或加 --skip-isa 跳过这道检查。")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
