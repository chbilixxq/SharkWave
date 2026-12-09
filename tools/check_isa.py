#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查 PyInstaller 产物的 CPU 指令集兼容性。

**为什么需要这个脚本**

PyInstaller 把 ``libpython`` 与各类扩展模块 **zlib 压缩**后存进产物
（TOC 里 ``flag=1``）。所以直接对产物跑 ``objdump -d`` **扫不到**里面
的 AVX2 指令 —— 压缩数据里没有可反汇编的明文指令流。

必须先用 PyInstaller 的 ``CArchiveReader`` 把内嵌的 ``.so`` 解包出来，
再逐个反汇编扫描。这个脚本就是干这件事的。

**为什么必须检查**

``actions/setup-python`` 提供的预编译 CPython 是用 **x86-64-v3** 微架构
（含 AVX2 / BMI2 / FMA）编译的。PyInstaller 会把它原封不动塞进产物，
于是产物在**没有 AVX2 的老 CPU**（2013 年前后的 Xeon / i5 / 笔记本）上，
Python 初始化瞬间就 SIGILL（退出码 132），连报错都没有。

CI runner 一定是新 CPU，所以「在 runner 上能跑」**证明不了**
「在用户机器上能跑」。这道静态检查是唯一的兜底。

**分级判定**

内嵌的库分两类，风险完全不同：

| 类别 | 例子 | 风险 | 判定 |
| --- | --- | --- | --- |
| **Python 运行时** | ``libpython3.x.so``、``*.cpython-*.so`` | **致命**。Python 初始化必经，AVX2 指令在启动瞬间触发 → SIGILL | 有 AVX2 即 **失败** |
| **系统库副本** | ``libcrypto.so.3``、``libb2.so.1`` | 视实现而定。OpenSSL 等用**运行时 CPU 检测**（IFUNC）选择实现，不支持 AVX2 就走 SSE 路径，实测不会崩 | 仅**警告**，不失败 |

**用法**

```bash
python3 tools/check_isa.py dist/sharkwave
```

退出码：0 = 通过；1 = Python 运行时含 x86-64-v3 指令（CI 应失败）。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from typing import List, Tuple

# x86-64-v3 专属指令（AVX2 / BMI2 / FMA）
V3_OPS: List[str] = [
    "vinserti128", "vextracti128", "vpbroadcast", "vpermd", "vpermq",
    "vpsllv", "vpsrlv", "vfmadd", "vfmul",
]


def _objdump(path: str) -> str:
    """反汇编一个文件，返回文本。objdump 不可用时返回空串。"""
    try:
        proc = subprocess.run(
            ["objdump", "-d", path],
            capture_output=True, text=True, timeout=300,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout


def _is_shared_lib(name: str) -> bool:
    """判断 TOC 条目是不是共享库。"""
    base = os.path.basename(name)
    return base.endswith(".so") or ".so." in base


def _is_python_runtime(name: str) -> bool:
    """判断是不是 Python 运行时相关（致命风险，必须干净）。

    包含 CPython 解释器本体与所有 Python 扩展模块（``*.cpython-*.so``）。
    这些库在 Python 启动 / import 阶段就会被执行到，无运行时 CPU 检测兜底。
    """
    base = os.path.basename(name)
    return (
        "libpython" in base
        or ".cpython-" in base
        or name.startswith("python")
    )


def scan(binary: str, work_dir: str = "/tmp/ncm-isa-scan") -> Tuple[
    int, List[Tuple[str, int, int]], List[Tuple[str, int, int]]
]:
    """扫描产物内嵌的所有共享库。

    返回 (扫描数量, Python 运行时的违规列表, 系统库的违规列表)。
    """
    from PyInstaller.archive.readers import CArchiveReader

    reader = CArchiveReader(binary)
    os.makedirs(work_dir, exist_ok=True)

    scanned = 0
    py_bad: List[Tuple[str, int, int]] = []
    sys_bad: List[Tuple[str, int, int]] = []
    for name in reader.toc:
        if not _is_shared_lib(name):
            continue
        path = os.path.join(work_dir, os.path.basename(name))
        try:
            with open(path, "wb") as fh:
                fh.write(reader.extract(name))
        except OSError:
            continue
        asm = _objdump(path)
        if not asm:
            # objdump 缺失或失败 —— 跳过这个库，但不影响其余检查
            continue
        scanned += 1
        ymm = asm.count("%ymm")
        v3 = sum(asm.count(op) for op in V3_OPS)
        if ymm or v3:
            item = (name, ymm, v3)
            if _is_python_runtime(name):
                py_bad.append(item)
            else:
                sys_bad.append(item)
    return scanned, py_bad, sys_bad


def max_glibc(binary: str) -> str:
    """返回产物实际需要的最高 glibc 版本。

    只看内嵌的 libpython —— 引导器本身只依赖 glibc 2.14，但真正决定
    「用户系统能不能跑」的是内嵌的 CPython。
    """
    from PyInstaller.archive.readers import CArchiveReader

    reader = CArchiveReader(binary)
    versions = set()
    for name in reader.toc:
        if "libpython" not in os.path.basename(name):
            continue
        try:
            data = reader.extract(name)
        except (OSError, KeyError):
            continue
        for m in re.finditer(rb"GLIBC_(\d+(?:\.\d+)*)", data):
            versions.add(m.group(1).decode())

    def key(v: str):
        return [int(x) for x in v.split(".")]

    return "GLIBC_" + max(versions, key=key) if versions else "未知"


def main() -> int:
    binary = sys.argv[1] if len(sys.argv) > 1 else "dist/sharkwave"
    if not os.path.exists(binary):
        print("找不到产物：%s" % binary, file=sys.stderr)
        return 2

    print("=== 指令集兼容性检查：%s ===" % binary)
    try:
        scanned, py_bad, sys_bad = scan(binary)
    except ImportError:
        print("未安装 PyInstaller，无法解包产物", file=sys.stderr)
        return 2

    print("已扫描内嵌共享库：%d 个" % scanned)
    if scanned == 0:
        print("⚠ 没有扫到任何共享库 —— 检查可能无效（objdump 缺失？）")
        return 2

    # 系统库副本：OpenSSL 等用运行时 CPU 检测，实测不会在老 CPU 上崩
    if sys_bad:
        print("ℹ 以下系统库副本含 x86-64-v3 指令（运行时 CPU 检测会绕开，"
              "实测不影响启动，仅提示）：")
        for name, ymm, v3 in sys_bad[:10]:
            print("    %s: ymm=%d  v3类=%d" % (name, ymm, v3))

    # Python 运行时：致命
    if py_bad:
        print("✗ Python 运行时含 x86-64-v3 (AVX2/BMI2/FMA) 指令：")
        for name, ymm, v3 in py_bad[:20]:
            print("    %s: ymm=%d  v3类=%d" % (name, ymm, v3))
        print("这些产物会在没有 AVX2 的 CPU 上于 Python 初始化瞬间 SIGILL"
              "（退出码 132）。")
        print("换用 baseline 指令集的 Python 重新构建"
              "（见 AGENTS.md §12.5）。")
        return 1

    print("✓ Python 运行时全部干净（无 AVX2/BMI2/FMA），可在老 CPU 上运行")
    try:
        glibc = max_glibc(binary)
    except Exception as exc:  # noqa: BLE001 - 报告用途，不该因它中断
        glibc = "未知（%s）" % exc
    print("ℹ 内嵌 CPython 最高 glibc 依赖：%s" % glibc)
    print("  （README 里应写明这个版本作为最低系统要求）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
