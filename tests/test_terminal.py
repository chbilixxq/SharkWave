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


