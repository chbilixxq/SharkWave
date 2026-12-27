#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包流程的回归测试（P3-26）。

**背景**

以前打包命令有**两份**：``tools/build_exe.py`` 一份，
``.github/workflows/release.yml`` 里又抄了一份（Linux / macOS / Windows 三处）。
两份各写各的，参数很容易对不上 —— v1.0.6 的 Linux 构建就因为 CI 那份
漏了 ``--add-data`` 而让主题 JSON 没进产物，打包版**静默**退化成单色模式
（程序照常启动，只是没有颜色，CI 与用户都不会立刻发现）。

**现在**：CI 直接调用 ``tools/build_exe.py``，仓库里只剩**一处** PyInstaller 命令。
这里钉住的就是这件事：

1. **打包参数只有一处** —— ``--add-data`` / ``--exclude-module`` /
   ``--hidden-import`` / ``-m PyInstaller`` 这些字样**只允许出现在**
   ``tools/build_exe.py`` 里；
2. **CI 必须调那个脚本** —— 三个平台的打包步骤都引用它；
3. **脚本生成的参数必须是对的** —— 主题目录用绝对路径、
   排除清单与 hidden-import 一个不落、Windows 不加 ``--strip``；
4. **指令集检查不能是假绿灯** —— 必须用 venv 里的 python 跑，
   而且必须发生在删 venv **之前**。
"""
from __future__ import annotations

import ast
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# tools/ 不是包，用路径把它加进来（与仓库里其它脚本测试的做法一致）
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_exe  # noqa: E402  —— 必须在 sys.path 调整之后 import

BUILD_SCRIPT = os.path.join("tools", "build_exe.py")
RELEASE_YML = os.path.join(".github", "workflows", "release.yml")

#: 只允许出现在打包脚本里的 PyInstaller 参数（拼出来是为了不让自己被扫到）
FORBIDDEN_ELSEWHERE = [
    "--" + "add-data",
    "--" + "exclude-module",
    "--" + "hidden-import",
    "-m PyInstaller",
]


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _scan_targets():
    """扫遍仓库里可能藏打包命令的地方（.py / .yml / .yaml）。

    ``tests/`` **不扫**：测试文件里必然会出现这些参数名（断言用），
    扫自己会永远报错。
    """
    targets = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs
                   if d not in (".git", "__pycache__", "tests", "dist",
                                "build", ".build-venv", ".pytest_cache",
                                ".mypy_cache", ".ruff_cache", "ffbin")]
        for f in files:
            if f.endswith((".py", ".yml", ".yaml")):
                targets.append(os.path.relpath(os.path.join(base, f), ROOT))
    return sorted(targets)


def _code_strings(rel: str):
    """取一个文件里「**真正会被执行的**」字符串字面量。

    - ``.py``：走 AST，收集所有字符串常量，但**排除 docstring**
      （docstring 只是说明文字，不是命令）；
    - ``.yml``：去掉整行注释与行尾注释，剩下的就是命令。

    这样一来，「注释里提到 ``--add-data``」不算违规，
    「命令里真的写了 ``--add-data``」才算。
    """
    text = _read(rel)
    if rel.endswith(".py"):
        tree = ast.parse(text, filename=rel)
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef,
                                 ast.AsyncFunctionDef, ast.ClassDef)):
                body = getattr(node, "body", None)
                if body and isinstance(body[0], ast.Expr) \
                        and isinstance(body[0].value, ast.Constant) \
                        and isinstance(body[0].value.value, str):
                    docstrings.add(id(body[0].value))
        return [n.value for n in ast.walk(tree)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and id(n) not in docstrings]
    out = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        # 行尾注释（YAML 里 # 出现在引号外就算注释）
        hash_at = line.find(" #")
        if hash_at >= 0:
            line = line[:hash_at]
        out.append(line)
    return out


# --------------------------------------------------------------------------
# 1. 打包参数只有一处
# --------------------------------------------------------------------------

def test_pyinstaller_flags_live_in_one_place_only():
    """PyInstaller 的参数**只允许**出现在 ``tools/build_exe.py`` 里。

    以前 ``release.yml`` 里也抄了一份，两份各写各的 ——
    v1.0.6 的 Linux 构建就因为 CI 那份漏了 ``--add-data`` 而挂了
    （产物静默退化成单色模式）。

    只看**真正会被执行的**内容：注释里提到某个参数不算，
    命令里写了才算。
    """
    offenders = []
    for rel in _scan_targets():
        if rel == BUILD_SCRIPT:
            continue
        blob = "\n".join(_code_strings(rel))
        for flag in FORBIDDEN_ELSEWHERE:
            if flag in blob:
                offenders.append("%s 含有 %s" % (rel, flag))
    assert not offenders, (
        "打包参数只允许写在 %s 里（P3-26）；发现：%s"
        % (BUILD_SCRIPT, "；".join(offenders)))


def test_build_script_is_the_only_place_with_the_flags():
    """反过来也钉一下：打包脚本**自己**必须带着这些参数。"""
    text = _read(BUILD_SCRIPT)
    for flag in FORBIDDEN_ELSEWHERE:
        assert flag in text, "%s 少了 %s" % (BUILD_SCRIPT, flag)


def test_ci_calls_the_shared_build_script():
    """CI 的三个平台打包步骤都必须调 ``tools/build_exe.py``。

    Linux / macOS 是真跑的，Windows 那一档是**注释态**（暂时下线），
    三处都必须在 workflow 里留痕 —— 恢复 Windows 构建时不用重写参数。
    """
    text = _read(RELEASE_YML)
    assert text.count("tools/build_exe.py") >= 3, (
        "release.yml 里对 tools/build_exe.py 的引用少于 3 处"
        "（Linux / macOS / Windows 三档都要有）")
    assert "-m PyInstaller" not in text, (
        "release.yml 里还有自己写的 PyInstaller 命令 —— "
        "打包参数必须只有 %s 一处" % BUILD_SCRIPT)


# --------------------------------------------------------------------------
# 2. 脚本生成的参数必须是对的
# --------------------------------------------------------------------------

def _flag_values(args, flag):
    """取参数列表里某个 flag 的全部取值。"""
    return [args[i + 1] for i, a in enumerate(args) if a == flag]


def test_pyinstaller_args_always_carry_the_theme_dir():
    """主题目录必须用**绝对路径**进产物。

    两点都要：
    * 源路径是绝对路径 —— PyInstaller 把相对源路径按「spec 所在目录」
      解析，配了 ``--specpath build`` 就会去找 ``build/ncm_player/theme``；
    * 终点是 ``ncm_player/theme`` —— 运行时按这个路径找主题目录。
    """
    args = build_exe.pyinstaller_args()
    values = _flag_values(args, "--" + "add-data")
    assert len(values) == 1, "应当只有一条 --add-data，实际 %d 条" % len(values)
    src, _, dest = values[0].partition(os.pathsep)
    assert os.path.isabs(src), "--add-data 的源路径必须写绝对路径：%s" % src
    assert os.path.isdir(src), "--add-data 的源目录不存在：%s" % src
    assert dest == build_exe.THEME_TARGET, (
        "--add-data 的终点应是 %s，实际 %s" % (build_exe.THEME_TARGET, dest))


def test_pyinstaller_args_cover_excludes_and_hidden_imports():
    """排除清单与 hidden-import 一个都不能少。

    断言时**不硬编码第二份清单** —— 直接对照脚本里的
    ``EXCLUDES`` / ``HIDDEN_IMPORTS``，免得清单本身漂移。
    """
    args = build_exe.pyinstaller_args()
    assert _flag_values(args, "--" + "exclude-module") == build_exe.EXCLUDES
    assert _flag_values(args, "--" + "hidden-import") == build_exe.HIDDEN_IMPORTS


def test_pyinstaller_args_use_the_expected_mode():
    """默认单文件；``--onedir`` 时切目录模式（Windows 档用）。"""
    onefile = build_exe.pyinstaller_args(onefile=True)
    assert "--onefile" in onefile and "--onedir" not in onefile
    onedir = build_exe.pyinstaller_args(onefile=False)
    assert "--onedir" in onedir and "--onefile" not in onedir


def test_no_strip_on_windows(monkeypatch):
    """Windows 上不加 ``--strip``。

    PE 文件用不了 strip，加上去只会在日志里刷一堆
    "Failed to run strip" 警告，减不了体积（AGENTS.md §12.3 第 8 条）。
    """
    monkeypatch.setattr(build_exe, "WINDOWS", True)
    assert "--strip" not in build_exe.pyinstaller_args()
    assert "--strip" not in build_exe.pyinstaller_args(strip=False)

    monkeypatch.setattr(build_exe, "WINDOWS", False)
    assert "--strip" in build_exe.pyinstaller_args()
    assert "--strip" not in build_exe.pyinstaller_args(strip=False)


def test_theme_dir_is_the_only_source_of_truth():
    """主题目录常量必须指向真实的 ``ncm_player/theme``。"""
    assert os.path.isdir(build_exe.THEME_DIR)
    assert os.path.basename(build_exe.THEME_DIR) == "theme"
    assert os.path.basename(os.path.dirname(build_exe.THEME_DIR)) == "ncm_player"


# --------------------------------------------------------------------------
# 3. 指令集检查不能是假绿灯
# --------------------------------------------------------------------------

def test_isa_check_runs_with_the_venv_python(monkeypatch):
    """指令集检查必须**用 venv 里的 python** 跑 ``tools/check_isa.py``。

    ``check_isa.py`` 要 ``import PyInstaller`` 才能解包产物，而 PyInstaller
    只装在 venv 里 —— 用系统 python 跑会永远「跳过检查」，那是一道**假绿灯**
    （这正是本轮修掉的第二个缺陷）。
    """
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        return type("P", (), {"returncode": 0})()

    monkeypatch.setattr(build_exe.subprocess, "run", fake_run)
    monkeypatch.setattr(build_exe.shutil, "which", lambda name: "/usr/bin/objdump")
    monkeypatch.setattr(build_exe.sys, "platform", "linux")

    build_exe.check_isa("dist/sharkwave", "/tmp/venv/bin/python")

    assert calls, "指令集检查根本没有执行 —— 那是一道假检查"
    cmd = calls[0]
    assert cmd[0] == "/tmp/venv/bin/python", (
        "指令集检查必须用 venv 的 python，实际用了 %s" % cmd[0])
    assert cmd[1].endswith("check_isa.py"), (
        "指令集检查必须调用 tools/check_isa.py，实际调用了 %s" % cmd[1])


def test_isa_check_happens_before_the_venv_is_removed():
    """ISA 检查必须发生在**删 venv 之前**。

    以前脚本先把 venv 删掉、再做检查 —— 而检查要 import PyInstaller，
    于是永远走 except 分支，**本地打包其实从没做过指令集检查**。
    """
    path = os.path.join(ROOT, BUILD_SCRIPT)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    main_fn = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            main_fn = node
            break
    assert main_fn is not None, "找不到 main()"

    check_line = None
    rmtree_line = None
    for node in ast.walk(main_fn):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        if name == "check_isa" and check_line is None:
            check_line = node.lineno
        if name == "rmtree" and rmtree_line is None:
            rmtree_line = node.lineno
    assert check_line is not None, "main() 里没有调用 check_isa()"
    assert rmtree_line is not None, "main() 里没有删 venv 的动作"
    assert check_line < rmtree_line, (
        "ISA 检查（第 %d 行）必须发生在删 venv（第 %d 行）之前"
        % (check_line, rmtree_line))


def test_isa_check_no_longer_imports_pyinstaller_in_process():
    """脚本不许再在当前解释器里 ``from check_isa import scan``。

    那样做的前提是「当前解释器装了 PyInstaller」，而它只装在 venv 里 ——
    于是这条路径永远失败。改成子进程调用 venv 的 python。

    用 AST 判定（不是文本匹配）—— 文档里提到这句话是允许的。
    """
    path = os.path.join(ROOT, BUILD_SCRIPT)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "check_isa":
            offenders.append(node.lineno)
    assert not offenders, (
        "不要再在当前解释器里 import check_isa（第 %s 行）—— "
        "要用 venv 的 python 起子进程跑 tools/check_isa.py"
        % ", ".join(str(n) for n in offenders))


# --------------------------------------------------------------------------
# 4. venv 里缺 PyInstaller 时要补装
# --------------------------------------------------------------------------

def test_ensure_venv_installs_pyinstaller_when_missing(monkeypatch):
    """venv 已存在但**没装 PyInstaller** 时，必须补装。

    CI 会预建 venv —— 只看「python 在不在」是不够的：
    那种情况下打包会在 ``venv_py -m PyInstaller`` 处直接失败。
    """
    calls = []
    monkeypatch.setattr(build_exe, "WINDOWS", False)
    monkeypatch.setattr(build_exe.os.path, "exists", lambda p: True)
    monkeypatch.setattr(build_exe, "_has_pyinstaller", lambda p: False)

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        return type("P", (), {"returncode": 0})()

    monkeypatch.setattr(build_exe.subprocess, "run", fake_run)

    venv_py = build_exe.ensure_venv("/tmp/venv", "/usr/bin/python3")

    assert venv_py == os.path.join("/tmp/venv", "bin", "python")
    installs = [c for c in calls if "pip" in c and "install" in c]
    assert installs, "venv 里没有 PyInstaller，却没有补装"
    assert any("pyinstaller==" + build_exe.PYINSTALLER_VERSION in " ".join(c)
               for c in installs), "补装时没有钉住 PyInstaller 版本"


def test_ensure_venv_does_not_reinstall_when_present(monkeypatch):
    """venv 里已经有 PyInstaller 时，不要重复安装（省 CI 时间）。"""
    calls = []
    monkeypatch.setattr(build_exe, "WINDOWS", False)
    monkeypatch.setattr(build_exe.os.path, "exists", lambda p: True)
    monkeypatch.setattr(build_exe, "_has_pyinstaller", lambda p: True)

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        return type("P", (), {"returncode": 0})()

    monkeypatch.setattr(build_exe.subprocess, "run", fake_run)
    build_exe.ensure_venv("/tmp/venv", "/usr/bin/python3")

    installs = [c for c in calls if "pip" in c and "install" in c]
    assert not installs, "PyInstaller 已经在了，却又装了一遍：%s" % installs


# --------------------------------------------------------------------------
# 5. 打包脚本本身能跑起来（冒烟）
# --------------------------------------------------------------------------

def test_build_script_help_works():
    """``--help`` 能正常打印 —— 脚本连 argparse 都没过就说明坏透了。"""
    import subprocess

    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, BUILD_SCRIPT), "--help"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    for flag in ("--venv-dir", "--no-strip", "--onedir", "--upx-dir"):
        assert flag in proc.stdout, "--help 里少了 %s" % flag


@pytest.mark.parametrize("rel", [BUILD_SCRIPT, RELEASE_YML])
def test_changed_files_are_text(rel):
    """两个改过的文件必须是**纯文本**（不是二进制）。

    仓库里踩过「Markdown 里写了真的 NUL 字节 → git diff 显示 Bin」的坑，
    这里顺手盯着。
    """
    with open(os.path.join(ROOT, rel), "rb") as fh:
        data = fh.read()
    assert b"\x00" not in data, "%s 里有 NUL 字节" % rel
    data.decode("utf-8")


# --------------------------------------------------------------------------
# 6. PR 只跑 Linux 冒烟（v1.0.9）
#
# 改前 pull_request 会进 build 的**三平台矩阵**，而 macOS runner 的计价是
# Linux 的 10 倍 —— 一个 PR 跑三遍全量构建，成本花在重复验证同一件事上。
# 现在 PR 只跑 pr-smoke（Linux）；tag / 手动触发才进 build 的全平台矩阵。
# --------------------------------------------------------------------------

def _workflow():
    """解析 release.yml（没装 PyYAML 时退回文本判断）。"""
    text = _read(RELEASE_YML)
    try:
        import yaml
    except ImportError:                              # pragma: no cover
        return text, None
    return text, yaml.safe_load(text)


def test_pr_only_builds_linux():
    """PR 事件只进 pr-smoke，且它只跑 Linux。"""
    _text, doc = _workflow()
    if doc is None:                                  # pragma: no cover
        pytest.skip("没装 PyYAML")
    jobs = doc["jobs"]
    assert "pr-smoke" in jobs, "PR 冒烟 job 不见了"
    smoke = jobs["pr-smoke"]
    assert smoke["runs-on"] == "ubuntu-latest", (
        "PR 冒烟必须只跑 Linux，实际 runs-on=%r" % (smoke["runs-on"],))
    assert "pull_request" in str(smoke.get("if", "")), (
        "pr-smoke 必须只在 PR 事件上跑")


def test_the_matrix_job_is_skipped_on_pull_requests():
    """三平台矩阵在 PR 上必须被跳过（否则成本一点没省）。"""
    _text, doc = _workflow()
    if doc is None:                                  # pragma: no cover
        pytest.skip("没装 PyYAML")
    build = doc["jobs"]["build"]
    cond = str(build.get("if", ""))
    assert "pull_request" in cond and "!=" in cond, (
        "build 必须在 PR 上跳过，实际 if=%r" % (cond,))


def test_pr_smoke_uses_the_shared_build_script():
    """PR 冒烟调的必须是同一个 ``tools/build_exe.py``（P3-26：参数只有一份）。"""
    _text, doc = _workflow()
    if doc is None:                                  # pragma: no cover
        pytest.skip("没装 PyYAML")
    blob = "\n".join(str(step.get("run", "")) for step in doc["jobs"]["pr-smoke"]["steps"])
    assert "tools/build_exe.py" in blob, "PR 冒烟没有调 tools/build_exe.py"
    assert "--selftest" in blob, "PR 冒烟没有跑 --selftest"
    for flag in FORBIDDEN_ELSEWHERE:
        assert flag not in blob, (
            "PR 冒烟里自己写了打包参数 %s —— 参数只能写在 %s 里"
            % (flag, BUILD_SCRIPT))
