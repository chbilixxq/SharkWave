#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import http.cookiejar
import json
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..audio import quality_ladder
from ..client import ApiError, NetEaseClient, NetworkError, friendly_code_message
from ..constants import API_HOST, QUALITY_LADDER, SEARCH_TYPES
from ..cover import MAX_COVER_BYTES, image_format_from_head
from ..crypto import md5_hex
from ..i18n import t
from ..models import Album, Artist, LyricSheet, Playlist, ResultSet, Song, SongMeta
from ..security import parse_cookie_token as _parse_cookie_token
from .base import MusicProvider

# --------------------------------------------------------------------------
# 网易云音乐 Provider
# --------------------------------------------------------------------------

#: 取「歌曲附加信息」时的单次请求超时（秒）。
#: 这几段数据是锦上添花，不值得让界面等太久 —— 超时就显示 ``--``。
META_TIMEOUT = 5.0

#: 取「歌曲附加信息」的**总**时限（秒）：三个接口加起来不超过这么久。
#: 免得网络抽风时一个 ``info`` 命令让人干等好几分钟。
META_TOTAL_TIMEOUT = 12.0


class NeteaseProvider(NetEaseClient, MusicProvider):
    """网易云音乐音源。

    实现 :class:`~ncm_player.providers.base.MusicProvider` 接口，
    并复用 :class:`~ncm_player.client.NetEaseClient` 的 Cookie / 双通道能力。
    """

    name = "netease"
    label = "网易云音乐"

    # -- 搜索 ----------------------------------------------------------
    def search(self, keyword: str, kind: str = "song", limit: int = 30,
               offset: int = 0) -> ResultSet:
        stype = SEARCH_TYPES.get(kind, 1)
        if kind == "song":
            res = self.request(
                "/api/cloudsearch/pc",
                {"s": keyword, "type": 1, "limit": limit, "offset": offset, "total": "true"},
            )
        else:
            res = self.request(
                "/api/search/get",
                {"s": keyword, "type": stype, "limit": limit, "offset": offset},
            )
        self.check(res, t('搜索失败'))
        result = res.get("result") or {}
        items: List[Any] = []
        total = int(result.get("songCount") or result.get("artistCount")
                    or result.get("albumCount") or result.get("playlistCount")
                    or result.get("resultCount") or 0)
        if kind == "song":
            items = [Song.from_api(s) for s in (result.get("songs") or [])]
        elif kind == "artist":
            items = [Artist.from_api(a) for a in (result.get("artists") or [])]
        elif kind == "album":
            items = [Album.from_api(a) for a in (result.get("albums") or [])]
        elif kind == "playlist":
            items = [Playlist.from_api(p) for p in (result.get("playlists") or [])]
        elif kind == "lyric":
            raw_items = (result.get("songs") or [])
            items = [Song.from_api(s) for s in raw_items]
        return ResultSet(kind=kind, items=items, total=total,
                         offset=offset, page=offset // max(1, limit) + 1,
                         page_size=limit, query=keyword)

    def search_suggest(self, keyword: str) -> List[str]:
        try:
            res = self.request("/api/search/suggest/web", {"s": keyword}, weapi=True)
            result = res.get("result") or {}
            out = [str(x.get("keyword") or "") for x in (result.get("allMatch") or [])]
            return [x for x in out if x]
        except Exception:
            return []

    # -- 歌曲 ----------------------------------------------------------
    def song_detail(self, ids: Sequence[int]) -> List[Song]:
        songs: List[Song] = []
        ids = [int(i) for i in ids if i]
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            payload = "[" + ",".join(json.dumps({"id": x}) for x in chunk) + "]"
            res = self.request("/api/v3/song/detail", {"c": payload}, weapi=True)
            self.check(res, t('获取歌曲详情失败'))
            songs.extend(Song.from_api(s) for s in (res.get("songs") or []))
        order = {sid: i for i, sid in enumerate(ids)}
        songs.sort(key=lambda s: order.get(s.id, 1 << 30))
        return songs

    def song_urls(self, ids: Sequence[int], br: int = 320000) -> Dict[int, Dict[str, Any]]:
        """批量获取播放地址，返回 {id: info}。"""
        if not ids:
            return {}
        payload = json.dumps([str(i) for i in ids])
        res = self.request(
            "/api/song/enhance/player/url",
            {"ids": payload, "br": int(br)},
        )
        self.check(res, t('获取播放链接失败'))
        out: Dict[int, Dict[str, Any]] = {}
        for item in (res.get("data") or []):
            if isinstance(item, dict) and item.get("id"):
                out[int(item["id"])] = item
        return out

    def resolve_song_url(self, song: Song) -> Dict[str, Any]:
        """带音质回退的播放地址解析（服务端按账号权限下发实际可用音质）。"""
        for _name, br in QUALITY_LADDER:
            info = self.song_urls([song.id], br=br).get(song.id)
            if info and info.get("url"):
                return info
        return {}

    def song_download_url(self, song_id: int, br: int = 320000) -> Dict[str, Any]:
        """官方下载接口；部分歌曲/账号不可用，失败返回空字典。"""
        try:
            res = self.request(
                "/api/song/enhance/download/url",
                {"id": int(song_id), "br": int(br)},
            )
            if res.get("code") not in (200, None):
                return {}
            data = res.get("data")
            return data if isinstance(data, dict) else {}
        except ApiError:
            return {}

    def resolve_download_info(self, song: Song, quality: str = "exhigh") -> Dict[str, Any]:
        """解析下载地址：优先播放地址（稳定），再试官方下载接口，按音质回退。"""
        fallback: Dict[str, Any] = {}
        for _name, br in quality_ladder(quality):
            try:
                info = self.song_urls([song.id], br=br).get(song.id) or {}
            except ApiError:
                info = {}
            if info.get("url"):
                return info
            if info and not fallback:
                fallback = dict(info)
        # 某些账号下播放接口不给地址，但官方下载接口可用
        for _name, br in quality_ladder(quality):
            info = self.song_download_url(song.id, br)
            if info.get("url"):
                return info
            if info and not fallback:
                fallback = dict(info)
        return fallback

    def check_music(self, song_id: int, br: int = 999000) -> bool:
        info = self.song_urls([song_id], br=br).get(song_id)
        return bool(info and info.get("url"))

    # -- 歌曲附加信息 --------------------------------------------------
    def song_meta(self, song_id: int, budget: float = 0.0) -> SongMeta:
        """取歌曲的附加信息：发布日期 / bpm / 曲风 / 播放次数。

        三段数据来自三个不同的接口：

        * 发布日期 —— ``/api/v3/song/detail`` 的 ``publishTime``；
          歌曲本身没有（0）时回退到所属专辑的发行时间。
        * bpm / 曲风 / 语种 / 推荐标签 / 播放次数 ——
          ``/api/song/play/about/block/page``（即网易云「歌曲详情」页）。

        任何一段失败都只丢对应字段，**绝不抛异常** ——
        界面上把缺的项显示成 ``--`` 即可，不该因为一个字段卡住整个页面。

        ``budget``（秒）是这次查询的**总时限**：``<= 0`` 用
        :data:`META_TOTAL_TIMEOUT`（后台预取走这条），
        ``> 0`` 则覆盖它（前台 ``info`` 只等 5 秒，就只给 5 秒）。
        """
        total = float(budget) if budget and budget > 0 else META_TOTAL_TIMEOUT
        meta = SongMeta()
        try:
            sid = int(song_id)
        except (TypeError, ValueError):
            return meta
        if sid <= 0:
            return meta
        deadline = time.monotonic() + total
        album_id = self._song_publish_info(sid, meta, deadline)
        if not meta.publish_time and album_id:
            self._album_publish_info(album_id, meta, deadline)
        self._song_about_info(sid, meta, deadline)
        return meta

    def _song_publish_info(self, song_id: int, meta: SongMeta,
                           deadline: float) -> int:
        """取歌曲首发时间与所属专辑 ID。返回专辑 ID（取不到为 0）。"""
        try:
            payload = json.dumps([{"id": song_id}])
            res = self.request("/api/v3/song/detail", {"c": payload}, weapi=True,
                               timeout=self._meta_timeout(deadline), retries=0)
            self.check(res, t('获取歌曲详情失败'))
        except Exception:      # noqa: BLE001 —— 附加信息取不到不影响其它字段
            return 0
        songs = res.get("songs") or []
        if not songs or not isinstance(songs[0], dict):
            return 0
        raw = songs[0]
        try:
            meta.publish_time = int(raw.get("publishTime") or 0)
        except (TypeError, ValueError):
            meta.publish_time = 0
        album = raw.get("al") or {}
        try:
            return int(album.get("id") or 0)
        except (TypeError, ValueError):
            return 0

    def _album_publish_info(self, album_id: int, meta: SongMeta,
                            deadline: float) -> None:
        """歌曲没有首发时间时，回退取专辑的发行时间。"""
        try:
            res = self.request("/api/v1/album/%d" % int(album_id), weapi=True,
                               timeout=self._meta_timeout(deadline), retries=0)
            self.check(res, t('获取专辑信息失败'))
        except Exception:      # noqa: BLE001 —— 回退失败就当没有日期
            return
        album = res.get("album") or {}
        try:
            meta.album_publish_time = int(album.get("publishTime") or 0)
        except (TypeError, ValueError):
            meta.album_publish_time = 0
        meta.publish_from_album = meta.album_publish_time > 0

    def _song_about_info(self, song_id: int, meta: SongMeta,
                         deadline: float) -> None:
        """取「歌曲详情」页的数据：bpm / 曲风 / 语种 / 标签 / 播放次数。"""
        try:
            res = self.request("/api/song/play/about/block/page",
                               {"songId": int(song_id), "type": 0},
                               timeout=self._meta_timeout(deadline), retries=0)
            self.check(res, t('获取歌曲信息失败'))
        except Exception:      # noqa: BLE001 —— 取不到就显示 --
            return
        data = res.get("data") or {}
        if not isinstance(data, dict):
            return
        for block in data.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            for creative in block.get("creatives") or []:
                if not isinstance(creative, dict):
                    continue
                self._parse_creative(creative, meta)

    @staticmethod
    def _meta_timeout(deadline: float) -> float:
        """这一次请求还能等多久（秒）。

        剩下的时间不够就直接给 1 秒 —— 与其卡着不动，不如让这一项空着。
        """
        left = deadline - time.monotonic()
        if left <= 0:
            return 1.0
        return max(1.0, min(META_TIMEOUT, left))

    @staticmethod
    def _parse_creative(creative: Dict[str, Any], meta: SongMeta) -> None:
        """解析「歌曲详情」页里的一个 creative（bpm / 曲风 / 回忆坐标……）。"""
        ctype = str(creative.get("creativeType") or "")
        if ctype == "songTag":
            meta.genres.extend(NeteaseProvider._creative_titles(
                creative.get("resources")))
        elif ctype == "songBizTag":
            meta.tags.extend(NeteaseProvider._creative_titles(
                creative.get("resources")))
        elif ctype == "bpm":
            try:
                meta.bpm = int(NeteaseProvider._creative_text(creative))
            except (TypeError, ValueError):
                meta.bpm = 0
        elif ctype == "language":
            meta.language = NeteaseProvider._creative_text(creative)
        elif ctype == "memoryGrid":
            for res in creative.get("resources") or []:
                if not isinstance(res, dict):
                    continue
                ext = res.get("resourceExt") or {}
                rtype = str(res.get("resourceType") or "")
                if rtype == "FIRST_LISTEN":
                    dto = ext.get("musicFirstListenDto") or {}
                    meta.first_listen = str(dto.get("date") or "").strip()
                elif rtype == "TOTAL_PLAY":
                    dto = ext.get("musicTotalPlayDto") or {}
                    try:
                        meta.play_count = int(dto.get("playCount") or 0)
                    except (TypeError, ValueError):
                        meta.play_count = 0

    @staticmethod
    def _creative_titles(resources: Any) -> List[str]:
        """取一组 resource 的标题（接口有时给字符串、有时给列表）。"""
        out: List[str] = []
        for res in resources or []:
            if not isinstance(res, dict):
                continue
            ui = res.get("uiElement") or {}
            main = ui.get("mainTitle") or {}
            title = main.get("title")
            if isinstance(title, str):
                out.append(title.strip())
            elif isinstance(title, list):
                for item in title:
                    if isinstance(item, str) and item.strip():
                        out.append(item.strip())
        return [x for x in out if x]

    @staticmethod
    def _creative_text(creative: Dict[str, Any]) -> str:
        """取一个 creative 的文本（``uiElement.textLinks[0].text``）。"""
        ui = creative.get("uiElement") or {}
        for link in ui.get("textLinks") or []:
            if not isinstance(link, dict):
                continue
            text = str(link.get("text") or "").strip()
            if text:
                return text
        return ""

    # -- 歌词 ----------------------------------------------------------
    def lyric_raw(self, song_id: int) -> Dict[str, str]:
        """返回歌词原文：{"lrc": ..., "tlyric": ..., "romalrc": ...}。"""
        try:
            res = self.request(
                "/api/song/lyric",
                {"id": song_id, "tv": -1, "lv": -1, "rv": -1, "kv": -1,
                 "_nmclfl": 1},
            )
        except ApiError:
            return {}
        if res.get("code") not in (200, None):
            return {}
        return {
            "lrc": str(((res.get("lrc") or {}).get("lyric")) or ""),
            "tlyric": str(((res.get("tlyric") or {}).get("lyric")) or ""),
            "romalrc": str(((res.get("romalrc") or {}).get("lyric")) or ""),
        }

    def lyric(self, song_id: int) -> LyricSheet:
        raw = self.lyric_raw(song_id)
        return LyricSheet.build(raw.get("lrc", ""), raw.get("tlyric", ""),
                                raw.get("romalrc", ""))

    # -- 封面 ----------------------------------------------------------
    def cover_url(self, song: Song, size: int = 800) -> str:
        """歌曲封面地址；歌曲上没带时按专辑 ID 兜底查一次。"""
        url = str(getattr(song, "cover", "") or "").strip()
        if not url and song.album_id:
            try:
                info, _songs = self.album(int(song.album_id))
            except ApiError:
                info = {}
            url = str(info.get("picUrl") or "").strip()
        if not url:
            return ""
        if size and "param=" not in url:
            url = f"{url}{'&' if '?' in url else '?'}param={size}y{size}"
        return url

    def cover_bytes(self, url: str, timeout: float = 20.0) -> bytes:
        """下载封面图片字节；失败返回空串。"""
        if not url:
            return b""
        try:
            data = self.get(url, timeout=timeout)
        except Exception:
            return b""
        if not data or len(data) > MAX_COVER_BYTES:
            return b""
        return data if image_format_from_head(data[:16]) else b""

    # -- 歌单 ----------------------------------------------------------
    def playlist_meta(self, playlist_id: int) -> Dict[str, Any]:
        res = self.request("/api/v6/playlist/detail",
                           {"id": playlist_id, "n": 100000, "s": 8})
        self.check(res, t('获取歌单详情失败'))
        pl = res.get("playlist") or {}
        return pl

    def playlist_tracks(self, playlist_id: int, limit: int = 0,
                        offset: int = 0) -> Tuple[Dict[str, Any], List[Song]]:
        pl = self.playlist_meta(playlist_id)
        track_ids = [int(t.get("id") or 0) for t in (pl.get("trackIds") or [])]
        track_ids = [x for x in track_ids if x]
        if limit:
            track_ids = track_ids[offset:offset + limit]
        else:
            track_ids = track_ids[offset:]
        songs = self.song_detail(track_ids) if track_ids else []
        return pl, songs

    def toplists(self) -> List[Playlist]:
        res = self.request("/api/toplist", {}, weapi=True)
        self.check(res, t('获取排行榜失败'))
        out = []
        for raw in (res.get("list") or []):
            pl = Playlist.from_api(raw)
            pl.update_frequency = str(raw.get("updateFrequency") or "")
            pl.track_count = int(raw.get("trackCount") or 0)
            out.append(pl)
        return out

    def hot_categories(self) -> List[str]:
        res = self.request("/api/playlist/hot", {}, method="GET")
        hots = ((res.get("result") or {}).get("hots")) or []
        return [str(h.get("name") or "") for h in hots if h.get("name")]

    def playlists_by_cat(self, cat: str = t('全部'), limit: int = 30,
                         offset: int = 0) -> ResultSet:
        res = self.request("/api/playlist/list", {
            "cat": cat, "limit": limit, "offset": offset, "total": "true",
        }, method="GET")
        self.check(res, t('获取歌单失败'))
        items = [Playlist.from_api(p) for p in (res.get("playlists") or [])]
        return ResultSet(kind="playlist", items=items,
                         total=int(res.get("total") or 0), offset=offset,
                         page=offset // max(1, limit) + 1, page_size=limit,
                         query=cat)

    def personalized_playlists(self, limit: int = 12) -> List[Playlist]:
        res = self.request("/api/personalized/playlist",
                           {"limit": limit, "total": "true", "n": limit}, weapi=True)
        self.check(res, t('获取推荐歌单失败'))
        return [Playlist.from_api(p) for p in (res.get("result") or [])]

    # -- 歌手 / 专辑 ---------------------------------------------------
    def artist(self, artist_id: int) -> Tuple[Dict[str, Any], List[Song]]:
        res = self.request(f"/api/artist/{artist_id}", {}, method="GET")
        self.check(res, t('获取歌手信息失败'))
        info = res.get("artist") or {}
        songs = [Song.from_api(s) for s in (res.get("hotSongs") or [])]
        return info, songs

    def artist_top_songs(self, artist_id: int, limit: int = 50) -> List[Song]:
        res = self.request("/api/artist/top/song", {"id": artist_id, "limit": limit},
                           method="GET")
        self.check(res, t('获取歌手热门歌曲失败'))
        return [Song.from_api(s) for s in (res.get("songs") or [])]

    def album(self, album_id: int) -> Tuple[Dict[str, Any], List[Song]]:
        res = self.request(f"/api/v1/album/{album_id}", {}, weapi=True)
        self.check(res, t('获取专辑信息失败'))
        info = res.get("album") or {}
        songs = [Song.from_api(s) for s in (res.get("songs") or [])]
        return info, songs

    # -- 账号 ----------------------------------------------------------
    def account(self) -> Dict[str, Any]:
        res = self.request("/api/nuser/account/get", {}, weapi=True)
        self.check(res, t('获取账号信息失败'))
        return res

    @property
    def credential_path(self) -> str:
        return self.cookie_path

    def import_cookie(self, token: str) -> Dict[str, Any]:
        """导入浏览器里的网易云 Cookie（MUSIC_U，可选 __csrf）。

        「凭证长什么样、放在哪个域」是网易云特有的，所以这段逻辑归提供方，
        上层的 ``login cookie`` 命令只负责拿到字符串再转过来。
        """
        music_u, csrf = _parse_cookie_token(token)
        if not music_u:
            raise ApiError(t('未在其中找到 MUSIC_U，请复制它的值后重试'), None)

        backup = list(self.jar)

        def _restore() -> None:
            for c in list(self.jar):
                try:
                    self.jar.clear(c.domain, c.path, c.name)
                except Exception:
                    pass
            for c in backup:
                self.jar.set_cookie(c)

        def _apply(value: str) -> Optional[Dict[str, Any]]:
            for c in list(self.jar):
                if c.name in ("MUSIC_U", "__csrf"):
                    try:
                        self.jar.clear(c.domain, c.path, c.name)
                    except Exception:
                        pass
            self.jar.set_cookie(http.cookiejar.Cookie(
                version=0, name="MUSIC_U", value=value, port=None,
                port_specified=False, domain=".music.163.com",
                domain_specified=True, domain_initial_dot=True, path="/",
                path_specified=True, secure=False, expires=None, discard=True,
                comment=None, comment_url=None, rest={}, rfc2109=False))
            if csrf:
                self.jar.set_cookie(http.cookiejar.Cookie(
                    version=0, name="__csrf", value=csrf, port=None,
                    port_specified=False, domain=".music.163.com",
                    domain_specified=True, domain_initial_dot=True, path="/",
                    path_specified=True, secure=False, expires=None, discard=True,
                    comment=None, comment_url=None, rest={}, rfc2109=False))
            try:
                data = self.account()
            except NetworkError:
                # 网络故障：服务端压根没应答，跟凭证**无关**。
                # 以前这里 `except Exception: return None` 把网络抖动
                # 和「服务端说凭证无效」混成了一回事，于是用户看到的是
                # 「Cookie 未生效」——他以为凭证坏了，就一遍遍重新登录（P3-20）。
                # 这里让网络错误往上抛，命令层会明确显示「网络错误」。
                raise
            except ApiError:
                # 服务端给了业务应答（未登录 / 凭证无效）→ 凭证确实没生效
                return None
            return (data.get("profile") or {}) or None

        try:
            profile = _apply(music_u)
            if profile is None and "%" not in music_u:
                # 浏览器开发者工具里看到的是解码值，直接发可能不被接受 → 再试 URL 编码
                import urllib.parse
                profile = _apply(urllib.parse.quote(music_u, safe=""))
        except NetworkError:
            # 网络故障：把原来的 Cookie 放回去，别让一次失败的网络抖动
            # 把用户**已经登录好的状态**顶掉
            _restore()
            raise
        if profile is None:
            _restore()
            raise ApiError(t(
                'Cookie 未生效：请确认复制的是 music.163.com 域下、未过期的 '
                'MUSIC_U（网页版登录后 F12 → 应用/存储 → Cookie）'), None)
        self.save_cookies()
        return profile

    def user_playlists(self, uid: int, limit: int = 100,
                       offset: int = 0) -> List[Playlist]:
        res = self.request("/api/user/playlist", {
            "uid": uid, "limit": limit, "offset": offset, "includeVideo": "true",
        }, weapi=True)
        self.check(res, t('获取用户歌单失败'))
        return [Playlist.from_api(p) for p in (res.get("playlist") or [])]

    def playlist_add_tracks(self, playlist_id: int,
                            song_ids: Sequence[int]) -> Dict[str, Any]:
        """把歌曲加入歌单（需要登录，且只能改自己创建的歌单）。

        对应接口 ``/api/playlist/manipulate/tracks``（weapi 通道）。
        ``trackIds`` 必须是 JSON 数组字符串，例如 ``"[1357375695]"``；
        用旧接口常见的 ``tracks`` 参数会被服务端判为参数错误。

        错误码语义（与登录场景的通用提示不同，这里单独给出文案）：
        502 歌单里已有该歌曲 · 404 歌单不存在或无权限 · 400 歌曲已下架。
        """
        ids = [int(x) for x in song_ids]
        if not ids:
            raise ApiError(t('没有要添加的歌曲'))
        res = self.request(
            "/api/playlist/manipulate/tracks",
            {"op": "add", "pid": int(playlist_id),
             "trackIds": json.dumps(ids), "imme": "true"},
            weapi=True,
        )
        code = res.get("code")
        if code == 200:
            return res
        if code == 502:
            raise ApiError(t('歌单里已经有这首歌了'), code)
        if code == 404:
            raise ApiError(t('歌单不存在，或你没有权限修改它'), code)
        if code == 400:
            raise ApiError(t('这首歌已下架，无法收藏'), code)
        self.check(res, t('加入歌单失败'))
        return res

    def likelist(self, uid: int) -> List[int]:
        res = self.request("/api/song/like/get", {"uid": uid}, weapi=True)
        if res.get("code") != 200:
            return []
        return [int(x) for x in (res.get("ids") or [])]

    # -- 每日推荐 / 私人 FM -------------------------------------------
    def daily_songs(self) -> List[Song]:
        res = self.request("/api/v3/discovery/recommend/songs", {}, weapi=True)
        self.check(res, t('获取每日推荐失败'))
        data = res.get("data") or {}
        return [Song.from_api(s) for s in (data.get("dailySongs") or [])]

    def daily_playlists(self) -> List[Playlist]:
        res = self.request("/api/v1/discovery/recommend/resource", {}, weapi=True)
        self.check(res, t('获取每日推荐歌单失败'))
        return [Playlist.from_api(p) for p in (res.get("recommend") or [])]

    def personal_fm(self) -> List[Song]:
        res = self.request("/api/v1/radio/get", {}, weapi=True)
        self.check(res, t('获取私人 FM 失败'))
        return [Song.from_api(s) for s in (res.get("data") or [])]

    def fm_trash(self, song_id: int) -> None:
        res = self.request("/api/radio/trash/add",
                           {"songId": song_id, "alg": "RT", "time": 25}, weapi=True)
        if res.get("code") != 200:
            raise ApiError(friendly_code_message(res.get("code"), str(res.get("msg") or "")),
                           res.get("code"))

    # -- 红心 / 评论 ---------------------------------------------------
    def like(self, song_id: int, like: bool = True) -> None:
        res = self.request("/api/radio/like", {
            "alg": "itembased", "trackId": song_id, "like": "true" if like else "false",
            "time": "3",
        }, weapi=True)
        if res.get("code") != 200:
            raise ApiError(friendly_code_message(res.get("code"), str(res.get("msg") or "")),
                           res.get("code"))

    def post_comment(self, song_id: int, content: str,
                     reply_to: Optional[int] = None) -> Dict[str, Any]:
        """发表（或回复）歌曲评论：weapi /api/resource/comments/add|reply。"""
        path = ("/api/resource/comments/reply" if reply_to
                else "/api/resource/comments/add")
        data: Dict[str, Any] = {
            "threadId": f"R_SO_4_{song_id}",
            "content": content,
        }
        if reply_to:
            data["commentId"] = reply_to
        return self.request(path, data, weapi=True, retries=0)

    def comments(self, song_id: int, page_size: int = 20, page_no: int = 1,
                 cursor: str = "0", sort_type: int = 99) -> Dict[str, Any]:
        """评论列表（v2）。

        以前走 v1（``/api/v1/resource/comments/R_SO_4_{id}``），实测有两个硬伤：

        * ``replyCount`` **恒为 ``None``** —— 界面那句「回复N」从来没显示过（P3-35）；
        * 楼中楼回复**混进主列表**（``parentCommentId != 0``），被当成普通评论渲染（P3-36）。

        v2（``/api/v2/resource/comments``）两样都正常，且 ``replyCount`` 与楼中楼
        ``totalCount`` 对得上。

        **分页不是 offset**：必须 ``pageNo`` 递增 **并** 传上一页返回的 ``cursor``。
        实测只传 ``cursor``（``pageNo`` 不动）会原样重复上一页；
        只传 ``pageNo``（``cursor`` 留 ``"0"``）会拿到 93 条且 ``hasMore=False``。
        """
        # 评论接口较容易被限流：只重试 1 次，失败快速返回让用户用 l/r 重试
        res = self.request("/api/v2/resource/comments", {
            "threadId": f"R_SO_4_{song_id}",
            "pageNo": int(page_no),
            "pageSize": int(page_size),
            "cursor": str(cursor),
            "sortType": int(sort_type),
            "showInner": True,
        }, weapi=False, retries=1)
        self.check(res, t('获取评论失败'))
        data = res.get("data") or {}
        return {
            "comments": list(data.get("comments") or []),
            "total": int(data.get("totalCount") or 0),
            "more": bool(data.get("hasMore")),
            "cursor": str(data.get("cursor") or ""),
        }

    def comment_floor(self, song_id: int, parent_comment_id: int,
                      limit: int = 20, time: int = -1) -> Dict[str, Any]:
        """楼中楼回复列表（v2 优先、v1 兜底）。

        **为什么不能只用 v1**：实测 ``/api/resource/comment/floor/get`` 对某些父评论
        直接返回 ``code=400 参数错误``（回复数三万多那条），v2 两种情况都正常。

        分页用 ``time`` 游标：下一页传响应里的 ``data.time``
        （实测与「最后一条回复的 ``time``」等价，翻页零重复）。
        """
        payload = {
            "parentCommentId": int(parent_comment_id),
            "threadId": f"R_SO_4_{song_id}",
            "time": int(time),
            "limit": int(limit),
        }
        res: Optional[Dict[str, Any]] = None
        for path in ("/api/v2/resource/comment/floor/get",
                     "/api/resource/comment/floor/get"):
            try:
                got = self.request(path, dict(payload), weapi=True, retries=1)
            except ApiError:
                got = None
            if isinstance(got, dict) and got.get("code") == 200:
                res = got
                break
            if res is None:
                res = got if isinstance(got, dict) else None
        if not isinstance(res, dict):
            raise ApiError(t('获取回复失败'), None)
        self.check(res, t('获取回复失败'))
        data = res.get("data") or {}
        return {
            "comments": list(data.get("comments") or []),
            "total": int(data.get("totalCount") or 0),
            "more": bool(data.get("hasMore")),
            "time": int(data.get("time") or 0),
        }

    def like_comment(self, song_id: int, comment_id: int,
                     like: bool = True) -> None:
        """点赞 / 取消点赞一条评论（需登录）。

        **``code=200`` 不代表成功**：实测拿一个不存在的评论 ID 去点赞，
        服务端返回的是 ``code=200`` + ``msg='nexist'``（未登录才会是 301）。
        所以除了 ``code``，还要看 ``msg`` / ``message`` 里有没有内容。
        """
        path = "/api/v1/comment/like" if like else "/api/v1/comment/unlike"
        res = self.request(path, {
            "threadId": f"R_SO_4_{song_id}",
            "commentId": int(comment_id),
        }, weapi=True, retries=0)
        if res.get("code") != 200:
            self.check(res, t('点赞失败'))
        msg = str(res.get("message") or res.get("msg") or "").strip()
        if msg:
            raise ApiError(
                friendly_code_message(res.get("code"), msg) or t('点赞失败'),
                res.get("code"))

    # -- 登录 / 登出 ---------------------------------------------------
    def qr_key(self) -> str:
        res = self.request("/api/login/qrcode/unikey", {"type": 3}, weapi=True)
        self.check(res, t('获取扫码登录钥匙失败'))
        return str(res.get("unikey") or "")

    def qr_check(self, key: str) -> Dict[str, Any]:
        res = self.request("/api/login/qrcode/client/login",
                           {"key": key, "type": 3}, weapi=True, retries=0)
        return res

    @staticmethod
    def qr_url(key: str) -> str:
        return f"{API_HOST}/login?codekey={key}"

    def login_cellphone(self, phone: str, password: str,
                        captcha: str = "",
                        countrycode: str = "86") -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "type": "1",
            "https": "true",
            "phone": phone,
            "countrycode": countrycode,
            "rememberLogin": "true",
        }
        if captcha:
            data["captcha"] = captcha
        else:
            data["password"] = md5_hex(password)
        res = self.request("/api/w/login/cellphone", data, weapi=True, retries=0)
        if res.get("code") == 200:
            self.save_cookies()
        return res

    def send_captcha(self, phone: str, ctcode: str = "86") -> Dict[str, Any]:
        """发送短信验证码（weapi /api/sms/captcha/sent）。"""
        return self.request("/api/sms/captcha/sent", {
            "ctcode": ctcode, "cellphone": phone,
        }, weapi=True, retries=0)

    def login_email(self, email: str, password: str) -> Dict[str, Any]:
        data = {
            "type": "0",
            "https": "true",
            "username": email,
            "password": md5_hex(password),
            "rememberLogin": "true",
        }
        res = self.request("/api/w/login", data, weapi=True, retries=0)
        if res.get("code") == 200:
            self.save_cookies()
        return res

    def logout(self) -> None:
        try:
            self.request("/api/logout", {}, weapi=True, retries=0)
        except Exception:
            pass
        for cookie in list(self.jar):
            self.jar.clear(cookie.domain, cookie.path, cookie.name)
        self.save_cookies()
