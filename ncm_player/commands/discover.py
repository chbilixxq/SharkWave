#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional

from ..i18n import t
from ..models import ResultSet
from ..textwidth import out_width, slice_disp
from ..ui.prompt import prompt_secret
from .helpers import (
    _big_id,
    _parse_pos,
    print_playlists,
    print_songs,
    reject_extra_args,
    reject_unknown_value,
    resolve_album_id,
    resolve_artist_id,
    resolve_playlist_id,
    song_context,
)
from .info import _require_login
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application
    from ..models import Playlist, Song

@command("top", t('排行榜'), t('top [序号]'), aliases=("toplist", "排行榜", "charts"),
         params=[
             (t('（省略）'), t('列出全部排行榜')),
             (t('<序号>'), t('直接打开该榜单的曲目列表')),
         ],
         detail=[t('不带参数时列出网易云全部官方榜单（云音乐热歌榜、新歌榜等）。'),
                 t('带序号时等价于 pl <该榜单>，打开后可以 play / download。'),
                 t('榜单列表会记为“当前列表”，后续 pl <序号> 直接可用。')],
         examples=["top", "top 1", "top 3 play"],
         notes=[t('序号超出榜单数量时报错并提示有效区间。')],
         see_also=["pl", "rec", "daily", "download"])
def cmd_top(app: Application, args: List[str], raw: str) -> None:
    items = app.api.toplists()
    if args:
        idx = _parse_pos(args[0])
        if idx is None or not (1 <= idx <= len(items)):
            app.error(t('序号应在 1-{_len_items_}', _len_items_=len(items)))
            return
        _open_playlist(app, items[idx - 1].id, args[1:] or [])
        return
    app.results = ResultSet(kind="playlist", items=items, total=len(items),
                            query="toplist")
    print_playlists(app, items, header=t('排行榜（{_len_items_} 个）', _len_items_=len(items)),
                    footer=t('pl <序号> 打开 · top <序号> 直接查看曲目'))


@command("pl", t('歌单（查看/播放）'), t('pl <序号|歌单ID> [play]'),
         aliases=("playlist", "歌单"),
         params=[
             (t('<序号>'), t('当前列表是歌单列表（top / rec / mine / search -t playlist）时取第 N 个')),
             (t('<歌单ID>'), t('大于 100000 的纯数字，直接按网易云歌单 ID 打开')),
             ("play", t('打开后立即把整张歌单载入队列并从第一首开始播放')),
         ],
         detail=[t('表头显示歌单名、歌曲数、更新频率与创建者。'),
                 t('打开后歌单成为“当前列表”，可用 play <序号>、download all 等。'),
                 t('记住这张歌单后，download pl（不带参数）会直接下载它。')],
         examples=["pl 1", "pl 1 play", "pl 3778678"],
         notes=[t('当前列表不是歌单列表且参数不是 ID 时会报错。')],
         see_also=["top", "rec", "mine", "play", "download"])
def cmd_pl(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.error(t('用法：pl <序号|歌单ID> [play]\u3000可先用 top / rec / mine 找歌单'))
        return
    pid = resolve_playlist_id(app, args[0])
    _open_playlist(app, pid, args[1:])


def _open_playlist(app: Application, pid: int, extra: List[str]) -> None:
    app.busy = t('读取歌单…')
    try:
        meta, songs = app.api.playlist_tracks(pid)
    finally:
        # 读完（成功或抛异常）都要把“正在…”提示收掉（P2-9）
        app.busy = ""
    name = str(meta.get("name") or t('歌单 {pid}', pid=pid))
    app.results = ResultSet(kind="tracks", items=songs, total=len(songs),
                            query=name)
    app.pl_meta = (pid, name, str(meta.get("coverImgUrl") or ""))
    app.al_meta = None
    play_now = any(x in ("play", t('播放'), "go") for x in extra)
    header = t('{name} · {_len_songs_} 首', name=name, _len_songs_=len(songs))
    freq = meta.get("updateFrequency")
    if freq:
        header += f" · {freq}"
    creator = (meta.get("creator") or {}).get("nickname")
    if creator:
        header += f" · by {creator}"
    print_songs(app, songs, 1, header=header,
                footer=t('play <序号>/play all 播放'))
    if play_now and songs:
        app.engine.set_queue(songs, start=0, source=f"playlist:{pid}")
        app.ok(t('已开始播放「{name}」', name=name))


def _resolve_add_song(app: Application, token: str) -> Optional[Song]:
    """把「当前列表序号 / 歌曲 ID」解析成要添加的歌曲。"""
    songs, _ = song_context(app)
    if not songs:
        app.error(t('没有可添加的歌曲，先 search 一下吧'))
        return None
    if _parse_pos(token) is not None and not _big_id(token):
        idx = int(token)
        if not (1 <= idx <= len(songs)):
            app.error(t('序号超出范围（1-{_len_songs_}）', _len_songs_=len(songs)))
            return None
        return songs[idx - 1]
    if _big_id(token):
        detail = app.api.song_detail([int(token)])
        if not detail:
            app.error(t('找不到歌曲 {token}', token=token))
            return None
        return detail[0]
    app.error(t('无法识别歌曲：{token}（可用 add <序号> 或 add <歌曲ID>）', token=token))
    return None


def _do_add_song(app: Application, playlist: Playlist, song: Song) -> None:
    """执行加入歌单（跑在后台任务里，不阻塞界面）。"""
    res = app.api.playlist_add_tracks(playlist.id, [song.id])
    total = res.get("count")
    suffix = t('，现有 {count} 首', count=total) if isinstance(total, int) else ""
    app.ok(t('已把「{song}」加入歌单「{pl}」{suffix}',
             song=song.name, pl=playlist.name, suffix=suffix))


@command("add", t('把歌曲加入歌单'), t('add [序号|歌曲ID]'),
         aliases=("添加", "加入"),
         params=[
             (t('（省略）'), t('默认添加当前正在播放的歌曲')),
             (t('<序号>'), t('当前列表（search / pl / likes 等）里的第 N 首')),
             (t('<歌曲ID>'), t('大于 100000 的纯数字，直接按网易云歌曲 ID 添加')),
         ],
         detail=[t('先按序号或歌曲 ID 选中歌曲，接着列出你的全部歌单。'),
                 t('不带参数时默认添加当前正在播放的歌曲；没有正在播放的歌曲时请带上序号或歌曲 ID。'),
                 t('这一步不返回主界面，直接在下方输入歌单序号就完成添加。'),
                 t('需要登录；只有自己创建的歌单才能添加歌曲。')],
         examples=["search 海阔天空", "add 1", "add"],
         notes=[t('歌单里已经有该歌曲时会提示重复。'),
                t('输入的歌单序号超出范围时会提示有效区间并取消本次操作。')],
         see_also=["mine", "pl", "play", "likes"])
def cmd_add(app: Application, args: List[str], raw: str) -> None:
    if args:
        song = _resolve_add_song(app, args[0])
    else:
        # 不带参数 → 默认添加当前正在播放的歌曲（与 download 的省略行为一致）
        song = app.engine.current
        if not song:
            app.error(t('当前没有正在播放的歌曲（先 play ...）'))
            app.info(t('也可以用 add <序号> 或 add <歌曲ID> 选中其它歌曲'))
            return
    if song is None:
        return
    uid = _require_login(app)
    playlists = app.api.user_playlists(uid, limit=100)
    if not playlists:
        app.warn(t('还没有歌单，先在网易云里创建一个吧'))
        return
    print_playlists(app, playlists,
                    header=t('我的歌单（{_len_items_} 个）', _len_items_=len(playlists)),
                    footer=t('在下方输入歌单序号即可加入'))

    def on_choice(text: str) -> None:
        token = (text or "").strip()
        if not token:
            return                      # 用户取消（Esc / 空回车）
        idx = _parse_pos(token)
        if idx is None or not (1 <= idx <= len(playlists)):
            app.error(t('歌单序号超出范围（1-{_len_items_}）', _len_items_=len(playlists)))
            return
        target = playlists[idx - 1]
        app.run_job(t('加入歌单'), lambda: _do_add_song(app, target, song))

    prompt_secret(app, t('请输入歌单序号：'), on_choice, secure=False)


@command("artist", t('歌手详情与热门歌曲'), t('artist <序号|歌手ID>'), aliases=("歌手",),
         params=[
             (t('<序号>'), t('当前列表是歌手列表（search -t artist）时取第 N 位')),
             (t('<歌手ID>'), t('大于 100000 的纯数字，直接按网易云歌手 ID 打开')),
         ],
         detail=[t('显示歌手的歌曲数、专辑数、粉丝数与简介。'),
                 t('列出该歌手的热门歌曲，并记为“当前列表”。'),
                 t('热门歌曲通常只有几十首，不是完整作品列表。')],
         examples=[t('search 周杰伦 -t artist'), "artist 1", "artist 6452"],
         notes=[t('不带参数时给出用法提示。')],
         see_also=["search", "album", "play", "download"])
def cmd_artist(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.error(t('用法：artist <序号|歌手ID>（可先 search <关键词> -t artist）'))
        return
    aid = resolve_artist_id(app, args[0])
    info, songs = app.api.artist(aid)
    name = str(info.get("name") or "")
    app.heading(t('{name} · 热门歌曲', name=name))
    bits = []
    if info.get("musicSize"):
        bits.append(t('歌曲 {_info__musicSize__}', _info__musicSize__=info['musicSize']))
    if info.get("albumSize"):
        bits.append(t('专辑 {_info__albumSize__}', _info__albumSize__=info['albumSize']))
    if info.get("fansCount"):
        bits.append(t('粉丝 {_info__fansCount__}', _info__fansCount__=info['fansCount']))
    if bits:
        app.println(" · ".join(bits), "muted")
    brief = str(info.get("briefDesc") or "").strip()
    if brief:
        app.println(slice_disp(brief.replace("\n", " "), out_width(app)), "muted")
    app.results = ResultSet(kind="tracks", items=songs, total=len(songs),
                            query=name)
    print_songs(app, songs, 1, footer=t('play <序号> / play all 播放'))


@command("album", t('专辑详情'), t('album <序号|专辑ID>'), aliases=("专辑",),
         params=[
             (t('<序号>'), t('当前列表是专辑列表（search -t album）时取第 N 张')),
             (t('<专辑ID>'), t('大于 100000 的纯数字，直接按网易云专辑 ID 打开')),
         ],
         detail=[t('显示专辑名、歌手、曲目数与发行时间。'),
                 t('列出专辑全部曲目，并记为“当前列表”。'),
                 t('记住这张专辑后，download al（不带参数）会直接下载它，并落到 download/<专辑名>/ 子目录。')],
         examples=[t('search 稻香 -t album'), "album 1", "album 260499608"],
         notes=[t('不带参数时给出用法提示。')],
         see_also=["search", "artist", "play", "download"])
def cmd_album(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.error(t('用法：album <序号|专辑ID>（可先 search <关键词> -t album）'))
        return
    alid = resolve_album_id(app, args[0])
    info, songs = app.api.album(alid)
    name = str(info.get("name") or "")
    artist = (info.get("artist") or {}).get("name", "")
    app.heading(f"{artist}《{name}》" if artist else name)
    if info.get("publishTime"):
        app.println(t('{_len_songs_} 首 · 发行 {_info_get__publishTime__}', _len_songs_=len(songs), _info_get__publishTime__=info.get('publishTime')), "muted")
    app.results = ResultSet(kind="tracks", items=songs, total=len(songs),
                            query=name)
    app.al_meta = (alid, name, str(info.get("picUrl") or ""))
    app.pl_meta = None
    print_songs(app, songs, 1, footer=t('play <序号> / play all 播放'))


@command("daily", t('每日推荐'), "daily [pl]", aliases=("每日推荐",), subcmds=["pl"],
         params=[
             (t('（省略）'), t('每日推荐歌曲：列出并立即开始播放')),
             ("pl", t('每日推荐歌单：只列出歌单，用 pl <序号> 打开')),
         ],
         detail=[t('推荐歌曲会直接载入播放队列并开始播放。'),
                 t('daily pl 只列出歌单，不改动播放队列。')],
         examples=["daily", "daily pl"],
         notes=[t('需要登录；未登录时结果不准或为空。')],
         see_also=["fm", "rec", "mine", "likes"])
def cmd_daily(app: Application, args: List[str], raw: str) -> None:
    if args and not reject_unknown_value(app, args[0], ("pl", t('歌单')), t('子命令')):
        return
    if args and args[0] in ("pl", t('歌单')):
        items = app.api.daily_playlists()
        app.results = ResultSet(kind="playlist", items=items, total=len(items),
                                query=t('每日推荐歌单'))
        print_playlists(app, items, header=t('每日推荐歌单'),
                        footer=t('pl <序号> 打开'))
        return
    songs = app.api.daily_songs()
    if not songs:
        app.warn(t('今天没有推荐内容（登录后更准）'))
        return
    app.results = ResultSet(kind="tracks", items=songs, total=len(songs),
                            query=t('每日推荐'))
    app.engine.set_queue(songs, start=0, source="daily")
    print_songs(app, songs, 1, header=t('每日推荐 · {_len_songs_} 首（已开始播放）', _len_songs_=len(songs)),
                footer=t('next 切歌 · list 查看队列'))


@command("fm", t('私人 FM'), "fm [trash]", aliases=("私人fm",), subcmds=["trash"],
         params=[
             (t('（省略）'), t('拉一批私人 FM 歌曲，载入队列并开始播放')),
             ("trash", t('把当前曲目丢进垃圾桶并自动切到下一首')),
         ],
         detail=[t('私人 FM 会根据听歌口味持续推荐，队列快播完时自动补新歌。'),
                 t('fm trash 之后立即跳到下一首，被丢弃的歌不会再出现在 FM 里。')],
         examples=["fm", "fm trash"],
         notes=[t('需要登录；未登录时直接报错。')],
         see_also=["daily", "rec", "next", "mode"])
def cmd_fm(app: Application, args: List[str], raw: str) -> None:
    eng = app.engine
    if args and not reject_unknown_value(
            app, args[0], ("trash", t('垃圾桶'), "delete"), t('子命令')):
        return
    if args and args[0] in ("trash", t('垃圾桶'), "delete"):
        if not eng.current:
            app.error(t('当前没有歌曲可丢进垃圾桶'))
            return
        app.api.fm_trash(eng.current.id)
        app.ok(t('已丢弃：{_eng_current_name}', _eng_current_name=eng.current.name))
        eng.next()
        return
    songs = app.api.personal_fm()
    if not songs:
        app.error(t('私人 FM 需要登录后才能收听'))
        return
    app.results = ResultSet(kind="tracks", items=songs, total=len(songs),
                            query=t('私人FM'))
    eng.set_queue(songs, start=0, source="fm")
    print_songs(app, songs, 1, header=t('私人 FM（{_len_songs_} 首，已开始播放）', _len_songs_=len(songs)),
                footer=t('fm trash 丢弃当前歌曲'))


@command("rec", t('推荐歌单'), "rec", aliases=("recommend", "推荐", "recommended"),
         detail=[t('列出 16 个个性化推荐歌单，记为“当前列表”。'),
                 t('用 pl <序号> 打开，或 pl <序号> play 直接播放。'),
                 t('未登录时返回的是通用热门推荐。')],
         examples=["rec", "pl 1 play"],
         notes=[t('不接受参数。')],
         see_also=["top", "daily", "mine", "pl"])
def cmd_rec(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "rec"):
        return
    items = app.api.personalized_playlists(16)
    app.results = ResultSet(kind="playlist", items=items, total=len(items),
                            query=t('推荐歌单'))
    print_playlists(app, items, header=t('推荐歌单'), footer=t('pl <序号> 打开'))


@command("mine", t('我的歌单（需登录）'), "mine", aliases=("my", "我的"),
         detail=[t('列出当前账号创建与收藏的歌单（最多 100 个），记为“当前列表”。'),
                 t('用 pl <序号> 打开，或 pl <序号> play 直接播放。')],
         examples=["mine", "pl 1"],
         notes=[t('需要登录；未登录时会提示先登录。'), t('不接受参数。')],
         see_also=["likes", "login", "me", "pl"])
def cmd_mine(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "mine"):
        return
    uid = _require_login(app)
    items = app.api.user_playlists(uid, limit=100)
    app.results = ResultSet(kind="playlist", items=items, total=len(items),
                            query=t('我的歌单'))
    print_playlists(app, items, header=t('我的歌单（{_len_items_} 个）', _len_items_=len(items)),
                    footer=t('pl <序号> 打开，或 pl <序号> play 直接播放'))


@command("likes", t('我喜欢的音乐（需登录）'), "likes", aliases=("红心", "love"),
         detail=[t('列出当前账号红心歌曲的全部曲目，记为“当前列表”。'),
                 t('超过 500 首时只取前 500 首，避免拖垮界面，表头会注明。'),
                 t('用 play <序号> / play all 播放，或 download all 下载。')],
         examples=["likes", "play all"],
         notes=[t('需要登录；未登录时会提示先登录。'), t('不接受参数。')],
         see_also=["mine", "login", "me", "play", "download"])
def cmd_likes(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "likes"):
        return
    uid = _require_login(app)
    ids = app.api.likelist(uid)
    if not ids:
        app.warn(t('还没有红心歌曲，用 like 给当前歌曲点个红心吧'))
        return
    cap = 500                      # 超大歌单只取前 500 首，避免拖垮界面
    shown_ids = ids[:cap]
    songs = app.api.song_detail(shown_ids)
    app.results = ResultSet(kind="tracks", items=songs, total=len(ids),
                            query=t('我喜欢的音乐'))
    suffix = t('，仅显示前 {cap} 首', cap=cap) if len(ids) > cap else ""
    print_songs(app, songs, 1, header=t('我喜欢的音乐（{_len_ids_} 首{suffix}）', _len_ids_=len(ids), suffix=suffix),
                footer=t('play <序号> / play all 播放'))
