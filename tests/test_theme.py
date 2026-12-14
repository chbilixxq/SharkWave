#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主题系统的回归测试（``ncm_player/theme/``）。

主题系统是 v1.0.6 的一次重做：主题从「写死在代码里的 color / mono 两套」
变成「``ncm_player/theme/*.json`` 文件，目录是主题列表的**唯一来源**」。

这里钉住的是**容易被改坏的地方**：

1. **主题目录是唯一来源** —— 代码里不许再出现硬编码的主题表，
   也不许出现第二个「内置主题清单」；
2. **每个主题文件都必须合法** —— ``id`` 要等于文件名主干、必需角色要齐全；
3. **坏文件不许连累别人** —— 一个坏 JSON 只该被跳过，其余主题照常可用；
4. **用户选的主题坏了不许让程序起不来** —— 必须自动回退到单色主题；
5. **默认主题的观感不许变** —— ``color.json`` 的角色 → 槽位映射钉成金标准。
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path

import pytest

from ncm_player.theme import (
    DEFAULT_PALETTE,
    REQUIRED_ROLES,
    Color,
    Theme,
    ThemeSpec,
    fallback_spec,
    load_theme,
    load_theme_file,
    parse_color,
    scan_themes,
    theme_dir,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEME_DIR = os.path.join(ROOT, "ncm_player", "theme")

#: 内置主题的 id（目录里必须有这些文件）
EXPECTED_IDS = (
    "amethyst", "color", "ember", "foundry", "hearth",
    "marlin", "mono", "nebula", "slate", "solar", "sorbet",
)

#: ``color.json`` 的角色 → ANSI 槽位（金标准：默认主题的观感不许变）
COLOR_GOLDEN = {
    "text": 7, "heading": 13, "muted": 8, "faint": 8, "border": 6,
    "focus": 6, "accent": 14, "selection": 10, "success": 10,
    "error": 9, "warning": 11, "info": 14, "label": 5, "symbol": 6,
    "progress": 2, "value": 3,
    "directory": 4, "executable": 2, "diff_add": 2, "diff_del": 9,
    "copyright": 1,
}


def _make_app():
    """造一个最小可用的 Application（不联网）。"""
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


# --------------------------------------------------------------------------
# 1. 目录是主题列表的唯一来源
# --------------------------------------------------------------------------

def test_theme_dir_contains_all_builtin_json_files():
    """内置主题必须是**文件**，不是代码里的常量。"""
    files = sorted(os.path.basename(p) for p in os.listdir(THEME_DIR)
                   if p.endswith(".json"))
    assert files == sorted("%s.json" % name for name in EXPECTED_IDS)


def test_old_theme_module_is_gone():
    """旧的 ``ncm_player/theme.py`` 必须已经变成包。"""
    assert not os.path.exists(os.path.join(ROOT, "ncm_player", "theme.py"))
    assert os.path.isdir(THEME_DIR)


def test_no_hardcoded_theme_table_in_code():
    """代码里不许再出现「主题名 → 颜色表」的硬编码字典。

    以前 ``ncm_player/theme.py`` 里有 ``_CODES``（color / mono 两套映射）。
    现在主题只在 JSON 文件里 —— 扫描源码，发现「字典字面量的键里同时有
    ``color`` 和 ``mono``、值是 ANSI 转义序列」就判失败。
    """
    suspects = []
    for base, dirs, files in os.walk(os.path.join(ROOT, "ncm_player")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fname in files:
            if not fname.endswith(".py"):
                continue
            path = os.path.join(base, fname)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), filename=path)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Dict):
                    continue
                keys = []
                values = []
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and isinstance(key.value, str):
                        keys.append(key.value)
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        values.append(value.value)
                if not keys or not values:
                    continue
                if "color" in keys and "mono" in keys:
                    suspects.append("%s:%d" % (os.path.relpath(path, ROOT),
                                               node.lineno))
    assert not suspects, "代码里仍有硬编码主题表：%s" % ", ".join(suspects)


def test_theme_list_comes_only_from_the_directory(tmp_path, monkeypatch):
    """临时目录里放一个新主题 → 必须立刻出现在主题表里。

    这条是「目录是唯一来源」的正向断言：主题表不是任何写死的清单。
    """
    from ncm_player.theme import core

    extra = tmp_path / "zz-test-theme.json"
    extra.write_text(json.dumps({
        "id": "zz-test-theme",
        "name": "测试主题",
        "roles": dict.fromkeys(REQUIRED_ROLES, "none"),
    }), encoding="utf-8")
    monkeypatch.setattr(core, "theme_dir", lambda: tmp_path)

    themes, errors = scan_themes()
    assert errors == []
    assert "zz-test-theme" in themes


# --------------------------------------------------------------------------
# 2. 每个主题文件都必须合法
# --------------------------------------------------------------------------

def test_every_theme_file_parses():
    """目录里每个 JSON 都要能解析成一个合法主题。"""
    themes, errors = scan_themes()
    assert errors == []
    assert sorted(themes) == sorted(EXPECTED_IDS)


def test_theme_id_equals_filename_stem():
    """``id`` 必须等于文件名主干（``foo.json`` → ``foo``）。"""
    for name in os.listdir(THEME_DIR):
        if not name.endswith(".json"):
            continue
        path = os.path.join(THEME_DIR, name)
        spec = load_theme_file(Path(path))
        assert spec.id == name[:-5]


def test_every_theme_has_all_required_roles():
    """必需角色一个都不能少。"""
    themes, _ = scan_themes()
    for theme_id, spec in themes.items():
        for role in REQUIRED_ROLES:
            assert role in spec.roles, "%s 缺角色 %s" % (theme_id, role)


def test_color_theme_matches_golden_slots():
    """默认主题的观感不许变（角色 → 槽位金标准）。"""
    spec = load_theme_file(Path(os.path.join(THEME_DIR, "color.json")))
    actual = {role: color.slot for role, color in spec.roles.items()}
    assert actual == COLOR_GOLDEN


def test_theme_id_mismatch_is_rejected(tmp_path):
    """``id`` 与文件名对不上 → 判为坏文件。"""
    path = tmp_path / "mismatch.json"
    path.write_text(json.dumps({
        "id": "other", "name": "X",
        "roles": dict.fromkeys(REQUIRED_ROLES, "none"),
    }), encoding="utf-8")
    with pytest.raises(ValueError):
        load_theme_file(path)


def test_missing_required_role_is_rejected(tmp_path):
    """少一个必需角色 → 判为坏文件（宁可不加载，也不要半残的主题）。"""
    roles = dict.fromkeys(REQUIRED_ROLES, "none")
    roles.pop("error")
    path = tmp_path / "broken.json"
    path.write_text(json.dumps({"id": "broken", "name": "X", "roles": roles}),
                    encoding="utf-8")
    with pytest.raises(ValueError):
        load_theme_file(path)


# --------------------------------------------------------------------------
# 3. 坏文件不许连累别人
# --------------------------------------------------------------------------

def test_broken_theme_file_does_not_affect_the_others(tmp_path, monkeypatch):
    """一个坏 JSON 只该被跳过，其余主题照常可用。"""
    from ncm_player.theme import core

    good = {"id": "good", "name": "好主题",
            "roles": dict.fromkeys(REQUIRED_ROLES, "none")}
    (tmp_path / "good.json").write_text(json.dumps(good), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{ 这不是 JSON", encoding="utf-8")
    (tmp_path / "halfbad.json").write_text(json.dumps({"id": "halfbad"}),
                                           encoding="utf-8")
    monkeypatch.setattr(core, "theme_dir", lambda: tmp_path)

    themes, errors = scan_themes()
    assert "good" in themes
    assert "bad" not in themes and "halfbad" not in themes
    assert len(errors) == 2


# --------------------------------------------------------------------------
# 4. 渲染
# --------------------------------------------------------------------------

def test_truecolor_output():
    """真彩终端 → 24 位色序列。"""
    spec = ThemeSpec(id="t", name="t", roles=dict.fromkeys(
        REQUIRED_ROLES, Color(kind="rgb", rgb=(237, 230, 242))))
    theme = Theme(spec, truecolor=True)
    assert theme.paint("测试", "text") == "\x1b[38;2;237;230;242m测试\x1b[0m"


def test_ansi_slot_output():
    """``ansi:N`` → 16 色槽位序列（跟随终端自己的调色板）。"""
    spec = ThemeSpec(id="t", name="t", roles=dict.fromkeys(
        REQUIRED_ROLES, Color(kind="ansi", slot=7)))
    theme = Theme(spec, truecolor=True)
    assert theme.paint("测试", "text") == "\x1b[37m测试\x1b[0m"


def test_hex_falls_back_to_nearest_ansi_slot():
    """终端不支持真彩 → 降级到色距最近的 16 色槽位。"""
    spec = ThemeSpec(id="t", name="t", roles=dict.fromkeys(
        REQUIRED_ROLES, Color(kind="rgb", rgb=(255, 0, 0))))
    theme = Theme(spec, truecolor=False)
    assert theme.paint("红", "text") == "\x1b[31m红\x1b[0m"


def test_palette_is_used_for_the_fallback():
    """主题自带 ``palette`` 时，降级按它来。"""
    spec = ThemeSpec(
        id="t", name="t",
        roles=dict.fromkeys(REQUIRED_ROLES, Color(kind="rgb", rgb=(0, 0, 255))),
        palette={"blue": (0, 0, 255), "white": (255, 255, 255)})
    theme = Theme(spec, truecolor=False)
    assert theme.paint("蓝", "text") == "\x1b[34m蓝\x1b[0m"


def test_mono_theme_disables_colour():
    """单色主题 → 整个界面不着色。"""
    themes, _ = scan_themes()
    theme = Theme(themes["mono"])
    assert theme.enabled is False
    assert theme.paint("测试", "text") == "测试"


def test_fallback_spec_is_mono_and_safe():
    """代码里保留的基础单色主题 —— 最后一道保险。"""
    spec = fallback_spec()
    assert spec.mono is True
    theme = Theme(spec)
    assert theme.enabled is False
    assert theme.paint("测试", "text") == "测试"


def test_no_color_escape_for_none():
    """``none`` → 不着色。"""
    assert parse_color("none").is_none is True
    spec = ThemeSpec(id="t", name="t", roles=dict.fromkeys(
        REQUIRED_ROLES, Color()))
    theme = Theme(spec, truecolor=True)
    assert theme.paint("测试", "text") == "测试"


def test_reverse_attribute_is_supported():
    """P3-25 已修：``reverse``（SGR 7 反显）现在**支持**了。

    改前 ``Theme._ATTRS`` 里没有 ``reverse``，于是输入光标那一
    ``paint(at, "reverse")`` 返回的只是原字符 —— **光标根本看不见**。
    现在 ``_ATTRS`` 补了 ``"reverse": "7"``，反显真的生效。
    """
    spec = ThemeSpec(id="t", name="t",
                     roles=dict.fromkeys(REQUIRED_ROLES, Color()))
    theme = Theme(spec, truecolor=True)
    assert theme.paint("x", "reverse") == "\x1b[7mx\x1b[0m"


def test_the_reverse_attribute_code_is_sgr_7():
    """反显的 ANSI 属性码就是 SGR 7（前景 / 背景对调）。"""
    assert Theme._ATTRS["reverse"] == "7"


def test_default_palette_covers_all_16_slots():
    """内置降级调色板必须覆盖 16 个槽位。"""
    assert len(DEFAULT_PALETTE) == 16


# --------------------------------------------------------------------------
# 5. 装载与回退
# --------------------------------------------------------------------------

def test_load_theme_by_id():
    themes, _ = scan_themes()
    spec, reason = load_theme("amethyst")
    assert spec is not None and reason == ""
    assert spec.id == "amethyst"
    assert themes["amethyst"].id == spec.id


def test_load_missing_theme_reports_reason():
    """主题文件不存在 → 返回原因（由调用方决定回退）。"""
    spec, reason = load_theme("no-such-theme")
    assert spec is None
    assert reason


def test_load_theme_rejects_illegal_id():
    """主题名不合法（路径穿越等）→ 直接拒绝。"""
    spec, reason = load_theme("../../etc/passwd")
    assert spec is None
    assert reason


def test_config_with_broken_theme_falls_back_to_mono(monkeypatch):
    """用户选的主题坏了 → 程序照常启动，并回退到单色主题。"""
    from ncm_player import i18n

    i18n.set_language("zh_CN")
    app = _make_app()
    app.cfg.set("theme", "no-such-theme")
    app.cfg.save()

    app2 = _make_app()
    assert app2.theme.enabled is False        # 已回退到单色
    assert app2.theme_notice                 # 并且给了用户一句提示
    assert app2.theme.spec.id == "mono"


def test_theme_command_lists_and_switches():
    """``theme`` 命令：列出全部主题；``theme <名>`` 切换。"""
    from ncm_player import i18n

    i18n.set_language("zh_CN")
    app = _make_app()
    app.execute("theme")
    text = "\n".join(app.messages)
    for theme_id in EXPECTED_IDS:
        assert theme_id in text

    app.execute("theme mono")
    assert app.theme.enabled is False
    assert app.cfg.get("theme") == "mono"

    app.execute("theme amethyst")
    assert app.theme.theme_id == "amethyst"
    assert app.theme.enabled is True


def test_theme_command_rejects_unknown_name():
    """未知主题名 → 报错并列出可用主题，不改配置。"""
    from ncm_player import i18n

    i18n.set_language("zh_CN")
    app = _make_app()
    before = app.cfg.get("theme")
    app.execute("theme no-such-theme")
    assert app.cfg.get("theme") == before
    assert any("✗" in line for line in app.messages)


def test_light_theme_warns_user():
    """浅色主题 → 提示用户把终端背景调成浅色。"""
    from ncm_player import i18n

    i18n.set_language("zh_CN")
    app = _make_app()
    app.execute("theme sorbet")
    assert app.theme.spec.is_light is True
    assert any("浅色" in line for line in app.messages)


# --------------------------------------------------------------------------
# 6. 打包与自检（v1.0.6 Linux 构建崩溃的回归防护）
# --------------------------------------------------------------------------
#
# 2026-12：Linux 的 PyInstaller 构建冒烟测试挂了 ——
#   [ERROR] QR code generation and rendering：AttributeError: 'NoneType' object has no attribute 'group'
#
# 根因有两层：
#   1. **CI 的打包命令没带 ``--add-data``** —— 主题 JSON 没进产物，
#      运行时主题回退成单色（这件事本身是**静默**的）；
#   2. 单色主题下二维码渲染器先按「有颜色」画、再按「没颜色」把颜色剥掉，
#      而自检里那条 ``assert`` 恰好被 ``--optimize 2`` 删掉了，
#      于是错误以 ``AttributeError`` 的形式冒出来，而不是一句人话。
#
# 下面这几条把两层都钉住。

def test_enabled_is_consistent_before_and_after_spec_resolution(monkeypatch):
    """主题是单色时，``enabled`` 从头到尾都必须是 False。

    以前 ``Theme.enabled`` 读的是 ``self._spec``：主题还没解析时它是 ``None``，
    于是 ``enabled`` 返回 True；等别处访问过 ``spec`` 之后又变成 False ——
    同一个对象前后给两个答案。
    """
    from ncm_player.theme import core

    monkeypatch.setattr(core, "default_spec", lambda: core.fallback_spec())
    theme = Theme(enabled=True)
    assert theme.enabled is False
    assert theme.spec.mono is True
    assert theme.enabled is False
    assert theme.paint("测试", "text") == "测试"


def test_qr_terminal_lines_gives_up_on_mono_theme(monkeypatch):
    """单色主题下二维码渲染器必须**直接放弃**（返回 None），而不是画完再剥色。

    画完再剥色会留下「看起来像二维码、其实扫不出来」的东西。
    """
    from ncm_player.qrcode.render import qr_terminal_lines
    from ncm_player.theme import core

    monkeypatch.setattr(core, "default_spec", lambda: core.fallback_spec())

    class _App:
        output_width = 200
        output_height = 0
        theme = Theme(enabled=True)

    assert qr_terminal_lines("https://music.163.com/login?codekey=test-0000",
                             _App()) is None


def test_selftest_must_not_use_assert_statements():
    """自检里不许出现 ``assert`` 语句。

    打包用了 ``--optimize 2``，那会把所有 ``assert`` 整条删掉 ——
    自检会变成「什么都查不出来」，只剩异常才能暴露问题。
    所以自检里的判据必须走 ``_check()``（显式抛错，不受 ``-O`` 影响）。
    """
    path = os.path.join(ROOT, "ncm_player", "selftest.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    offenders = [node.lineno for node in ast.walk(tree)
                 if isinstance(node, ast.Assert)]
    assert not offenders, ("selftest.py 里还有 assert 语句（行 %s）；"
                           "打包用了 --optimize 2，会被整条删掉"
                           % ", ".join(str(n) for n in offenders))


def test_selftest_checks_the_theme_files_are_present():
    """自检里必须有一项在查「主题文件带没带进来」。"""
    from ncm_player.selftest import _self_theme_checks

    _self_theme_checks()          # 源码树里主题齐全 → 必须通过


def test_packaging_carries_the_theme_files():
    """打包命令必须把主题目录带进产物。

    ``tools/build_exe.py`` 与 ``.github/workflows/release.yml`` **两处**都有
    PyInstaller 命令，参数容易各写各的 —— 少一个 ``--add-data``，
    产物就会静默退化成单色模式。两处都要检查。
    """
    for rel in ("tools/build_exe.py", ".github/workflows/release.yml"):
        path = os.path.join(ROOT, rel)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        assert "--add-data" in text, "%s 没有 --add-data" % rel
        assert "ncm_player/theme" in text, "%s 没有带上主题目录" % rel


# --------------------------------------------------------------------------
# 7. 主题名与描述的多语言
# --------------------------------------------------------------------------
#
# 主题的 ``name`` / ``description`` 住在 **JSON 数据文件**里（不在源码里），
# 所以它们不进消息目录，而是各自带一张 ``{语言: 文本}`` 表。
# 界面语言变了，展示出来的文案也得跟着变。

def test_localized_text_follows_the_current_language():
    """``localized_text`` 按当前语言取值，并按既定顺序回落。"""
    from ncm_player import i18n

    table = {"zh_CN": "品红与宝蓝", "en": "Magenta and royal blue",
             "zh_TW": "品紅與寶藍"}
    i18n.set_language("zh_CN")
    assert i18n.localized_text(table) == "品红与宝蓝"
    i18n.set_language("en")
    assert i18n.localized_text(table) == "Magenta and royal blue"
    i18n.set_language("zh_TW")
    assert i18n.localized_text(table) == "品紅與寶藍"
    # 繁体香港与繁体中文共用一份目录
    i18n.set_language("zh_HK")
    assert i18n.localized_text(table) == "品紅與寶藍"


def test_localized_text_falls_back_when_language_is_missing():
    """当前语言没有 → 依次退到英语、简体中文、原文（与 ``t()`` 同一套顺序）。"""
    from ncm_player import i18n

    table = {"en": "Only English"}
    i18n.set_language("zh_CN")
    assert i18n.localized_text(table) == "Only English"
    # 繁体界面没有繁体文案、英语也没有 → 退到简体中文（源码语言）
    i18n.set_language("zh_TW")
    assert i18n.localized_text({"zh_CN": "只有简体"}) == "只有简体"
    # 表是空的 → 用调用方给的兜底
    assert i18n.localized_text({}, "兜底") == "兜底"


def test_every_builtin_theme_has_multilingual_description():
    """内置主题的描述必须给至少两种语言（不许只有一种）。"""
    themes, errors = scan_themes()
    assert errors == []
    for theme_id, spec in themes.items():
        assert spec.description_i18n, "%s 的描述没有多语言表" % theme_id
        assert "zh_CN" in spec.description_i18n, "%s 缺 zh_CN 描述" % theme_id
        assert len(spec.description_i18n) >= 2, \
            "%s 的描述只有一种语言" % theme_id


def test_theme_description_follows_the_interface_language():
    """界面语言变了，主题描述跟着变。"""
    from ncm_player import i18n

    themes, _ = scan_themes()
    spec = themes["amethyst"]
    i18n.set_language("zh_CN")
    assert spec.display_description() == "品红与宝蓝"
    i18n.set_language("en")
    assert spec.display_description() == "Magenta and royal blue"
    i18n.set_language("zh_TW")
    assert spec.display_description() == "品紅與寶藍"


def test_theme_label_uses_the_localized_description():
    """``theme`` 命令列出的那一行用当前语言的描述。"""
    from ncm_player import i18n

    themes, _ = scan_themes()
    spec = themes["amethyst"]
    i18n.set_language("en")
    label = spec.label()
    assert "Magenta and royal blue" in label
    assert "品红与宝蓝" not in label


def test_theme_name_can_be_multilingual():
    """``name`` 也支持多语言写法（``color`` / ``mono`` 两套中文名就是）。"""
    from ncm_player import i18n

    themes, _ = scan_themes()
    color = themes["color"]
    i18n.set_language("zh_CN")
    assert color.display_name() == "默认彩色"
    i18n.set_language("en")
    assert color.display_name() == "Default Color"
    i18n.set_language("zh_TW")
    assert color.display_name() == "預設彩色"


def test_plain_string_name_still_works(tmp_path):
    """``name`` / ``description`` 写成纯文本时照旧能用（向后兼容）。"""
    from ncm_player import i18n
    from ncm_player.theme import spec as spec_mod

    plain = spec_mod._parse_localized("纯文本")
    assert plain == ("纯文本", {})
    i18n.set_language("en")
    assert spec_mod._parse_localized({"en": "Plain"})[1] == {"en": "Plain"}


def test_theme_files_have_no_emoji():
    """主题文件里不许有 emoji —— 终端字体未必装得下。

    主题的展示名与描述都直接打在终端里，emoji 在缺字体的终端上会变成
    方块（豆腐），所以约定：**主题文件里一律不用 emoji**。
    """
    for name in os.listdir(THEME_DIR):
        if not name.endswith(".json"):
            continue
        path = os.path.join(THEME_DIR, name)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for field in ("name", "description"):
            value = data.get(field)
            texts = [value] if isinstance(value, str) else list(
                (value or {}).values())
            for text in texts:
                assert not _has_emoji(text), \
                    "%s 的 %s 里还有 emoji：%r" % (name, field, text)


def _has_emoji(text: str) -> bool:
    """文本里有没有 emoji（按 Unicode 区段粗判，够用即可）。"""
    for ch in text or "":
        code = ord(ch)
        if 0x1F000 <= code <= 0x1FAFF:      # 绝大多数 emoji 与符号
            return True
        if 0x2600 <= code <= 0x27BF:        # 杂项符号与 dingbat
            return True
        if code in (0x2B50, 0x2B55, 0xFE0F, 0x203C, 0x2049):
            return True
    return False
