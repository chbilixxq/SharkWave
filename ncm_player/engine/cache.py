#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地缓存：直连播放失败时把歌曲下下来再播，并定期清理。

从 ``engine.py`` 里独立出来的一块 —— 它只管缓存目录与缓存文件，
不碰播放内核与队列。
"""
from __future__ import annotations

import os
import urllib.parse
from typing import Any, Callable, Dict, Optional

from ..models import Song
from ..util import ensure_dir

#: 单曲缓存上限
CACHE_LIMIT_BYTES = 80 * 1024 * 1024

#: 缓存里最多保留多少个文件
CACHE_KEEP = 30

_AUDIO_EXTS = (".mp3", ".flac", ".aac", ".m4a", ".ogg", ".wav")


class SongCache:
    """本地歌曲缓存。"""

    def __init__(self, cfg_dir: str):
        self.cfg_dir = cfg_dir

    @property
    def directory(self) -> str:
        return ensure_dir(os.path.join(self.cfg_dir, "cache"))

    @staticmethod
    def ext_for(url: str, kind: str = "") -> str:
        """按接口返回的格式 / URL 后缀猜扩展名。"""
        if kind in ("mp3", "flac", "aac", "m4a", "ogg", "wav"):
            return "." + kind
        path = urllib.parse.urlparse(url).path
        ext = os.path.splitext(path)[1].lower()
        return ext if ext in _AUDIO_EXTS else ".mp3"

    def target_for(self, song: Song, info: Dict[str, Any]) -> str:
        ext = self.ext_for(str(info.get("url") or ""), str(info.get("type") or ""))
        return os.path.join(self.directory, f"{song.id}{ext}")

    def fetch(self, song: Song, info: Dict[str, Any],
              download: Callable[[str], None]) -> Optional[str]:
        """确保这首歌在本地缓存里，返回本地路径（失败返回 None）。

        ``download`` 负责把音频写到给定的临时路径（由调用方实现，
        这样缓存模块不依赖具体的 HTTP 客户端）。
        """
        target = self.target_for(song, info)
        try:
            if os.path.exists(target) and os.path.getsize(target) > 4096:
                return target
        except OSError:
            pass
        tmp = target + ".part"
        try:
            download(tmp)
            if not os.path.exists(tmp) or os.path.getsize(tmp) < 1024:
                raise IOError("缓存内容过短")
            os.replace(tmp, target)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            return None
        self.prune()
        return target

    def prune(self, keep: int = CACHE_KEEP) -> None:
        """清理缓存目录。

        两条规则：

        * **数量**：只保留最近修改的 ``keep`` 个音频文件，其余删掉；
        * **体积**：保留的文件加起来超过 :data:`CACHE_LIMIT_BYTES` 时，
          从最旧的文件开始删，直到回到上限以内。

        任何一步出错都直接跳过（缓存清理失败不该影响播放）。
        """
        try:
            files = [os.path.join(self.directory, name)
                     for name in os.listdir(self.directory)
                     if name.endswith(_AUDIO_EXTS)]
        except OSError:
            return
        try:
            files.sort(key=os.path.getmtime, reverse=True)
        except OSError:
            return

        kept = files[:keep]
        total = 0
        for path in kept:
            try:
                total += os.path.getsize(path)
            except OSError:
                pass

        # 体积超限：从最旧的文件开始删
        for path in reversed(kept):
            if total <= CACHE_LIMIT_BYTES:
                break
            try:
                size = os.path.getsize(path)
                os.remove(path)
            except OSError:
                continue
            total -= size

        # 数量超限：剩下的旧文件直接删掉
        for stale in files[keep:]:
            try:
                os.remove(stale)
            except OSError:
                pass
