#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import base64
import json
import os
import re
import struct
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .constants import APP_ROOT, QUALITY_LADDER
from .crypto import (
    _aes128_decrypt_block,
    _aes128_expand_key,
    aes_ecb_decrypt,
    aes_ecb_encrypt,
)
from .i18n import t
from .util import data_home, is_writable_dir, safe_json

# --------------------------------------------------------------------------
# 下载：NCM 解密 / 音频格式识别 / 文件名与目录处理
# --------------------------------------------------------------------------

AUDIO_EXTENSIONS = ("mp3", "flac", "m4a", "aac", "ogg", "wav")
_AUDIO_FORMAT_ALIASES = {
    "mp3": "mp3", "mpeg": "mp3", "mpeg3": "mp3",
    "flac": "flac",
    "m4a": "m4a", "mp4": "m4a", "alac": "m4a",
    "aac": "aac",
    "ogg": "ogg", "opus": "ogg",
    "wav": "wav", "wave": "wav",
}

# 下载音质偏好直接沿用 QUALITY_LADDER（服务端按账号权限实际下发）
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024       # 单曲上限 300MB（足够无损）
NCM_MAGIC = b"CTENFDAM"
NCM_KEY_PREFIX = b"neteasecloudmusic"
NCM_META_PREFIX = b"163 key(Don't modify):"
NCM_CORE_KEY = bytes.fromhex("687A4852416D736F356B496E62617857")
NCM_META_KEY = bytes.fromhex("2331346C6A6B5F215C5D2630553C2728")


class DownloadError(Exception):
    """下载 / 解密过程中可展示给用户的错误。"""


def default_download_dir() -> str:
    """默认下载目录：用户数据目录下的 download/。

    以前落在程序目录（``APP_ROOT/download``），有两个真实问题：

    * 程序目录可能是只读的（``/Applications``、``/usr/local/bin``），
      下载会直接失败；
    * 打包成单文件运行时 ``APP_ROOT`` 可能是 PyInstaller / Nuitka 的
      临时解压目录，下载的歌会被系统清理。

    现在优先用 XDG 数据目录（``~/.local/share/sharkwave/download``），
    只有它不可写时才退回程序目录。
    """
    base = data_home("sharkwave")
    if base:
        candidate = os.path.join(base, "download")
        if is_writable_dir(candidate):
            return candidate
    return os.path.join(APP_ROOT, "download")


def configured_download_dir(cfg: Any) -> str:
    """读取配置里的下载目录；空值表示使用默认目录。"""
    raw = str(cfg.get("download_dir", "") or "").strip()
    if not raw:
        return default_download_dir()
    path = os.path.expanduser(raw)
    if not os.path.isabs(path):
        path = os.path.abspath(path)
    return path


def ensure_writable_dir(path: str) -> str:
    """创建目录并确认可写；失败时抛 OSError。"""
    os.makedirs(path, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path, prefix=".ncm-write-",
                                     delete=True) as fh:
        fh.write(b"ok")
    return path


def sanitize_filename(name: Any, max_bytes: int = 180) -> str:
    """把歌名/歌手变成安全的文件名（去掉路径分隔符与控制字符）。"""
    text = str(name or "").strip()
    text = re.sub(r"[\x00-\x1f\x7f/\\:*?\"<>|]+", "_", text)
    text = re.sub(r"\s+", " ", text).strip().strip(" .")
    if not text:
        text = t('未命名')
    if len(text.encode("utf-8")) > max_bytes:
        while text and len(text.encode("utf-8")) > max_bytes:
            text = text[:-1]
        text = text.rstrip(" .") or t('未命名')
    return text


# NTFS 保留设备名：即使带扩展名也不允许直接作为文件/目录名
_NTFS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def sanitize_dirname(name: Any, max_bytes: int = 200) -> str:
    """把歌单 / 专辑名变成同时兼容 NTFS 与 ext4 的目录名。

    在 sanitize_filename 的基础上额外处理：
    * NTFS 保留设备名（CON / PRN / AUX / NUL / COM1-9 / LPT1-9，含带扩展名形式）
    * 目录名长度按字节裁剪（ext4 单个组件上限 255 字节，留出余量）
    """
    text = sanitize_filename(name, max_bytes=max_bytes)
    stem = text.split(".", 1)[0].strip().lower()
    if stem in _NTFS_RESERVED:
        text = "_" + text
    return text


def normalize_audio_format(value: Any) -> str:
    """把服务端 / NCM 元数据里的格式名规范成扩展名。"""
    token = str(value or "").strip().lower().lstrip(".")
    return _AUDIO_FORMAT_ALIASES.get(token, "")


def audio_format_from_head(head: bytes) -> str:
    """根据文件头判断音频格式（mp3/flac/m4a/aac/ogg/wav）。"""
    if head.startswith(b"fLaC"):
        return "flac"
    if head.startswith(b"ID3"):
        return "mp3"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "m4a"
    if head.startswith(b"OggS"):
        return "ogg"
    if len(head) >= 12 and head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "wav"
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        # ADTS AAC 与 MP3 的同步字相同，用 layer 位区分
        return "aac" if (head[1] & 0x06) == 0 else "mp3"
    return ""


def download_format_hint(info: Dict[str, Any]) -> str:
    """从下载接口返回的 type / URL 后缀推断格式。"""
    fmt = normalize_audio_format(info.get("type"))
    if fmt:
        return fmt
    path = urllib.parse.urlparse(str(info.get("url") or "")).path
    return normalize_audio_format(os.path.splitext(path)[1])


def quality_ladder(preferred: str = "exhigh") -> List[Tuple[str, int]]:
    """返回从当前音质偏好开始的回退阶梯（去重码率）。"""
    names = [name for name, _br in QUALITY_LADDER]
    key = str(preferred or "exhigh").lower()
    start = names.index(key) if key in names else names.index("exhigh")
    out: List[Tuple[str, int]] = []
    seen = set()
    for name, br in QUALITY_LADDER[start:]:
        if br in seen:
            continue
        seen.add(br)
        out.append((name, br))
    return out

def _read_exact(fh: Any, size: int, what: str) -> bytes:
    data = fh.read(size)
    if len(data) != size:
        raise DownloadError(t('NCM 文件不完整（{what}）', what=what))
    return data


def _read_u32(fh: Any, what: str) -> int:
    raw = _read_exact(fh, 4, what)
    return struct.unpack("<I", raw)[0]


def _ncm_keybox(key_data: bytes) -> bytes:
    """NCM 的 RC4 变体密钥盒。"""
    if not key_data:
        raise DownloadError(t('NCM 密钥为空'))
    box = bytearray(range(256))
    c = 0
    last_byte = 0
    offset = 0
    for i in range(256):
        swap = box[i]
        c = (swap + last_byte + key_data[offset]) & 0xFF
        offset += 1
        if offset >= len(key_data):
            offset = 0
        box[i] = box[c]
        box[c] = swap
        last_byte = c
    return bytes(box)


def _ncm_keystream(keybox: bytes) -> bytes:
    """NCM 的 256 字节密钥流（每 256 字节循环一次）。"""
    out = bytearray(256)
    for n in range(1, 257):
        j = n & 0xFF
        out[n - 1] = keybox[(keybox[j] + keybox[(keybox[j] + j) & 0xFF]) & 0xFF]
    return bytes(out)


def _ncm_xor(data: bytes, keybox: bytes, offset: int = 0,
              stream: Optional[bytes] = None) -> bytes:
    """用 NCM 密钥流异或数据；大块用大整数异或，比逐字节循环快得多。"""
    if not data:
        return b""
    stream = stream or _ncm_keystream(keybox)
    if offset:
        shift = offset % 256
        stream = stream[shift:] + stream[:shift]
    reps = (len(data) + 255) // 256
    mask = (stream * reps)[:len(data)]
    return (int.from_bytes(data, "big")
            ^ int.from_bytes(mask, "big")).to_bytes(len(data), "big")


def ncm_read_header(fh: Any) -> Tuple[Dict[str, Any], bytes, bytes]:
    """读取并解密 NCM 头部，返回 (元数据, RC4 密钥, 内嵌封面字节)。"""
    magic = fh.read(8)
    if magic != NCM_MAGIC:
        raise DownloadError(t('不是 NCM 文件'))
    _read_exact(fh, 2, t('文件头'))
    key_len = _read_u32(fh, t('密钥长度'))
    if not (0 < key_len <= 1 << 20):
        raise DownloadError(t('NCM 密钥长度异常'))
    enc_key = _read_exact(fh, key_len, t('密钥数据'))
    try:
        key_plain = aes_ecb_decrypt(
            bytes(b ^ 0x64 for b in enc_key), NCM_CORE_KEY, unpad=False)
    except ValueError as exc:
        raise DownloadError(t('NCM 密钥解密失败：{exc}', exc=exc)) from exc
    if not key_plain.startswith(NCM_KEY_PREFIX):
        raise DownloadError(t('NCM 密钥校验失败（文件可能不是 NCM 或已损坏）'))
    key_data = key_plain[len(NCM_KEY_PREFIX):]
    if not key_data:
        raise DownloadError(t('NCM 密钥为空'))

    meta_len = _read_u32(fh, t('元数据长度'))
    meta: Dict[str, Any] = {}
    if meta_len:
        if meta_len > 16 * 1024 * 1024:
            raise DownloadError(t('NCM 元数据长度异常'))
        enc_meta = _read_exact(fh, meta_len, t('元数据'))
        try:
            raw = bytes(b ^ 0x63 for b in enc_meta)
            if raw.startswith(NCM_META_PREFIX):
                raw = raw[len(NCM_META_PREFIX):]
            plain = aes_ecb_decrypt(base64.b64decode(raw), NCM_META_KEY,
                                    unpad=False)
            if plain.startswith(b"music:"):
                plain = plain[len(b"music:"):]
            text = plain.decode("utf-8", "ignore").rstrip("\x00")
            end = text.rfind("}")
            if end >= 0:
                text = text[:end + 1]
            if text:
                parsed = safe_json(text, {})
                if isinstance(parsed, dict):
                    meta = parsed
        except Exception:            # 元数据损坏不影响音频解密
            meta = {}

    _read_exact(fh, 4, "CRC")
    _read_exact(fh, 5, t('间隔区'))
    image_len = _read_u32(fh, t('封面长度'))
    cover = b""
    if image_len:
        if image_len > 64 * 1024 * 1024:
            raise DownloadError(t('NCM 封面数据异常'))
        cover = _read_exact(fh, image_len, t('封面数据'))
    return meta, key_data, cover


def ncm_extract(src_path: str, dst_path: str,
                cover_out: Optional[List[bytes]] = None) -> Dict[str, Any]:
    """把 NCM 文件解密成可直接播放的音频文件，返回其中的元数据。

    cover_out 传入一个列表时，会把 NCM 内嵌的封面图片字节追加进去（没有则不追加）。
    """
    with open(src_path, "rb") as fin:
        meta, key_data, cover = ncm_read_header(fin)
        if cover_out is not None and cover:
            cover_out.append(cover)
        keybox = _ncm_keybox(key_data)
        stream = _ncm_keystream(keybox)
        total = 0
        with open(dst_path, "wb") as fout:
            while True:
                chunk = fin.read(0x10000)      # 0x10000 是 256 的倍数
                if not chunk:
                    break
                fout.write(_ncm_xor(chunk, keybox, 0, stream))
                total += len(chunk)
    if total < 1024:
        raise DownloadError(t('NCM 解密后的音频内容过短'))
    return meta


def selftest_ncm() -> bool:
    """离线验证 NCM 解密（构造一个符合格式的加密样本）。"""
    # 1) AES-128 解密向量
    key = bytes(range(16))
    cipher = bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a")
    plain = bytes.fromhex("00112233445566778899aabbccddeeff")
    assert _aes128_decrypt_block(cipher, _aes128_expand_key(key)) == plain

    # 2) 构造 NCM：密钥块 + 元数据块 + 封面块 + 加密音频
    audio = b"fLaC" + bytes((i * 7) & 0xFF for i in range(4096))
    cover = b"\xff\xd8\xff\xe0" + b"COVER" * 64
    meta = {"format": "flac", "musicName": t('测试歌曲'), "artist": [[t('测试歌手'), 1]]}
    key_plain = NCM_KEY_PREFIX + bytes((i * 37 + 11) & 0xFF for i in range(111))
    enc_key = bytes(b ^ 0x64 for b in aes_ecb_encrypt(
        key_plain, NCM_CORE_KEY, pad=False))
    meta_plain = b"music:" + json.dumps(meta, ensure_ascii=False).encode("utf-8")
    meta_blob = NCM_META_PREFIX + base64.b64encode(
        aes_ecb_encrypt(meta_plain, NCM_META_KEY, pad=True))
    enc_meta = bytes(b ^ 0x63 for b in meta_blob)
    enc_audio = _ncm_xor(audio, _ncm_keybox(key_plain[len(NCM_KEY_PREFIX):]))
    blob = bytearray()
    blob += NCM_MAGIC + b"\x00\x00"
    blob += struct.pack("<I", len(enc_key)) + enc_key
    blob += struct.pack("<I", len(enc_meta)) + enc_meta
    blob += b"\x00" * 4 + b"\x00" * 5
    blob += struct.pack("<I", len(cover)) + cover
    blob += enc_audio

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "sample.ncm")
        dst = os.path.join(tmp, "sample.flac")
        with open(src, "wb") as fh:
            fh.write(blob)
        covers: List[bytes] = []
        got_meta = ncm_extract(src, dst, cover_out=covers)
        with open(dst, "rb") as fh:
            decrypted = fh.read()
        assert decrypted == audio, t('NCM 解密结果与原音频不一致')
        assert got_meta.get("format") == "flac", got_meta
        assert got_meta.get("musicName") == t('测试歌曲'), got_meta
        assert audio_format_from_head(decrypted[:16]) == "flac"
        assert covers and covers[0] == cover, t('NCM 内嵌封面应原样取出')
    assert sanitize_filename('a/b:c*?"<>|') == "a_b_c_"
    assert sanitize_filename("  ") == t('未命名')
    assert sanitize_dirname("CON") == "_CON"
    assert sanitize_dirname("com1.mp3") == "_com1.mp3"
    assert sanitize_dirname('a/b:c*?"<>|') == "a_b_c_"
    assert len(sanitize_dirname(t('歌') * 400).encode("utf-8")) <= 200
    return True
