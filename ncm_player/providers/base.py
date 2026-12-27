#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""音源抽象层：程序与「音乐服务」之间的边界。

以前 ``api.py`` 里的 ``NcmApi`` 直接封装网易云的端点，``models.py`` 里的
``Song`` / ``Playlist`` / ``Album`` 也直接对应网易云的响应结构，
``engine.py`` 直接依赖这两者 —— 想接第二个音源就得同时改
``api`` / ``models`` / ``engine`` 三处。

现在把「程序需要音乐服务提供什么」抽成 :class:`MusicProvider`：

* ``providers/base.py``     —— 接口定义（只描述能力，不含任何网易云细节）
* ``providers/netease.py``  —— 网易云实现（原来的 ``NcmApi``）
* ``providers/__init__.py`` —— 注册表与工厂

新增一个音源 = 写一个 :class:`MusicProvider` 子类 + 在注册表里登记，
上层（``engine`` / ``commands`` / ``ui`` / ``downloader``）一行都不用改。

接口里的返回值统一用 ``models`` 里的**领域模型**（Song / Playlist /
Album / LyricSheet / ResultSet）—— 各家服务的响应结构不同，
由各自的 Provider 负责翻译成同一套模型。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..models import Album, Artist, LyricSheet, Playlist, ResultSet, Song, SongMeta


class MusicProvider(ABC):
    """音源接口。

    实现者负责把「自己那家服务」的响应翻译成统一的领域模型，
    上层只认这里的接口，不认具体是哪家服务。
    """

    #: 提供方代号（注册表用的 key）
    name: str = "base"

    def __init__(self, cfg_dir: str = "") -> None:
        """实现方需要保存配置目录（Cookie、设备标识等）。"""
        self.cfg_dir = cfg_dir

    #: 面向用户的显示名
    label: str = "Music Provider"

    # -- 登录状态 ------------------------------------------------------
    @property
    @abstractmethod
    def logged_in(self) -> bool:
        """当前是否已登录。"""

    @abstractmethod
    def save_cookies(self) -> None:
        """把登录态持久化。"""

    @abstractmethod
    def logout(self) -> None:
        """退出登录并清空本地登录态。"""

    @abstractmethod
    def account(self) -> Dict[str, Any]:
        """账号信息（含 ``profile``）。"""

    # -- 搜索 ----------------------------------------------------------
    @abstractmethod
    def search(self, keyword: str, kind: str = "song", limit: int = 30,
               offset: int = 0) -> ResultSet:
        """按类型搜索。``kind`` 取值：song / artist / album / playlist / lyric。"""

    @abstractmethod
    def search_suggest(self, keyword: str) -> List[str]:
        """搜索建议词。"""

    # -- 歌曲 ----------------------------------------------------------
    @abstractmethod
    def song_detail(self, ids: Sequence[int]) -> List[Song]:
        """按 ID 批量取歌曲详情。"""

    @abstractmethod
    def song_urls(self, ids: Sequence[int], br: int = 320000) -> Dict[int, Dict[str, Any]]:
        """批量取播放地址。"""

    @abstractmethod
    def resolve_song_url(self, song: Song) -> Dict[str, Any]:
        """带音质回退的播放地址解析。"""

    @abstractmethod
    def lyric(self, song_id: int) -> LyricSheet:
        """解析后的歌词表。"""

    @abstractmethod
    def lyric_raw(self, song_id: int) -> Dict[str, str]:
        """歌词原文：``{"lrc": ..., "tlyric": ..., "romalrc": ...}``。"""

    @abstractmethod
    def cover_url(self, song: Song, size: int = 800) -> str:
        """封面图片地址。"""

    @abstractmethod
    def cover_bytes(self, url: str, timeout: float = 20.0) -> bytes:
        """封面图片字节。"""

    # -- 歌单 ----------------------------------------------------------
    @abstractmethod
    def playlist_meta(self, playlist_id: int) -> Dict[str, Any]:
        """歌单元信息。"""

    @abstractmethod
    def playlist_tracks(self, playlist_id: int, limit: int = 0,
                        offset: int = 0) -> Tuple[Dict[str, Any], List[Song]]:
        """歌单元信息 + 曲目。"""

    @abstractmethod
    def toplists(self) -> List[Playlist]:
        """排行榜列表。"""

    @abstractmethod
    def hot_categories(self) -> List[str]:
        """歌单分类。"""

    @abstractmethod
    def playlists_by_cat(self, cat: str = "全部", limit: int = 30,
                         offset: int = 0) -> ResultSet:
        """按分类取歌单。"""

    @abstractmethod
    def personalized_playlists(self, limit: int = 12) -> List[Playlist]:
        """推荐歌单。"""

    @abstractmethod
    def user_playlists(self, uid: int, limit: int = 100,
                       offset: int = 0) -> List[Playlist]:
        """用户创建的歌单。"""

    @abstractmethod
    def playlist_add_tracks(self, playlist_id: int,
                            song_ids: Sequence[int]) -> Dict[str, Any]:
        """把歌曲加入歌单。"""

    # -- 歌手 / 专辑 ---------------------------------------------------
    @abstractmethod
    def artist(self, artist_id: int) -> Tuple[Dict[str, Any], List[Song]]:
        """歌手信息 + 热门歌曲。"""

    @abstractmethod
    def artist_top_songs(self, artist_id: int, limit: int = 50) -> List[Song]:
        """歌手热门歌曲。"""

    @abstractmethod
    def album(self, album_id: int) -> Tuple[Dict[str, Any], List[Song]]:
        """专辑信息 + 曲目。"""

    # -- 推荐 ----------------------------------------------------------
    @abstractmethod
    def likelist(self, uid: int) -> List[int]:
        """红心歌曲 ID 列表。"""

    @abstractmethod
    def daily_songs(self) -> List[Song]:
        """每日推荐歌曲。"""

    @abstractmethod
    def daily_playlists(self) -> List[Playlist]:
        """每日推荐歌单。"""

    @abstractmethod
    def personal_fm(self) -> List[Song]:
        """私人 FM。"""

    @abstractmethod
    def fm_trash(self, song_id: int) -> None:
        """把 FM 里的歌标记为「不喜欢」。"""

    @abstractmethod
    def like(self, song_id: int, like: bool = True) -> None:
        """红心 / 取消红心。"""

    # -- 评论 ----------------------------------------------------------
    @abstractmethod
    def post_comment(self, song_id: int, content: str,
                     reply_to: Optional[int] = None) -> Dict[str, Any]:
        """发表评论或回复。"""

    @abstractmethod
    def comments(self, song_id: int, page_size: int = 20, page_no: int = 1,
                 cursor: str = "0", sort_type: int = 99) -> Dict[str, Any]:
        """评论列表（**分页靠 ``page_no`` + ``cursor``，不是 offset**）。

        返回归一化后的字典：

        * ``comments`` —— 这一页的评论（**不含**楼中楼回复）；
        * ``total``    —— 评论总数；
        * ``more``     —— 还有没有下一页；
        * ``cursor``   —— 下一页要传的游标（下一页必须 ``page_no + 1`` 且带上它）。
        """

    @abstractmethod
    def comment_floor(self, song_id: int, parent_comment_id: int,
                      limit: int = 20, time: int = -1) -> Dict[str, Any]:
        """楼中楼：某条评论下面的回复列表。

        分页靠 ``time`` 游标（上一页最后一条回复的时间戳），**不是 offset**。
        返回 ``{"comments", "total", "more", "time"}``。
        """

    @abstractmethod
    def like_comment(self, song_id: int, comment_id: int,
                     like: bool = True) -> None:
        """点赞 / 取消点赞一条评论（需登录）。"""

    # -- 登录 ----------------------------------------------------------
    @abstractmethod
    def qr_key(self) -> str:
        """扫码登录的钥匙。"""

    @abstractmethod
    def qr_check(self, key: str) -> Dict[str, Any]:
        """轮询扫码登录状态。"""

    @abstractmethod
    def login_cellphone(self, phone: str, password: str, captcha: str = "",
                        countrycode: str = "86") -> Dict[str, Any]:
        """手机号 + 密码 / 验证码登录。"""

    @abstractmethod
    def send_captcha(self, phone: str, ctcode: str = "86") -> Dict[str, Any]:
        """发送短信验证码。"""

    @abstractmethod
    def login_email(self, email: str, password: str) -> Dict[str, Any]:
        """邮箱 + 密码登录。"""

    # -- 可选能力（有则用，没有就跳过） ---------------------------------
    @property
    def credential_path(self) -> str:
        """凭证（Cookie / token）保存的位置；用于提示用户「登录状态存在哪」。"""
        return ""

    def resolve_download_info(self, song: Song, quality: str = "exhigh") -> Dict[str, Any]:
        """下载地址解析；默认退回到播放地址。"""
        return self.resolve_song_url(song)

    def import_cookie(self, token: str) -> Dict[str, Any]:
        """导入外部会话凭证（浏览器 Cookie 等）。

        默认不支持（抛 :class:`NotImplementedError`）——
        「凭证长什么样」各家服务不一样，只有实现方才知道。
        返回账号资料；失败时抛异常。
        """
        raise NotImplementedError(
            "%s 不支持导入 Cookie 凭证" % (self.label or self.name))

    def check_music(self, song_id: int, br: int = 999000) -> bool:
        """该歌曲当前是否可播放。"""
        info = self.song_urls([song_id], br=br).get(song_id)
        return bool(info and info.get("url"))

    def song_meta(self, song_id: int, budget: float = 0.0) -> SongMeta:
        """歌曲的附加信息（发布日期 / bpm / 曲风 / 播放次数等）。

        默认返回空信息 —— 不是每个音源都提供这些字段。
        实现方**不要抛异常**：取不到哪一项就留哪一项空。

        ``budget`` 是这次查询的**总时限**（秒）：
        ``<= 0`` 表示用实现方自己的默认值；
        ``> 0`` 则覆盖它 —— 前台 ``info`` 只等 5 秒，就该给这次请求 5 秒的预算，
        免得它在用户放弃之后还占着连接继续跑。
        """
        return SongMeta()

    def open_url(self, url: str, timeout: float = 30.0) -> Any:
        """打开一个下载直链（返回可读的响应对象）。"""
        raise NotImplementedError


__all__ = ["MusicProvider", "Album", "Artist"]
