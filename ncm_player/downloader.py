#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .audio import (
    AUDIO_EXTENSIONS,
    MAX_DOWNLOAD_BYTES,
    NCM_MAGIC,
    DownloadError,
    audio_format_from_head,
    download_format_hint,
    ensure_writable_dir,
    normalize_audio_format,
    sanitize_dirname,
    sanitize_filename,
)
from .client import ApiError
from .cover import COVER_EMBEDDABLE, embed_cover, image_format_from_head
from .decryptor import decrypt_ncm
from .i18n import list_sep, t
from .textwidth import human_size

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from .app import Application
    from .models import Song

# --------------------------------------------------------------------------
# 下载器：把歌曲保存成可直接播放的本地文件（NCM 自动解密）
# --------------------------------------------------------------------------

class DownloadManager:
    """下载单曲 / 歌单，负责格式识别、NCM 解密、封面与歌词落盘、文件命名。"""

    def __init__(self, app: "Application", directory: str,
                 quality: str = "exhigh", cover: bool = True,
                 lyric: bool = False):
        self.app = app
        self.api = app.api
        self.directory = directory
        self.quality = quality
        self.cover = cover            # 是否下载封面（能内嵌就内嵌，否则旁挂）
        self.lyric = lyric            # 是否下载歌词（旁挂 .lrc）
        self.success = 0
        self.skipped = 0
        self.failed = 0
        self.saved: List[str] = []

    # -- 文件命名 ------------------------------------------------------
    def _base_name(self, song: Song) -> str:
        artists = list_sep().join(a for a in song.artists if a)
        if artists:
            name = f"{artists} - {song.name}"
        else:
            name = song.name or t('歌曲 {_song_id}', _song_id=song.id)
        return sanitize_filename(name)

    def _find_existing(self, song: Song) -> Optional[str]:
        """按“歌手 - 歌名.扩展名”查找已下载的同名文件。"""
        base = self._base_name(song)
        for ext in AUDIO_EXTENSIONS:
            path = os.path.join(self.directory, f"{base}.{ext}")
            try:
                if os.path.isfile(path) and os.path.getsize(path) > 4096:
                    return path
            except OSError:
                pass
        return None

    def _target_path(self, song: Song, ext: str) -> str:
        ext = normalize_audio_format(ext) or "mp3"
        base = self._base_name(song)
        path = os.path.join(self.directory, f"{base}.{ext}")
        if not os.path.exists(path):
            return path
        try:
            if os.path.getsize(path) <= 4096:      # 覆盖上次失败的残缺文件
                return path
        except OSError:
            return path
        for i in range(2, 1000):
            cand = os.path.join(self.directory, f"{base} ({i}).{ext}")
            if not os.path.exists(cand):
                return cand
        raise DownloadError(t('同名文件过多，无法生成目标文件名'))

    # -- 下载 ----------------------------------------------------------
    def download(self, song: Song, index: int = 0,
                 total: int = 0) -> Optional[str]:
        """下载一首歌；已存在则跳过。失败抛 DownloadError。"""
        prefix = f"[{index}/{total}] " if total > 1 else ""
        existing = self._find_existing(song)
        if existing:
            self.skipped += 1
            self.app.info(t('{prefix}已存在，跳过：{_os_path_basename_existing_}', prefix=prefix, _os_path_basename_existing_=os.path.basename(existing)))
            return existing

        resolver = getattr(self.api, "resolve_download_info", None)
        info = resolver(song, self.quality) if callable(resolver) else {}
        if not info or not info.get("url"):
            # 兼容只实现播放地址解析的客户端（老版本 / 自定义后端）
            try:
                info = self.api.resolve_song_url(song)
            except Exception:
                info = {}
        if not info or not info.get("url"):
            raise DownloadError(t('没有可用的下载地址（版权 / VIP / 地区限制）'))

        trial_end = float(info.get("trial") or 0)
        trial_info = info.get("freeTrialInfo")
        if isinstance(trial_info, dict) and trial_info.get("end"):
            trial_end = max(trial_end, float(trial_info.get("end") or 0))
        if trial_end and song.duration_s and trial_end + 1 < song.duration_s:
            self.app.warn(t('{prefix}该歌曲仅能下载试听片段（{_int_trial_end_} 秒）', prefix=prefix, _int_trial_end_=int(trial_end)))

        self.app.busy = t('{prefix}下载 {_song_name}…', prefix=prefix, _song_name=song.name)
        fd, temp_path = tempfile.mkstemp(prefix=".ncm-dl-", suffix=".part",
                                         dir=self.directory)
        os.close(fd)
        size = 0
        try:
            resp = self.api.open_url(info["url"], timeout=30)
            try:
                try:
                    total_hint = int(resp.headers.get("Content-Length") or 0)
                except Exception:
                    total_hint = 0
                if total_hint > MAX_DOWNLOAD_BYTES:
                    raise DownloadError(t('文件超过下载上限'))
                last_update = 0.0
                with open(temp_path, "wb") as fh:
                    while True:
                        chunk = resp.read(64 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            raise DownloadError(t('文件超过下载上限'))
                        fh.write(chunk)
                        now = time.time()
                        if now - last_update >= 0.5:
                            last_update = now
                            pct = (f" {int(size * 100 / total_hint)}%"
                                   if total_hint else "")
                            self.app.busy = t('{prefix}下载 {_song_name}{pct}', prefix=prefix, _song_name=song.name, pct=pct)
            finally:
                resp.close()
            if size < 1024:
                raise DownloadError(t('下载内容过短'))
            target, _meta, ncm_cover = self._commit(song, temp_path, info)
            temp_path = ""              # 已改名，不需要再清理
        except DownloadError:
            raise
        except urllib.error.HTTPError as exc:
            raise DownloadError(t('音乐服务器返回 HTTP {_exc_code}', _exc_code=exc.code)) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise DownloadError(t('网络错误：{exc}', exc=exc)) from exc
        except OSError as exc:
            raise DownloadError(t('写入文件失败：{exc}', exc=exc)) from exc
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

        self.success += 1
        self.saved.append(target)
        self.app.ok(t('{prefix}已保存：{target}（{_human_size_os_path_getsize_target__}）', prefix=prefix, target=target, _human_size_os_path_getsize_target__=human_size(os.path.getsize(target))))
        if self.cover:
            self._attach_cover(song, target, prefix, ncm_cover)
        if self.lyric:
            self._attach_lyric(song, target, prefix)
        return target

    # -- 封面 ----------------------------------------------------------
    def _fetch_cover(self, song: Song, fallback: bytes = b"") -> bytes:
        """取封面图片字节：优先接口，失败用 NCM 内嵌封面兜底。"""
        getter = getattr(self.api, "cover_bytes", None)
        url_getter = getattr(self.api, "cover_url", None)
        if callable(url_getter) and callable(getter):
            try:
                data = getter(url_getter(song))
            except Exception:
                data = b""
            if data:
                return data
        return fallback or b""

    def _attach_cover(self, song: Song, target: str, prefix: str = "",
                      fallback: bytes = b"") -> None:
        """把封面写进音频文件；该格式不支持内嵌时改为旁挂图片。"""
        image = self._fetch_cover(song, fallback)
        if not image:
            self.app.warn(t('{prefix}没有取到封面：{_song_name}', prefix=prefix, _song_name=song.name))
            return
        fmt = normalize_audio_format(os.path.splitext(target)[1]) or ""
        if fmt in COVER_EMBEDDABLE and embed_cover(target, fmt, image):
            self.app.info(t('{prefix}封面已写入 {_os_path_basename_target_}', prefix=prefix, _os_path_basename_target_=os.path.basename(target)))
            return
        ext = image_format_from_head(image[:16]) or "jpeg"
        ext = "jpg" if ext == "jpeg" else ext
        path = os.path.splitext(target)[0] + "." + ext
        try:
            with open(path, "wb") as fh:
                fh.write(image)
        except OSError as exc:
            self.app.warn(t('{prefix}封面保存失败：{exc}', prefix=prefix, exc=exc))
            return
        note = "" if fmt in COVER_EMBEDDABLE else t('（{_fmt_upper__} 不支持内嵌封面）', _fmt_upper__=fmt.upper())
        self.app.info(t('{prefix}封面已旁挂：{_os_path_basename_path_}{note}', prefix=prefix, _os_path_basename_path_=os.path.basename(path), note=note))

    def save_cover_file(self, url: str, base_path: str, prefix: str = "") -> bool:
        """把一张封面（歌单 / 专辑）单独存成 jpg / png。"""
        getter = getattr(self.api, "cover_bytes", None)
        if not callable(getter) or not url:
            return False
        try:
            image = getter(url)
        except Exception:
            image = b""
        if not image:
            self.app.warn(t('{prefix}没有取到封面图片', prefix=prefix))
            return False
        ext = image_format_from_head(image[:16]) or "jpeg"
        ext = "jpg" if ext == "jpeg" else ext
        path = f"{base_path}.{ext}"
        try:
            with open(path, "wb") as fh:
                fh.write(image)
        except OSError as exc:
            self.app.warn(t('{prefix}封面保存失败：{exc}', prefix=prefix, exc=exc))
            return False
        self.app.info(t('{prefix}封面已保存：{_os_path_basename_path_}', prefix=prefix, _os_path_basename_path_=os.path.basename(path)))
        return True

    # -- 歌词 ----------------------------------------------------------
    def _attach_lyric(self, song: Song, target: str, prefix: str = "") -> None:
        """把歌词旁挂成 .lrc（翻译 / 罗马音另存）。"""
        getter = getattr(self.api, "lyric_raw", None)
        if not callable(getter):
            self.app.warn(t('{prefix}当前接口不支持歌词下载', prefix=prefix))
            return
        try:
            raw = getter(song.id) or {}
        except Exception as exc:
            self.app.warn(t('{prefix}歌词获取失败：{exc}', prefix=prefix, exc=exc))
            return
        base = os.path.splitext(target)[0]
        wrote = False
        for key, suffix in (("lrc", ".lrc"), ("tlyric", ".trans.lrc"),
                            ("romalrc", ".rom.lrc")):
            text = str(raw.get(key) or "").strip()
            if not text:
                continue
            try:
                with open(base + suffix, "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
            except OSError as exc:
                self.app.warn(t('{prefix}歌词保存失败：{exc}', prefix=prefix, exc=exc))
                return
            wrote = True
        if wrote:
            self.app.info(t('{prefix}歌词已保存：{_os_path_basename_base_}.lrc', prefix=prefix, _os_path_basename_base_=os.path.basename(base)))
        else:
            self.app.warn(t('{prefix}该歌曲没有歌词', prefix=prefix))

    def _commit(self, song: Song, temp_path: str,
                info: Dict[str, Any]) -> Tuple[str, Dict[str, Any], bytes]:
        """检测 NCM 并解密，按真实音频格式落盘。

        返回 (目标路径, NCM 元数据, NCM 内嵌封面字节)。

        解密走 :func:`ncm_player.decryptor.decrypt_ncm` —— 大文件会自动
        放到独立进程里做，不占主进程的 GIL，界面不会卡住。
        """
        with open(temp_path, "rb") as fh:
            head = fh.read(16)
        if head.startswith(NCM_MAGIC):
            dec_path = temp_path + ".dec"
            covers: List[bytes] = []
            try:
                meta = decrypt_ncm(temp_path, dec_path, cover_out=covers)
                with open(dec_path, "rb") as fh:
                    dec_head = fh.read(16)
                fmt = (audio_format_from_head(dec_head)
                       or normalize_audio_format(meta.get("format"))
                       or download_format_hint(info) or "mp3")
                target = self._target_path(song, fmt)
                os.replace(dec_path, target)
            finally:
                if os.path.exists(dec_path):
                    try:
                        os.remove(dec_path)
                    except OSError:
                        pass
            self.app.info(
                t('检测到 NCM 加密格式，已解密为 {_fmt_upper__}：{_os_path_basename_target_}', _fmt_upper__=fmt.upper(), _os_path_basename_target_=os.path.basename(target)))
            return target, meta, (covers[0] if covers else b"")

        fmt = (audio_format_from_head(head)
               or download_format_hint(info) or "mp3")
        target = self._target_path(song, fmt)
        os.replace(temp_path, target)
        return target, {}, b""

    # -- 批量下载 ------------------------------------------------------
    def download_many(self, songs: List[Song], title: str = "",
                      subdir: str = "", cover_url: str = "") -> None:
        """批量下载。subdir 非空时落到 download/<subdir>/ 子目录。

        cover_url 非空时把该歌单 / 专辑的封面另存到同一目录。
        """
        songs = [s for s in songs if s]
        if not songs:
            self.app.warn(t('没有可下载的歌曲'))
            return
        if subdir:
            self.directory = os.path.join(self.directory,
                                          sanitize_dirname(subdir))
        ensure_writable_dir(self.directory)
        label = f"「{title}」" if title else ""
        self.app.info(t('开始下载{label}：共 {_len_songs_} 首 → {_self_directory}', label=label, _len_songs_=len(songs), _self_directory=self.directory))
        if self.cover and cover_url:
            base = os.path.join(self.directory,
                                sanitize_dirname(title) if title else "cover")
            self.save_cover_file(cover_url, base)
        total = len(songs)
        for i, song in enumerate(songs, 1):
            try:
                self.download(song, i, total)
            except DownloadError as exc:
                self.failed += 1
                self.app.error(t('[{i}/{total}] 下载失败：{_song_display__}（{exc}）', i=i, total=total, _song_display__=song.display(), exc=exc))
            except ApiError as exc:
                self.failed += 1
                self.app.error(t('[{i}/{total}] 下载失败：{_song_display__}（{_exc_message}）', i=i, total=total, _song_display__=song.display(), _exc_message=exc.message))
            except Exception as exc:          # 单曲失败不中断整张歌单
                self.failed += 1
                self.app.error(t('[{i}/{total}] 下载失败：{_song_display__}（{exc}）', i=i, total=total, _song_display__=song.display(), exc=exc))
        if total > 1:
            self.app.ok(t('下载结束：成功 {_self_success}，跳过 {_self_skipped}，失败 {_self_failed}（目录：{_self_directory}）', _self_success=self.success, _self_skipped=self.skipped, _self_failed=self.failed, _self_directory=self.directory))
