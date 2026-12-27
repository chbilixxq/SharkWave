#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全屏视图的底部按键提示行：窄终端下不许把「怎么退出」切掉（P3-16）。

背景：

浏览视图与评论页的底部都有一行按键提示。以前它是一条**整串消息**
（``'  j/k/Up/Down 翻行 · PgUp/PgDn/空格 翻页 · g/G 首尾 · Ctrl-P/Ctrl-N 历史 · q 返回'``），
渲染时按显示宽度**从右边硬切** —— 而「q 返回」（怎么退出）恰好在**最右边**，
于是终端一窄，最先被切掉的就是它：用户看到的是

    `` j/k/Up/Down 翻行 · PgUp/PgDn/空格 翻页 · g/G 首尾 · Ctrl-P/C…``

完全不知道自己按什么能出去。

现在改成**分段折叠**：

* 提示拆成若干**整段**，每段带一个优先级；
* 优先级 ``0`` 的段（怎么退出）**永远保留**；
* 其余段按优先级从高到低**整段**塞入，塞不下就整段丢掉 —— **绝不切半句**；
* 浏览视图的提示**独占一行**（状态行挪到倒数第二行）。
"""
from __future__ import annotations

import pytest

from ncm_player import textwidth as tw
from ncm_player.ansi import ansi_width
from ncm_player.keys import KeyEvent
from ncm_player.theme import strip_ansi

#: 各种终端宽度（含很窄的极端情况）
WIDTHS = (40, 60, 80, 100, 120)

#: 浏览视图的整条提示（中文）—— 五段，一段都不能少
BROWSE_SEGMENTS = ("j/k/Up/Down 翻行", "PgUp/PgDn/空格 翻页", "g/G 首尾",
                   "Ctrl-P/Ctrl-N 历史", "q 返回")


@pytest.fixture(autouse=True)
def _fixed_ambiguous_width():
    """固定歧义宽度（盒绘 / ``·`` 这类字符的列宽），让断言可复现。

    CJK Windows 控制台里 ``·`` 占 2 列、其它平台占 1 列 ——
    宽度结论会随平台变，测试不能跟着平台漂。
    """
    tw.set_ambiguous_width(1)
    yield
    tw.set_ambiguous_width(None)


@pytest.fixture(autouse=True)
def _zh_cn_language():
    """把界面语言钉成简体中文。

    界面语言在**第一次调用** ``t()`` 时定型（模块级 ``t()`` 在导入期就跑掉了），
    跟着跑测试的机器的 locale 走 —— 断言不能依赖环境。
    """
    from ncm_player import i18n

    old = i18n.current_language()
    i18n.set_language("zh_CN")
    yield
    i18n.set_language(old)


def _make_app():
    from ncm_player.app import Application

    args = type("Args", (), {"backend": "sim", "mono": False,
                             "command": [], "plain": False})()
    return Application(args)


def _make_ui(rows: int = 24):
    from ncm_player.ui.terminal import TerminalUI

    app = _make_app()
    for i in range(200):
        app.messages.append("第 %d 行输出" % (i + 1))
    ui = TerminalUI(app)
    ui.cols, ui.rows = 80, rows
    app.browse_offset = 0
    return app, ui


# --------------------------------------------------------------------------
# 提示行本身
# --------------------------------------------------------------------------

def test_browse_hint_keeps_the_exit_key_at_every_width():
    """浏览视图：无论多窄，「q 返回」都必须看得见。"""
    _app, ui = _make_ui()
    for cols in WIDTHS:
        hint = strip_ansi(ui._build_browse_frame(cols, 24)[-1])
        assert "q 返回" in hint, (
            "%d 列下浏览页的提示行把「q 返回」弄丢了：%r" % (cols, hint)
        )


def test_comment_hint_keeps_the_exit_key_at_every_width():
    """评论页：同样，「q 返回」必须永远看得见。"""
    app, ui = _make_ui()
    app.cm_active = True
    for cols in WIDTHS:
        hint = strip_ansi(ui._build_cm_frame(cols, 24)[-1])
        assert "q 返回" in hint, (
            "%d 列下评论页的提示行把「q 返回」弄丢了：%r" % (cols, hint)
        )


def test_hints_never_exceed_the_terminal_width():
    """提示行不能超宽 —— 超了会把画面顶出终端。"""
    _app, ui = _make_ui()
    for cols in WIDTHS:
        assert ansi_width(ui._build_browse_frame(cols, 24)[-1]) <= cols
        assert ansi_width(ui._build_cm_frame(cols, 24)[-1]) <= cols


def test_hints_never_exceed_the_terminal_width_on_cjk_windows():
    """歧义宽度=2（CJK Windows 控制台）时同样不许超宽。"""
    tw.set_ambiguous_width(2)
    _app, ui = _make_ui()
    for cols in WIDTHS:
        assert ansi_width(ui._build_browse_frame(cols, 24)[-1]) <= cols
        assert ansi_width(ui._build_cm_frame(cols, 24)[-1]) <= cols


def test_hints_are_never_cut_in_the_middle_of_a_segment():
    """折叠是**整段丢弃**，不是从右边硬切。

    切到一半的提示（「Ctrl-P/C…」）既看不懂、又占着地方，比整段丢掉更糟。
    """
    _app, ui = _make_ui()
    for cols in WIDTHS:
        hint = strip_ansi(ui._build_browse_frame(cols, 24)[-1])
        assert "…" not in hint, "%d 列下提示行被切了半句：%r" % (cols, hint)
        # 要么整段出现，要么整段不出现 —— 不许出现半截
        for seg in BROWSE_SEGMENTS:
            assert not (seg[:5] in hint and seg not in hint), (
                "%d 列下出现了半截片段 %r：%r" % (cols, seg, hint)
            )


def test_the_exit_hint_survives_when_everything_else_is_dropped():
    """窄到只够放一段时，留下的必须是「q 返回」。"""
    _app, ui = _make_ui()
    hint = strip_ansi(ui._build_browse_frame(12, 24)[-1])
    assert "q 返回" in hint
    assert "翻行" not in hint, "12 列下不该还塞着翻行提示：%r" % hint


def test_the_exit_hint_degrades_to_the_key_name_on_a_tiny_screen():
    """窄到连「q 返回」都放不下时，退化成只剩键名 ``q`` —— 仍然看得见怎么退。"""
    _app, ui = _make_ui()
    frame = ui._build_browse_frame(3, 24)
    hint = strip_ansi(frame[-1])
    assert "q" in hint
    assert ansi_width(frame[-1]) <= 3


# --------------------------------------------------------------------------
# 浏览视图的布局：提示独占一行，状态行在倒数第二行
# --------------------------------------------------------------------------

def test_browse_status_row_sits_above_the_hint_row():
    """浏览视图底部两行：上状态（页码）、下按键提示。"""
    _app, ui = _make_ui()
    frame = ui._build_browse_frame(80, 24)
    assert "浏览" in strip_ansi(frame[-2]), "状态行应当落在倒数第二行"
    assert "q 返回" in strip_ansi(frame[-1])


def test_browse_frame_reserves_two_bottom_rows():
    """浏览视图的内容区要给底部两行让位。"""
    _app, ui = _make_ui()
    assert ui._page_rows() == 24 - 2


def test_browse_frame_has_exactly_the_requested_number_of_rows():
    _app, ui = _make_ui()
    assert len(ui._build_browse_frame(80, 24)) == 24


@pytest.mark.parametrize("cols", (100, 120))
def test_wide_browsers_keep_every_hint_segment(cols):
    """够宽时不该丢任何一段 —— 折叠只发生在真的放不下的时候。"""
    _app, ui = _make_ui()
    hint = strip_ansi(ui._build_browse_frame(cols, 24)[-1])
    for seg in BROWSE_SEGMENTS:
        assert seg in hint, "%d 列下不该丢掉 %r：%r" % (cols, seg, hint)


# --------------------------------------------------------------------------
# 英文界面
# --------------------------------------------------------------------------

def test_english_hints_keep_the_exit_key_at_every_width():
    """换英文界面，结论一样：「q back」必须永远看得见。"""
    from ncm_player import i18n

    old = i18n.current_language()
    try:
        i18n.set_language("en")
        _app, ui = _make_ui()
        for cols in WIDTHS:
            hint = strip_ansi(ui._build_browse_frame(cols, 24)[-1])
            assert "q back" in hint, (
                "%d 列下英文提示行把「q back」弄丢了：%r" % (cols, hint)
            )
            assert "…" not in hint
    finally:
        i18n.set_language(old)


def test_english_comment_hint_keeps_the_exit_key():
    from ncm_player import i18n

    old = i18n.current_language()
    try:
        i18n.set_language("en")
        app, ui = _make_ui()
        app.cm_active = True
        for cols in WIDTHS:
            hint = strip_ansi(ui._build_cm_frame(cols, 24)[-1])
            assert "q back" in hint, (
                "%d 列下英文评论页把「q back」弄丢了：%r" % (cols, hint)
            )
    finally:
        i18n.set_language(old)


# --------------------------------------------------------------------------
# 窄屏极简模式：进度条**后面不许再挂数字**（P3-17）
# --------------------------------------------------------------------------
#
# 极简模式那一行长这样：
#
#     00:00/00:00 [████░░░░░░░░░░░░░░░░░░] 80%
#                                 ^^^^^^^^^ 这里是**音量**
#
# 音量是播放期间**恒定不变**的常量，又紧跟在进度条后面，
# 看着就像「进度一直卡在 100%」—— 用户报的正是这条。


class _FakeEngine:
    """够用的假播放引擎（只给极简模式用）。"""

    def __init__(self, volume: int = 100):
        from ncm_player.models import Song

        self.current = Song(id=1, name="稻香", artists=["周杰伦"],
                            album="测试专辑", duration=200_000)
        self.state = "playing"
        self.volume = volume
        self.duration = 200.0
        self._pos = 60.0
        self.lyric = None

    def status_icon(self) -> str:
        return "▶"

    def position(self) -> float:
        return self._pos

    def progress(self) -> float:
        return self._pos / self.duration


def _mini_progress_line(cols: int, volume: int = 100) -> str:
    """极简模式的那一行（时间 + 进度条）。"""
    app, ui = _make_ui()
    app.engine = _FakeEngine(volume)
    return ui._mini_line(1, cols, 4)


def test_mini_progress_line_has_no_number_after_the_bar():
    """进度条后面不许再挂数字（P3-17）。"""
    line = strip_ansi(_mini_progress_line(60))
    assert "%" not in line, "进度条后面不该再有数字：%r" % line
    assert "]" in line, "进度条本身不能少：%r" % line


def test_mini_progress_line_still_shows_the_time_and_the_bar():
    line = strip_ansi(_mini_progress_line(60))
    assert line.strip().startswith("01:00/03:20"), "时间不能少：%r" % line
    assert "[" in line and "]" in line, "进度条不能少：%r" % line


@pytest.mark.parametrize("cols", (40, 60, 80, 100))
def test_mini_progress_line_never_exceeds_the_terminal_width(cols):
    line = _mini_progress_line(cols)
    assert ansi_width(line) <= cols, "%d 列下超宽了：%r" % (cols, line)


def test_mini_progress_bar_uses_the_space_freed_by_the_number():
    """去掉数字腾出来的列数还给进度条 —— 极简模式每一列都金贵。"""
    line = strip_ansi(_mini_progress_line(60))
    inner = line[line.index("[") + 1:line.index("]")]
    assert tw.disp_width(inner) > 60 - 20, (
        "进度条应该比原来（宽度 cols - 20）更宽：%r" % line
    )


def test_mini_progress_line_is_unaffected_by_the_volume():
    """音量改成多少都不该再冒到这一行上来。"""
    a = strip_ansi(_mini_progress_line(60, volume=0))
    b = strip_ansi(_mini_progress_line(60, volume=100))
    assert a == b, "音量不该再显示在极简模式的这一行上：%r / %r" % (a, b)




# --------------------------------------------------------------------------
# 主页面底部的快捷键栏（命令行**下面**那一行）
# --------------------------------------------------------------------------
#
# 主页面底部现在是两行：
#
#     > 稻香                                  ← 命令行（倒数第二行）
#      Ctrl-S 搜索 | Ctrl-Space 播放/暂停 | …  ← 快捷键栏（最后一行）
#
# 放不下时按**优先级整段折叠**（同 P3-16 的按键提示行）——
# 绝不从右边硬切，切出半截「Ctrl-Spa…」比整段不显示更糟。

#: 快捷键栏里的六个整段（简体中文）
SHORTCUTS = ("Ctrl-S 搜索", "Ctrl-Space 播放/暂停", "F3 上一首",
             "F4 下一首", "+ 音量+", "- 音量-")


def _main_frame(cols: int = 80, rows: int = 24):
    """主页面的一帧（不含全屏视图）。

    终端尺寸要**钉死**：``build_frame()`` 每帧都会去问一次真实终端尺寸，
    测试环境里没有 TTY，问到的是兜底值（80×24）—— 不钉死就测不出窄终端。
    """
    app, ui = _make_ui()
    ui.cols, ui.rows = cols, rows
    ui._terminal_size = lambda: (cols, rows)
    return app, ui, ui.build_frame()


def test_the_shortcut_bar_sits_below_the_input_line():
    """底部两行：上命令行（提示符 ``>``），下快捷键栏。"""
    _app, _ui, frame = _main_frame()
    assert "> " in strip_ansi(frame[-2]), "命令行应当落在倒数第二行"
    assert "Ctrl-S" in strip_ansi(frame[-1]), "快捷键栏应当落在最后一行"


def test_the_shortcut_bar_lists_every_shortcut():
    _app, _ui, frame = _main_frame()
    bar = strip_ansi(frame[-1])
    for seg in SHORTCUTS:
        assert seg in bar, "快捷键栏里少了 %r：%r" % (seg, bar)


def test_the_shortcut_bar_never_exceeds_the_terminal_width():
    for cols in WIDTHS:
        _app, _ui, frame = _main_frame(cols)
        assert ansi_width(frame[-1]) <= cols, "%d 列下超宽了" % cols


def test_the_shortcut_bar_never_exceeds_the_terminal_width_on_cjk_windows():
    tw.set_ambiguous_width(2)
    for cols in WIDTHS:
        _app, _ui, frame = _main_frame(cols)
        assert ansi_width(frame[-1]) <= cols, "%d 列下超宽了" % cols


def test_the_shortcut_bar_is_never_cut_in_the_middle():
    """快捷键栏要么**整栏都在**，要么**整栏不画** —— 绝不切半句。

    断言方式：整栏按 ``|`` 拆开，每一段都必须是**完整的**快捷键。
    （不能只查前缀 —— ``Ctrl-S 搜索`` 的前缀 ``Ctrl-`` 在
    ``Ctrl-Space 播放/暂停`` 里也有，会误报。）
    """
    for cols in WIDTHS:
        _app, ui, frame = _main_frame(cols)
        if not ui._shortcut_bar_fits(cols):
            continue                     # 放不下 → 整栏不画（最后一行是命令行）
        bar = strip_ansi(frame[-1]).strip()
        assert "…" not in bar, "%d 列下快捷键栏被切了半句：%r" % (cols, bar)
        for part in bar.split("|"):
            part = part.strip()
            assert part in SHORTCUTS, (
                "%d 列下出现了半截片段 %r：%r" % (cols, part, bar)
            )


def test_the_shortcut_bar_is_hidden_entirely_when_narrow():
    """窄终端下**整栏取消**（v1.0.9）：不留半截栏，也不留空行。"""
    _app, ui, frame = _main_frame(40)
    bar = strip_ansi(frame[-1])
    assert "Ctrl-Space 播放/暂停" not in bar, "40 列下不该再画快捷键栏：%r" % bar
    assert "> " in bar, "隐藏快捷键栏后，最后一行应当是命令行：%r" % bar
    assert ui._cursor_row == len(frame), "光标应当落在命令行（最后一行）"
    assert len(frame) == 24, "总行数不变"


def test_the_shortcut_bar_returns_as_soon_as_it_fits():
    """阈值按**当前语言的实际显示宽度**算，且每帧重算（终端随时会 resize）。"""
    _app, ui, frame = _main_frame(80)
    assert ui._shortcut_bar_fits(80) is True
    bar = strip_ansi(frame[-1])
    for seg in SHORTCUTS:
        assert seg in bar, "80 列下应当整栏显示：%r" % bar

    # 找到一个刚好放不下的宽度：整栏宽度 - 1
    full = " " + " | ".join(SHORTCUTS)
    from ncm_player.textwidth import disp_width

    tight = disp_width(full)
    assert ui._shortcut_bar_fits(tight) is True
    assert ui._shortcut_bar_fits(tight - 1) is False


def test_the_hidden_shortcut_bar_gives_its_row_back_to_the_content_area():
    """隐藏时 ``bottom_rows`` 从 2 变 1 —— 那一行回到输出 / 实况区。

    这里走**真实的 ``build_frame()``**（看 ``app.output_height``），
    而不是直接调 ``adaptive_layout()`` —— 后者只会证明数学对，
    证明不了界面真的把那一行还回去了。
    """
    app_wide, _ui_w, frame_w = _main_frame(80)
    app_narrow, _ui_n, frame_n = _main_frame(40)

    assert len(frame_w) == len(frame_n) == 24, "总行数不变"

    # 底部占用的行数：宽终端两行（命令行 + 快捷键栏），窄终端一行（只有命令行）
    assert "> " in strip_ansi(frame_w[-2]), "宽终端：命令行在倒数第二行"
    assert "Ctrl-S" in strip_ansi(frame_w[-1]), "宽终端：快捷键栏在最后一行"
    assert "> " in strip_ansi(frame_n[-1]), "窄终端：命令行就是最后一行"

    # 多出来的那一行回到了输出 / 实况区
    assert app_narrow.output_height == app_wide.output_height + 1, \
        "隐藏快捷键栏后，输出 / 实况区应当多出一行"


def test_the_cursor_sits_on_the_input_line_not_on_the_bar():
    """光标要落在命令行那一行（快捷键栏是最后一行）。"""
    _app, ui, frame = _main_frame()
    assert ui._cursor_row == len(frame) - 1, (
        "光标应当落在倒数第二行（命令行），实际是 %d" % ui._cursor_row
    )


def test_the_output_area_gives_one_row_to_the_shortcut_bar():
    """多出来的那一行是从内容区挤出来的（总行数不变）。"""
    from ncm_player.render import adaptive_layout

    layout = adaptive_layout(80, 24, bottom_rows=2)
    assert layout["prompt_rows"] == 2
    assert layout["out_h"] + layout["live_h"] == 24 - 2
    # 兼容旧调用：默认只留一行给命令行
    assert adaptive_layout(80, 24)["prompt_rows"] == 1


def test_the_main_frame_still_has_exactly_the_requested_number_of_rows():
    _app, _ui, frame = _main_frame(80, 24)
    assert len(frame) == 24


# --------------------------------------------------------------------------
# 快捷键本身
# --------------------------------------------------------------------------

def test_ctrl_s_prefills_the_search_command():
    """Ctrl-S：把 ``search `` 填进命令行，光标停在末尾。"""
    app, ui = _make_ui()
    ui.handle_events([KeyEvent("key", name="ctrl-s")])
    assert ui.input_text == "search "
    assert ui.cursor == len("search ")


def test_ctrl_s_replaces_the_text_typed_before():
    app, ui = _make_ui()
    ui.handle_events([KeyEvent("kind_char", char="a"),
                       KeyEvent("key", name="ctrl-s")])
    assert ui.input_text == "search "


def _record_commands(app):
    """把 app.execute 换成一个只记命令的假货，返回记录表。"""
    calls = []
    app.execute = lambda line: calls.append(line)
    return calls


def test_ctrl_space_toggles_playback():
    app, ui = _make_ui()
    calls = _record_commands(app)
    ui.handle_events([KeyEvent("key", name="ctrl-space")])
    assert calls == ["pause"]


def test_f3_and_f4_switch_tracks():
    app, ui = _make_ui()
    calls = _record_commands(app)
    ui.handle_events([KeyEvent("key", name="f3")])
    ui.handle_events([KeyEvent("key", name="f4")])
    assert calls == ["prev", "next"]


def test_plus_and_minus_adjust_the_volume_when_the_line_is_empty():
    """输入行为空时，``+`` / ``-`` 调音量。"""
    app, ui = _make_ui()
    before = app.engine.volume
    ui.handle_events([KeyEvent("kind_char", char="+")])
    assert app.engine.volume == min(100, before + 5)
    ui.handle_events([KeyEvent("kind_char", char="-")])
    assert app.engine.volume == max(0, before)


def test_equals_and_underscore_also_adjust_the_volume_when_the_line_is_empty():
    """没有小键盘的机器上，``+`` 要按 Shift+``=``、``-`` 要按 Shift+``_``。

    终端送过来的是 ``=`` / ``_`` —— 它们也得是音量快捷键，
    否则这类键盘根本按不到音量快捷键。
    """
    app, ui = _make_ui()
    before = app.engine.volume
    ui.handle_events([KeyEvent("kind_char", char="=")])
    assert app.engine.volume == min(100, before + 5)
    assert ui.input_text == "", "音量键不该被输进输入行"
    ui.handle_events([KeyEvent("kind_char", char="_")])
    assert app.engine.volume == max(0, before)
    assert ui.input_text == "", "音量键不该被输进输入行"


def test_equals_and_underscore_are_typed_when_the_line_is_not_empty():
    """输入行**有内容**时，``=`` / ``_`` 照常是字符。

    和 ``+`` / ``-`` 一样：只在输入行为空时才被当成音量快捷键，
    否则 ``vol =5`` / ``seek _30`` 这类命令就再也打不出来了。
    """
    app, ui = _make_ui()
    ui.handle_events([KeyEvent("kind_char", char="v"),
                       KeyEvent("kind_char", char="o"),
                       KeyEvent("kind_char", char="l"),
                       KeyEvent("kind_char", char=" "),
                       KeyEvent("kind_char", char="="),
                       KeyEvent("kind_char", char="5")])
    assert ui.input_text == "vol =5"
    assert app.engine.volume == 80, "不该动音量"


def test_the_four_volume_symbols_cannot_start_a_command():
    """``+ - = _`` 四个符号**都不能作为命令的开头**（一律被音量键吃掉）。

    代价是：想搜一个以这些符号开头的关键词做不到 ——
    这是从 ``+`` / ``-`` 时代就有的取舍，现在扩到 ``=`` / ``_``。
    """
    app, ui = _make_ui()
    for sym in ("+", "-", "=", "_"):
        ui.input_text = ""
        ui.handle_events([KeyEvent("kind_char", char=sym)])
        assert ui.input_text == "", "%r 不该被输进输入行" % sym


def test_plus_and_minus_are_typed_when_the_line_is_not_empty():
    """输入行**有内容**时，``+`` / ``-`` 照常是字符。

    否则 ``vol +5`` / ``seek -30`` 这类命令就再也打不出来了。
    """
    app, ui = _make_ui()
    ui.handle_events([KeyEvent("kind_char", char="v"),
                       KeyEvent("kind_char", char="o"),
                       KeyEvent("kind_char", char="l"),
                       KeyEvent("kind_char", char=" "),
                       KeyEvent("kind_char", char="+"),
                       KeyEvent("kind_char", char="5")])
    assert ui.input_text == "vol +5"
    assert app.engine.volume == 80, "不该动音量"


def test_the_number_keys_are_not_taken_over():
    """``-`` 之外的数字键当然还是数字。"""
    app, ui = _make_ui()
    ui.handle_events([KeyEvent("kind_char", char="1"),
                       KeyEvent("kind_char", char="2")])
    assert ui.input_text == "12"


# --------------------------------------------------------------------------
# 搜索结果：按 l 加载更多（more 命令已移除）
# --------------------------------------------------------------------------
#
# 以前「翻到下一页」是一条命令（more / nextpage）：用户得先记住命令名、
# 再去敲它。现在和评论页一样，搜索结果页直接按 l 就加载更多 ——
# 而且是**追加**（序号连续），不是把当前列表换成下一页。


def _fake_search(app, total=6, per_page=2):
    """给 app.api 装一个假的 search，返回调用记录表。

    每页 ``per_page`` 条，一共 ``total`` 条；第 N 页的条目 id 从
    ``N * per_page + 1`` 开始 —— 用来验证追加之后序号是连续的。
    """
    from ncm_player.models import ResultSet, Song

    calls = []

    def search(keyword, kind="song", limit=30, offset=0):
        calls.append((keyword, kind, limit, offset))
        items = [Song(id=offset + i + 1, name="歌曲%d" % (offset + i + 1),
                      artists=["歌手"], duration=1000)
                 for i in range(per_page)]
        return ResultSet(kind=kind, items=items, total=total, offset=offset,
                         page=offset // max(1, limit) + 1,
                         page_size=limit, query=keyword)

    app.api.search = search
    return calls


def _wait_jobs(app, timeout=5.0):
    """等后台任务队列跑空（加载更多是在后台线程里做的）。"""
    import time

    deadline = time.time() + timeout
    while app.has_pending_jobs() and time.time() < deadline:
        time.sleep(0.01)


def test_pressing_l_loads_more_search_results():
    """搜索结果还有下一页时，按 l 加载更多。"""
    app, ui = _make_ui()
    calls = _fake_search(app)
    app.results = app.api.search("海阔天空", "song", limit=2, offset=0)
    before = len(app.results.items)

    ui.handle_events([KeyEvent("kind_char", char="l")])
    _wait_jobs(app)

    assert len(app.results.items) == before + 2, "新的一页应当追加到当前列表"
    assert app.results.items[before].id == before + 1, "追加之后序号要连续"
    assert calls[-1][3] == before, "第二次请求的 offset 要接在已加载的条数之后"
    assert ui.input_text == "", "l 不该被输进输入行"


def test_loading_more_appends_instead_of_replacing():
    """加载更多是**追加**，不是把当前列表换成下一页。"""
    app, ui = _make_ui()
    _fake_search(app)
    app.results = app.api.search("海阔天空", "song", limit=2, offset=0)
    first_page = list(app.results.items)

    ui.handle_events([KeyEvent("kind_char", char="l")])
    _wait_jobs(app)

    assert app.results.items[:len(first_page)] == first_page, "原来那几条不能被换掉"
    assert app.results.page == 2, "页码要跟着往后走"


def test_l_is_a_plain_character_without_search_results():
    """没搜过的时候，l 就是个普通字符（还得能打出 login 这种命令）。"""
    app, ui = _make_ui()
    ui.handle_events([KeyEvent("kind_char", char="l")])
    assert ui.input_text == "l"


def test_l_is_a_plain_character_when_there_is_no_next_page():
    """已经到底了，l 也不能被吞掉。"""
    from ncm_player.models import ResultSet, Song

    app, ui = _make_ui()
    app.results = ResultSet(kind="song",
                             items=[Song(id=1, name="歌", artists=["人"], duration=1)],
                             total=1, offset=0, page=1, page_size=30,
                             query="海阔天空")
    ui.handle_events([KeyEvent("kind_char", char="l")])
    assert ui.input_text == "l"


def test_l_is_a_plain_character_when_the_line_is_not_empty():
    """输入行有内容时，l 照常是字符。"""
    app, ui = _make_ui()
    _fake_search(app)
    app.results = app.api.search("海阔天空", "song", limit=2, offset=0)

    ui.handle_events([KeyEvent("kind_char", char="s"),
                       KeyEvent("kind_char", char="e"),
                       KeyEvent("kind_char", char="l")])
    assert ui.input_text == "sel"


def test_the_swallowed_l_is_given_back_when_a_command_follows():
    """l 被「加载更多」吃掉后，紧接着的字符能拼出命令前缀就把 l 还回去。

    否则 list / login / logout / lyric 这些命令一个都输不出来
    （它们的首字母都是 l）。
    """
    app, ui = _make_ui()
    _fake_search(app)
    app.results = app.api.search("海阔天空", "song", limit=2, offset=0)

    for ch in "list":
        ui.handle_events([KeyEvent("kind_char", char=ch)])
    assert ui.input_text == "list"
    _wait_jobs(app)


def test_the_swallowed_l_is_not_given_back_for_an_ordinary_word():
    """l 被吃掉后，接下来的字符拼不成命令前缀 —— l 就不还了。

    这时用户是在输别的词（比如 search），把 l 塞回去反而碍事。
    """
    app, ui = _make_ui()
    _fake_search(app)
    app.results = app.api.search("海阔天空", "song", limit=2, offset=0)

    ui.handle_events([KeyEvent("kind_char", char="l")])
    ui.handle_events([KeyEvent("kind_char", char="x")])
    assert ui.input_text == "x"
    _wait_jobs(app)


# --------------------------------------------------------------------------
# 输入光标：反显（SGR 7）必须真的生效（P3-25）
# --------------------------------------------------------------------------

def test_the_input_cursor_is_visible():
    """输入行的光标要画得出来 —— 改前它「反显」但根本没反显。

    ``ui/terminal.py`` 用 ``theme.paint(at, "reverse")`` 画光标，
    而 ``Theme._ATTRS`` 里以前**没有** ``reverse`` 这一项，
    于是 ``paint`` 找不到样式就原样返回 —— 光标字符跟旁边的字长得一模一样，
    用户根本看不出光标在哪。
    """
    app, ui = _make_ui()
    ui.input_text = "abc"
    ui.cursor = 1

    line = ui._prompt_line(80)

    assert "\x1b[7m" in line, "输入行没有反显（SGR 7）—— 光标看不见"
    assert "b" in strip_ansi(line)


def test_the_input_cursor_is_reverse_painted_at_the_cursor_position():
    """反显要落在光标所在的那个字符上。"""
    app, ui = _make_ui()
    ui.input_text = "abc"
    ui.cursor = 2

    line = strip_ansi(ui._prompt_line(80))
    assert "abc" in line
    # 反显段落在原始串里，紧挨着光标字符
    raw = ui._prompt_line(80)
    idx = raw.index("\x1b[7m")
    assert raw[idx + 4] == "c"      # ESC[7m 是 4 个字符


def test_the_input_cursor_is_visible_on_an_empty_input_line():
    """命令行是空的（最常见的情况）时光标也得看得见。

    没有字符可反显时，光标会**整个消失** —— 所以行尾画一个反显的空格。
    """
    app, ui = _make_ui()
    ui.input_text = ""
    ui.cursor = 0

    line = ui._prompt_line(80)

    assert "\x1b[7m" in line, "空命令行上光标也要画出来"
