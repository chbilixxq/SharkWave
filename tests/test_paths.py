#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置目录 / 数据目录 / 下载目录测试（评审第 9、10 条）。

两条硬要求：

* **配置目录不能兜底到临时目录** —— 系统清理临时目录后，
  配置、Cookie、设备标识会全部消失，用户只看到「突然退出登录」；
* **下载目录不能落在程序目录** —— 程序目录可能是只读的，
  打包成单文件运行时还可能是解压出来的临时目录。
"""
from __future__ import annotations

import os

import pytest

from ncm_player import util
from ncm_player.audio import default_download_dir

# --------------------------------------------------------------------------
# 配置目录
# --------------------------------------------------------------------------

def test_config_dir_honours_env(monkeypatch, tmp_path):
    target = tmp_path / "my-config"
    monkeypatch.setenv("NCM_CONFIG_DIR", str(target))
    assert util.config_home() == str(target)
    assert target.is_dir()


def test_config_dir_uses_xdg(monkeypatch, tmp_path):
    """没有 NCM_CONFIG_DIR 时走 XDG_CONFIG_HOME。"""
    monkeypatch.delenv("NCM_CONFIG_DIR", raising=False)
    xdg = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    assert util.config_home() == os.path.join(str(xdg), "ncm-player")


def test_config_dir_never_falls_back_to_tmp():
    """候选链里不允许出现临时目录（只看代码，不看解释这件事的文档字符串）。"""
    import ast

    tree = ast.parse(open(util.__file__, encoding="utf-8").read())
    func = next(n for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name == "config_home")
    # 文档字符串本身要讲清楚「以前是 $TMPDIR」，所以只检查其余字符串常量
    doc_node = None
    if (func.body and isinstance(func.body[0], ast.Expr)
            and isinstance(func.body[0].value, ast.Constant)):
        doc_node = func.body[0].value
    for node in ast.walk(func):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and node is not doc_node):
            assert "tmp" not in node.value.lower(), node.value


def test_config_dir_never_returns_a_temp_path(no_writable_candidate):
    """行为层面的保证：解析结果永远不在系统临时目录下面。"""
    import tempfile

    tmp = os.path.realpath(tempfile.gettempdir())
    try:
        path = os.path.realpath(util.config_home())
    except util.ConfigDirError:
        return                       # 报错也算合格（绝不兜底到临时目录）
    assert not path.startswith(tmp + os.sep)


@pytest.fixture()
def no_writable_candidate(monkeypatch):
    """把所有候选目录都指向不可写的地方（含程序目录下的便携兜底）。"""
    blocked = "/proc/definitely-not-writable"
    monkeypatch.setenv("NCM_CONFIG_DIR", blocked + "/x")
    monkeypatch.setenv("XDG_CONFIG_HOME", blocked + "/y")
    # %APPDATA% 也是候选之一 —— 必须一起堵上，否则「全部候选都不可写」
    # 这条断言在 Windows 上（以及设了 APPDATA 的环境里）会走偏。
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setenv("HOME", blocked + "/z")
    monkeypatch.setattr(util, "APP_ROOT", blocked + "/app-root")
    return blocked


def test_config_dir_error_lists_candidates(no_writable_candidate):
    """全部候选都不可写时必须明确报错，而不是悄悄换个地方。"""
    with pytest.raises(util.ConfigDirError) as exc:
        util.config_home()
    message = str(exc.value)
    assert "NCM_CONFIG_DIR" in message


def test_config_home_notice_is_empty_for_normal_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("NCM_CONFIG_DIR", str(tmp_path / "c"))
    util.config_home()
    assert util.config_home_notice() == ""


def test_is_writable_dir(tmp_path):
    assert util.is_writable_dir(str(tmp_path / "sub")) is True
    assert util.is_writable_dir(str(tmp_path / "sub")).__class__ is bool


def test_is_writable_dir_rejects_unwritable(tmp_path):
    assert util.is_writable_dir("/proc/nope-nope") is False


def test_is_writable_dir_rejects_empty():
    assert util.is_writable_dir("") is False


# --------------------------------------------------------------------------
# 数据目录
# --------------------------------------------------------------------------

def test_data_home_uses_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    assert util.data_home("sharkwave") == os.path.join(str(tmp_path / "share"),
                                                       "sharkwave")


def test_data_home_falls_back_to_local_share(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert util.data_home("sharkwave") == os.path.join(
        str(tmp_path), ".local", "share", "sharkwave")


def test_data_home_honours_app_name(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert util.data_home("other") == os.path.join(str(tmp_path), "other")
    assert util.data_home("sharkwave") == os.path.join(str(tmp_path), "sharkwave")


# --------------------------------------------------------------------------
# Windows 惯例：%APPDATA% / %LOCALAPPDATA%
#
# 这两条候选**不做平台判定** —— 只看环境变量在不在。
# 于是 Linux / macOS 上它们几乎不存在，落点完全不变；
# Windows 上它们一定存在，落点就自然变成 Windows 惯例。
# --------------------------------------------------------------------------

def test_config_dir_uses_appdata(monkeypatch, tmp_path):
    """没有 NCM_CONFIG_DIR / XDG_CONFIG_HOME 时走 %APPDATA%。"""
    monkeypatch.delenv("NCM_CONFIG_DIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    appdata = tmp_path / "AppData" / "Roaming"
    monkeypatch.setenv("APPDATA", str(appdata))
    assert util.config_home() == os.path.join(str(appdata), "ncm-player")


def test_config_dir_prefers_xdg_over_appdata(monkeypatch, tmp_path):
    """显式设置的 XDG_CONFIG_HOME 优先于平台惯例。"""
    monkeypatch.delenv("NCM_CONFIG_DIR", raising=False)
    xdg = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert util.config_home() == os.path.join(str(xdg), "ncm-player")


def test_config_dir_prefers_ncm_config_dir_over_appdata(monkeypatch, tmp_path):
    """NCM_CONFIG_DIR 优先级最高，任何平台上都一样。"""
    target = tmp_path / "explicit"
    monkeypatch.setenv("NCM_CONFIG_DIR", str(target))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    assert util.config_home() == str(target)


def test_data_home_uses_localappdata(monkeypatch, tmp_path):
    """没有 XDG_DATA_HOME 时走 %LOCALAPPDATA%。"""
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    local = tmp_path / "AppData" / "Local"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    assert util.data_home("sharkwave") == os.path.join(str(local), "sharkwave")


def test_data_home_prefers_xdg_over_localappdata(monkeypatch, tmp_path):
    """显式设置的 XDG_DATA_HOME 优先于平台惯例。"""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert util.data_home("sharkwave") == os.path.join(str(tmp_path / "share"),
                                                       "sharkwave")


# --------------------------------------------------------------------------
# 下载目录
# --------------------------------------------------------------------------

def test_download_dir_is_not_program_dir(monkeypatch, tmp_path):
    """默认下载目录必须在用户数据目录下面，而不是程序目录。"""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    path = default_download_dir()
    assert path != os.path.join(util.APP_ROOT, "download")
    assert path.startswith(str(tmp_path / "share"))


def test_download_dir_creates_the_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    path = default_download_dir()
    assert os.path.isdir(path)


def test_download_dir_falls_back_when_data_unwritable(monkeypatch, tmp_path):
    """数据目录不可写时才退回程序目录（这是唯一允许的兜底）。"""
    monkeypatch.setenv("XDG_DATA_HOME", "/proc/nope-nope/share")
    monkeypatch.setenv("HOME", "/proc/nope-nope")
    path = default_download_dir()
    assert path == os.path.join(util.APP_ROOT, "download")


# --------------------------------------------------------------------------
# 杂项
# --------------------------------------------------------------------------

def test_safe_json():
    assert util.safe_json('{"a": 1}') == {"a": 1}
    assert util.safe_json("not json", default={}) == {}
    assert util.safe_json("", None) is None


def test_clamp():
    assert util.clamp(5, 0, 10) == 5
    assert util.clamp(-1, 0, 10) == 0
    assert util.clamp(99, 0, 10) == 10


def test_now_ms_is_int():
    assert isinstance(util.now_ms(), int)
