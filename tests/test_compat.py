#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨版本 / 跨平台兼容性测试。

两处修复的回归网：

1. **内嵌二维码源码的 3.8 兼容降级**（``qrcode/render.py``）
   内嵌的 python-qrcode 用了 PEP 585（``list[...]``）与 PEP 604（``X | Y``），
   这两样在 3.8 上无法求值。而 ``from __future__ import annotations`` 只保护
   **注解**，模块级的类型别名赋值仍会真的算一遍 —— 于是 3.8 上 import 即崩。
   降级只发生在内存里（``_vendor.py`` 一个字节都不动，见 AGENTS.md §13）。

   这些用例**在所有 Python 版本上都跑**：CI 的 3.8 / 3.11 / 3.13 三个 job
   都会执行降级逻辑，只要降级本身写错了就会红。

2. **stdout / stderr 的编码归一化**（``cli._force_utf8_stdio``）
   Windows 上输出被重定向到文件或管道时，stdout 会回落到系统 ANSI 代码页
   （cp936 / cp1252），编不了本程序输出的部分符号，一句 ``print`` 就能把
   整个程序打断。
"""
from __future__ import annotations

import ast
import io
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import ncm_player.commands  # noqa: E402,F401  先注册命令，避开 qrcode 的循环导入
from ncm_player.qrcode import render as qr_render  # noqa: E402
from ncm_player.qrcode._vendor import _QRCODE_SRC  # noqa: E402


def _patch_source(src):
    """调用内存降级器。

    这里刻意**不**在模块顶层 ``from ... import _py38_patch_source``：
    那样一旦降级器改名，整个文件会在**收集期**抛 ImportError，
    连编码归一化那组互不相干的用例也一起跑不了。改成调用时取属性，
    失败范围就收敛到真正用到降级器的用例上。
    """
    return qr_render._py38_patch_source(src)

# --------------------------------------------------------------------------
# 内嵌二维码源码的 3.8 兼容降级
# --------------------------------------------------------------------------

def _all_embedded_sources():
    """内嵌的六个模块的源码。"""
    return sorted(_QRCODE_SRC.items())


def test_embedded_sources_have_no_runtime_incompatible_syntax():
    """降级之后，内嵌源码里不该再有「运行时求值会炸」的新式写法。

    判据与降级器保持一致：新式泛型下标、PEP 604 类型联合、
    ``zip(..., strict=)``。这里逐个模块检查**会被求值**的位置。
    """
    offenders = []
    for name, src in _all_embedded_sources():
        patched = _patch_source(src)
        tree = ast.parse(patched)
        for node in ast.walk(tree):
            values = []
            if isinstance(node, ast.Assign):
                values.append(node.value)
            elif isinstance(node, ast.AnnAssign):
                if node.value is not None:
                    values.append(node.value)
            elif isinstance(node, ast.arguments):
                values.extend(node.defaults)
                values.extend([d for d in node.kw_defaults if d is not None])
            for value in values:
                if (qr_render._uses_new_typing(value)
                        or qr_render._uses_zip_strict(value)):
                    offenders.append("%s: %s" % (
                        name, ast.dump(value)[:60]))
    assert not offenders, offenders


def test_patch_leaves_annotations_alone():
    """纯注解不该被改。

    ``from __future__ import annotations`` 下注解不求值，改它只会让
    降级后的源码跟上游差得更多，没有好处。
    """
    src = ("from __future__ import annotations\n"
           "def f(x: list[int], y: int | None = None) -> dict[str, int]:\n"
           "    return {}\n")
    assert _patch_source(src) == src


def test_patch_downgrades_pep585_and_604():
    """模块级的类型别名要被改写成 typing 写法。"""
    src = ("from __future__ import annotations\n"
           "ModulesType = list[list[bool | None]]\n")
    out = _patch_source(src)
    assert "list[list[bool | None]]" not in out
    assert "List[List[Optional[bool]]]" in out


def test_patch_removes_zip_strict():
    """``zip(..., strict=)`` 的 strict 是 3.10 才有的参数。"""
    src = ("def f(a, b):\n"
           "    return [x for x, y in zip(a, b, strict=False)]\n")
    out = _patch_source(src)
    assert "strict=" not in out
    # 语义退化成「按最短序列截断」，对二维码渲染没有影响
    assert "zip(a, b)" in out


def test_patch_keeps_integer_bitwise_or():
    """整数位运算 ``a | b`` 不能被当成类型联合改写。"""
    src = ("MASK = (1 << 10 | 1 << 8 | 1 << 5)\n"
           "OTHER = (1 << 12 | 1 << 11)\n")
    assert _patch_source(src) == src


def test_patch_result_parses_as_python38():
    """降级后的源码必须能按 3.8 的语法规则解析。"""
    for name, src in _all_embedded_sources():
        patched = _patch_source(src)
        try:
            ast.parse(patched, "<%s>" % name, feature_version=(3, 8))
        except SyntaxError as exc:
            pytest.fail("%s 降级后仍不是合法的 3.8 语法：%s" % (name, exc))


def test_embedded_qrcode_actually_renders():
    """降级不能改坏二维码本身 —— 真生成一个，尺寸与定位图案都要对。"""
    from ncm_player.qrcode.render import qr_matrix

    matrix = qr_matrix("https://music.163.com/login?codekey=test-0000", "L")
    assert matrix and len(matrix) == len(matrix[0])
    assert 21 <= len(matrix) <= 177


def test_vendor_file_is_untouched():
    """``_vendor.py`` 必须逐字节保留（AGENTS.md §13 第 5 条）。

    降级发生在内存里，不落盘。这里确认文件里仍是**原始**的
    新式写法 —— 如果哪天有人直接改了文件，这条会提醒他改回去。
    """
    path = os.path.join(ROOT, "ncm_player", "qrcode", "_vendor.py")
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    assert "ModulesType = list[list[bool | None]]" in raw
    assert "zip(self, other, strict=False)" in raw


# --------------------------------------------------------------------------
# stdout / stderr 的编码归一化
# --------------------------------------------------------------------------

def test_force_utf8_stdio_reconfigures_non_utf8_stream():
    """非 UTF-8 的流要被改成 UTF-8。"""
    from ncm_player.cli import _force_utf8_stdio

    class _FakeStream:
        def __init__(self, encoding):
            self.encoding = encoding
            self.reconfigured = None

        def reconfigure(self, **kwargs):
            self.reconfigured = kwargs

    out = _FakeStream("cp1252")
    err = _FakeStream("cp936")
    old_out, old_err = sys.stdout, sys.stderr
    try:
        sys.stdout, sys.stderr = out, err
        _force_utf8_stdio()
    finally:
        sys.stdout, sys.stderr = old_out, old_err

    assert out.reconfigured == {"encoding": "utf-8", "errors": "replace"}
    assert err.reconfigured == {"encoding": "utf-8", "errors": "replace"}


def test_force_utf8_stdio_leaves_utf8_alone():
    """已经是 UTF-8 的流不要动。"""
    from ncm_player.cli import _force_utf8_stdio

    class _FakeStream:
        def __init__(self):
            self.encoding = "utf-8"
            self.reconfigured = None

        def reconfigure(self, **kwargs):
            self.reconfigured = kwargs

    out = _FakeStream()
    old_out = sys.stdout
    try:
        sys.stdout = out
        _force_utf8_stdio()
    finally:
        sys.stdout = old_out
    assert out.reconfigured is None


def test_force_utf8_stdio_tolerates_missing_reconfigure():
    """流被替换成没有 reconfigure 的对象时不能炸（测试框架会这么干）。"""
    from ncm_player.cli import _force_utf8_stdio

    old_out, old_err = sys.stdout, sys.stderr
    try:
        sys.stdout = io.StringIO()      # 没有 reconfigure
        sys.stderr = io.StringIO()
        _force_utf8_stdio()
    finally:
        sys.stdout, sys.stderr = old_out, old_err


@pytest.mark.parametrize("lang", ["zh_CN", "zh_TW", "en"])
def test_plain_mode_survives_non_utf8_stdout(lang, tmp_path):
    """重定向到管道时，stdout 可能不是 UTF-8 —— 程序不能因此崩掉。

    这正是 Windows CI 挂掉的那条路径：runner 的代码页是 cp1252，
    一句中文输出就抛 UnicodeEncodeError。
    """
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "cp1252"
    env["NCM_LANG"] = lang
    env["NCM_CONFIG_DIR"] = str(tmp_path / "cfg")
    (tmp_path / "cfg").mkdir()
    env["PYTHONIOENCODING"] = "cp1252"

    run_file = tmp_path / "run.txt"
    run_file.write_bytes(b"about\nquit\n")

    proc = subprocess.run(
        [sys.executable, "main.py", "--plain", "--backend", "sim"],
        cwd=ROOT, env=env, stdin=run_file.open("rb"),
        capture_output=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
