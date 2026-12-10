#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载功能离线测试：不需要网易云账号，也不需要联网。

覆盖：NCM 解密 / 音频格式识别 / 文件命名 / 单曲下载 / 批量下载 /
已存在跳过 / 下载目录配置。
"""
import base64
import json
import os
import struct
import sys
import tempfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 断言与截图依赖简体中文界面：固定语言，避免受终端 locale 影响
os.environ.setdefault("NCM_LANG", "zh_CN")
sys.path.insert(0, ROOT)
import ncm_player.commands  # noqa: F401  注册全部命令
from ncm_player.audio import (
    NCM_CORE_KEY,
    NCM_KEY_PREFIX,
    NCM_MAGIC,
    NCM_META_KEY,
    NCM_META_PREFIX,
    _ncm_keybox,
    _ncm_xor,
    audio_format_from_head,
    configured_download_dir,
    default_download_dir,
    ncm_extract,
    quality_ladder,
)
from ncm_player.cover import _id3_read
from ncm_player.crypto import aes_ecb_encrypt
from ncm_player.downloader import DownloadManager
from ncm_player.models import Song

FAILURES: list = []


def check(cond: bool, label: str) -> None:
    print(("  [PASS] " if cond else "  [FAIL] ") + label, flush=True)
    if not cond:
        FAILURES.append(label)


def make_ncm(audio: bytes, meta: dict) -> bytes:
    """按 NCM 格式构造一个加密样本（与真实文件结构一致）。"""
    key_plain = NCM_KEY_PREFIX + bytes((i * 37 + 11) & 0xFF for i in range(111))
    enc_key = bytes(b ^ 0x64 for b in aes_ecb_encrypt(
        key_plain, NCM_CORE_KEY, pad=False))
    meta_plain = b"music:" + json.dumps(
        meta, ensure_ascii=False).encode("utf-8")
    meta_blob = NCM_META_PREFIX + base64.b64encode(
        aes_ecb_encrypt(meta_plain, NCM_META_KEY, pad=True))
    enc_meta = bytes(b ^ 0x63 for b in meta_blob)
    enc_audio = _ncm_xor(
        audio, _ncm_keybox(key_plain[len(NCM_KEY_PREFIX):]))
    blob = bytearray()
    blob += NCM_MAGIC + b"\x00\x00"
    blob += struct.pack("<I", len(enc_key)) + enc_key
    blob += struct.pack("<I", len(enc_meta)) + enc_meta
    blob += b"\x00" * 4 + b"\x00" * 5
    blob += struct.pack("<I", 0)
    blob += enc_audio
    return bytes(blob)


class _Handler(BaseHTTPRequestHandler):
    payloads: dict = {}

    def do_GET(self):                                  # noqa: N802
        data = self.payloads.get(self.path)
        if data is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


class FakeApi:
    def __init__(self, urls: dict):
        self.urls = urls
        self.cover = b"\xff\xd8\xff\xe0" + b"COVERIMG" * 64
        self.lyrics = {"lrc": "[00:01.00]测试歌词", "tlyric": "[00:01.00]test",
                       "romalrc": ""}

    def resolve_download_info(self, song, quality="exhigh"):
        return self.urls[song.id]

    def open_url(self, url, timeout=30):
        return urllib.request.urlopen(url)

    def cover_url(self, song, size=800):
        return f"http://cover/{song.id}"

    def cover_bytes(self, url, timeout=20):
        return self.cover

    def lyric_raw(self, song_id):
        return dict(self.lyrics)


class FakeApp:
    def __init__(self, api: FakeApi):
        self.api = api
        self.busy = ""
        self.logs: list = []

    def _log(self, level, text):
        self.logs.append((level, text))

    def info(self, text):
        self._log("info", text)

    def ok(self, text):
        self._log("ok", text)

    def warn(self, text):
        self._log("warn", text)

    def error(self, text):
        self._log("error", text)

    def println(self, text="", *_styles):
        self._log("println", text)


def main() -> int:
    print("下载功能离线测试", flush=True)
    mp3 = (b"ID3\x04\x00\x00\x00\x00\x00\x00"
           + bytes((i * 5) & 0xFF for i in range(9000)))
    flac = b"fLaC" + bytes((i * 7) & 0xFF for i in range(9000))
    ncm = make_ncm(flac, {"format": "flac", "musicName": "测试歌曲"})

    _Handler.payloads = {"/song.mp3": mp3, "/song.ncm": ncm}
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    api = FakeApi({
        1: {"url": base + "/song.mp3", "type": "mp3", "br": 320000},
        2: {"url": base + "/song.ncm", "type": "ncm", "br": 999000},
        3: {"url": base + "/song.mp3", "type": "mp3", "br": 128000,
            "freeTrialInfo": {"start": 0, "end": 30}},
    })
    app = FakeApp(api)
    song1 = Song(id=1, name="晴天", artists=["周杰伦"], duration=269000)
    song2 = Song(id=2, name='A/B:C*?"<>|', artists=["歌手/二"],
                    duration=200000)
    song3 = Song(id=3, name="试听片段", artists=["X"], duration=200000)

    try:
        with tempfile.TemporaryDirectory() as tmp:
            # 1) 单曲 mp3（关掉封面 / 歌词，验证字节级一致）
            mgr = DownloadManager(app, tmp, cover=False, lyric=False)
            p1 = mgr.download(song1)
            check(p1 is not None and p1.endswith("周杰伦 - 晴天.mp3"),
                  "单曲下载：生成「歌手 - 歌名.mp3」")
            with open(p1, "rb") as fh:
                check(fh.read() == mp3, "单曲下载：内容与源文件一致")

            # 2) NCM 自动解密为 FLAC
            p2 = mgr.download(song2)
            check(p2 is not None and p2.endswith(".flac"),
                  "NCM 下载：解密后按真实格式保存为 .flac")
            with open(p2, "rb") as fh:
                check(fh.read() == flac, "NCM 下载：解密后音频与原始 FLAC 一致")
            check("/" not in os.path.basename(p2)
                  and ":" not in os.path.basename(p2),
                  "文件名过滤路径分隔符与非法字符")

            # 3) 已存在跳过
            before = mgr.success
            again = mgr.download(song1)
            check(again == p1 and mgr.success == before and mgr.skipped == 1,
                  "重复下载：自动跳过已存在文件")

            # 4) 批量下载 / 失败不中断
            api.urls[99] = {"url": base + "/not-found.mp3", "type": "mp3"}
            missing = Song(id=99, name="坏链接", artists=["X"], duration=1000)
            mgr2 = DownloadManager(app, tmp, cover=False, lyric=False)
            mgr2.download_many([song1, song2, missing, song3], "测试歌单")
            check(mgr2.skipped == 2 and mgr2.failed == 1 and mgr2.success == 1,
                  "批量下载：统计成功 / 跳过 / 失败，单曲失败不中断")
            check(any(lv == "warn" and "试听" in txt for lv, txt in app.logs),
                  "试听片段：给出提示")

            # 5) NCM 解密函数直接验证
            with tempfile.TemporaryDirectory() as tmp2:
                src = os.path.join(tmp2, "x.ncm")
                dst = os.path.join(tmp2, "x.flac")
                with open(src, "wb") as fh:
                    fh.write(ncm)
                meta = ncm_extract(src, dst)
                with open(dst, "rb") as fh:
                    check(fh.read() == flac, "ncm_extract：解密结果正确")
                check(meta.get("format") == "flac", "ncm_extract：读取元数据")

            # 6) 默认下载目录 / 自定义目录
            class FakeCfg:
                def __init__(self, value=""):
                    self.value = value

                def get(self, _key, default=None):
                    return self.value

            # 默认下载目录：优先用户数据目录（XDG），程序目录只是兜底
            xdg = os.environ.get("XDG_DATA_HOME", "").strip()
            if not xdg:
                xdg = os.path.join(os.path.expanduser("~"), ".local", "share")
            expect = os.path.join(xdg, "sharkwave", "download")
            check(default_download_dir() == expect,
                  "默认下载目录：用户数据目录下的 download/")
            check(configured_download_dir(FakeCfg(""))
                  == default_download_dir(),
                  "下载目录：配置为空时使用默认目录")
            custom = os.path.join(tmp, "custom")
            check(configured_download_dir(FakeCfg(custom)) == custom,
                  "下载目录：支持配置自定义路径")

            # 7) 音质回退阶梯 / 格式识别
            check(quality_ladder("lossless")[0][1] == 999000
                  and quality_ladder("exhigh")[0][1] == 320000
                  and audio_format_from_head(b"fLaC....") == "flac"
                  and audio_format_from_head(b"ID3....") == "mp3",
                  "音质回退阶梯与音频格式识别")

            # 8) 封面内嵌：mp3 写 APIC，音频数据保持不变
            with tempfile.TemporaryDirectory() as tmp3:
                mgr3 = DownloadManager(app, tmp3, cover=True, lyric=False)
                p = mgr3.download(song1)
                ver, _flags, frames, rest = _id3_read(p)
                ids = [f[0] for f in frames]
                check(ver in (3, 4) and b"APIC" in ids,
                      "封面：mp3 写入 ID3v2 APIC 帧")
                check(api.cover in b"".join(f[2] for f in frames if f[0] == b"APIC"),
                      "封面：APIC 内含原始图片字节")
                check(rest == mp3[10:],
                      "封面：写入后音频数据未被破坏")
                check(not any(f.endswith(".jpg") for f in os.listdir(tmp3)),
                      "封面：mp3 内嵌成功时不产生旁挂图片")

            # 9) 封面旁挂：不支持内嵌的格式改为同名 .jpg
            with tempfile.TemporaryDirectory() as tmp4:
                api.urls[4] = {"url": base + "/song.m4a", "type": "m4a",
                               "br": 320000}
                _Handler.payloads["/song.m4a"] = (
                    b"\x00\x00\x00\x20ftypM4A "
                    + bytes((i * 3) & 0xFF for i in range(9000)))
                song4 = Song(id=4, name="旁挂测试", artists=["Y"],
                                duration=100000)
                mgr4 = DownloadManager(app, tmp4, cover=True, lyric=False)
                p = mgr4.download(song4)
                check(p is not None and p.endswith(".m4a"),
                      "封面：m4a 原样保存为 .m4a")
                sidecar = os.path.splitext(p)[0] + ".jpg"
                check(os.path.isfile(sidecar),
                      "封面：不支持内嵌的格式旁挂同名 .jpg")
                with open(sidecar, "rb") as fh:
                    check(fh.read() == api.cover, "封面：旁挂图片内容正确")

            # 10) 歌词旁挂：.lrc 与 .trans.lrc
            with tempfile.TemporaryDirectory() as tmp5:
                mgr5 = DownloadManager(app, tmp5, cover=False, lyric=True)
                p = mgr5.download(song1)
                base = os.path.splitext(p)[0]
                check(os.path.isfile(base + ".lrc"), "歌词：旁挂 .lrc")
                check(os.path.isfile(base + ".trans.lrc"), "歌词：翻译另存 .trans.lrc")
                with open(base + ".lrc", encoding="utf-8") as fh:
                    check("[00:01.00]测试歌词" in fh.read(), "歌词：内容正确")

            # 11) --no-cover：不应产生封面
            with tempfile.TemporaryDirectory() as tmp6:
                mgr6 = DownloadManager(app, tmp6, cover=False, lyric=False)
                p = mgr6.download(song1)
                _v, _f, frames, _r = _id3_read(p)
                check(not any(f[0] == b"APIC" for f in frames),
                      "--no-cover：不写入 APIC 帧")

            # 12) 歌单 / 专辑落到同名子目录，并保存容器封面
            with tempfile.TemporaryDirectory() as tmp7:
                mgr7 = DownloadManager(app, tmp7, cover=True, lyric=False)
                mgr7.download_many([song1], "CON:歌单/名", subdir="CON:歌单/名",
                                   cover_url="http://cover/pl")
                sub = os.path.join(tmp7, "CON_歌单_名")
                check(os.path.isdir(sub), "子目录：歌单名做 NTFS/ext4 兼容清洗")
                names = sorted(os.listdir(sub))
                check(any(n.endswith(".mp3") for n in names),
                      "子目录：歌曲落在子目录内")
                check(any(n == "CON_歌单_名.jpg" for n in names),
                      "子目录：歌单封面另存为 jpg")
    finally:
        server.shutdown()

    if FAILURES:
        print(f"\n下载测试失败：{len(FAILURES)} 项", flush=True)
        return 1
    print("\n下载测试全部通过", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
