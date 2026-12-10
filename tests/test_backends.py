#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放内核的自动探测与回退路径测试。

要守住三条行为：

1. **回退路径固定** —— mpv → ffmpeg → mpg123 → sim，不因机器而异；
2. **界面显示的与真正跑的是同一个** —— mpg123 不能自称 ffplay；
3. **显式指定但本机没有** —— 说清楚原因并退回自动探测，不闷声换成 sim。
"""
from __future__ import annotations

from ncm_player import backends
from ncm_player.backends import (
    BACKEND_CLASSES,
    FALLBACK_PATH,
    available_backends,
    backend_names,
    detect_backend,
)
from ncm_player.backends.ffplay import FfplayBackend
from ncm_player.backends.mpg123 import Mpg123Backend
from ncm_player.backends.sim import SimBackend


def _fake(name, ok=True, aliases=()):
    """造一个假的内核类：能实例化、能探测，探测结果由 ``ok`` 决定。"""
    class Fake:
        label = name
        probed = 0

        def __init__(self, volume=0, cfg_dir="", **kwargs):
            self.tool_name = name

        @classmethod
        def available(cls):
            return True

        @classmethod
        def probe(cls):
            cls.probed += 1
            return ok, ""

        def display_name(self):
            return self.tool_name

    Fake.name = name
    Fake.aliases = aliases
    return Fake


# --------------------------------------------------------------------------
# 回退路径
# --------------------------------------------------------------------------

def test_fallback_path_is_the_documented_one():
    assert FALLBACK_PATH == ("mpv", "ffmpeg", "mpg123", "sim")


def test_backend_registry_follows_the_fallback_path():
    """登记表顺序 = 回退顺序；ffmpeg 那一档由 ffplay 家族承担。"""
    assert [cls.name for cls in BACKEND_CLASSES] == ["mpv", "ffplay", "mpg123", "sim"]
    assert "ffmpeg" in FfplayBackend.aliases


def test_backend_names_include_aliases():
    names = backend_names()
    assert names[0] == "auto"
    for want in ("mpv", "ffplay", "ffmpeg", "mpg123", "sim"):
        assert want in names
    assert len(names) == len(set(names)), "别名不能重复出现"


def test_detect_backend_follows_the_fallback_order(monkeypatch):
    """逐个探测：第一个能出声的胜出，后面的一律不碰。"""
    mpv = _fake("mpv", ok=False)
    ffplay = _fake("ffplay", ok=True)
    mpg123 = _fake("mpg123", ok=True)
    monkeypatch.setattr(backends, "BACKEND_CLASSES", [mpv, ffplay, mpg123])
    chosen, _ = backends.detect_backend("auto")
    assert chosen is ffplay
    assert mpv.probed == 1
    assert mpg123.probed == 0


def test_detect_backend_falls_back_to_sim(monkeypatch):
    """全都不可用时落到 sim（无声环境 / 自动化测试）。"""
    fakes = [_fake("mpv", ok=False), _fake("ffplay", ok=False),
             _fake("mpg123", ok=False), _fake("sim")]
    monkeypatch.setattr(backends, "BACKEND_CLASSES", fakes)
    chosen, _ = backends.detect_backend("auto")
    assert chosen.name == "sim"


# --------------------------------------------------------------------------
# 显式指定
# --------------------------------------------------------------------------

def test_detect_backend_matches_alias(monkeypatch):
    fake = _fake("ffplay", aliases=("ffmpeg",))
    monkeypatch.setattr(backends, "BACKEND_CLASSES", [fake])
    chosen, reason = backends.detect_backend("ffmpeg")
    assert chosen is fake
    assert reason == ""


def test_detect_backend_reports_unknown_backend():
    """显式指定但本机没有：给出原因，而不是默默换成 sim。"""
    chosen, reason = backends.detect_backend("不存在的内核")
    assert chosen is None
    assert reason


# --------------------------------------------------------------------------
# 显示名
# --------------------------------------------------------------------------

def test_mpg123_does_not_call_itself_ffplay():
    """界面显示的内核名必须跟真正跑的进程对得上。"""
    backend = Mpg123Backend()
    assert backend.tool_name == "mpg123"
    assert backend.display_name() == "mpg123"
    assert Mpg123Backend.aliases == ()


def test_ffplay_family_reports_the_real_tool():
    backend = FfplayBackend()
    assert backend.display_name() in ("ffplay", "ffmpeg")


def test_sim_backend_says_it_is_simulated():
    from ncm_player.i18n import set_language

    set_language("zh_CN")
    try:
        assert SimBackend().display_name() == "模拟播放"
    finally:
        set_language("zh_CN")


# --------------------------------------------------------------------------
# 内核管理器
# --------------------------------------------------------------------------

def _manager(tmp_path, monkeypatch, fake_map):
    """造一个 BackendManager，并把探测结果换成假的。"""
    from ncm_player.config import Config
    from ncm_player.engine import backends as engine_backends

    events = []

    def fake_detect(preference="auto"):
        pref = str(preference or "auto").lower()
        if pref == "auto":
            return fake_map.get("auto"), ""
        return fake_map.get(pref), fake_map.get("reason", "未安装")

    monkeypatch.setattr(engine_backends, "detect_backend", fake_detect)
    mgr = engine_backends.BackendManager(
        Config(str(tmp_path / "cfg")), str(tmp_path / "cfg"), 80,
        lambda level, text: events.append((level, text)))
    return mgr, events


def test_manager_warns_and_falls_back_to_auto(tmp_path, monkeypatch):
    """显式指定的内核不存在：说清楚，再退回自动探测。"""
    auto = _fake("mpv")
    mgr, events = _manager(tmp_path, monkeypatch,
                           {"auto": auto, "ffmpeg": None, "reason": "未找到 ffmpeg"})
    mgr.override = "ffmpeg"
    mgr.init()
    assert mgr.backend is not None
    assert mgr.backend.name == "mpv"
    assert any(level == "warn" and "ffmpeg" in text for level, text in events)


def test_manager_honours_the_override(tmp_path, monkeypatch):
    """启动参数 --backend 的优先级高于配置。"""
    auto = _fake("mpv")
    mgr, _ = _manager(tmp_path, monkeypatch,
                      {"auto": auto, "mpg123": _fake("mpg123")})
    mgr.override = "mpg123"
    mgr.init()
    assert mgr.backend.name == "mpg123"


def test_available_backends_lists_local_binaries():
    """available() 只看「本机找得到可执行文件」。"""
    pool = available_backends()
    assert SimBackend in pool
    for cls in pool:
        assert cls.available()


# --------------------------------------------------------------------------
# 启动参数 --backend
# --------------------------------------------------------------------------

def test_backend_option_is_ephemeral(tmp_path):
    """--backend 不能写进配置：否则「自动探测」再也回不来。"""
    import json
    import os
    import subprocess
    import sys

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    env = dict(os.environ)
    env["NCM_CONFIG_DIR"] = str(cfg)
    proc = subprocess.run([sys.executable, "main.py", "--backend", "sim", "--plain"],
                          capture_output=True, text=True, cwd=root, env=env, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    stored = json.loads((cfg / "config.json").read_text(encoding="utf-8"))
    assert stored["backend"] == "auto"


# --------------------------------------------------------------------------
# 内核的平台说明
#
# 这是**静态**说明：回答「这个内核在哪些平台上能用」，
# 不检测当前机器是什么系统。切换内核时提示一行，
# 让用户在 Windows 上选内核时能直接看见 mpv 不适用。
# --------------------------------------------------------------------------

def test_backend_platforms_lists_supported_platforms():
    assert backends.backend_platforms("mpv")
    assert backends.backend_platforms("ffmpeg")
    assert backends.backend_platforms("mpg123")
    assert backends.backend_platforms("sim")


def test_backend_platforms_matches_aliases():
    """ffmpeg 是 ffplay 的别名，两者查到的说明必须一致。"""
    assert (backends.backend_platforms("ffmpeg")
            == backends.backend_platforms("ffplay"))


def test_backend_platforms_is_empty_for_auto_and_unknown():
    """auto 与未知名字没有可提示的内容（返回空串，不报错）。"""
    assert backends.backend_platforms("auto") == ""
    assert backends.backend_platforms("") == ""
    assert backends.backend_platforms("no-such-backend") == ""


def test_backend_platforms_covers_every_registered_backend():
    """登记表里的每个内核都要有平台说明 —— 漏一个就会静默不提示。"""
    for cls in BACKEND_CLASSES:
        assert backends.BACKEND_PLATFORMS.get(cls.name), cls.name


def test_mpv_is_not_advertised_as_a_windows_backend():
    """mpv 的 JSON IPC 在 Windows 上走命名管道，暂不覆盖 Windows。"""
    assert "Windows" not in backends.backend_platforms("mpv")
