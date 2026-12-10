#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""版本号一致性检查（CI 阻断项）。

评审第 5 条：版本号曾经同时写在 ``ncm_player/constants.py`` 与
``pyproject.toml`` 里，两处各改各的，``--version`` 与包元数据会漂移。

现在真值来源只有一个：``ncm_player/version.py``。这个脚本校验：

* ``ncm_player/version.py`` 的 ``__version__``；
* ``ncm_player/constants.py`` 的 ``APP_VERSION``（必须转发，不能各写一份）；
* ``ncm_player/__init__.py`` 导出的 ``__version__``；
* ``pyproject.toml`` 用了 ``dynamic = ["version"]``（不能硬编码）；
* ``CHANGELOG.md`` 里确实有当前版本的条目。

用法::

    python3 tools/check_version.py           # 检查，有问题退出码 1
    python3 tools/check_version.py --show    # 顺便打印当前版本
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import sys
from typing import List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 版本号的唯一来源
VERSION_FILE = os.path.join("ncm_player", "version.py")


def read_version() -> str:
    """从 ncm_player/version.py 里读出 __version__。"""
    path = os.path.join(ROOT, VERSION_FILE)
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (isinstance(target, ast.Name) and target.id == "__version__"
                        and isinstance(node.value, ast.Constant)):
                    return str(node.value.value)
        if (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                and node.target.id == "__version__"
                and isinstance(node.value, ast.Constant)):
            return str(node.value.value)
    raise SystemExit("在 %s 里找不到 __version__" % VERSION_FILE)


def _import_module_value(module_path: str, name: str) -> Optional[str]:
    """静态读一个模块里的常量（不真的 import，避免副作用）。"""
    path = os.path.join(ROOT, module_path)
    if not os.path.isfile(path):
        return None
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    if isinstance(node.value, ast.Constant):
                        return str(node.value.value)
                    if isinstance(node.value, ast.Call):
                        # from .version import APP_VERSION 之类的转发写法
                        return "<转发>"
    return None


def check() -> List[str]:
    """返回问题列表（空列表表示一切正常）。"""
    problems: List[str] = []
    version = read_version()

    # constants.py 必须是转发，不能自己写一份
    constants_src = os.path.join(ROOT, "ncm_player", "constants.py")
    if os.path.isfile(constants_src):
        text = open(constants_src, encoding="utf-8").read()
        if not re.search(r"from\s+\.version\s+import\s+APP_VERSION", text):
            problems.append(
                "ncm_player/constants.py 必须写 `from .version import APP_VERSION`，"
                "不能自己硬编码一份版本号")
        elif version in text and "APP_VERSION = " in text:
            problems.append(
                "ncm_player/constants.py 里出现了硬编码的版本号 %s" % version)

    # __init__.py 要导出同一个版本
    init_src = os.path.join(ROOT, "ncm_player", "__init__.py")
    if os.path.isfile(init_src):
        text = open(init_src, encoding="utf-8").read()
        if version not in text and "from .version import" not in text:
            problems.append(
                "ncm_player/__init__.py 没有从 .version 导出 __version__")

    # pyproject.toml 必须用 dynamic
    pyproject = os.path.join(ROOT, "pyproject.toml")
    if os.path.isfile(pyproject):
        text = open(pyproject, encoding="utf-8").read()
        if 'dynamic = ["version"]' not in text:
            problems.append("pyproject.toml 缺少 dynamic = [\"version\"]")
        if 'attr = "ncm_player.version.__version__"' not in text:
            problems.append(
                "pyproject.toml 没有从 ncm_player.version.__version__ 取版本号")
        if version in text:
            problems.append(
                "pyproject.toml 里硬编码了版本号 %s（应走 dynamic）" % version)

    # CHANGELOG 必须有当前版本的条目
    changelog = os.path.join(ROOT, "CHANGELOG.md")
    if os.path.isfile(changelog):
        text = open(changelog, encoding="utf-8").read()
        if version not in text:
            problems.append(
                "CHANGELOG.md 里没有 %s 的条目" % version)
    else:
        problems.append("找不到 CHANGELOG.md")

    return problems


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="检查版本号是否只有一个来源")
    parser.add_argument("--show", action="store_true", help="打印当前版本号")
    args = parser.parse_args(argv)

    version = read_version()
    if args.show:
        print("当前版本：%s" % version)

    problems = check()
    if problems:
        print("发现 %d 处版本号问题：" % len(problems))
        for item in problems:
            print("  [问题] %s" % item)
        return 1
    print("版本号一致：%s" % version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
