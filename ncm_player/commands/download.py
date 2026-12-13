#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from typing import TYPE_CHECKING, List, Optional, Tuple

from ..audio import default_download_dir, ensure_writable_dir
from ..downloader import DownloadManager
from ..i18n import list_sep, t
from .helpers import (
    _big_id,
    _parse_pos,
    reject_unknown_value,
    resolve_album_id,
    resolve_playlist_id,
    song_context,
)
from .registry import SONG_KINDS, command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

def _download_dir_command(app: Application, rest: List[str]) -> None:
    """查看 / 修改下载目录。"""
    if not rest:
        custom = bool(str(app.cfg.get("download_dir", "") or "").strip())
        app.println(t('下载目录：{_app_download_dir}（{__自定义__if_custom_else__默认_}）', _app_download_dir=app.download_dir, __自定义__if_custom_else__默认_='自定义' if custom else '默认'))
        app.println(t('默认音质：{_app_cfg_get__quality____exhigh__}（用 quality 命令修改；单次下载可用 -q 覆盖）', _app_cfg_get__quality____exhigh__=app.cfg.get('quality', 'exhigh')), "muted")
        app.println(t('修改：download dir <路径>；恢复默认：download dir default'),
                    "muted")
        return
    raw = " ".join(rest).strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
        raw = raw[1:-1].strip()
    if raw.lower() in ("default", "reset", t('默认'), t('恢复默认')):
        default = default_download_dir()
        try:
            ensure_writable_dir(default)
        except OSError as exc:
            app.error(t('默认下载目录不可用：{default}（{exc}）', default=default, exc=exc))
            return
        app.cfg.set("download_dir", "")
        app.ok(t('下载目录已恢复默认：{default}', default=default))
        return
    path = os.path.expanduser(raw)
    if not os.path.isabs(path):
        path = os.path.abspath(path)
    if os.path.exists(path) and not os.path.isdir(path):
        app.error(t('不是目录：{path}', path=path))
        return
    try:
        ensure_writable_dir(path)
    except OSError as exc:
        app.error(t('无法使用该目录：{path}（{exc}）', path=path, exc=exc))
        return
    app.cfg.set("download_dir", path)
    app.ok(t('下载目录已设为：{path}', path=path))


def _download_playlist_by_id(app: Application, manager: DownloadManager,
                             pid: int) -> None:
    meta, songs = app.api.playlist_tracks(pid)
    name = str(meta.get("name") or t('歌单 {pid}', pid=pid))
    manager.download_many(songs, name, subdir=name,
                          cover_url=str(meta.get("coverImgUrl") or ""))


def _download_album_by_id(app: Application, manager: DownloadManager,
                          alid: int) -> None:
    info, songs = app.api.album(alid)
    name = str(info.get("name") or t('专辑 {alid}', alid=alid))
    manager.download_many(songs, name, subdir=name,
                          cover_url=str(info.get("picUrl") or ""))


def _download_playlist_command(app: Application, manager: DownloadManager,
                               rest: List[str]) -> None:
    """下载歌单：download pl [序号|歌单ID]。"""
    if rest:
        pid = resolve_playlist_id(app, rest[0])
        app.busy = t('读取歌单…')
        app.run_job(t('下载歌单'),
                    lambda: _download_playlist_by_id(app, manager, pid))
        return

    res = app.results
    if (res is not None and res.kind in SONG_KINDS and res.items
            and app.pl_meta and res.query == app.pl_meta[1]):
        _pid, name, cover = app.pl_meta
        songs = list(res.items)
        app.busy = t('下载歌单「{name}」…', name=name)
        app.run_job(t('下载歌单'),
                    lambda: manager.download_many(songs, name, subdir=name,
                                                  cover_url=cover))
        return

    if app.pl_meta and (res is None or res.query == app.pl_meta[1]):
        pid, name, _cover = app.pl_meta
        app.busy = t('下载歌单「{name}」…', name=name)
        app.run_job(t('下载歌单'),
                    lambda: _download_playlist_by_id(app, manager, pid))
        return

    source = str(app.engine.queue_source or "")
    if source.startswith("playlist:"):
        try:
            pid = int(source.split(":", 1)[1])
        except ValueError:
            pid = 0
        if pid:
            app.busy = t('下载当前歌单…')
            app.run_job(t('下载歌单'),
                        lambda: _download_playlist_by_id(app, manager, pid))
            return
    app.error(t('当前没有打开歌单：先 pl <序号|歌单ID>，或直接 download pl <序号|歌单ID>'))


def _download_album_command(app: Application, manager: DownloadManager,
                            rest: List[str]) -> None:
    """下载专辑：download al [序号|专辑ID]。"""
    if rest:
        alid = resolve_album_id(app, rest[0])
        app.busy = t('读取专辑…')
        app.run_job(t('下载专辑'),
                    lambda: _download_album_by_id(app, manager, alid))
        return

    res = app.results
    if (res is not None and res.kind in SONG_KINDS and res.items
            and app.al_meta and res.query == app.al_meta[1]):
        _alid, name, cover = app.al_meta
        songs = list(res.items)
        app.busy = t('下载专辑「{name}」…', name=name)
        app.run_job(t('下载专辑'),
                    lambda: manager.download_many(songs, name, subdir=name,
                                                  cover_url=cover))
        return

    if app.al_meta and (res is None or res.query == app.al_meta[1]):
        alid, name, _cover = app.al_meta
        app.busy = t('下载专辑「{name}」…', name=name)
        app.run_job(t('下载专辑'),
                    lambda: _download_album_by_id(app, manager, alid))
        return
    app.error(t('当前没有打开专辑：先 album <序号|专辑ID>，或直接 download al <序号|专辑ID>'))


# --------------------------------------------------------------------------
# cmd_download 的零件
#
# 命令本身只做三件事：解析选项 → 准备下载器 → 按目标分发。
# 每种目标各是一个独立的小函数，行为与拆分前**逐字一致**。
# --------------------------------------------------------------------------

def _parse_download_options(app: Application,
                            args: List[str],
                            ) -> Optional[Tuple[str, bool, bool, List[str]]]:
    """摘出选项，剩下的是位置参数（目标）。

    返回 ``(音质, 要封面, 要歌词, 位置参数)``；选项有误时给出提示并返回
    ``None``（调用方直接返回即可）。
    """
    quality = str(app.cfg.get("quality", "exhigh"))
    want_cover = True
    want_lyric = False
    rest: List[str] = []
    i = 0
    while i < len(args):
        tok = args[i]
        low = tok.lower()
        if low in ("-q", "--quality"):
            if i + 1 >= len(args):
                app.error(t('用法：download ... -q <音质>'))
                app.println(t('    可选：') + list_sep().join(DOWNLOAD_QUALITIES), "muted")
                return None
            quality = args[i + 1].lower()
            i += 2
            continue
        if low.startswith("--quality="):
            quality = low.split("=", 1)[1]
            i += 1
            continue
        if low in ("-l", "--lyric"):
            want_lyric = True
            i += 1
            continue
        if low == "--no-cover":
            want_cover = False
            i += 1
            continue
        rest.append(tok)
        i += 1

    if not reject_unknown_value(app, quality, DOWNLOAD_QUALITIES, t('音质')):
        return None
    return quality, want_cover, want_lyric, rest


def _make_download_manager(app: Application, quality: str, want_cover: bool,
                           want_lyric: bool) -> Optional[DownloadManager]:
    """检查下载目录可不可写，然后建下载器。目录不可用时给出提示并返回 None。"""
    directory = app.download_dir
    try:
        ensure_writable_dir(directory)
    except OSError as exc:
        app.error(t('下载目录不可写：{directory}（{exc}）', directory=directory, exc=exc))
        app.info(t('可用 download dir <路径> 指定其它目录'))
        return None
    return DownloadManager(app, directory, quality,
                           cover=want_cover, lyric=want_lyric)


def _download_current_song(app: Application, manager: DownloadManager) -> None:
    """下载当前正在播放的那一首。"""
    current = app.engine.current
    if not current:
        app.error(t('当前没有正在播放的歌曲（先 play ...）'))
        return
    song = current
    app.busy = t('下载 {_song_name}…', _song_name=song.name)
    app.run_job(t('下载'),
                lambda: manager.download_many([song], song.display()))


def _download_all_songs(app: Application, manager: DownloadManager) -> None:
    """下载当前列表（搜索结果 / 歌单 / 专辑 / 队列）的全部歌曲。"""
    res = app.results
    if res is not None and res.kind == "playlist" and res.items:
        app.error(t('当前是歌单列表：请用 download pl <序号|歌单ID> 下载整个歌单'))
        return
    if res is not None and res.kind == "album" and res.items:
        app.error(t('当前是专辑列表：请用 download al <序号|专辑ID> 下载整张专辑'))
        return
    songs, from_results = song_context(app)
    if not songs:
        app.error(t('当前列表和播放队列都是空的'))
        return
    # 当前上下文是已打开的歌单 / 专辑：落到同名子目录
    subdir = ""
    cover_url = ""
    title = (str(res.query) if from_results and res and res.query
             else str(app.engine.queue_source or t('当前列表')))
    if from_results and res is not None:
        if app.pl_meta and res.query == app.pl_meta[1]:
            subdir, cover_url = app.pl_meta[1], app.pl_meta[2]
        elif app.al_meta and res.query == app.al_meta[1]:
            subdir, cover_url = app.al_meta[1], app.al_meta[2]
    app.busy = t('下载 {_len_songs_} 首…', _len_songs_=len(songs))
    app.run_job(t('下载'),
                lambda: manager.download_many(list(songs), title,
                                              subdir=subdir,
                                              cover_url=cover_url))


def _download_song_by_id(app: Application, manager: DownloadManager,
                         song_id: int) -> None:
    """按网易云歌曲 ID 下载单曲。"""
    app.busy = t('下载歌曲…')

    def job_by_id() -> None:
        songs = app.api.song_detail([song_id])
        if not songs:
            app.error(t('找不到歌曲 {song_id}', song_id=song_id))
            return
        manager.download_many([songs[0]], songs[0].display())

    app.run_job(t('下载'), job_by_id)


def _download_song_by_index(app: Application, manager: DownloadManager,
                            idx: int) -> None:
    """下载当前列表里的第 N 首。"""
    songs, _from_results = song_context(app)
    if not songs:
        app.error(t('当前没有可下载的列表，先 search 或 play'))
        return
    if not 1 <= idx <= len(songs):
        app.error(t('序号超出范围（1-{_len_songs_}）', _len_songs_=len(songs)))
        return
    song = songs[idx - 1]
    app.busy = t('下载 {_song_name}…', _song_name=song.name)
    app.run_job(t('下载'),
                lambda: manager.download_many([song], song.display()))


def _download_by_keyword(app: Application, manager: DownloadManager,
                         keyword: str) -> None:
    """按关键词搜索并下载第一条结果。"""
    app.busy = t('搜索并下载「{keyword}」…', keyword=keyword)

    def job_by_keyword() -> None:
        res = app.api.search(keyword, "song", limit=1)
        if not res.items:
            app.error(t('没有搜到「{keyword}」', keyword=keyword))
            return
        manager.download_many([res.items[0]], res.items[0].display())

    app.run_job(t('下载'), job_by_keyword)


# download 的音质可选值（与 quality 命令保持一致）
DOWNLOAD_QUALITIES = ("lower", "standard", "higher", "exhigh", "hires",
                      "lossless")

_DOWNLOAD_USAGE = (
    t('download [目标] [-q <音质>] [-l] [--no-cover]\n  目标：省略=当前播放 · <序号> · all · <歌曲ID> · <关键词>\n        pl <序号|歌单ID> · al <序号|专辑ID> · dir [路径]'))


@command("download", t('下载歌曲 / 歌单 / 专辑（封面内嵌，歌词旁挂）'),
         _DOWNLOAD_USAGE,
         aliases=("dl", "下载"),
         subcmds=["current", "all", "pl", "al", "dir"],
         params=[
             (t('（省略）'), t('下载当前正在播放的歌曲')),
             ("current", t('同上，显式写法')),
             (t('<序号>'), t('下载当前列表（搜索结果 / 歌单 / 专辑 / 队列）中的第 N 首')),
             ("all", t('下载当前列表的全部歌曲；列表是已打开的歌单 / 专辑时落到同名子目录')),
             (t('<歌曲ID>'), t('大于 100000 的纯数字，按网易云歌曲 ID 下载单曲')),
             (t('<关键词>'), t('其余文本当作关键词：搜索单曲并下载第一条结果')),
             (t('pl <序号|歌单ID>'), t('下载整个歌单；省略参数则下载当前已打开的歌单')),
             (t('al <序号|专辑ID>'), t('下载整张专辑；省略参数则下载当前已打开的专辑')),
             (t('dir [路径]'), t('查看 / 修改下载目录；dir default 恢复默认')),
             (t('-q, --quality <音质>'),
              t('本次下载音质：lower / standard / higher / exhigh / hires / lossless；默认沿用播放音质（quality 命令的设置）')),
             ("-l, --lyric", t('同时下载歌词，旁挂为同名 .lrc（翻译 / 罗马音另存）')),
             ("--no-cover", t('不下载封面（默认会下载封面）')),         ],
         detail=[
             t('文件名形如「歌手 - 歌名.mp3」，已存在的同名文件自动跳过。'),
             t('服务端下发 NCM 加密容器时会自动解密，按真实音频内容输出 .mp3 / .flac。'),
             t('封面：mp3 写进 ID3v2 的 APIC 帧，flac 写进 PICTURE 元数据块；其它格式（m4a / aac / ogg / wav）不支持内嵌，改为旁挂同名 .jpg。'),
             t('歌词（-l）：旁挂 <文件名>.lrc；有翻译另存 .trans.lrc，有罗马音另存 .rom.lrc。'),
             t('歌单 / 专辑：全部歌曲落到 download/<歌单或专辑名>/ 子目录，并把歌单 / 专辑封面另存为同目录下的 .jpg / .png。'),
             t('子目录名会做 NTFS / ext4 兼容处理：去掉非法字符、规避 CON / PRN / COM1 等保留名、按字节裁剪长度。'),
             t('下载在后台任务里执行，不阻塞播放和界面；脚本模式下会等下载完成再退出。'),
         ],
         examples=[
             "download",
             "download -l",
             "download 3",
             "download all -q lossless",
             "download pl 3778678 --no-cover",
             "download al 260499608 -l",
             "download 186016",
             t('download 稻香'),
             "download dir ~/Music/ncm",
         ],
         notes=[
             t('选项可以出现在目标前后任意位置；-q 与 --quality=<值> 等价。'),
             t('音质只是偏好，实际以下发结果为准；不可用时自动逐级回退。'),
             t('受版权 / VIP 限制的歌曲可能只能下载试听片段，会给出提示。'),
             t('封面或歌词获取失败只给警告，不会让整首歌的下载失败。'),
         ],
         see_also=["quality", "play", "pl", "album", "list"])
def cmd_download(app: Application, args: List[str], raw: str) -> None:
    """download [目标] [-q <音质>] [-l] [--no-cover]

    这里只做三件事：解析选项 → 准备下载器 → 按目标分发；
    每种目标的实现都在下面那些小函数里（行为与拆分前逐字一致）。
    """
    parsed = _parse_download_options(app, args)
    if parsed is None:
        return
    quality, want_cover, want_lyric, rest = parsed

    if rest and rest[0].lower() in ("dir", "path", "folder", "directory",
                                    t('目录'), t('文件夹')):
        _download_dir_command(app, rest[1:])
        return

    manager = _make_download_manager(app, quality, want_cover, want_lyric)
    if manager is None:
        return

    if not rest:
        _download_current_song(app, manager)
        return

    token = rest[0].lower()
    if token in ("current", "song", "now", t('当前'), t('本曲')):
        _download_current_song(app, manager)
        return

    if token in ("all", t('全部'), "*", "queue", "list", t('队列')):
        _download_all_songs(app, manager)
        return

    if token in ("pl", "playlist", "playlists", t('歌单')):
        _download_playlist_command(app, manager, rest[1:])
        return

    if token in ("al", "album", "albums", t('专辑')):
        _download_album_command(app, manager, rest[1:])
        return

    if _big_id(rest[0]):
        _download_song_by_id(app, manager, int(rest[0]))
        return

    idx = _parse_pos(rest[0])
    if idx is not None:
        _download_song_by_index(app, manager, idx)
        return

    # 关键词：搜索并下载第一首
    keyword = " ".join(rest).strip()
    if not keyword:
        app.error(t('用法：') + _DOWNLOAD_USAGE)
        return
    _download_by_keyword(app, manager, keyword)
