#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库卫生的回归测试：死代码别留着，测试产物别落在仓库里。

两件事都是**结构上**该有的约束，靠人 review 守不住：

1. **P3-14 死代码**
   ``commands/registry.py`` 的 ``_KIND_ALIAS`` 和 ``app.py`` 的
   ``app._main_lock`` 都是「定义后从未被引用」的东西 —— 它们看起来像
   在用，实际上是纯负担（读者会以为有别名表 / 有主线程锁在保护什么）。

2. **P3-15 测试产物落进仓库**
   ``tests/test_legacy_tools.py`` 以前把 ``NCM_CONFIG_DIR`` 默认指向
   ``ROOT/.pytest-cache/config`` —— 配置目录里可能有 **cookies.txt**
   （真实凭证），而这个目录在仓库**里面**。现在默认改成
   ``tempfile.mkdtemp()``（仓库外），并且 ``.gitignore`` 两种拼写都加了。

**注意**：``.mypy_cache`` / ``.ruff_cache`` 之所以一直被忽略，
是因为那两个工具自己会在缓存目录里写一个 ``.gitignore``；
``.pytest_cache`` 没有这个待遇（pytest 不写），所以必须由我们自己加。
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --------------------------------------------------------------------------
# P3-14 死代码
# --------------------------------------------------------------------------

def test_kind_alias_table_is_gone():
    """``_KIND_ALIAS`` 这张从未被引用的别名表已经删掉了。"""
    from ncm_player.commands import registry

    assert not hasattr(registry, "_KIND_ALIAS"), (
        "registry._KIND_ALIAS 是死代码，应当删除")


def test_main_lock_is_gone():
    """``app._main_lock`` 从来没被用过，应当删除。

    删掉它不影响任何行为 —— 有测试会真的去碰它，只是为了确认它不在。
    """
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    app = Application(args)

    assert not hasattr(app, "_main_lock"), "app._main_lock 是死代码，应当删除"
    # 真正在用的是 jobs 那一套，别顺手把它也删了
    assert hasattr(app, "_jobs_lock")


def test_no_unreferenced_module_level_private_dicts():
    """粗筛一遍：模块级私有字典常量（``_XXX = {...}``）必须至少被引用一次。

    这不是完备检查（只查字典字面量），但足以挡住
    ``_KIND_ALIAS`` 这一类「看着挺有用、其实没人用」的表。

    引用是**全包**统计的 —— 私有常量常常被别的模块 import
    （例如 ``_KIND_CN`` 就被 ``commands/search.py`` 用着）。
    """
    pkg = os.path.join(ROOT, "ncm_player")
    files = []
    for dirpath, dirs, names in os.walk(pkg):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in sorted(names):
            if name.endswith(".py"):
                files.append(os.path.join(dirpath, name))

    # 全包统计每个名字被「读取」了多少次（不算定义处）
    reads = {}
    defined = []
    for path in files:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
        for stmt in tree.body:
            if not isinstance(stmt, ast.Assign):
                continue
            if not isinstance(stmt.value, ast.Dict):
                continue
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id.startswith("_"):
                    defined.append((target.id, path, stmt.lineno))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                reads[node.id] = reads.get(node.id, 0) + 1
            elif isinstance(node, ast.Attribute):
                reads[node.attr] = reads.get(node.attr, 0) + 1
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    reads[alias.asname or alias.name] = \
                        reads.get(alias.asname or alias.name, 0) + 1

    offenders = ["%s:%d → %s" % (os.path.relpath(path, ROOT), lineno, var)
                 for var, path, lineno in defined if not reads.get(var)]
    assert not offenders, ("模块级私有字典常量无人引用：\n"
                            + "\n".join(offenders))


# --------------------------------------------------------------------------
# P3-15 测试产物不落进仓库
# --------------------------------------------------------------------------

def _gitignore_lines():
    path = os.path.join(ROOT, ".gitignore")
    with open(path, encoding="utf-8") as fh:
        return [ln.strip() for ln in fh.read().splitlines()]


def test_gitignore_covers_both_pytest_cache_spellings():
    """两种拼写都要忽略 —— 少了哪一种都会让产物有机会进仓库。"""
    lines = _gitignore_lines()
    assert ".pytest_cache/" in lines, ".gitignore 缺 .pytest_cache/"
    assert ".pytest-cache/" in lines, ".gitignore 缺 .pytest-cache/"


def test_gitignore_actually_ignores_the_paths():
    """真跑一次 ``git check-ignore`` —— 光写进文件里还不够。"""
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        pytest.skip("不是 git 仓库（仓库外副本），跳过")
    for rel in (".pytest_cache/x", ".pytest-cache/x"):
        proc = subprocess.run(
            ["git", "check-ignore", "-q", rel],
            cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 0, "%s 没有被 .gitignore 忽略" % rel


def test_legacy_tools_config_dir_defaults_outside_the_repo():
    """``test_legacy_tools.py`` 的配置目录默认值不许落在仓库里。

    配置目录里可能有 ``cookies.txt``（真实凭证），落在仓库里迟早误提交。
    """
    path = os.path.join(ROOT, "tests", "test_legacy_tools.py")
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    assert "tempfile.mkdtemp" in source, (
        "配置目录默认值应当用 tempfile.mkdtemp()（仓库外）")
    assert '".pytest-cache"' not in source, (
        "配置目录默认值不许再指向仓库内的 .pytest-cache")


def test_repo_has_no_stray_pytest_cache_dir():
    """仓库里不该有 ``.pytest-cache/``（本项目遗留的那个）。

    ``.pytest_cache/`` 是 pytest 自己建的（已被 ``.gitignore`` 忽略），
    但里面不该混进本项目的配置 / 凭证文件。
    """
    legacy = os.path.join(ROOT, ".pytest-cache")
    assert not os.path.exists(legacy), (
        "仓库里残留了 .pytest-cache/，请删掉")

    cache = os.path.join(ROOT, ".pytest_cache")
    if not os.path.isdir(cache):
        return
    for dirpath, dirs, files in os.walk(cache):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            assert "cookie" not in name.lower(), (
                "pytest 缓存目录里出现了凭证文件：%s"
                % os.path.join(dirpath, name))


def test_repo_has_no_config_or_cookie_leftovers():
    """仓库里不该残留配置目录 / Cookie 文件（凭证绝不入库）。"""
    for rel in ("cookies.txt", ".ncm-player", "device.json"):
        assert not os.path.exists(os.path.join(ROOT, rel)), (
            "仓库里残留了 %s，请删掉" % rel)


def test_config_dir_env_is_not_pointing_inside_the_repo():
    """测试运行时 ``NCM_CONFIG_DIR`` 不许指向仓库内部。"""
    value = os.environ.get("NCM_CONFIG_DIR")
    if not value:
        return          # 没设置就无所谓
    abs_root = os.path.realpath(ROOT)
    abs_value = os.path.realpath(value)
    assert not abs_value.startswith(abs_root + os.sep), (
        "NCM_CONFIG_DIR=%s 指向仓库内部" % value)


if __name__ == "__main__":       # pragma: no cover
    sys.exit(pytest.main([__file__, "-v"]))


# --------------------------------------------------------------------------
# P3-23：音源实现里的公有方法不许是死代码
# --------------------------------------------------------------------------

def _provider_interface_methods():
    """``providers/base.py`` 的 ``MusicProvider`` 声明了哪些公有方法。

    这些是**接口**：实现方必须提供，但「当前没人调用」不算死代码
    （接口是契约，不是实现细节）。
    """
    path = os.path.join(ROOT, "ncm_player", "providers", "base.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if (isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and not item.name.startswith("_")):
                    names.add(item.name)
    return names


def _provider_impl_methods():
    """音源实现文件（``providers/*.py``，不含 base.py）里定义的公有方法。"""
    pkg = os.path.join(ROOT, "ncm_player", "providers")
    out = []
    for name in sorted(os.listdir(pkg)):
        if not name.endswith(".py") or name in ("base.py", "__init__.py"):
            continue
        path = os.path.join(pkg, name)
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if (isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                            and not item.name.startswith("_")):
                        out.append((name, node.name, item.name, item.lineno))
    return out


def _name_reads():
    """全项目每个名字被「读取」了多少次（属性访问 / 名字引用 / import）。"""
    files = []
    for sub in ("ncm_player", "tests"):
        base = os.path.join(ROOT, sub)
        for dirpath, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in sorted(names):
                if name.endswith(".py"):
                    files.append(os.path.join(dirpath, name))
    reads = {}
    for path in files:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                reads[node.id] = reads.get(node.id, 0) + 1
            elif isinstance(node, ast.Attribute):
                reads[node.attr] = reads.get(node.attr, 0) + 1
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    key = alias.asname or alias.name
                    reads[key] = reads.get(key, 0) + 1
    return reads


def test_no_dead_public_method_in_the_provider_implementation():
    """音源实现里不许留「没人调用、又不在接口里」的公有方法。

    ``providers/netease.py::login_status()`` 就是这么来的：
    全项目没有调用者，``MusicProvider`` 接口里也没声明它 ——
    纯负担，而 CI 扫不到（死代码扫描只看模块级私有字典常量）。

    规则：

    * 在 ``providers/base.py`` 的接口里声明过的 → 是接口，不算死代码；
    * 其它公有方法 → 全项目至少要有**一处调用**（属性访问也算）。
    """
    interface = _provider_interface_methods()
    reads = _name_reads()
    offenders = []
    for fname, cls, meth, lineno in _provider_impl_methods():
        if meth in interface:
            continue
        if not reads.get(meth):
            offenders.append("%s:%d → %s.%s（无人调用）"
                            % (fname, lineno, cls, meth))
    assert not offenders, ("音源实现里有无人调用的公有方法：\n"
                            + "\n".join(offenders))


def test_the_login_status_method_is_gone():
    """``login_status()`` 已经删掉了（P3-23）。"""
    from ncm_player.providers.netease import NeteaseProvider

    assert not hasattr(NeteaseProvider, "login_status"), (
        "NeteaseProvider.login_status 是死代码，应当删除")


# --------------------------------------------------------------------------
# P3-31：``ncm_player/api.py`` 兼容垫片已删除
# --------------------------------------------------------------------------

def test_the_api_compat_shim_is_gone():
    """``ncm_player/api.py`` 兼容垫片不许重新长出来。

    它只剩 ``NcmApi = NeteaseProvider`` 一行，仓库里最后两处引用
    （``tools/add_test.py`` 与 ``tests/test_providers.py``）已改到
    ``providers.netease``，仓库所有者也确认过没有外部用户 —— 整文件删掉。
    """
    assert not os.path.exists(os.path.join(ROOT, "ncm_player", "api.py")), (
        "ncm_player/api.py 兼容垫片不该重新出现")


def test_no_code_imports_the_removed_shim():
    """仓库自己的代码里不许再 import 那个垫片（``tests/`` 除外）。

    ``tests/test_providers.py`` 里那一条是**故意**去 import 它、
    断言它已经不存在 —— 所以扫的时候跳过 ``tests/``。
    """
    needles = ("ncm_player.api", "from .api import", "from ..api import")
    skip = {".git", "__pycache__", "tests", ".pytest_cache", ".mypy_cache",
            ".ruff_cache", "build", "dist", ".build-venv", "ffbin"}
    offenders = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(base, name)
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            for needle in needles:
                if needle in src:
                    offenders.append("%s 含有 %r"
                                     % (os.path.relpath(path, ROOT), needle))
    assert not offenders, ("以下文件还在引用已删除的兼容垫片：\n"
                            + "\n".join(offenders))
