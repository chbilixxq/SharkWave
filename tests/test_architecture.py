#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""架构约束的回归测试：依赖方向与「不许捅私有成员」。

两条都是**结构���**约束，靠人 review 守不住 —— 必须用测试钉死：

1. **P2-13 依赖方向单向**
   ``ui/``（以及 ``qrcode/``）**不许** import ``commands/``。
   以前有三处例外（终端层拿评论页逻辑与命令表、二维码拿 ``out_width``），
   现在全部消除：评论页逻辑下沉到 ``ui/comment.py``，``out_width`` 挪到
   ``textwidth.py``，命令表通过 ``Application`` 的方法拿。

2. **P2-11 命令层不许改引擎私有成员**
   ``commands/`` 以前直接把 ``engine._init_backend()`` /
   ``engine._url_cache`` / ``engine._op_lock`` / ``engine._file_fallback``
   当公共 API 用 —— 引擎一重构就断。现在这些都收成了公开方法。

另外顺带守住老规矩：**``commands/`` 不许在运行时 import ``app.py``**
（否则和 ``app → commands`` 形成环）。
"""
from __future__ import annotations

import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _py_files(rel_dir):
    base = os.path.join(ROOT, rel_dir)
    out = []
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in sorted(files):
            if name.endswith(".py"):
                out.append(os.path.join(dirpath, name))
    return out


def _parse(path):
    with open(path, encoding="utf-8") as fh:
        return ast.parse(fh.read(), filename=path)


def _runtime_imports(tree):
    """模块**运行时**真正会执行的 import（跳过 ``if TYPE_CHECKING:`` 块）。"""
    out = []
    for stmt in tree.body:
        if isinstance(stmt, ast.If):
            test = stmt.test
            is_type_checking = (
                isinstance(test, ast.Name) and test.id == "TYPE_CHECKING")
            if is_type_checking:
                continue
        if isinstance(stmt, ast.ImportFrom):
            out.append((stmt.module or "", stmt.level, stmt.lineno))
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                out.append((alias.name, 0, stmt.lineno))
    return out


# --------------------------------------------------------------------------
# P2-13 依赖方向
# --------------------------------------------------------------------------

def test_ui_and_qrcode_do_not_import_commands():
    """``ui/`` 与 ``qrcode/`` 不许 import ``commands/``。"""
    offenders = []
    for rel in ("ncm_player/ui", "ncm_player/qrcode"):
        for path in _py_files(rel):
            for module, _level, lineno in _runtime_imports(_parse(path)):
                parts = module.split(".")
                if "commands" in parts:
                    offenders.append("%s:%d → %s"
                                     % (os.path.relpath(path, ROOT), lineno, module))
    assert not offenders, "UI 层反向 import 了 commands/：\n" + "\n".join(offenders)


def test_commands_do_not_import_app_at_runtime():
    """``commands/`` 不许在运行时 import ``app.py``（否则成环）。"""
    offenders = []
    for path in _py_files("ncm_player/commands"):
        for module, level, lineno in _runtime_imports(_parse(path)):
            if level >= 2 and module.split(".")[-1] == "app":
                offenders.append("%s:%d → %s"
                                 % (os.path.relpath(path, ROOT), lineno, module))
    assert not offenders, "命令层运行时 import 了 app.py：\n" + "\n".join(offenders)


def test_comment_page_logic_lives_in_ui_layer():
    """评论页的业务逻辑现在都住在 ``ui/comment.py``，两边都能用。"""
    from ncm_player.ui import comment as ui_comment

    for name in ("comment_page_lines", "comment_view", "current_entry",
                 "entry_count", "select_entry", "load_comments",
                 "load_replies", "load_more", "load_more_comments",
                 "toggle_floor", "toggle_comment_like", "send_comment"):
        assert hasattr(ui_comment, name), name

    from ncm_player.commands import comment as cmd_comment

    assert cmd_comment.load_comments is ui_comment.load_comments


# --------------------------------------------------------------------------
# P2-11 命令层不许捅引擎私有成员
# --------------------------------------------------------------------------

def test_commands_do_not_touch_engine_private_members():
    """``commands/`` 里不许出现 ``engine._xxx`` 这种私有成员访问。"""
    offenders = []
    for path in _py_files("ncm_player/commands"):
        tree = _parse(path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            if not node.attr.startswith("_"):
                continue
            base = node.value
            if isinstance(base, ast.Name):
                owner = base.id
            elif isinstance(base, ast.Attribute):
                owner = base.attr
            else:
                continue
            if owner in ("engine", "eng"):
                offenders.append("%s:%d → %s.%s"
                                 % (os.path.relpath(path, ROOT), node.lineno,
                                    owner, node.attr))
    assert not offenders, ("命令层改引擎私有成员：\n" + "\n".join(offenders))


def test_engine_exposes_the_public_api_commands_need():
    """引擎把命令层要用的几件事收成了公开方法。"""
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    eng = Application(args).engine

    for name in ("reload_backend", "clear_url_cache", "cached_url",
                 "file_fallback", "clear_queue"):
        assert hasattr(eng, name), "引擎缺少公开接口 %s" % name


def test_clear_queue_reports_how_many_songs_were_removed():
    from ncm_player.app import Application
    from ncm_player.models import Song

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    eng = Application(args).engine

    assert eng.clear_queue() == 0, "空队列应当返回 0"
    eng.queue = [Song(id=1, name="甲", artists=["歌手"], album="专辑", duration=1000),
                 Song(id=2, name="乙", artists=["歌手"], album="专辑", duration=1000)]
    assert eng.clear_queue() == 2
    assert eng.queue == []


def test_url_cache_public_api():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    eng = Application(args).engine

    assert eng.cached_url(12345) is None
    eng.clear_url_cache()          # 空缓存清一次也不该炸
