#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多语言（i18n）支持。

语言来源
--------
Linux 上依次读取 ``LC_ALL`` → ``LC_MESSAGES`` → ``LANG`` → ``LANGUAGE``，
取第一个非空值作为 locale；另外可以用环境变量 ``NCM_LANG`` 强制指定
（``main.py --lang`` 就是通过它生效的）。

Windows 的 ``cmd.exe`` / PowerShell 默认不设置上述变量，因此会改走系统 API：
``GetUserDefaultLocaleName()`` → ``locale.getdefaultlocale()`` → ANSI 代码页
（``936`` / ``54936`` = 简体中文，``950`` = 繁体中文）。

语言映射
--------
======================  ==========
locale                  语言
======================  ==========
``zh_CN``               简体中文
``zh_TW`` / ``zh_HK``   繁体中文
``en`` / ``en_*``       英语
其它任何取值            回退到英语
======================  ==========

实现约定
--------
刻意**不做「非中文即英语」这类硬编码分支**：语言通过 :data:`LOCALE_TO_LANG`
显式登记，消息目录通过 :data:`CATALOG_MODULE` 显式挂载。将来新增语言时，
只要在这两张表里各加一条、并补一份 ``ncm_player/locale/<语言>.py`` 即可；
无法识别的 locale 一律回退到 :data:`DEFAULT_LANG`（英语）。

简体中文是源码语言：代码里的中文串本身就是消息键（key），
因此 ``zh_CN`` 不需要消息目录，:func:`t` 直接返回键本身。
"""
from __future__ import annotations

import importlib
import os
import sys
import threading
from typing import Any, Dict, List, Optional, Sequence

# --------------------------------------------------------------------------
# 语言登记表
# --------------------------------------------------------------------------

# 语言代码 -> 显示名
LANGUAGES: Dict[str, str] = {
    "en": "English",
    "zh_CN": "简体中文",
    "zh_TW": "繁體中文",
    "zh_HK": "繁體中文（香港）",
}

# 兜底语言：无法识别的 locale 一律回退到这里
DEFAULT_LANG = "en"

# 规范化后的 locale -> 语言代码（显式登记，未登记的一律回退 DEFAULT_LANG）
LOCALE_TO_LANG: Dict[str, str] = {
    "zh_cn": "zh_CN",
    "zh_tw": "zh_TW",
    "zh_hk": "zh_HK",
    # 简体 / 繁体的其它写法（Windows 的 BCP-47 标签、新加坡 / 澳门变体等）
    "zh_sg": "zh_CN",
    "zh_hans": "zh_CN",
    "zh_hans_cn": "zh_CN",
    "zh_hans_sg": "zh_CN",
    "zh_hant": "zh_TW",
    "zh_hant_tw": "zh_TW",
    "zh_hant_hk": "zh_HK",
    "zh_hant_mo": "zh_HK",
    "zh_mo": "zh_HK",
    "en": "en",
}

# 语言代码 -> 消息目录模块名（相对 ncm_player.locale）。
# None 表示「源码即该语言」，无需目录。
CATALOG_MODULE: Dict[str, Optional[str]] = {
    "en": "en",
    "zh_CN": None,
    "zh_TW": "zh_TW",
    "zh_HK": "zh_TW",
}

# 读取 locale 的环境变量，按优先级从高到低
LOCALE_ENV_VARS = ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")

# 强制指定语言的覆盖环境变量（优先级最高）
OVERRIDE_ENV = "NCM_LANG"

# 明确表示「不区分语言」的特殊 locale
_NEUTRAL_LOCALES = frozenset({"c", "posix"})

# 列表分隔符：语言代码 -> 分隔符（同样显式登记，缺失时回退 DEFAULT_LANG）
LIST_SEP: Dict[str, str] = {
    "en": ", ",
    "zh_CN": "、",
    "zh_TW": "、",
    "zh_HK": "、",
}


# --------------------------------------------------------------------------
# locale 解析
# --------------------------------------------------------------------------

def normalize_locale(raw: str) -> str:
    """把 locale 规范成 ``语言_地区`` 的小写形式。

    ``"zh_CN.UTF-8@euro"`` → ``"zh_cn"``；``"zh-Hans-CN"`` → ``"zh_hans_cn"``。
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    text = text.split("@", 1)[0]        # 去掉修饰符 @euro
    text = text.split(".", 1)[0]        # 去掉编码 .UTF-8
    return text.replace("-", "_").lower()


def resolve_language(locale: str) -> str:
    """把 locale 解析成 :data:`LANGUAGES` 里的语言代码。

    先按完整 locale 精确匹配，再按语言主项匹配；都匹配不到时回退到
    :data:`DEFAULT_LANG`。注意这里没有任何「不是中文就是英语」的判断，
    回退目标只由 :data:`DEFAULT_LANG` 决定。
    """
    norm = normalize_locale(locale)
    if not norm or norm in _NEUTRAL_LOCALES:
        return DEFAULT_LANG
    lang = LOCALE_TO_LANG.get(norm)
    if lang is not None:
        return lang
    base = norm.split("_", 1)[0]
    lang = LOCALE_TO_LANG.get(base)
    if lang is not None:
        return lang
    return DEFAULT_LANG


def resolve_language_strict(locale: str) -> Optional[str]:
    """严格解析 locale：识别不了就返回 ``None``，而不是回退到默认语言。

    与 :func:`resolve_language` 的区别在于「无法识别」时不会静默回退，
    供启动参数校验使用 —— 用户显式指定了语言时应当得到明确反馈。
    ``"C"`` / ``"POSIX"`` 视为「不指定语言」，同样返回 ``None``。
    """
    norm = normalize_locale(locale)
    if not norm or norm in _NEUTRAL_LOCALES:
        return None
    lang = LOCALE_TO_LANG.get(norm)
    if lang is not None:
        return lang
    base = norm.split("_", 1)[0]
    return LOCALE_TO_LANG.get(base)


#: Windows ANSI 代码页 -> locale（只登记有消息目录的语言）
_ACP_LOCALES: Dict[int, str] = {
    936: "zh_CN",        # 简体中文 GBK
    54936: "zh_CN",      # GB18030
    950: "zh_TW",        # 繁体中文 Big5
}


def _acp_locale(code_page: int) -> str:
    """ANSI 代码页 -> locale；没有对应语言的代码页返回空串。"""
    return _ACP_LOCALES.get(int(code_page or 0), "")


def _windows_locale() -> str:
    """Windows 上探测用户默认语言。

    ``cmd.exe`` / PowerShell 默认不设置 ``LC_ALL`` / ``LANG`` 这类 POSIX
    环境变量，只看环境变量的话 Windows 永远落到 ``DEFAULT_LANG``（英语）。
    这里依次尝试：

    1. ``kernel32.GetUserDefaultLocaleName()`` —— BCP-47 形式，如 ``"zh-CN"``；
    2. 标准库 ``locale.getdefaultlocale()``；
    3. ``kernel32.GetACP()`` 的 ANSI 代码页（``936`` = 简中、``950`` = 繁中）。

    返回值交给 :func:`normalize_locale` / :func:`resolve_language` 解析；
    全部失败时返回空串（由调用方回退默认语言）。
    """
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        windll = getattr(ctypes, "windll", None)
        if windll is not None:
            buf = ctypes.create_unicode_buffer(128)
            size = windll.kernel32.GetUserDefaultLocaleName(buf, len(buf))
            if size > 1 and buf.value:
                return buf.value
    except Exception:
        pass
    try:
        import locale as _locale
        getter = getattr(_locale, "getdefaultlocale", None)
        if getter is not None:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                value = getter()[0]
            if value:
                return value
    except Exception:
        pass
    try:
        import ctypes
        windll = getattr(ctypes, "windll", None)
        if windll is not None:
            return _acp_locale(int(windll.kernel32.GetACP()))
    except Exception:
        pass
    return ""


def detect_locale() -> str:
    """按优先级读取当前终端的 locale；都没有时返回空串。"""
    override = os.environ.get(OVERRIDE_ENV, "").strip()
    if override:
        return override
    for name in LOCALE_ENV_VARS:
        raw = os.environ.get(name, "").strip()
        if not raw:
            continue
        # LANGUAGE 是冒号分隔的优先级列表，取第一项
        return raw.split(":", 1)[0].strip() if name == "LANGUAGE" else raw
    # Windows 的 cmd / PowerShell 默认没有上面这些变量，改走系统 API
    if sys.platform == "win32":
        return _windows_locale()
    return ""


# --------------------------------------------------------------------------
# 命令行参数里的语言
# --------------------------------------------------------------------------

def extract_language_option(argv: Sequence[str]) -> Optional[str]:
    """从命令行参数里取出 ``--lang`` 的值。

    支持 ``--lang zh_CN`` 与 ``--lang=zh_CN`` 两种写法。下一个参数是选项
    （以 ``-`` 开头）或压根没有下一个参数时视为缺值，返回 ``None`` ——
    让 argparse 去报标准错误信息。
    """
    args = list(argv or [])
    for i, arg in enumerate(args):
        if arg == "--lang":
            if i + 1 >= len(args):
                return None
            value = args[i + 1]
            if value.startswith("-"):
                return None
            return value
        if arg.startswith("--lang="):
            return arg.split("=", 1)[1]
    return None


def apply_language_option(argv: Sequence[str]) -> Optional[str]:
    """把命令行里的 ``--lang`` 写进环境变量并立刻生效。

    必须在任何会调用 :func:`t` 的模块被导入**之前**调用：消息键在导入期
    就定型了（命令注册表的 ``@command`` 装饰器就是例子），语言晚一步就只会
    剩下「设了但没生效」的假象。

    命令行优先于环境变量 —— ``NCM_LANG=zh_CN ... --lang en`` 以 ``en`` 为准。
    """
    value = extract_language_option(argv)
    if not value:
        return None
    os.environ[OVERRIDE_ENV] = value
    set_language(value)
    return value


# --------------------------------------------------------------------------
# 消息目录
# --------------------------------------------------------------------------

_lock = threading.Lock()
_state: Dict[str, Any] = {
    "lang": None,                       # None = 尚未初始化
    "locale": "",
    "catalogs": {},                     # 模块名 -> dict
    "missing": set(),                   # 目录里查不到的消息键
}

#: 严格模式：查不到消息键时往标准错误打一条警告
STRICT_ENV = "NCM_I18N_STRICT"


def missing_keys() -> set:
    """到目前为止**在所有语言目录里都查不到**的消息键。

    消息键就是源码里的简体中文原文，所以源码改了一个字、目录没跟着改，
    英文 / 繁中就会静默退回中文。这里把这类失配记下来，
    ``tools/i18n_check.py`` 与 ``--selftest`` 都会检查它。
    """
    return set(_state["missing"])


def clear_missing_keys() -> None:
    """清空失配记录（测试用）。"""
    _state["missing"] = set()


def _load_catalog(module: str) -> Dict[str, str]:
    """载入并缓存 ``ncm_player.locale.<module>`` 里的 MESSAGES。"""
    cached = _state["catalogs"].get(module)
    if cached is not None:
        return cached
    try:
        mod = importlib.import_module(f"{__package__}.locale.{module}")
        table = dict(getattr(mod, "MESSAGES", {}) or {})
    except ImportError:
        table = {}
    _state["catalogs"][module] = table
    return table


def _ensure_language() -> str:
    lang = _state["lang"]
    if lang is None:
        set_language_from_env()
        lang = _state["lang"]
    return lang


def set_language(lang: str) -> str:
    """显式切换语言；传入未登记的语言代码时回退到 :data:`DEFAULT_LANG`。"""
    code = str(lang or "").strip()
    if code not in LANGUAGES:
        # 也允许传 locale 形式（zh_CN.UTF-8 等）
        code = resolve_language(code)
    if code not in LANGUAGES:
        code = DEFAULT_LANG
    _state["lang"] = code
    _state["locale"] = code
    return code


def set_language_from_env() -> str:
    """按环境变量（locale 或 ``NCM_LANG``）确定语言。"""
    locale = detect_locale()
    lang = resolve_language(locale)
    _state["lang"] = lang
    _state["locale"] = locale
    return lang


def current_language() -> str:
    """当前生效的语言代码。"""
    return _ensure_language()


def current_locale() -> str:
    """探测到的原始 locale 字符串（可能为空）。"""
    _ensure_language()
    return _state["locale"]


def available_languages() -> Dict[str, str]:
    """已实现的语言：代码 -> 显示名（显示名本身即翻译键）。"""
    return dict(LANGUAGES)


def translated_languages() -> Dict[str, str]:
    """已实现的语言：代码 -> 按当前语言翻译后的显示名。"""
    return {code: t(name) for code, name in LANGUAGES.items()}


def language_locale_examples() -> Dict[str, str]:
    """每个语言代码可接受的 locale 写法示例，供 ``--help`` 与报错提示使用。"""
    return {
        "en": "en / en_US / en_GB",
        "zh_CN": "zh_CN / zh_CN.UTF-8",
        "zh_TW": "zh_TW / zh_TW.UTF-8",
        "zh_HK": "zh_HK / zh_HK.UTF-8",
    }


def list_sep() -> str:
    """列表项之间的分隔符（中文用顿号，英语用逗号）。"""
    return LIST_SEP.get(current_language(), LIST_SEP[DEFAULT_LANG])


def language_aliases(lang: str) -> List[str]:
    """某个语言可用的等价语言（按优先级）。

    ``zh_HK`` 的消息目录与 ``zh_TW`` 共用，因此它俩互为等价。
    """
    module = CATALOG_MODULE.get(lang)
    if module and module != lang:
        return [lang, module]
    return [lang]


def localized_text(mapping: Dict[str, str], fallback: str = "") -> str:
    """从 ``{语言: 文本}`` 里按当前语言取一条文本。

    查找顺序：当前语言 → 它的等价语言 → 默认语言（英语）→ 简体中文（源码语言）
    → ``fallback``。取不到就返回 ``fallback``（调用方给的原文）。

    这是**给数据文件用的**多语言入口 —— 主题文件里的 ``name`` / ``description``
    就是一个 ``{语言: 文本}`` 字典；它们的文案不在源码里，
    因此不进消息目录（:func:`t` 只服务源码里的文案）。
    """
    chain: List[str] = []
    for code in language_aliases(current_language()):
        if code not in chain:
            chain.append(code)
    for code in (DEFAULT_LANG, "zh_CN"):
        if code not in chain:
            chain.append(code)
    for code in chain:
        text = mapping.get(code)
        if text:
            return text
    return fallback


# --------------------------------------------------------------------------
# 翻译入口
# --------------------------------------------------------------------------

def t(key: str, *args: Any, **kwargs: Any) -> str:
    """翻译一条消息。

    查找顺序：当前语言目录 → 默认语言（英语）目录 → 消息键本身。
    消息键里可以带 ``{name}`` / ``{name:格式}`` / ``{name!r}`` 占位符，
    参数原样交给 :meth:`str.format`。

    两个目录里都查不到时（说明源码改了文案、目录没跟上），
    会把这条键记进 :func:`missing_keys`；设置 ``NCM_I18N_STRICT=1``
    还会往标准错误打一条警告 —— **不再静默退回中文**。
    """
    lang = _ensure_language()
    module = CATALOG_MODULE.get(lang)
    if module is None:
        # 源码即该语言（简体中文）：键本身就是译文
        text = key
    else:
        found: Optional[str] = _load_catalog(module).get(key)
        if found is None:
            fallback = CATALOG_MODULE.get(DEFAULT_LANG)
            found = (_load_catalog(fallback).get(key, key)
                    if fallback else key)
            if found is key:
                _note_missing(key)
        text = found
    if args or kwargs:
        try:
            text = text.format(*args, **kwargs)
        except (IndexError, KeyError, ValueError):
            # 译文缺占位符时不要让界面崩掉，退回未格式化的文本
            pass
    return text


def _note_missing(key: str) -> None:
    """记录一条「目录里查不到」的消息键，并在严格模式下告警。"""
    missing = _state["missing"]
    if key in missing:
        return
    missing.add(key)
    if os.environ.get(STRICT_ENV, "").strip() not in ("", "0", "false"):
        try:
            import sys
            print("[i18n] 消息键不在任何语言目录中：%r" % (key,), file=sys.stderr)
        except Exception:
            pass


# 常用别名
_ = t
