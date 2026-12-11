#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""i18n 测试（评审第 4 条）。

关键断言：**源码里用到的每一个消息键，英文与繁中目录里都必须有**。
少一条，界面就会静默退回中文 —— 用户以为看的是英文，其实看到的是中文，
而且没有任何提示。
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys

import pytest

from ncm_player import i18n
from ncm_player.locale import en, zh_TW

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --------------------------------------------------------------------------
# locale 解析
# --------------------------------------------------------------------------

@pytest.mark.parametrize("locale,expected", [
    ("zh_CN", "zh_CN"),
    ("zh_CN.UTF-8", "zh_CN"),
    ("zh_TW", "zh_TW"),
    ("zh_TW.UTF-8", "zh_TW"),
    ("zh_HK", "zh_HK"),
    ("en", "en"),
    ("en_US", "en"),
    ("en_GB.UTF-8", "en"),
])
def test_resolve_language(locale, expected):
    assert i18n.resolve_language(locale) == expected


@pytest.mark.parametrize("locale", ["ja_JP", "fr_FR", "C", "POSIX", "", "xx_YY"])
def test_resolve_language_falls_back_to_default(locale):
    """未登记的 locale 一律回退到默认语言，不做「非中文即英语」的判断。"""
    assert i18n.resolve_language(locale) == i18n.DEFAULT_LANG


@pytest.mark.parametrize("locale,expected", [
    ("zh_CN", "zh_CN"),
    ("zh_TW.UTF-8", "zh_TW"),
    ("en_GB", "en"),
])
def test_resolve_language_strict(locale, expected):
    assert i18n.resolve_language_strict(locale) == expected


@pytest.mark.parametrize("locale", ["ja_JP", "C", "POSIX", ""])
def test_resolve_language_strict_returns_none(locale):
    """严格模式识别不了就返回 None（供 --lang 校验用）。"""
    assert i18n.resolve_language_strict(locale) is None


def test_normalize_locale():
    assert i18n.normalize_locale("zh_CN.UTF-8@euro") == "zh_cn"
    assert i18n.normalize_locale("zh-Hans-CN") == "zh_hans_cn"
    assert i18n.normalize_locale("") == ""


@pytest.mark.parametrize("locale,expected", [
    ("zh_SG", "zh_CN"),
    ("zh-Hans-CN", "zh_CN"),
    ("zh-Hans-SG", "zh_CN"),
    ("zh-Hant-TW", "zh_TW"),
    ("zh-Hant-HK", "zh_HK"),
    ("zh-MO", "zh_HK"),
])
def test_resolve_language_chinese_variants(locale, expected):
    """简体 / 繁体的其它写法（Windows 的 BCP-47 标签等）也要能识别。"""
    assert i18n.resolve_language(locale) == expected


# --------------------------------------------------------------------------
# Windows 语言探测
# --------------------------------------------------------------------------

@pytest.mark.parametrize("code_page,expected", [
    (936, "zh_CN"),        # 简体中文 GBK
    (54936, "zh_CN"),      # GB18030
    (950, "zh_TW"),        # 繁体中文 Big5
    (1252, ""),            # 西欧：没有对应目录，回退默认语言
    (0, ""),
])
def test_acp_locale_mapping(code_page, expected):
    assert i18n._acp_locale(code_page) == expected


def test_windows_locale_returns_empty_on_posix(monkeypatch):
    monkeypatch.setattr(i18n.sys, "platform", "linux")
    assert i18n._windows_locale() == ""


def test_detect_locale_uses_windows_probe(monkeypatch):
    """Windows 上没有 POSIX 环境变量时，走系统 API 探测。"""
    for name in i18n.LOCALE_ENV_VARS + (i18n.OVERRIDE_ENV,):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(i18n.sys, "platform", "win32")
    monkeypatch.setattr(i18n, "_windows_locale", lambda: "zh-Hant-TW")
    assert i18n.detect_locale() == "zh-Hant-TW"
    assert i18n.resolve_language(i18n.detect_locale()) == "zh_TW"


def test_detect_locale_env_beats_windows_probe(monkeypatch):
    monkeypatch.setenv("NCM_LANG", "en")
    monkeypatch.setattr(i18n.sys, "platform", "win32")
    monkeypatch.setattr(i18n, "_windows_locale", lambda: "zh-CN")
    assert i18n.detect_locale() == "en"


# --------------------------------------------------------------------------
# 语言登记表
# --------------------------------------------------------------------------

def test_languages_and_catalogs_agree():
    assert set(i18n.LANGUAGES) == set(i18n.CATALOG_MODULE)


def test_list_separator_exists_for_every_language():
    for lang in i18n.LANGUAGES:
        assert lang in i18n.LIST_SEP


# --------------------------------------------------------------------------
# 命令行里的 --lang
# --------------------------------------------------------------------------

@pytest.mark.parametrize("argv,expected", [
    (["--lang", "zh_CN"], "zh_CN"),
    (["--lang=zh_TW"], "zh_TW"),
    (["-c", "search a", "--lang", "en"], "en"),
    (["--lang"], None),                 # 缺值：交给 argparse 报错
    (["--lang", "--plain"], None),      # 下一个是选项：同样算缺值
    ([], None),
])
def test_extract_language_option(argv, expected):
    assert i18n.extract_language_option(argv) == expected


def test_apply_language_option_takes_effect(monkeypatch):
    """--lang 必须立刻换掉生效的语言，而不只是记进环境变量。"""
    monkeypatch.setenv("NCM_LANG", "en")
    try:
        assert i18n.apply_language_option(["--lang", "zh_CN"]) == "zh_CN"
        assert os.environ["NCM_LANG"] == "zh_CN"
        assert i18n.current_language() == "zh_CN"
        assert i18n.t("播放") == "播放"
    finally:
        i18n.set_language("zh_CN")


def test_apply_language_option_beats_environment(monkeypatch):
    """命令行比环境变量优先。"""
    monkeypatch.setenv("NCM_LANG", "zh_CN")
    try:
        i18n.apply_language_option(["--lang", "en"])
        assert i18n.current_language() == "en"
    finally:
        i18n.set_language("zh_CN")


def test_apply_language_option_ignores_absent_option(monkeypatch):
    """没有 --lang 时不动环境变量（locale 自动选择照旧）。"""
    monkeypatch.setenv("NCM_LANG", "zh_CN")
    assert i18n.apply_language_option(["--plain"]) is None
    assert os.environ["NCM_LANG"] == "zh_CN"


# --------------------------------------------------------------------------
# 消息目录
# --------------------------------------------------------------------------

def test_catalogs_are_not_empty():
    assert len(en.MESSAGES) > 0
    assert len(zh_TW.MESSAGES) > 0


def test_zh_tw_is_subset_of_en():
    assert set(zh_TW.MESSAGES) - set(en.MESSAGES) == set()


def _source_keys():
    """用 AST 扫出全项目的 t('...') 调用。"""
    keys = set()
    for base, dirs, files in os.walk(os.path.join(ROOT, "ncm_player")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(base, name)
            if "locale" in path or "_vendor" in name:
                continue
            tree = ast.parse(open(path, encoding="utf-8").read())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                func = node.func
                if getattr(func, "id", None) != "t" and \
                        getattr(func, "attr", None) != "t":
                    continue
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    keys.add(first.value)
    return keys


def test_no_missing_keys_in_english():
    missing = sorted(_source_keys() - set(en.MESSAGES))
    assert missing == [], "英文目录缺少这些消息键：%r" % (missing,)


def test_no_missing_keys_in_traditional_chinese():
    missing = sorted(_source_keys() - set(zh_TW.MESSAGES))
    assert missing == [], "繁中目录缺少这些消息键：%r" % (missing,)


def test_language_names_are_translated():
    """语言显示名本身也是消息键，英文界面下不能显示中文。"""
    for name in i18n.LANGUAGES.values():
        assert name in en.MESSAGES
        assert name in zh_TW.MESSAGES


def test_no_placeholder_translations_left():
    """占位译文必须清零（TODO 前缀）。"""
    for name, table in (("en", en.MESSAGES), ("zh_TW", zh_TW.MESSAGES)):
        left = [k for k, v in table.items() if v.startswith("TODO")]
        assert left == [], "%s 目录还有占位译文：%r" % (name, left)


# --------------------------------------------------------------------------
# 翻译入口
# --------------------------------------------------------------------------

def test_t_returns_source_text_for_chinese(monkeypatch):
    i18n.set_language("zh_CN")
    assert i18n.t("播放") == "播放"


def test_t_translates_for_english(monkeypatch):
    i18n.set_language("en")
    try:
        assert i18n.t("播放") != "播放"
    finally:
        i18n.set_language("zh_CN")


def test_t_falls_back_to_key_when_missing():
    i18n.set_language("en")
    try:
        assert i18n.t("绝对不存在的一条消息键") == "绝对不存在的一条消息键"
    finally:
        i18n.set_language("zh_CN")


def test_missing_keys_are_recorded():
    """查不到的键要被记下来，不能静默吞掉。"""
    i18n.clear_missing_keys()
    i18n.set_language("en")
    try:
        i18n.t("另外一条不存在的消息键")
        assert "另外一条不存在的消息键" in i18n.missing_keys()
    finally:
        i18n.clear_missing_keys()
        i18n.set_language("zh_CN")


def test_missing_keys_can_be_cleared():
    i18n.clear_missing_keys()
    i18n.set_language("en")
    try:
        i18n.t("第三条不存在的消息键")
        assert i18n.missing_keys()
        i18n.clear_missing_keys()
        assert i18n.missing_keys() == set()
    finally:
        i18n.clear_missing_keys()
        i18n.set_language("zh_CN")


def test_t_formats_placeholders():
    i18n.set_language("zh_CN")
    assert i18n.t("共 {count} 首", count=3) == "共 3 首"


def test_t_survives_broken_placeholder():
    """译文缺占位符时不能把界面搞崩。"""
    i18n.set_language("zh_CN")
    assert isinstance(i18n.t("共 {count} 首", wrong=1), str)


# --------------------------------------------------------------------------
# 工具脚本
# --------------------------------------------------------------------------

def test_i18n_check_tool_passes():
    """CI 里跑的目录一致性检查必须是通过的。"""
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "i18n_check.py")],
        capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "i18n 目录与源码一致" in proc.stdout
