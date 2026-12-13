#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Callable, List, Tuple

from .ansi import _CSI_RE, ansi_cut, ansi_width
from .audio import sanitize_dirname, selftest_ncm
from .commands.account import parse_cookie_token
from .commands.download import DOWNLOAD_QUALITIES
from .commands.search import parse_search_args
from .cover import (
    COVER_EMBEDDABLE,
    _flac_read,
    _id3_read,
    _syncsafe,
    embed_cover,
    image_format_from_head,
    image_mime_from_head,
)
from .crypto import selftest_crypto
from .i18n import (
    CATALOG_MODULE,
    LANGUAGES,
    missing_keys,
    resolve_language,
    resolve_language_strict,
    t,
)
from .keys import parse_input
from .models import LyricSheet
from .qrcode.render import qr_matrix, qr_terminal_lines
from .render import adaptive_layout
from .textwidth import disp_width, fmt_time, pad_disp, slice_disp
from .theme import Theme

# --------------------------------------------------------------------------
# 自检与命令行入口
# --------------------------------------------------------------------------

def _check(cond: Any, message: str = "") -> None:
    """自检断言：不成立就抛 ``AssertionError``。

    **这里不能用 ``assert`` 语句** —— 打包时用了 ``--optimize 2``，
    那会把所有 ``assert`` 整条删掉，自检就变成「什么都查不出来」。
    所以自检里所有的判据都走这个函数（显式抛错，不受 ``-O`` 影响）。

    失败时的说明文字用**技术性英文**：这些消息只在自检失败时出现，
    不是界面文案，不进 i18n 目录（`assert_eq` 同理）。
    """
    if not cond:
        raise AssertionError(message or "check failed")


def _self_qr_checks() -> None:
    url = "https://music.163.com/login?codekey=test-0000"
    matrix = qr_matrix(url, "L")               # 与渲染器的优先级别保持一致（L 优先）
    size = len(matrix)
    _check(matrix and size == len(matrix[0]), t('QR 矩阵应为方阵'))
    _check(21 <= size <= 177, t('QR 尺寸异常：{size}', size=size))
    # 三个角的定位图案（7x7 + 分隔带），注意 quiet zone 会带来偏移
    finder = [
        "1111111", "1000001", "1011101", "1011101",
        "1011101", "1000001", "1111111",
    ]
    off = next(y for y in range(size) if any(matrix[y]))
    offx = next(x for x in range(size) if matrix[off][x])
    _check(offx == off == 2, t('quiet zone 应为 2，实际 {offx}/{off}', offx=offx, off=off))

    def check_at(ox: int, oy: int) -> None:
        for dy, row in enumerate(finder):
            for dx, ch in enumerate(row):
                got = matrix[oy + dy][ox + dx]
                _check(got == (ch == "1"), t('定位图案不符 ({_ox___dx},{_oy___dy})', _ox___dx=ox + dx, _oy___dy=oy + dy))

    check_at(offx, off)                                   # 左上
    check_at(size - offx - 7, off)                        # 右上
    check_at(offx, size - off - 7)                        # 左下
    _check(not matrix[off + 7][offx + 7], t('定位符分隔带应为浅色'))

    # 终端渲染还原检查：每个字符的上下半块必须与矩阵一致
    class _FakeApp:
        output_width = 200
        theme = Theme(enabled=True)
        output_height = 0
    lines = qr_terminal_lines(url, _FakeApp())   # type: ignore[arg-type]
    _check(lines, t('二维码渲染失败'))
    for li, line in enumerate(lines or []):
        visible = _CSI_RE.sub("", line)
        _check(len(visible) == size, t('渲染宽度不符：{_len_visible_} != {size}', _len_visible_=len(visible), size=size))
        y = li * 2
        for x, ch in enumerate(visible):
            _check(ch == "▀", t('应全部为半块字符'))
            top = matrix[y][x]
            bot = matrix[y + 1][x] if y + 1 < size else top
            m = re.match(r"\x1b\[(\d+);(\d+)m▀", line[x * 9:x * 9 + 9])
            _check(m, t('颜色序列缺失'))
            fg, bg = int(m.group(1)), int(m.group(2))   # type: ignore[union-attr]
            _check((fg == 30) == top, t('上半块颜色不符'))
            _check((bg == 40) == bot, t('下半块颜色不符'))


def _self_theme_checks() -> None:
    """离线验证主题文件确实带在程序里（打包漏带 ``--add-data`` 时会在这里露馅）。

    主题目录整个不见了的时候，程序会**回退到单色主题**照常启动 ——
    也就是说「主题文件没打包进去」在运行时是**静默**的，
    只有自检能把它抓出来。这也是 CI 冒烟测试必须真的检查它的原因。
    """
    spec = Theme(enabled=True).spec
    _check(not spec.mono, 'theme files are missing: the app would fall back to mono')
    _check(Theme(enabled=True).enabled, 'theme files are missing: theme looks like mono')


def _self_cover_checks() -> None:
    """离线验证封面内嵌：mp3 写 APIC、flac 写 PICTURE、其它格式旁挂。"""
    image = b"\xff\xd8\xff\xe0" + b"COVERIMG" * 64
    audio = bytes((i * 5) & 0xFF for i in range(4096))
    _check(image_mime_from_head(image[:16]) == "image/jpeg", 'JPEG header not detected')
    _check(image_mime_from_head(b"\x89PNG\r\n\x1a\n") == "image/png", 'PNG header not detected')
    _check(image_format_from_head(b"garbage") == "", 'garbage must not yield a format')

    with tempfile.TemporaryDirectory() as tmp:
        # 1) 无标签的 mp3：新建 ID3v2.3 并写入 APIC
        p = os.path.join(tmp, "plain.mp3")
        with open(p, "wb") as fh:
            fh.write(b"\xff\xfb\x90\x00" + audio)
        _check(embed_cover(p, "mp3", image) is True, 'mp3 cover embed failed')
        ver, _flags, frames, rest = _id3_read(p)
        _check(ver == 3, 'mp3 tag version != 3: %r' % (ver,))
        _check([f[0] for f in frames] == [b"APIC"], 'mp3 frames wrong: %r' % (frames,))
        _check(rest[:4] == b"\xff\xfb\x90\x00" and len(rest) == len(audio) + 4,
               'mp3 audio payload was modified')
        _check(image in frames[0][2], 'mp3 cover payload wrong')
        # 重复写入应替换旧 APIC，而不是叠加
        _check(embed_cover(p, "mp3", image) is True, 'mp3 re-embed failed')
        _v, _f, frames2, rest2 = _id3_read(p)
        _check([f[0] for f in frames2] == [b"APIC"], 'mp3 frames wrong after re-embed')
        _check(len(rest2) == len(rest), 'mp3 payload length changed after re-embed')

        # 2) 已有 ID3v2.4 标签的 mp3：保留原有帧
        p2 = os.path.join(tmp, "tagged.mp3")
        body = b"TSSE" + _syncsafe(5) + b"\x00\x00" + b"x" * 5
        with open(p2, "wb") as fh:
            fh.write(b"ID3\x04\x00\x00" + _syncsafe(len(body)) + body
                     + b"\xff\xfb\x90\x00" + audio)
        _check(embed_cover(p2, "mp3", image) is True, 'tagged mp3 embed failed')
        ver2, _f2, frames3, rest3 = _id3_read(p2)
        _check(ver2 == 4, 'tagged mp3 version was changed')
        _check([f[0] for f in frames3] == [b"TSSE", b"APIC"], 'tagged mp3 frames wrong: %r' % (frames,))
        _check(rest3[:4] == b"\xff\xfb\x90\x00", 'tagged mp3 audio header changed')

        # 3) 带 unsynchronisation 标志的标签：拒绝改写，交给调用方旁挂
        p3 = os.path.join(tmp, "unsync.mp3")
        with open(p3, "wb") as fh:
            fh.write(b"ID3\x04\x00\x80" + _syncsafe(len(body)) + body
                     + b"\xff\xfb\x90\x00" + audio)
        _check(embed_cover(p3, "mp3", image) is False, 'unsynchronised tag must not be rewritten')

        # 4) flac：写入 type=6 的 PICTURE 块，STREAMINFO 仍排第一
        p4 = os.path.join(tmp, "a.flac")
        streaminfo = b"\x00" * 34
        with open(p4, "wb") as fh:
            fh.write(b"fLaC" + bytes([0x80]) + len(streaminfo).to_bytes(3, "big")
                     + streaminfo + b"\xff\xf8" + audio)
        _check(embed_cover(p4, "flac", image) is True, 'flac cover embed failed')
        blocks, rest4 = _flac_read(p4)
        _check([b[0] for b in blocks] == [0, 6], 'flac block order wrong: %r' % (blocks,))
        _check(image in blocks[-1][1], 'flac cover payload wrong')
        _check(rest4[:2] == b"\xff\xf8" and len(rest4) == len(audio) + 2,
               'flac audio payload was modified')
        _check(embed_cover(p4, "flac", image) is True, 'flac re-embed failed')
        blocks2, _r = _flac_read(p4)
        _check([b[0] for b in blocks2] == [0, 6], t('重复写入不应叠加 PICTURE 块'))

        # 5) 不支持内嵌的格式返回 False
        p5 = os.path.join(tmp, "a.m4a")
        with open(p5, "wb") as fh:
            fh.write(b"\x00\x00\x00\x20ftypM4A " + audio)
        for fmt in ("m4a", "aac", "ogg", "wav"):
            _check(embed_cover(p5, fmt, image) is False, '%s must not be embedded' % (fmt,))
    _check(COVER_EMBEDDABLE == ("mp3", "flac"), 'COVER_EMBEDDABLE table wrong')


def _self_option_checks() -> None:
    """离线验证 search / download 的选项解析。"""
    # search：默认单曲；类型与页码必须显式指定；关键词不被吞
    assert_eq(parse_search_args(['周杰伦']), ('周杰伦', "song", 1))
    assert_eq(parse_search_args(['周杰伦', "-t", "artist"]), ('周杰伦', "artist", 1))
    assert_eq(parse_search_args(['周杰伦', "--type=album"]), ('周杰伦', "album", 1))
    assert_eq(parse_search_args(['周杰伦', "--playlist"]), ('周杰伦', "playlist", 1))
    assert_eq(parse_search_args(['周杰伦', "--lyric"]), ('周杰伦', "lyric", 1))
    assert_eq(parse_search_args(['周杰伦', "-p", "2"]), ('周杰伦', "song", 2))
    assert_eq(parse_search_args(['周杰伦', "-t", "artist", "-p", "3"]),
              ('周杰伦', "artist", 3))
    assert_eq(parse_search_args(['周杰伦', "--page=4"]), ('周杰伦', "song", 4))
    assert_eq(parse_search_args(['周杰伦', "-t", '歌手']), ('周杰伦', "artist", 1))
    # 关键词里的数字 / 类型词不再被误当成选项
    assert_eq(parse_search_args(["50"]), ("50", "song", 1))
    assert_eq(parse_search_args(["1989"]), ("1989", "song", 1))
    assert_eq(parse_search_args(['歌手']), ('歌手', "song", 1))
    assert_eq(parse_search_args(['周杰伦', "2"]), ('周杰伦 2', "song", 1))
    assert_eq(parse_search_args(['周杰伦', "artist"]), ('周杰伦 artist', "song", 1))
    # 非法取值
    assert_eq(parse_search_args(['周杰伦', "-t", "bogus"])[1], "")
    assert_eq(parse_search_args(['周杰伦', "-p", "x"])[2], 0)
    assert_eq(parse_search_args(["-t", "artist"])[0], "")

    # download：音质取值与 quality 命令保持一致
    assert_eq(tuple(DOWNLOAD_QUALITIES),
              ("lower", "standard", "higher", "exhigh", "hires", "lossless"))

    # 目录名清洗：NTFS 保留名 / 非法字符 / 长度
    assert_eq(sanitize_dirname("CON"), "_CON")
    assert_eq(sanitize_dirname("com1.mp3"), "_com1.mp3")
    assert_eq(sanitize_dirname("LPT9"), "_LPT9")
    assert_eq(sanitize_dirname('a/b:c*?"<>|'), "a_b_c_")
    assert_eq(sanitize_dirname("  "), t('未命名'))
    _check(len(sanitize_dirname('歌' * 400).encode("utf-8")) <= 200,
           'sanitised name is too long')


def _source_message_keys() -> set:
    """用 AST 扫描包内的 ``t('...')`` 调用，拿到全部消息键。

    （不要用正则：字符串里可能有转义、换行、引号。）
    """
    import ast

    pkg_dir = os.path.dirname(os.path.abspath(__file__))
    keys = set()
    for base, dirs, files in os.walk(pkg_dir):
        dirs[:] = [d for d in dirs if d not in {"__pycache__", "locale"}]
        for name in files:
            if not name.endswith(".py") or name == "_vendor.py":
                continue
            path = os.path.join(base, name)
            try:
                tree = ast.parse(open(path, encoding="utf-8").read())
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                func = node.func
                fname = getattr(func, "id", None) or getattr(func, "attr", None)
                if fname != "t":
                    continue
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    keys.add(first.value)
    return keys


def _self_i18n_checks() -> None:
    """离线验证 locale 解析、语言回退与消息目录一致性。"""
    # 常规解析：登记过的 locale -> 对应语言
    assert_eq(resolve_language("zh_CN.UTF-8"), "zh_CN")
    assert_eq(resolve_language("zh_CN"), "zh_CN")
    assert_eq(resolve_language("zh_TW"), "zh_TW")
    assert_eq(resolve_language("zh_HK"), "zh_HK")
    assert_eq(resolve_language("en_US.UTF-8"), "en")
    assert_eq(resolve_language("en"), "en")
    # 未登记的 locale 一律回退到默认语言（英语），而不是「非中文即英语」
    assert_eq(resolve_language("ja_JP"), "en")
    assert_eq(resolve_language("fr_FR"), "en")
    assert_eq(resolve_language("C"), "en")
    assert_eq(resolve_language(""), "en")
    # 严格解析：识别不了返回 None，用于 --lang 的显式校验
    assert_eq(resolve_language_strict("zh_CN"), "zh_CN")
    assert_eq(resolve_language_strict("zh_TW.UTF-8"), "zh_TW")
    assert_eq(resolve_language_strict("zh_HK"), "zh_HK")
    assert_eq(resolve_language_strict("en_GB"), "en")
    assert_eq(resolve_language_strict("ja_JP"), None)
    assert_eq(resolve_language_strict(""), None)
    assert_eq(resolve_language_strict("C"), None)
    # 语言登记表与消息目录必须一一对应
    assert_eq(set(LANGUAGES), set(CATALOG_MODULE))
    # 各语言目录都非空，且繁体的键必须都在英语目录里存在
    from .locale import en, zh_TW
    assert_eq(len(en.MESSAGES) > 0, True)
    assert_eq(len(zh_TW.MESSAGES) > 0, True)
    assert_eq(set(zh_TW.MESSAGES) - set(en.MESSAGES), set())
    # 源码里用到的每一个消息键，两个目录里都必须有 —— 否则会静默退回中文
    source_keys = _source_message_keys()
    assert_eq(sorted(source_keys - set(en.MESSAGES)), [])
    assert_eq(sorted(source_keys - set(zh_TW.MESSAGES)), [])
    # 语言显示名是动态送进 t() 的，同样不能缺译文
    for name in LANGUAGES.values():
        assert_eq(name in en.MESSAGES, True)
        assert_eq(name in zh_TW.MESSAGES, True)


def _self_backend_checks() -> None:
    """离线验证播放内核的回退路径、别名与显示名。"""
    from .backends import BACKEND_CLASSES, FALLBACK_PATH, backend_names
    from .backends.ffplay import FfplayBackend
    from .backends.mpg123 import Mpg123Backend
    from .backends.sim import SimBackend
    # 回退路径固定：mpv → ffmpeg → mpg123 → sim
    assert_eq(FALLBACK_PATH, ("mpv", "ffmpeg", "mpg123", "sim"))
    # 登记表顺序与回退路径一致（ffmpeg 那一档由 ffplay 家族承担）
    assert_eq([cls.name for cls in BACKEND_CLASSES],
              ["mpv", "ffplay", "mpg123", "sim"])
    assert_eq("ffmpeg" in FfplayBackend.aliases, True)
    # 命令行里能用的名字（含别名）不能重样
    names = backend_names()
    assert_eq(len(names) == len(set(names)), True)
    # 界面显示的必须是真正被调起来的那个可执行程序
    assert_eq(Mpg123Backend().tool_name, "mpg123")
    assert_eq(Mpg123Backend().display_name(), "mpg123")
    assert_eq(FfplayBackend().display_name() in ("ffplay", "ffmpeg"), True)
    assert_eq(SimBackend().display_name(), t('模拟播放'))


def run_selftest() -> int:
    """离线自检：不需要联网即可验证核心算法。"""
    # 断言项写成 (assert_eq(...), assert_eq(...), ...) 的元组，返回值类型用 Any
    checks: List[Tuple[str, Callable[[], Any]]] = [
        (t('AES / weapi 加密（NIST 向量）'), selftest_crypto),
        (t('NCM 解密 / 下载格式识别'), selftest_ncm),
        (t('封面内嵌（ID3 APIC / FLAC PICTURE）'), _self_cover_checks),
        (t('命令选项解析与目录名清洗'), _self_option_checks),
        (t('locale 解析与语言回退'), _self_i18n_checks),
        (t('播放内核回退路径与显示名'), _self_backend_checks),
        (t('全角宽度与排版'), lambda: (
            assert_eq(disp_width('海阔天空 Beyond'), 15),
            assert_eq(disp_width("abc"), 3),
            assert_eq(slice_disp('海阔天空', 7), '海阔天…'),
            assert_eq(slice_disp('海阔天空', 8), '海阔天空'),
            assert_eq(disp_width(slice_disp('海阔天空', 7)), 7),
            assert_eq(pad_disp('测试', 8, "center", "."), '..测试..'),
        )),
        (t('时间格式化'), lambda: (
            assert_eq(fmt_time(296), "04:56"),
            assert_eq(fmt_time(3725), "1:02:05"),
            assert_eq(fmt_time(-1), "--:--"),
        )),
        (t('LRC 歌词解析'), lambda: (
            assert_eq(len(LyricSheet.build("[00:01.00]a\n[00:02.50]b").lines), 2),
            assert_eq(LyricSheet.build("[00:01.00]a\n[00:02.50]b").index_at(2.0), 0),
            assert_eq(LyricSheet.build(
                "[00:01.00]a", '[00:01.00]甲').lines[0].trans, '甲'),
        )),
        (t('终端布局自适应'), lambda: (
            assert_eq(adaptive_layout(160, 40)["mode"], "wide"),
            assert_eq(adaptive_layout(80, 24)["mode"], "stack"),
            assert_eq(adaptive_layout(40, 10)["mode"], "mini"),
            assert_eq(adaptive_layout(80, 24)["out_h"] > 0, True),
        )),
        (t('ANSI 保留截断'), lambda: (
            assert_eq(ansi_cut("\x1b[31mabc\x1b[0m", 2), "\x1b[31ma…\x1b[0m"),
            assert_eq(ansi_width(ansi_cut("\x1b[31mabc\x1b[0m", 2)), 2),
            assert_eq(ansi_width("\x1b[31mabc\x1b[0m"), 3),
        )),
        (t('二维码生成与渲染'), _self_qr_checks),
        (t('主题文件可加载'), _self_theme_checks),
        (t('二维码尺寸（L 级，便于整屏显示）'), lambda: (
            assert_eq(len(qr_matrix(
                "https://music.163.com/login?codekey="
                "00000000-0000-0000-0000-000000000000", "L")[0]) <= 45, True),
        )),
        (t('Cookie 凭证解析'), lambda: (
            assert_eq(parse_cookie_token("MUSIC_U=abc%2B12; __csrf=tok1"),
                      ("abc%2B12", "tok1")),
            assert_eq(parse_cookie_token("  plainValue  "), ("plainValue", "")),
            assert_eq(parse_cookie_token('MUSIC_U="x%3D"; a=b'), ("x%3D", "")),
        )),
        (t('按键序列解析'), lambda: (
            assert_eq([e.name for e in parse_input(b"\x1b[A")[0]], ["up"]),
            assert_eq([e.char for e in parse_input('中a'.encode())[0]], ['中', "a"]),
            assert_eq(len(parse_input(b"\x1b[3~")[0]), 1),
            assert_eq([e.name for e in parse_input(b"\r\x7f")[0]],
                      ["enter", "backspace"]),
        )),
        # 放在最后：此时上面所有检查都已经调用过 t()，
        # 任何一条消息在目录里查不到都会在这里被抓住（不再静默退回中文）
        (t('消息目录无缺口（无静默回退）'), lambda: (
            assert_eq(sorted(missing_keys()), []),
        )),
    ]
    passed = failed = 0
    for name, fn in checks:
        try:
            fn()
            print(f"  [PASS] {name}")
            passed += 1
        except AssertionError as exc:
            print(f"  [FAIL] {name}：{exc}")
            failed += 1
        except Exception as exc:            # noqa: BLE001
            print(f"  [ERROR] {name}：{type(exc).__name__}: {exc}")
            failed += 1
    print(t('自检完成：{passed} 通过，{failed} 失败', passed=passed, failed=failed))
    return 0 if failed == 0 else 1


def assert_eq(actual: Any, expected: Any) -> bool:
    """断言相等；不等就抛 AssertionError。

    返回 True（而不是 None）是有意为之：断言项常被写成
    ``(assert_eq(...), assert_eq(...))`` 这样的元组，
    返回 None 会让类型检查器以为这些值参与了运算。
    """
    if actual != expected:
        raise AssertionError(f"{actual!r} != {expected!r}")
    return True
