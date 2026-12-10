#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import struct
from typing import List, Tuple

from .audio import DownloadError, normalize_audio_format
from .i18n import t

# --------------------------------------------------------------------------
# 封面：格式识别 + 内嵌写入（纯标准库，仅 mp3 / flac 支持内嵌）
# --------------------------------------------------------------------------

# 支持把封面直接写进音频文件的格式；其余格式改为旁挂图片
COVER_EMBEDDABLE = ("mp3", "flac")
MAX_COVER_BYTES = 16 * 1024 * 1024        # 封面图片上限 16MB


def image_format_from_head(head: bytes) -> str:
    """根据文件头判断图片格式（jpeg / png / gif / webp / bmp）。"""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a"):
        return "gif"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"BM"):
        return "bmp"
    return ""


def image_mime_from_head(head: bytes) -> str:
    """图片文件头 → MIME（无法识别时返回空串）。"""
    fmt = image_format_from_head(head)
    return f"image/{fmt}" if fmt else ""


def _syncsafe(n: int) -> bytes:
    return bytes([(n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F])


def _unsyncsafe(raw: bytes) -> int:
    n = 0
    for b in raw:
        n = (n << 7) | (b & 0x7F)
    return n


def _id3_frame_size(raw: bytes, version: int) -> int:
    if version >= 4:
        return _unsyncsafe(raw)
    return int.from_bytes(raw, "big")


def _id3_read(path: str) -> Tuple[int, int, List[Tuple[bytes, bytes, bytes]], bytes]:
    """读取 ID3v2 标签，返回 (版本, 标志, 帧列表, 标签之后的音频数据)。

    标签不存在时版本为 0、帧列表为空、音频数据为整个文件。
    """
    with open(path, "rb") as fh:
        head = fh.read(10)
        if len(head) < 10 or head[:3] != b"ID3":
            fh.seek(0)
            return 0, 0, [], fh.read()
        version = int(head[3])
        flags = int(head[5])
        size = _unsyncsafe(head[6:10])
        body = fh.read(size)
        rest = fh.read()
    if len(body) < size:
        raise DownloadError(t('ID3 标签不完整'))
    # 扩展头（v2.3 用 4 字节长度，v2.4 用 syncsafe）直接跳过
    offset = 0
    if flags & 0x40:
        if version >= 4:
            ext = _unsyncsafe(body[:4])
        else:
            ext = int.from_bytes(body[:4], "big")
        offset = 4 + ext
    frames: List[Tuple[bytes, bytes, bytes]] = []
    while offset + 10 <= len(body):
        fid = body[offset:offset + 4]
        if fid == b"\x00\x00\x00\x00" or not fid.strip(b"\x00"):
            break
        fsize = _id3_frame_size(body[offset + 4:offset + 8], version)
        if fsize < 0 or offset + 10 + fsize > len(body):
            break
        frames.append((fid, body[offset + 8:offset + 10],
                       body[offset + 10:offset + 10 + fsize]))
        offset += 10 + fsize
    return version, flags, frames, rest


def _id3_write(path: str, version: int, flags: int,
               frames: List[Tuple[bytes, bytes, bytes]], rest: bytes) -> None:
    body = bytearray()
    for fid, fflags, data in frames:
        if version >= 4:
            body += fid + _syncsafe(len(data)) + fflags + data
        else:
            body += fid + len(data).to_bytes(4, "big") + fflags + data
    # 保留扩展头标志之外的全部标志位（unsynchronisation 已在上层拒绝）
    header = b"ID3" + bytes([version, 0, flags & 0x0F]) + _syncsafe(len(body))
    tmp = path + ".id3-tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(header)
            fh.write(bytes(body))
            fh.write(rest)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def mp3_embed_cover(path: str, image: bytes, mime: str = "") -> bool:
    """把封面写进 MP3 的 ID3v2 APIC 帧；不支持时返回 False。"""
    if not image:
        return False
    mime = mime or image_mime_from_head(image[:16])
    if not mime:
        return False
    version, flags, frames, rest = _id3_read(path)
    if version and (flags & 0x80 or flags & 0x40):
        # 带 unsynchronisation / 扩展头的标签重建风险高，交给调用方旁挂
        return False
    if not version:
        version, flags = 3, 0            # 新建标签用兼容性最好的 v2.3
    apic = (bytes([0]) + mime.encode("ascii", "ignore") + b"\x00"
            + bytes([3]) + b"Cover\x00" + image)
    frames = [f for f in frames if f[0] != b"APIC"]
    frames.append((b"APIC", b"\x00\x00", apic))
    _id3_write(path, version, flags, frames, rest)
    return True


def _flac_read(path: str) -> Tuple[List[Tuple[int, bytes]], bytes]:
    """读取 FLAC 的 metadata blocks 与其后的音频帧。"""
    with open(path, "rb") as fh:
        magic = fh.read(4)
        if magic != b"fLaC":
            raise DownloadError(t('不是 FLAC 文件'))
        blocks: List[Tuple[int, bytes]] = []
        while True:
            head = fh.read(4)
            if len(head) < 4:
                raise DownloadError(t('FLAC 元数据不完整'))
            last = bool(head[0] & 0x80)
            btype = head[0] & 0x7F
            length = int.from_bytes(head[1:4], "big")
            data = fh.read(length)
            if len(data) < length:
                raise DownloadError(t('FLAC 元数据不完整'))
            blocks.append((btype, data))
            if last:
                break
        return blocks, fh.read()


def _flac_write(path: str, blocks: List[Tuple[int, bytes]], rest: bytes) -> None:
    tmp = path + ".flac-tmp"
    try:
        with open(tmp, "wb") as fh:
            fh.write(b"fLaC")
            for i, (btype, data) in enumerate(blocks):
                last = 0x80 if i == len(blocks) - 1 else 0
                fh.write(bytes([last | btype]))
                fh.write(len(data).to_bytes(3, "big"))
                fh.write(data)
            fh.write(rest)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _flac_picture_block(image: bytes, mime: str = "") -> bytes:
    """构造 FLAC METADATA_BLOCK_PICTURE（type=6）的内容。"""
    mime_bytes = (mime or image_mime_from_head(image[:16])).encode("ascii", "ignore")
    desc = b"Cover"
    body = bytearray()
    body += struct.pack(">I", 3)                       # 图片类型：封面（正面）
    body += struct.pack(">I", len(mime_bytes)) + mime_bytes
    body += struct.pack(">I", len(desc)) + desc
    body += struct.pack(">III", 0, 0, 0)                # 宽 / 高 / 色深（未知填 0）
    body += struct.pack(">I", 0)                       # 调色板颜色数
    body += struct.pack(">I", len(image)) + image
    return bytes(body)


def flac_embed_cover(path: str, image: bytes, mime: str = "") -> bool:
    """把封面写进 FLAC 的 PICTURE 元数据块；不支持时返回 False。"""
    if not image:
        return False
    if not (mime or image_mime_from_head(image[:16])):
        return False
    blocks, rest = _flac_read(path)
    blocks = [b for b in blocks if b[0] != 6]
    # STREAMINFO 必须排第一，PICTURE 插到末尾（padding 之前）
    streaminfo = [b for b in blocks if b[0] == 0]
    others = [b for b in blocks if b[0] != 0]
    blocks = streaminfo + others + [(6, _flac_picture_block(image, mime))]
    _flac_write(path, blocks, rest)
    return True


def embed_cover(path: str, fmt: str, image: bytes, mime: str = "") -> bool:
    """按音频格式把封面写进文件；该格式不支持内嵌时返回 False。"""
    fmt = normalize_audio_format(fmt) or str(fmt or "").lower()
    if fmt not in COVER_EMBEDDABLE or not image:
        return False
    try:
        if fmt == "mp3":
            return mp3_embed_cover(path, image, mime)
        if fmt == "flac":
            return flac_embed_cover(path, image, mime)
    except (DownloadError, OSError, struct.error, ValueError):
        return False
    return False
