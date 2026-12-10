#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""i18n 消息目录一致性检查（CI 阻断项）。

问题
----
``ncm_player/locale/en.py`` / ``zh_TW.py`` 的**键就是源码里的简体中文原文**。
这意味着：源码里任何一个中文字符被改动（标点、空格、措辞），
对应的键就失配了，而 ``i18n.t()`` 查不到会**静默退回中文**，
界面上看不出任何异常。

这个脚本把「静默失配」变成「CI 变红」：

* 用 **AST**（不是正则）扫描全项目的 ``t('...')`` 调用，拿到全部消息键；
* 与 ``en`` / ``zh_TW`` 目录逐条比对，报告缺口与多余条目；
* 校验 ``zh_TW ⊆ en``；
* ``--fix`` 可以补齐缺失条目（补的是占位译文，仍需人工翻译）。

用法::

    python3 tools/i18n_check.py            # 只检查，有缺口时退出码 1
    python3 tools/i18n_check.py --fix      # 补齐缺失条目（占位译文）
    python3 tools/i18n_check.py --verbose  # 打印每一条明细
"""
from __future__ import annotations

import argparse
import ast
import os
import sys
from typing import Dict, List, Set

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 不参与扫描的目录
SKIP_DIRS = {
    "__pycache__", ".git", ".build-venv", "build", "dist",
    "ffbin", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    # 测试里会**故意**调用查不到的消息键来验证回退路径，不算漂移
    "tests",
}

#: 不参与扫描的文件（第三方代码，逐字节保留）
SKIP_FILES = {"ncm_player/qrcode/_vendor.py"}

#: 目标目录 -> 目录模块名
CATALOGS: Dict[str, str] = {
    "en": "en",
    "zh_TW": "zh_TW",
}

#: 占位译文的前缀（--fix 用；带上它就说明还没翻译）
PLACEHOLDER_PREFIX = "TODO"


def collect_language_names(root: str) -> Set[str]:
    """提取 :data:`ncm_player.i18n.LANGUAGES` 的显示名。

    这些显示名是被**动态**送进 ``t()`` 的（``t(name)`` 而非 ``t('...')``），
    AST 扫描 ``t()`` 抓不到它们，但它们同样是消息键、同样需要译文，
    所以这里单独解析一次，避免目录里出现「多了但没人用」的条目。
    """
    path = os.path.join(root, "ncm_player", "i18n.py")
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except (OSError, SyntaxError):
        return set()
    names: Set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.AnnAssign) or not isinstance(node.target, ast.Name):
            continue
        if node.target.id != "LANGUAGES" or not isinstance(node.value, ast.Dict):
            continue
        for value in node.value.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                names.add(value.value)
    return names


def collect_source_keys(root: str) -> Set[str]:
    """用 AST 扫描全项目的 ``t('...')`` 调用，返回全部消息键。"""
    keys: Set[str] = collect_language_names(root)
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if rel in SKIP_FILES or rel.startswith("ncm_player/locale/"):
                continue
            try:
                tree = ast.parse(open(path, encoding="utf-8").read())
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                func = node.func
                name = getattr(func, "id", None) or getattr(func, "attr", None)
                if name != "t":
                    continue
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    keys.add(first.value)
    return keys


def load_catalog(root: str, module: str) -> Dict[str, str]:
    path = os.path.join(root, "ncm_player", "locale", module + ".py")
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except (OSError, SyntaxError):
        return {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == "MESSAGES":
            value = node.value
            if isinstance(value, ast.Dict):
                out: Dict[str, str] = {}
                for k, v in zip(value.keys, value.values):
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) \
                            and isinstance(v, ast.Constant) and isinstance(v.value, str):
                        out[k.value] = v.value
                return out
    return {}


def render_catalog(module: str, table: Dict[str, str], header: str) -> str:
    """把目录重新序列化（用 repr，不用正则 —— 正则会破坏转义序列）。"""
    lines = [header.rstrip("\n"), "", "from __future__ import annotations", "",
             "from typing import Dict", "", "MESSAGES: Dict[str, str] = {"]
    for key in sorted(table):
        lines.append("    %r: %r," % (key, table[key]))
    lines.append("}")
    return "\n".join(lines) + "\n"


EN_HEADER = (
    "#!/usr/bin/env python3\n"
    "# -*- coding: utf-8 -*-\n"
    '"""英语消息目录（en，也是 i18n.DEFAULT_LANG）。\n'
    "\n"
    "键是源码里的简体中文原文（可含 {占位符}），值是英文译文。\n"
    '"""\n'
)

ZH_TW_HEADER = (
    "#!/usr/bin/env python3\n"
    "# -*- coding: utf-8 -*-\n"
    '"""繁体中文消息目录（zh_TW / zh_HK 共用）。\n'
    "\n"
    "键是源码里的简体中文原文（可含 {占位符}），值是繁体译文。\n"
    "由简→繁转换 + 台湾用语词表生成。\n"
    '"""\n'
)


def fix_catalogs(root: str, source_keys: Set[str]) -> int:
    """补齐缺失条目（占位译文）。返回新增条数。"""
    added = 0
    for module in CATALOGS.values():
        path = os.path.join(root, "ncm_player", "locale", module + ".py")
        table = load_catalog(root, module)
        changed = False
        for key in sorted(source_keys):
            if key not in table:
                table[key] = "%s(%s): %s" % (PLACEHOLDER_PREFIX, module, key)
                changed = True
                added += 1
        if changed:
            header = EN_HEADER if module == "en" else ZH_TW_HEADER
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(render_catalog(module, table, header))
            print("已补齐 %s：%d 条" % (path, added))
    return added


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查 i18n 消息目录与源码是否一致")
    parser.add_argument("--fix", action="store_true", help="补齐缺失条目（占位译文）")
    parser.add_argument("--verbose", action="store_true", help="打印每一条明细")
    args = parser.parse_args(argv)

    source_keys = collect_source_keys(ROOT)
    catalogs = {name: load_catalog(ROOT, module) for name, module in CATALOGS.items()}

    if args.fix:
        fix_catalogs(ROOT, source_keys)
        catalogs = {name: load_catalog(ROOT, module) for name, module in CATALOGS.items()}

    print("源码消息键：%d 条" % len(source_keys))
    problems = 0
    for name, table in catalogs.items():
        missing = sorted(source_keys - set(table))
        extra = sorted(set(table) - source_keys)
        placeholder = sorted(k for k, v in table.items()
                             if v.startswith(PLACEHOLDER_PREFIX))
        print("%s：%d 条（缺 %d，多 %d，待翻译 %d）"
              % (name, len(table), len(missing), len(extra), len(placeholder)))
        if missing:
            problems += len(missing)
            for key in missing:
                print("  [缺] %s: %r" % (name, key))
        if extra and args.verbose:
            for key in extra:
                print("  [多] %s: %r" % (name, key))
        if placeholder:
            problems += len(placeholder)
            for key in placeholder:
                print("  [待译] %s: %r" % (name, key))

    # zh_TW 必须是 en 的子集
    en_keys = set(catalogs.get("en", {}))
    for name, table in catalogs.items():
        if name == "en":
            continue
        only = sorted(set(table) - en_keys)
        if only:
            problems += len(only)
            print("%s 里有 %d 条 en 中不存在的条目" % (name, len(only)))
            for key in only:
                print("  [多] %s: %r" % (name, key))

    if problems:
        print("发现 %d 处问题（CI 会因此失败）" % problems)
        return 1
    print("i18n 目录与源码一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
