#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List

from ..client import ApiError
from ..constants import PLAY_MODE_NAMES
from ..i18n import list_sep, t
from ..models import Song, SongMeta
from ..textwidth import fmt_time
from .helpers import reject_unknown_value
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

#: 接口没给这个字段时显示的占位符
_MISSING = "--"

def _require_login(app: Application) -> int:
    if not app.api.logged_in:
        raise ApiError(t('该功能需要登录：输入 login qr 扫码登录'))
    if app.user.get("userId"):
        return int(app.user["userId"])
    data = app.api.account()
    profile = data.get("profile") or {}
    app.user = profile
    uid = profile.get("userId")
    if not uid:
        raise ApiError(t('登录状态异常，请 logout 后重新登录'))
    return int(uid)


# -- 歌词 / 信息 / 评论 ---------------------------------------------------

def _fetch_song_meta(app: Application, song: Song) -> SongMeta:
    """取当前歌曲的附加信息；取不到就返回空信息（界面显示 ``--``）。

    走 :class:`~ncm_player.metacache.MetaPrefetcher`（P3-27）：
    播放时已经在后台预取过，**命中缓存时一个网络请求都不发**；
    没命中也**最多等 5 秒**，等不到就显示 ``--`` ——
    而后台那次请求继续跑完并入缓存，下一次 ``info`` 立刻就有。

    期间挂上「正在…」提示；任何异常都在这里吞掉 ——
    附加信息是锦上添花，不该让整条命令失败。
    """
    app.busy = t('读取歌曲信息…')
    try:
        return app.meta_prefetch.get(song.id)
    except Exception:      # noqa: BLE001 —— 附加信息取不到不影响本地字段
        return SongMeta()
    finally:
        app.busy = ""


def _publish_text(meta: SongMeta) -> str:
    """发布日期文本；歌曲本身没有首发时间时回退到专辑日期并标注。"""
    date = meta.publish_date
    if not date:
        return _MISSING
    if meta.publish_from_album:
        return date + t('（专辑日期）')
    return date


@command("info", t('当前歌曲详情'), "info [--all]", aliases=("song", "歌曲信息"),
         params=[(t('（省略）'), t('按固定顺序显示歌名、作者、所属专辑、时长、歌曲发布日期、bpm、曲风与播放次数。')),
                 ('--all', t('显示全部信息：在上面几项之外，再显示语种、推荐标签、首次收听、歌曲 ID、MV、播放内核、音量、播放模式与进度。'))],
         detail=[t('歌曲发布日期、bpm、曲风与播放次数来自接口查询，缺字段时显示 --。'),
                 t('歌曲没有首发时间时，日期回退成所属专辑的发行时间并标注「（专辑日期）」。'),
                 t('播放次数是当前账号自己的累计播放次数（网易云「回忆坐标」），未登录时显示 --。'),
                 t('有版权限制时额外显示 fee 字段（VIP 专享 / 付费）。'),
                 t('有缓存地址时显示实际播放码率，试听片段会标注。'),
                 t('歌词可用时显示是否含翻译 / 罗马音。')],
         examples=["info", "info --all"],
         notes=[t('没有正在播放的歌曲时报错。'), t('只接受 --all 这一个参数。')],
         see_also=["play", "lyric", "comment", "seek"])
def cmd_info(app: Application, args: List[str], raw: str) -> None:
    show_all = False
    for arg in args:
        if arg == "--all":
            show_all = True
        elif not reject_unknown_value(app, arg, ("--all",), t('参数')):
            return
    song = app.engine.current
    if not song:
        app.error(t('当前没有播放的歌曲'))
        return
    eng = app.engine
    meta = _fetch_song_meta(app, song)
    app.heading(f"{song.name} - {song.artist}")
    # 歌名 / 作者 / 所属专辑用三种不同的颜色区分
    lines: List[str] = [
        t('歌名：') + app.theme.paint(song.name, "heading"),
        t('作者：') + app.theme.paint(song.artist, "accent"),
        t('所属专辑：') + app.theme.paint(song.album_name, "label"),
        t('时长：') + fmt_time(song.duration_s),
        t('歌曲发布日期：') + _publish_text(meta),
        t('bpm：') + (str(meta.bpm) if meta.bpm else _MISSING),
        t('曲风：') + (meta.genre_text or _MISSING),
        t('播放次数：') + (str(meta.play_count) if meta.play_count else _MISSING),
    ]
    if show_all:
        lines.extend([
            t('语种：') + (meta.language or _MISSING),
            t('推荐标签：') + (meta.tag_text or _MISSING),
            t('首次收听：') + (meta.first_listen or _MISSING),
            t('歌曲 ID：') + str(song.id),
            t('MV：') + (str(song.mv_id) if song.mv_id else t('无')),
            t('播放内核：{_eng_backend_name}\u3000音量：{_eng_volume}%\u3000模式：{_PLAY_MODE_NAMES_get_eng_mode__eng_mode_}', _eng_backend_name=eng.backend_name, _eng_volume=eng.volume, _PLAY_MODE_NAMES_get_eng_mode__eng_mode_=PLAY_MODE_NAMES.get(eng.mode, eng.mode)),
            t('进度：{_fmt_time_eng_position___} / {_fmt_time_eng_duration_}（{_int_eng_progress_____100_}%）', _fmt_time_eng_position___=fmt_time(eng.position()), _fmt_time_eng_duration_=fmt_time(eng.duration), _int_eng_progress_____100_=int(eng.progress() * 100)),
        ])
        if song.fee:
            lines.append(t('版权：fee={_song_fee}（{__VIP_专享__if_song_fee____1_else__付费_受限_}）', _song_fee=song.fee, __VIP_专享__if_song_fee____1_else__付费_受限_='VIP 专享' if song.fee == 1 else '付费/受限'))
        if song.alias:
            lines.append(t('别名：') + list_sep().join(song.alias))
        cached = eng.cached_url(song.id)
        if cached and cached.get("br"):
            note = t('（试听片段）') if eng.duration and eng.duration + 1 < song.duration_s else ""
            lines.append(t('播放音质：{_int_cached__br_______1000} kbps{___u3000缓存于本地__if_eng_file_fallback_else___}{note}', _int_cached__br_______1000=int(cached['br']) // 1000, ___u3000缓存于本地__if_eng_file_fallback_else___='\u3000缓存于本地' if eng.file_fallback else '', note=note))
    for text in lines:
        app.println(text)
    tr = eng.lyric
    if tr and not tr.empty():
        tags = []
        if tr.has_translation:
            tags.append(t('含翻译'))
        if tr.has_roman:
            tags.append(t('含罗马音'))
        app.println(t('歌词：') + (list_sep().join(tags) if tags else t('有')), "muted")


@command("lyric", t('歌词控制'),
         t('lyric [on|off|trans|roman|full|offset <±秒>]'),
         aliases=("lrc", "歌词", "lyrics"), subcmds=["on", "off", "trans", "roman", "full", "offset"],
         params=[
             (t('（省略）'), t('打印当前歌词的上下文窗口（当前行前 8 行、后 15 行），当前行高亮')),
             ("on / off", t('歌词翻译显示开关：on 等同 trans 打开，off 等同关闭')),
             ("trans", t('切换翻译显示（与 on / off 等价，写入配置）')),
             ("roman", t('切换罗马音显示（写入配置）')),
             ("full", t('等同不带参数：打印当前歌词上下文')),
             (t('offset <±秒>'), t('调整歌词时间轴，例：lyric offset +0.5')),
         ],
         detail=[t('歌词在播放时自动异步加载，并按播放位置滚动高亮。'),
                 t('翻译与罗马音来自独立接口，缺失时只显示原文。'),
                 t('offset 只影响本次运行内的显示，不写入配置。')],
         examples=["lyric", "lyric trans", "lyric roman", "lyric offset +0.5"],
         notes=[t('当前歌曲没有歌词时给出提示。'),
                t('想下载歌词到本地请用 download -l。')],
         see_also=["info", "download", "play", "seek"])
def cmd_lyric(app: Application, args: List[str], raw: str) -> None:
    eng, cfg = app.engine, app.cfg
    if not args:
        tr = eng.lyric
        if tr is None or tr.empty():
            app.warn(t('当前没有可用歌词'))
            return
        idx = eng.lyric_index()
        app.heading(t('歌词 · {_eng_current_name_if_eng_current_else___}', _eng_current_name_if_eng_current_else___=eng.current.name if eng.current else ''))
        start = max(0, idx - 8)
        for i in range(start, min(len(tr.lines), idx + 15)):
            ln = tr.lines[i]
            text = ln.main
            if tr.has_translation and cfg.get("translation", True) and ln.trans:
                text = f"{text}　{ln.trans}"
            if i == idx:
                app.println(f"› {text}", "warning", "bold")
            else:
                app.println(f"  {text}", "muted")
        return
    key = args[0].lower()
    if key in ("on", "off"):
        app.cfg.set("translation", key == "on")
        app.println(t('歌词翻译显示：{__开__if_key_____on__else__关_}', __开__if_key_____on__else__关_='开' if key == 'on' else '关'))
    elif key in ("trans", t('翻译')):
        val = not bool(cfg.get("translation", True))
        cfg.set("translation", val)
        app.println(t('翻译显示：{__开__if_val_else__关_}', __开__if_val_else__关_='开' if val else '关'))
    elif key in ("roman", t('罗马音')):
        val = not bool(cfg.get("roman", False))
        cfg.set("roman", val)
        app.println(t('罗马音显示：{__开__if_val_else__关_}', __开__if_val_else__关_='开' if val else '关'))
    elif key == "full":
        cmd_lyric(app, [], raw)
    elif key == "offset":
        if len(args) < 2:
            app.error(t('用法：lyric offset <±秒>'))
            app.println(t('    例：lyric offset +0.5 / lyric offset -0.3'), "muted")
            return
        try:
            delta = float(args[1])
        except ValueError:
            app.error(t('偏移量应为秒数，如 +0.5'))
            return
        eng.lyric.offset += delta
        app.println(t('歌词偏移 {_eng_lyric_offset:+.2f}s', _eng_lyric_offset=eng.lyric.offset))
    else:
        if not reject_unknown_value(
                app, key,
                ("on", "off", "trans", t('翻译'), "roman", t('罗马音'), "full",
                 "offset"), t('子命令')):
            return


# -- 评论页（全屏浏览 + 发表）----------------------------------------------
