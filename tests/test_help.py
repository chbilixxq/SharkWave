#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""裸 ``help`` 的命令一览：分组表不许和命令注册表漂移。

背景（见 CHANGELOG v1.0.5 一节）：

``commands/help.py`` 里的分组表是一份**手抄的**命令清单。抄着抄着就和
注册表 ``COMMANDS`` 对不上了：

* **漏**了 ``help`` / ``provider`` 两条已注册的命令
  —— 它们在命令一览里根本看不到；
* **多**了 ``"n"``（其实是 ``next`` 的别名，不是命令）和 ``"quit"``
  （压根没注册，退出词是 ``app.execute()`` 里另写的一份）。

以前渲染时那句 ``if not fn or name in seen: continue`` 会把多出来的条目
**悄悄吞掉**，所以从界面上看不出任何异常 —— 这正是它能一路活下来的原因。

现在分组表只负责「归组」和「顺序」，**内容以注册表为准**：
没注册的条目忽略，注册表里有而表里没写的命令自动落到末尾的「其它命令」组。
下面几条用例把这件事钉死。
"""
from __future__ import annotations

import re

import ncm_player.commands  # noqa: F401  触发命令注册
from ncm_player.commands import COMMANDS
from ncm_player.commands.help import _help_groups, cmd_help
from ncm_player.i18n import t
from ncm_player.theme import strip_ansi


def _listed_names():
    """分组表里列出的全部命令名（按展示顺序）。"""
    return [name for _title, names in _help_groups() for name in names]


def _curated_names():
    """**手工归过组**的命令名（不含末尾兜底的「其它命令」组）。"""
    return [name for title, names in _help_groups()
            if title != t('其它命令') for name in names]


def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


# --------------------------------------------------------------------------
# 分组表 ↔ 注册表
# --------------------------------------------------------------------------

def test_help_groups_cover_every_registered_command():
    """每条注册过的命令都必须出现在命令一览里。"""
    listed = _listed_names()
    missing = sorted(set(COMMANDS) - set(listed))
    assert not missing, "以下命令在命令一览里查不到：%s" % (missing,)
    assert len(listed) == len(set(listed)), "同一条命令不能出现在多个分组里"


def test_help_groups_contain_no_unregistered_command():
    """分组表里不能混进没注册的东西（别名、拼错的命令）。"""
    for title, names in _help_groups():
        for name in names:
            assert name in COMMANDS, (
                "分组 %r 里混进了没注册的命令 %r —— 渲染时会被悄悄吞掉"
                % (title, name)
            )


def test_previously_missing_commands_are_listed():
    """历史上漏掉的两条命令必须**回到分组表里**（而不是掉进兜底组）。"""
    curated = set(_curated_names())
    for name in ("help", "provider"):
        assert name in curated, "%s 没出现在分组表里" % name


def test_no_command_falls_into_the_other_group():
    """当前注册表里的每条命令都必须**手工归过组**。

    这是「分组表不许漂移」的核心断言：一旦有人新增了命令却忘了写进
    分组表，这条用例就会红。（兜底组的作用只是不让新命令**静默消失**，
    不代表可以长期不归组。）
    """
    rest = [name for title, names in _help_groups()
            if title == t('其它命令') for name in names]
    assert not rest, "这些命令没被归进任何分组：%s" % (rest,)


def test_previously_bogus_entries_are_gone():
    """历史上多出来的两个条目不能还在表里。

    ``n`` 是 ``next`` 的别名、``quit`` 压根不是注册的命令 ——
    两条以前都被 ``if not fn: continue`` 吞掉，等于分组表已经漂移了。
    """
    listed = set(_listed_names())
    assert "n" not in listed, "n 是 next 的别名，不是命令"
    assert "quit" not in listed, "quit 不是注册的命令（退出词另有出处）"


def test_new_command_falls_back_to_the_other_group(monkeypatch):
    """新增命令但忘了写进分组表时，它会落到「其它命令」组 —— 不会静默消失。"""
    from ncm_player.commands import help as help_mod

    fake = dict(COMMANDS)
    fake["brandnew"] = lambda app, args, raw: None
    monkeypatch.setattr(help_mod, "COMMANDS", fake)

    groups = help_mod._help_groups()
    assert groups[-1][0] == t('其它命令')
    assert "brandnew" in groups[-1][1]
    # 手工归过的分组不受影响
    assert "brandnew" not in [n for t_, names in groups[:-1] for n in names]


# --------------------------------------------------------------------------
# 真正渲染出来的输出
# --------------------------------------------------------------------------

def test_rendered_overview_mentions_every_registered_command():
    """跑一次真正的裸 help，每条命令都得在输出里占一行。"""
    app = _make_app()
    cmd_help(app, [], "")
    text = strip_ansi("\n".join(app.messages))

    missing = []
    for name in COMMANDS:
        # 命令行的行首是「两个空格 + 命令名（可能带 /别名）」
        if not re.search(r"^  %s(/|\s|$)" % re.escape(name), text, re.M):
            missing.append(name)
    assert not missing, "这些命令没出现在 help 输出里：%s" % (missing,)


# --------------------------------------------------------------------------
# about 页的版权行（v1.0.6 新增）
# --------------------------------------------------------------------------

def _run_about():
    """跑一次 about，返回 (app, 最后一行原文)。"""
    from ncm_player.commands.help import cmd_about
    from ncm_player.theme import Theme

    app = _make_app()
    # 强制开颜色：测试机上若设了 NO_COLOR / mono，标红就看不见了
    app.theme = Theme(enabled=True)
    cmd_about(app, [], "")
    assert app.messages, "about 页没有输出"
    return app, app.messages[-1]


def test_about_page_ends_with_the_copyright_line():
    """about 页的**输出末端**要有版权行。"""
    from ncm_player.constants import APP_NAME, COPYRIGHT_YEAR

    _app, last = _run_about()
    text = strip_ansi(last)
    expected = "%s Copyright (C) %s SharkWave contributors." % (APP_NAME,
                                                                COPYRIGHT_YEAR)
    assert text == expected, "about 页最后一行应当是版权行，实际是 %r" % (text,)


def test_about_copyright_line_is_painted_red():
    """版权行必须**标红**。"""
    _app, last = _run_about()
    assert last.startswith("\x1b[31m"), (
        "版权行应当用红色（ESC[31m）开头，实际是 %r" % (last,)
    )


def test_about_copyright_line_survives_in_every_language():
    """三种界面语言下，版权行都是同一句（法律声明不翻译）。"""
    from ncm_player import i18n
    from ncm_player.commands.help import cmd_about
    from ncm_player.constants import APP_NAME, COPYRIGHT_YEAR
    from ncm_player.theme import Theme

    expected = "%s Copyright (C) %s SharkWave contributors." % (APP_NAME,
                                                                COPYRIGHT_YEAR)
    old = i18n.current_language()
    try:
        for lang in ("zh_CN", "en", "zh_TW"):
            i18n.set_language(lang)
            app = _make_app()
            app.theme = Theme(enabled=True)
            cmd_about(app, [], "")
            assert strip_ansi(app.messages[-1]) == expected, (
                "%s 语言下的版权行不对：%r" % (lang, app.messages[-1])
            )
    finally:
        i18n.set_language(old)


# --------------------------------------------------------------------------
# about 页的新年祝福（v1.0.10 新增）
# --------------------------------------------------------------------------

def test_about_page_greets_happy_new_year():
    """about 页要有一句新年祝福。"""
    from ncm_player import i18n

    old = i18n.current_language()
    try:
        i18n.set_language("zh_CN")
        app, _last = _run_about()
        text = strip_ansi("\n".join(app.messages))
        assert "新年快乐" in text, "about 页应当有新年祝福，实际输出：%r" % (text,)
    finally:
        i18n.set_language(old)


def test_about_greeting_is_translated_in_every_language():
    """祝福语要跟着界面语言走（英文界面不能漏出中文）。"""
    from ncm_player import i18n
    from ncm_player.commands.help import cmd_about
    from ncm_player.theme import Theme

    expected = {
        "zh_CN": "新年快乐",
        "en": "Happy New Year!",
        "zh_TW": "新年快樂",
    }
    old = i18n.current_language()
    try:
        for lang, word in expected.items():
            i18n.set_language(lang)
            app = _make_app()
            app.theme = Theme(enabled=True)
            cmd_about(app, [], "")
            text = strip_ansi("\n".join(app.messages))
            assert word in text, "%s 语言下的祝福语不对：%r" % (lang, text)
    finally:
        i18n.set_language(old)


# --------------------------------------------------------------------------
# 非简体中文界面下，help 页面不展示中文别名（P3-18）
# --------------------------------------------------------------------------
#
# 别名是**固定字面量**（不过 ``t()`` —— 见 ``registry.py`` 的约定）：
# ``stop`` 的别名就是「停止」这三个简体字。
#
# 于是中文别名在**英文界面**里是外语，在**繁体界面**里字形也不对
# （「歌词」在繁体里该是「歌詞」）。两者都不该出现在界面上。
#
# 规则：**非简体中文界面只展示 ASCII（英文）别名** ——
# 英文界面里 ``stop/停止`` 变成 ``stop``；简体中文界面保持原样。
#
# 注意：这**只影响展示**。中文别名在**任何**界面语言下都照常可用
# （注册表里就是这么注册的，见 ``tests/test_aliases.py``）。


def _run_help(lang: str, args=None) -> str:
    """在指定界面语言下跑一次 help，返回输出纯文本。"""
    from ncm_player import i18n

    old = i18n.current_language()
    try:
        i18n.set_language(lang)
        app = _make_app()
        cmd_help(app, list(args or []), "")
        return strip_ansi("\n".join(app.messages))
    finally:
        i18n.set_language(old)


def _command_tokens(text: str):
    """命令一览里每一行开头的「命令名[/别名]」部分。"""
    tokens = []
    for line in text.splitlines():
        m = re.match(r"^  (\S+)", line)
        if not m:
            continue
        token = m.group(1)
        if token.startswith("─"):  # 分组标题
            continue
        tokens.append(token)
    return tokens


def test_english_overview_shows_no_chinese_alias():
    """英文界面下，命令一览里不该出现任何非 ASCII 的别名。"""
    text = _run_help("en")
    for token in _command_tokens(text):
        if "/" not in token:
            continue
        alias = token.split("/", 1)[1]
        assert alias.isascii(), (
            "英文界面下不该出现中文别名：%r" % (token,)
        )


def test_english_overview_drops_the_chinese_alias_of_stop():
    """用户报的那一条：``stop/停止`` → ``stop``。"""
    text = _run_help("en")
    assert "stop/停止" not in text
    assert re.search(r"^  stop\s", text, re.M), (
        "英文界面下 stop 这一行应当只剩命令名：%r" % (text,)
    )


def test_english_overview_keeps_the_ascii_aliases():
    """过滤的是**中文**别名，英文别名一个都不能少。"""
    text = _run_help("en")
    for token in ("pause/resume", "likes/love", "about/version", "help/h",
                  "vol/volume", "me/whoami"):
        assert token in text, "英文界面下 %r 不该被藏起来：%r" % (token, text)


def test_simplified_chinese_overview_keeps_the_chinese_aliases():
    """简体中文界面保持原样 —— 中文别名是给中文用户的。"""
    text = _run_help("zh_CN")
    for token in ("stop/停止", "daily/每日推荐", "login/登录",
                  "mode/播放模式", "artist/歌手"):
        assert token in text, "简体中文界面下 %r 不该被藏起来：%r" % (token, text)


def test_traditional_chinese_overview_hides_the_simplified_aliases():
    """繁体界面下中文别名是**简体原文**，字形不对，也不该展示。"""
    text = _run_help("zh_TW")
    assert "stop/停止" not in text
    for token in _command_tokens(text):
        if "/" not in token:
            continue
        alias = token.split("/", 1)[1]
        assert alias.isascii(), (
            "繁体界面下不该出现简体别名：%r" % (token,)
        )


def test_english_detail_page_hides_the_chinese_aliases():
    """详细帮助页的「别名」行遵守同一条规则。

    ``stop`` 只有中文别名 —— 英文界面下干脆**不显示这一行**，
    免得留一个空壳。
    """
    text = _run_help("en", ["stop"])
    assert "Aliases" not in text, (
        "stop 没有英文别名，英文界面下不该有别名行：%r" % (text,)
    )
    assert "停止" not in text


def test_english_detail_page_keeps_the_ascii_aliases():
    text = _run_help("en", ["pause"])
    assert "Aliases" in text, "pause 有英文别名，别名行不能少：%r" % (text,)
    for alias in ("resume", "toggle", "space"):
        assert alias in text, "英文别名 %r 不该被藏起来：%r" % (alias, text)
    assert "空格" not in text, "中文别名不该出现在英文界面：%r" % (text,)


def test_traditional_chinese_detail_page_hides_the_simplified_aliases():
    text = _run_help("zh_TW", ["pause"])
    assert "別名" in text, "繁体界面下别名行不能少：%r" % (text,)
    assert "空格" not in text, "简体别名不该出现在繁体界面：%r" % (text,)
    assert "resume" in text


def test_simplified_chinese_detail_page_keeps_the_chinese_aliases():
    text = _run_help("zh_CN", ["pause"])
    assert "别名" in text, "简体中文界面下别名行不能少：%r" % (text,)
    assert "空格" in text, "中文别名不该被藏起来：%r" % (text,)


def test_the_chinese_aliases_are_still_registered():
    """只是**不展示** —— 注册表里的中文别名一个都没删，照常能用。"""
    from ncm_player.commands import ALIASES

    assert ALIASES.get("停止") == "stop"
    assert ALIASES.get("空格") == "pause"
    assert ALIASES.get("歌词") == "lyric"


def test_the_more_command_is_removed():
    """``more`` / ``nextpage`` 不再是命令 —— 搜索结果页按 l 加载更多。

    「翻页」变成界面上的一个手势（和评论页的 l 一样），
    就不用再让用户记一条命令名了。
    """
    from ncm_player.commands import ALIASES

    assert "more" not in COMMANDS
    assert "nextpage" not in ALIASES


# --------------------------------------------------------------------------
# 命令一览按**显示列宽**对齐（P3-30）
#
# 改前那一行是 ``f"  {left:<14}{desc}"`` —— ``{left:<14}`` 按**字符个数**补齐，
# 而中文一个字占 **2 个显示列**。中文界面下别名是中文（「每日推荐」占 8 列），
# 于是说明文字被顶得参差不齐。
#
# 现在按 ``disp_width()``（显示列宽）算补齐，**同一分组内**每行的说明
# 都从同一列开始。
# --------------------------------------------------------------------------

def _overview_rows(text):
    """把命令一览解析成 ``[(分组标题, [(left, 描述起始列), ...]), ...]``。

    只认**真的命令行**（``left`` 的命令名部分必须在注册表里）——
    末尾那两行「细节 / 例」提示也会匹配上正则，但不是命令行。
    """
    from ncm_player.textwidth import disp_width

    groups = []
    title, rows = None, []
    for line in text.splitlines():
        if line.startswith("── "):
            if title is not None:
                groups.append((title, rows))
            title, rows = line[3:].strip(), []
            continue
        m = re.match(r"^  (\S+)( +)(\S.*)$", line)
        if not m or title is None:
            continue
        left, gap = m.group(1), m.group(2)
        if left.split("/", 1)[0] not in COMMANDS:
            continue
        rows.append((left, disp_width("  " + left) + disp_width(gap)))
    if title is not None:
        groups.append((title, rows))
    return groups


def test_overview_descriptions_align_within_each_group():
    """同一分组里，每一行的说明文字都从**同一列**开始。"""
    text = _run_help("zh_CN")
    groups = _overview_rows(text)
    assert groups, "没解析出任何命令行 —— 用例本身坏了"
    for title, rows in groups:
        if len(rows) < 2:
            continue
        cols = {col for _left, col in rows}
        assert len(cols) == 1, (
            "分组 %r 里的说明列没对齐：%s" % (title, sorted(cols))
        )


def test_overview_alignment_holds_with_chinese_aliases():
    """必须真的有一行带中文别名 —— 否则上面那条对齐用例是空跑的。"""
    text = _run_help("zh_CN")
    rows = [left for _title, rs in _overview_rows(text) for left, _col in rs]
    cjk = [left for left in rows
           if "/" in left and not left.isascii()]
    assert cjk, "简体中文界面下应当有带中文别名的命令行"
    # 中文别名与纯 ASCII 的命令行必须落在同一个分组里对齐
    for title, rs in _overview_rows(text):
        lefts = [left for left, _col in rs]
        if not any(not token.isascii() for token in lefts):
            continue
        cols = {col for _left, col in rs}
        assert len(cols) == 1, (
            "分组 %r 混着中文与 ASCII 别名，说明列却没对齐：%s"
            % (title, sorted(cols))
        )


def test_overview_alignment_is_not_char_count_padding():
    """反向钉一下：**不能**退回按字符个数补齐。

    按字符个数补齐时，中文别名那一行的说明起始列会比纯 ASCII 行**更靠左**
    （因为一个字算 1 而不是 2）。这里断言列宽是按显示宽度算的。
    """
    from ncm_player.textwidth import disp_width

    text = _run_help("zh_CN")
    for _title, rows in _overview_rows(text):
        for left, col in rows:
            if left.isascii():
                continue
            # 显示宽度 >= 字符个数：中文每字 2 列
            assert col >= len("  " + left), (
                "%r 的说明起始列 %d 小于字符数 %d —— 像是按字符个数补的"
                % (left, col, len("  " + left))
            )
            assert disp_width(left) >= len(left)


def test_overview_alignment_holds_in_every_language():
    """三种界面语言下都要对齐（英文 / 繁体界面没有中文别名，但规则一样）。"""
    for lang in ("zh_CN", "en", "zh_TW"):
        text = _run_help(lang)
        for title, rows in _overview_rows(text):
            if len(rows) < 2:
                continue
            cols = {col for _left, col in rows}
            assert len(cols) == 1, (
                "%s 界面下分组 %r 的说明列没对齐：%s" % (lang, title, sorted(cols))
            )
