#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List

from ..constants import PLAY_MODE_NAMES, PLAY_MODES
from ..i18n import t
from .helpers import (
    _big_id,
    _parse_pos,
    out_width,
    print_songs,
    reject_extra_args,
    reject_unknown_value,
    song_context,
)
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

@command("play", t('播放（序号/全部/歌曲ID/关键词）'),
         t('play [序号|all|歌曲ID|关键词]'), aliases=("p", t('播放')),
         params=[
             (t('（省略）'), t('已暂停则继续播放；有队列则重播当前曲目；否则把当前列表载入队列')),
             (t('<序号>'), t('播放当前列表（搜索结果 / 歌单 / 专辑 / 队列）中的第 N 首')),
             ("all", t('把当前列表全部载入播放队列并从第一首开始')),
             (t('<歌曲ID>'), t('大于 100000 的纯数字视为网易云歌曲 ID，直接取详情播放')),
             (t('<关键词>'), t('其余文本当作关键词：搜索单曲、列出前 8 条并播放第一首')),
         ],
         detail=[
             t('“当前列表”优先取搜索 / 歌单 / 专辑的结果，没有结果时取播放队列。'),
             t('播放会替换现有队列；只想换一首时用 play <序号>。'),
             t('地址解析带音质回退：首选音质不可用时自动降一档。'),
             t('直连流地址失败时自动下载到本地缓存再播。'),
         ],
         examples=[t('search 海阔天空'), "play 2", "play all", "play 186016",
                   t('play 稻香')],
         notes=[
             t('序号超出当前列表范围会报错并提示有效区间。'),
             t('受版权 / VIP 限制的歌曲可能只能播放试听片段。'),
         ],
         see_also=["pause", "next", "prev", "stop", "list", "mode"])
def cmd_play(app: Application, args: List[str], raw: str) -> None:
    eng = app.engine
    if not args:
        if eng.state == "paused":
            app.println(eng.toggle_pause())
            return
        if eng.queue:
            eng.play_index(eng.index if eng.index >= 0 else 0)
            return
        songs, _ = song_context(app)
        if songs:
            eng.set_queue(songs, start=0, source="results")
            return
        app.error(t('还没有可播放的歌曲，先 search 一下吧'))
        return

    token = args[0]
    if token.lower() in ("all", t('全部'), "*"):
        songs, from_results = song_context(app)
        if not songs:
            app.error(t('没有可播放的歌曲'))
            return
        eng.set_queue(songs, start=0,
                      source="results" if from_results else eng.queue_source)
        app.ok(t('已载入 {_len_songs_} 首到播放队列', _len_songs_=len(songs)))
        return
    if _parse_pos(token) is not None and not _big_id(token):
        idx = int(token)
        songs, from_results = song_context(app)
        if not songs:
            app.error(t('没有可播放的歌曲'))
            return
        if not (1 <= idx <= len(songs)):
            app.error(t('序号超出范围（1-{_len_songs_}）', _len_songs_=len(songs)))
            return
        if from_results:
            eng.set_queue(songs, start=idx - 1, source="results")
        else:
            eng.play_index(idx - 1)
        return
    if _big_id(token):
        songs = app.api.song_detail([int(token)])
        if not songs:
            app.error(t('找不到歌曲 {token}', token=token))
            return
        eng.play_song(songs[0], source="id")
        return
    # 关键词：直接搜索并播放第一首
    keyword = " ".join(args)
    res = app.api.search(keyword, "song", limit=int(app.cfg.get("page_size", 30)))
    if not res.items:
        app.error(t('没有搜到「{keyword}」', keyword=keyword))
        return
    app.results = res
    app.info(t('为你搜到 {_len_res_items_} 首「{keyword}」，开始播放第一首', _len_res_items_=len(res.items), keyword=keyword))
    print_songs(app, res.items[:8], 1, header=t('搜索结果（前 8 条）'))
    eng.set_queue(res.items, start=0, source="search")


@command("pause", t('暂停 / 继续'), "pause", aliases=("resume", "toggle", t('空格')),
         detail=[t('在“播放中”和“已暂停”之间切换，不接受参数。'),
                 t('暂停会保留当前播放位置，继续时从原位置接上。'),
                 t('mpv / ffmpeg / mpg123 / 模拟内核都支持暂停。')],
         examples=["pause", "pause"],
         notes=[t('没有正在播放的歌曲时只会给出提示。')],
         see_also=["play", "stop", "next", "prev"])
def cmd_pause(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "pause"):
        return
    app.println(app.engine.toggle_pause())


@command("next", t('下一首'), "next", aliases=("n", "skip"),
         detail=[t('按当前播放模式跳到队列中的下一首。'),
                 t('列表循环 / 顺序 / 随机模式下的“下一首”含义不同；单曲循环下也切到下一首。'),
                 t('私人 FM 队列快播完时会自动补一批新歌。')],
         examples=["next"],
         notes=[t('队列为空时报错。')],
         see_also=["prev", "mode", "list", "fm"])
def cmd_next(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "next"):
        return
    if not app.engine.queue:
        app.error(t('播放队列是空的'))
        return
    app.engine.next()


@command("prev", t('上一首'), "prev", aliases=("previous", "b"),
         detail=[t('回到队列中的上一首（按播放历史回退）。'),
                 t('当前曲目刚开始播放时优先回到上一首，否则重播当前曲目。')],
         examples=["prev"],
         notes=[t('队列为空时报错。')],
         see_also=["next", "mode", "list"])
def cmd_prev(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "prev"):
        return
    if not app.engine.queue:
        app.error(t('播放队列是空的'))
        return
    app.engine.prev()


@command("stop", t('停止播放'), "stop", aliases=(t('停止'),),
         detail=[t('停止播放并释放播放内核子进程，队列与当前曲目保持不变。'),
                 t('停止后可以用 play 重新开始。')],
         examples=["stop"],
         notes=[t('stop 不会清空队列；要清空请用 list clear。')],
         see_also=["play", "pause", "list"])
def cmd_stop(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "stop"):
        return
    app.engine.stop()


@command("retry", t('重新加载当前歌曲'), "retry", aliases=("reload",),
         detail=[t('丢弃已缓存的播放地址，重新向服务端请求并从头播放当前曲目。'),
                 t('换源 / 换音质后用它生效：先 quality <档位>，再 retry。'),
                 t('直连失败后的本地缓存也会一并作废。')],
         examples=["quality standard", "retry"],
         notes=[t('没有当前曲目时报错。')],
         see_also=["quality", "play", "backend"])
def cmd_retry(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "retry"):
        return
    if not app.engine.current:
        app.error(t('当前没有歌曲'))
        return
    app.engine.retry()


# -- 下载 ---------------------------------------------------------------

@command("seek", t('跳转进度'), t('seek <+秒|-秒|秒|mm:ss|百分比>'), aliases=(t('跳转'),),
         params=[
             (t('<+秒>'), t('从当前位置向后跳 N 秒，例：seek +30')),
             (t('<-秒>'), t('从当前位置向前跳 N 秒，例：seek -15')),
             (t('<秒>'), t('不带正负号时跳到绝对位置，例：seek 90')),
             ("<mm:ss>", t('跳到指定分秒位置，例：seek 1:30')),
             (t('<百分比>'), t('跳到总时长的百分之几，例：seek 50%')),
         ],
         detail=[t('按当前可听长度计算跳转目标。'),
                 t('mpv / ffmpeg / mpg123 / 模拟内核都支持跳转；ffmpeg 家族通过重启进程实现。')],
         examples=["seek 90", "seek -15", "seek +30", "seek 1:30", "seek 50%"],
         notes=[t('VIP 试听片段按真实可听长度计算，超出部分会被截到末尾。'),
                t('不带参数时给出用法提示。')],
         see_also=["play", "pause", "info"])
def cmd_seek(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.error(t('用法：seek <+秒|-秒|秒|mm:ss|百分比>'))
        app.println(t('    例：seek 90 / seek -15 / seek 1:30 / seek 50%'), "gray")
        return
    token = args[0]
    eng = app.engine
    if token.endswith("%"):
        try:
            pct = float(token[:-1]) / 100.0
        except ValueError:
            app.error(t('百分比格式不对'))
            return
        app.println(eng.seek_to(eng.duration * pct))
        return
    if ":" in token:
        parts = token.split(":")
        try:
            secs = int(parts[0]) * 60 + int(parts[-1])
        except ValueError:
            app.error(t('时间格式应为 mm:ss'))
            return
        app.println(eng.seek_to(float(secs)))
        return
    try:
        delta = float(token)
    except ValueError:
        app.error(t('请输入秒数，例如 seek 90 或 seek -15'))
        return
    if token[0] in "+-":
        app.println(eng.seek_by(delta))
    else:
        app.println(eng.seek_to(delta))


@command("vol", t('调节音量'), "vol [0-100|+N|-N]", aliases=("volume", t('音量')),
         params=[
             (t('（省略）'), t('显示当前音量')),
             ("<0-100>", t('把音量设为绝对值，例：vol 80')),
             ("<+N>", t('在当前音量上增加 N，例：vol +5')),
             ("<-N>", t('在当前音量上减少 N，例：vol -10')),
         ],
         detail=[t('音量范围 0-100，超出范围会被夹到边界。'),
                 t('设置会写入配置，下次启动继续生效。')],
         examples=["vol", "vol 80", "vol +5", "vol -10"],
         notes=[t('非数字参数会给出用法提示。')],
         see_also=["play", "pause", "backend"])
def cmd_vol(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.println(t('当前音量 {_app_engine_volume}%', _app_engine_volume=app.engine.volume))
        return
    token = args[0]
    try:
        if token[0] in "+-":
            value = app.engine.volume + int(token)
        else:
            value = int(token)
    except (ValueError, IndexError):
        app.error(t('用法：vol [0-100|+N|-N]'))
        app.println(t('    例：vol 80 / vol +5 / vol -10'), "gray")
        return
    app.println(app.engine.set_volume(value))


@command("mode", t('播放模式'), "mode [list|one|seq|shuffle]",
         aliases=(t('播放模式'),), subcmds=["list", "one", "seq", "shuffle"],
         params=[
             (t('（省略）'), t('显示当前播放模式')),
             ("list", t('列表循环：播到队尾回到队首')),
             ("one", t('单曲循环：一直重播当前曲目')),
             ("seq", t('顺序播放：播到队尾就停止')),
             ("shuffle", t('随机播放：按随机顺序走完队列')),
         ],
         detail=[t('模式会写入配置，下次启动继续生效。'),
                 t('影响 next / prev 以及歌曲自然播完后的行为。'),
                 t('私人 FM 队列播完时会自动补新歌，与模式无关。')],
         examples=["mode", "mode list", "mode one", "mode shuffle"],
         notes=[t('脚本 / 管道模式在输入结束后会自动切成 seq，保证进程能自然退出。')],
         see_also=["next", "prev", "list", "fm"])
def cmd_mode(app: Application, args: List[str], raw: str) -> None:
    mapping = {"列表": "list", "循环": "list", "单曲": "one", "顺序": "seq",
               "随机": "shuffle", "shuffle": "shuffle"}
    if not args:
        app.println(t('当前：') + PLAY_MODE_NAMES.get(app.engine.mode, app.engine.mode)
                    + "（mode list/one/seq/shuffle）")
        return
    token = mapping.get(args[0], args[0])
    if not reject_unknown_value(app, token, PLAY_MODES, t('播放模式')):
        return
    app.println(app.engine.set_mode(token))


@command("list", t('查看播放队列（全部歌曲）'), "list [clear]",
         aliases=("queue", "ls", t('播放列表')), subcmds=["clear"],
         params=[
             (t('（省略）'), t('列出队列中的全部歌曲，▶ 标记当前曲目')),
             ("clear", t('清空播放队列并停止播放')),
         ],
         detail=[t('表头显示歌曲数、当前播放模式与队列来源。'),
                 t('输出超过窗口高度时会自动切入全屏浏览，j/k 翻行、PgUp/PgDn 翻页、q 返回。'),
                 t('list clear 会同时清空播放历史；只是暂停请用 pause。')],
         examples=["list", "list clear"],
         notes=[t('队列为空时给出提示。')],
         see_also=["play", "mode", "next", "prev", "stop"])
def cmd_list(app: Application, args: List[str], raw: str) -> None:
    eng = app.engine
    if args and not reject_unknown_value(
            app, args[0].lower(), ("clear", "c", t('清空')), t('子命令')):
        return
    if args and args[0].lower() in ("clear", "c", t('清空')):
        with eng._op_lock:
            total = len(eng.queue)
            if total == 0:
                app.warn(t('播放队列已经是空的'))
                return
            eng.queue = []
            eng.index = -1
            eng.history = []
        eng.stop()
        app.ok(t('已清空播放队列（原 {total} 首）并停止播放', total=total))
        return
    if not eng.queue:
        app.warn(t('播放队列是空的（play / pl play 会自动填充）'))
        return
    width = out_width(app)
    app.heading(t('播放队列（{_len_eng_queue_} 首 · 模式 {_PLAY_MODE_NAMES_get_eng_mode__eng_mode_} · 来源 {_eng_queue_source_or__自定义_}）', _len_eng_queue_=len(eng.queue), _PLAY_MODE_NAMES_get_eng_mode__eng_mode_=PLAY_MODE_NAMES.get(eng.mode, eng.mode), _eng_queue_source_or__自定义_=eng.queue_source or '自定义'))
    rows = []
    for i, item in enumerate(eng.queue):
        mark = "▶" if i == eng.index else " "
        line = item.row(i + 1, width)
        if line.startswith(" "):
            line = mark + line[1:]          # 行首空格换成播放标记，序号保留
        else:
            line = f"{mark}{line}"
        rows.append(line)
    app.table(rows)


# -- 发现音乐 -----------------------------------------------------------
