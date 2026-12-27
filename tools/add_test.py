#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""add 命令离线测试：不需要网易云账号，也不需要联网。

覆盖：歌曲定位（序号 / 歌曲 ID / 越界 / 非法）· 登录校验 ·
歌单列表展示 · 交互式选择歌单 · 加入请求的参数构造 ·
服务端错误码（重复 / 无权限 / 已下架）的友好提示。
"""
import builtins
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 断言依赖简体中文界面：固定语言，避免受终端 locale 影响
os.environ.setdefault("NCM_LANG", "zh_CN")
sys.path.insert(0, ROOT)

import ncm_player.commands  # noqa: F401  注册全部命令
from ncm_player.client import ApiError
from ncm_player.commands.discover import cmd_add
from ncm_player.models import Playlist, ResultSet, Song

FAILURES: list = []


def check(cond: bool, label: str) -> None:
    print(("  [PASS] " if cond else "  [FAIL] ") + label, flush=True)
    if not cond:
        FAILURES.append(label)


def make_song(sid: int, name: str) -> Song:
    return Song(id=sid, name=name, artists=["测试歌手"], album="测试专辑",
                duration=200_000)


def make_pl(pid: int, name: str, count: int = 3) -> Playlist:
    return Playlist(id=pid, name=name, creator="测试用户", track_count=count)


class FakeApi:
    """只实现 add 命令用到的接口。"""

    def __init__(self, logged_in: bool = True, playlists=None,
                 detail=None, add_error: str = ""):
        self.logged_in = logged_in
        self._playlists = playlists if playlists is not None else [
            make_pl(1001, "老歌"), make_pl(1002, "新歌")]
        self._detail = detail if detail is not None else [make_song(1357375695, "海阔天空")]
        self.add_error = add_error
        self.calls: list = []          # 记录 playlist_add_tracks 的调用
        self.detail_calls: list = []

    def user_playlists(self, uid: int, limit: int = 100):
        return self._playlists

    def song_detail(self, ids):
        self.detail_calls.append(list(ids))
        return [s for s in self._detail if s.id in set(ids)]

    def playlist_add_tracks(self, playlist_id: int, song_ids):
        self.calls.append((playlist_id, list(song_ids)))
        if self.add_error:
            raise ApiError(self.add_error)
        return {"code": 200, "playlistId": playlist_id, "count": 4}


class FakeEngine:
    """播放引擎替身：只需要 queue 与 current（正在播放的歌曲）。"""

    def __init__(self, current=None):
        self.queue: list = []
        self.current = current


class FakeApp:
    """最小化的 Application 替身。"""

    def __init__(self, api: FakeApi, results=None, current=None):
        self.api = api
        self.results = results
        self.engine = FakeEngine(current)
        self.user = {"userId": 12345} if api.logged_in else {}
        self.messages: list = []
        self.jobs: list = []
        self.output_width = 100

    # -- 输出 --
    def println(self, text: str, style: str = "") -> None:
        self.messages.append(text)

    def heading(self, text: str) -> None:
        self.messages.append(text)

    def table(self, rows, footer: str = "") -> None:
        self.messages.extend(rows)
        if footer:
            self.messages.append(footer)

    def ok(self, text: str) -> None:
        self.messages.append("OK " + text)

    def warn(self, text: str) -> None:
        self.messages.append("WARN " + text)

    def error(self, text: str) -> None:
        self.messages.append("ERR " + text)

    def info(self, text: str) -> None:
        self.messages.append("INFO " + text)

    # -- 任务 --
    def run_job(self, name: str, fn) -> None:
        self.jobs.append(name)
        fn()          # 测试里同步执行，便于断言

    @property
    def texts(self) -> str:
        return "\n".join(self.messages)


def run_add(app: FakeApp, args, stdin_answer: str = "") -> FakeApp:
    """执行一次 add，并把预设输入喂给交互提示。"""
    real_input = builtins.input
    builtins.input = lambda *_a, **_k: stdin_answer
    try:
        cmd_add(app, list(args), "add " + " ".join(args))
    except ApiError as exc:          # 与程序里的命令分发器一致：报错到输出区
        app.error(exc.message)
    finally:
        builtins.input = real_input
    return app


def make_app(api=None, results=None, current=None) -> FakeApp:
    return FakeApp(api or FakeApi(), results=results, current=current)


def main() -> int:
    songs = [make_song(1, "第一首"), make_song(2, "第二首"), make_song(3, "第三首")]
    res = ResultSet(kind="tracks", items=songs, total=len(songs), query="q")

    # 1) 不带参数 + 没有正在播放的歌曲
    app = run_add(make_app(), [])
    check(any("没有正在播放的歌曲" in m for m in app.messages),
          "add 不带参数 + 没有正在播放 → 提示先 play")

    # 1b) 不带参数 + 有正在播放的歌曲 → 默认添加当前歌曲
    cur = make_song(4242, "正在播放的歌")
    api = FakeApi()
    app = run_add(make_app(api, res, current=cur), [], stdin_answer="1")
    check(api.calls == [(1001, [4242])],
          "add 不带参数 → 默认加入当前正在播放的歌曲")
    check(any("我的歌单" in m for m in app.messages),
          "add 不带参数 → 照样列出我的歌单")

    # 2) 当前列表为空
    app = run_add(make_app(), ["1"])
    check(any("没有可添加的歌曲" in m for m in app.messages),
          "当前列表为空 → 提示先 search")

    # 3) 序号越界
    app = run_add(make_app(results=res), ["9"])
    check(any("序号超出范围" in m for m in app.messages), "序号越界 → 提示有效区间")

    # 4) 非法参数
    app = run_add(make_app(results=res), ["abc"])
    check(any("无法识别歌曲" in m for m in app.messages), "非法参数 → 提示无法识别")

    # 5) 未登录
    app = run_add(make_app(FakeApi(logged_in=False), res), ["1"])
    check(any("需要登录" in m for m in app.messages), "未登录 → 提示先登录")

    # 6) 正常流程：序号 → 歌单列表 → 输入歌单序号
    api = FakeApi()
    app = run_add(make_app(api, res), ["2"], stdin_answer="1")
    check(api.calls == [(1001, [2])], "add 2 → 加入第 1 个歌单（pid=1001, song=2）")
    check(any("我的歌单" in m for m in app.messages), "显示我的歌单列表")
    check(any("老歌" in m for m in app.messages)
          and any("新歌" in m for m in app.messages),
          "歌单列表包含全部歌单名")
    check(any("已把" in m and "加入歌单" in m for m in app.messages),
          "添加成功后给出提示")

    # 7) 选第二个歌单
    api = FakeApi()
    run_add(make_app(api, res), ["1"], stdin_answer="2")
    check(api.calls == [(1002, [1])], "输入 2 → 加入第 2 个歌单")

    # 8) 歌单序号越界
    api = FakeApi()
    app = run_add(make_app(api, res), ["1"], stdin_answer="99")
    check(not api.calls, "歌单序号越界 → 不发请求")
    check(any("歌单序号超出范围" in m for m in app.messages),
          "歌单序号越界 → 提示有效区间")

    # 9) 歌单序号非数字
    api = FakeApi()
    app = run_add(make_app(api, res), ["1"], stdin_answer="abc")
    check(not api.calls, "歌单序号非数字 → 不发请求")
    check(any("歌单序号超出范围" in m for m in app.messages),
          "歌单序号非数字 → 提示有效区间")

    # 10) 直接用歌曲 ID
    api = FakeApi()
    run_add(make_app(api, res), ["1357375695"], stdin_answer="1")
    check(api.detail_calls == [[1357375695]], "add <歌曲ID> → 走 song_detail 查询")
    check(api.calls == [(1001, [1357375695])], "add <歌曲ID> → 加入对应歌单")

    # 11) 服务端错误：歌单里已有该歌曲
    api = FakeApi(add_error="歌单里已经有这首歌了")
    app = run_add(make_app(api, res), ["1"], stdin_answer="1")
    check(any("已经有这首歌" in m for m in app.messages),
          "服务端报 502 → 提示歌单里已有该歌曲")

    # 12) 服务端错误：歌单不存在 / 无权限
    api = FakeApi(add_error="歌单不存在，或你没有权限修改它")
    app = run_add(make_app(api, res), ["1"], stdin_answer="1")
    check(any("没有权限" in m for m in app.messages),
          "服务端报 404 → 提示无权限")

    # 13) 服务端错误：歌曲已下架
    api = FakeApi(add_error="这首歌已下架，无法收藏")
    app = run_add(make_app(api, res), ["1"], stdin_answer="1")
    check(any("已下架" in m for m in app.messages), "服务端报 400 → 提示歌曲已下架")

    # 14) 没有歌单
    api = FakeApi(playlists=[])
    app = run_add(make_app(api, res), ["1"], stdin_answer="1")
    check(any("还没有歌单" in m for m in app.messages), "没有歌单 → 提示先创建")

    # 15) playlist_add_tracks 的请求参数（用桩替换 request）
    from ncm_player.providers.netease import NeteaseProvider
    sent: dict = {}

    def fake_request(self, path, data=None, weapi=False, **kw):
        sent.update({"path": path, "data": dict(data or {}), "weapi": weapi})
        return {"code": 200, "playlistId": 1001, "count": 9}

    real_request = NeteaseProvider.request
    NeteaseProvider.request = fake_request
    try:
        api2 = NeteaseProvider("/tmp/ncm-add-test")
        api2.playlist_add_tracks(1001, [1357375695, 186016])
    finally:
        NeteaseProvider.request = real_request
    check(sent.get("path") == "/api/playlist/manipulate/tracks",
          "playlist_add_tracks 走 /api/playlist/manipulate/tracks")
    check(sent.get("weapi") is True, "playlist_add_tracks 使用 weapi 加密通道")
    check(sent["data"].get("op") == "add", "请求参数 op=add")
    check(sent["data"].get("pid") == 1001, "请求参数 pid=歌单 ID")
    check(json.loads(sent["data"].get("trackIds", "[]")) == [1357375695, 186016],
          "请求参数 trackIds 是 JSON 数组字符串")
    check("tracks" not in sent["data"], "不使用旧接口的 tracks 参数")

    print()
    if FAILURES:
        print(f"失败 {len(FAILURES)} 项：")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
