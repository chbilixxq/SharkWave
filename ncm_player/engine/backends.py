#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""播放内核的选择、探测与自动降级。

从 ``engine.py`` 里独立出来的一块 —— 它只管「用哪个内核放声音」，
不碰队列、歌词与网络请求。

内核来源的优先级：

1. 启动参数 ``--backend``（只对本次运行生效，不写进配置）；
2. 配置里的 ``backend``（界面里 ``backend`` 命令写进去的）；
3. 自动探测 —— 按 ``mpv → ffmpeg → mpg123 → sim`` 的顺序逐个试。

显式指定但本机没有对应可执行程序时，会把原因说出来并退回自动探测，
不会闷声不响地换成 ``sim``。
"""
from __future__ import annotations

from typing import Any, Callable, List, Optional

from ..backends import available_backends, detect_backend
from ..backends.base import PlaybackBackend
from ..backends.sim import SimBackend
from ..i18n import t


class BackendManager:
    """播放内核管理。

    ``emit(level, text)`` 用来把提示消息抛给上层（通常是事件队列）。
    """

    def __init__(self, cfg: Any, cfg_dir: str, volume: int,
                 emit: Callable[[str, str], None],
                 override: str = ""):
        self.cfg = cfg
        self.cfg_dir = cfg_dir
        self.volume = volume
        self._emit = emit
        #: 启动参数 ``--backend`` 给的覆盖（只对本次运行生效）
        self.override = str(override or "")
        self.pool: List[Any] = []
        self.pool_index: int = 0
        self.backend: Optional[PlaybackBackend] = None
        self.backend_name: str = "-"

    # -- 初始化 --------------------------------------------------------
    def init(self) -> None:
        """按配置选定内核（必要时做能力探测）。"""
        pref = str(self.override or self.cfg.get("backend", "auto") or "auto")
        chosen = self._choose(pref)
        self.pool = [c for c in available_backends() if c.name != "sim"]
        self.pool_index = 0
        if chosen.name != "sim":
            for i, c in enumerate(self.pool):
                if c.name == chosen.name:
                    self.pool_index = i
                    break
            if not any(c.name == chosen.name for c in self.pool):
                self.pool.insert(0, chosen)
        self.create(chosen)

    def _choose(self, pref: str) -> Any:
        """挑一个内核：显式指定优先，不可用就退回自动探测。"""
        if pref == "auto":
            chosen, _ = detect_backend("auto")
            return chosen or SimBackend
        chosen, reason = detect_backend(pref)
        if chosen is None:
            # 显式指定但本机没有：说清楚为什么，再退回自动探测
            self._emit("warn", t('指定的内核 {_name} 不可用（{_reason}），改为自动探测',
                                 _name=pref, _reason=reason or t('未安装')))
            chosen, _ = detect_backend("auto")
            return chosen or SimBackend
        ok, why = chosen.probe()        # 探测：确认可用并锁定能力降级
        if not ok:
            self._emit("warn", t(
                '{_chosen_label} 不可用（{_reason_or__探测失败_}），自动改用其它内核',
                _chosen_label=chosen.label,
                _reason_or__探测失败_=why or t('探测失败')))
            chosen, _ = detect_backend("auto")
        return chosen or SimBackend

    def create(self, cls: Any) -> None:
        """实例化一个内核并广播提示。"""
        self.backend = cls(volume=self.volume, cfg_dir=self.cfg_dir)
        self.backend_name = getattr(self.backend, "tool_name", cls.name)
        self._emit("info", t('播放内核：{_name}',
                              _name=self.backend.display_name()))

    # -- 降级 ----------------------------------------------------------
    def rotate(self) -> bool:
        """换一个可用后端（当前后端出问题时自动降级）。返回是否还有新后端。"""
        pool = [c for c in available_backends() if c.name != "sim"]
        if not pool:
            return False
        current_name = self.backend_name
        for _ in range(len(pool) + 1):
            self.pool_index = (self.pool_index + 1) % len(self.pool or pool)
            nxt = (self.pool or pool)[self.pool_index]
            if nxt.name == current_name and len(pool) > 1:
                continue
            ok, reason = nxt.probe()
            if ok:
                self.create(nxt)
                return True
        return False

    # -- 展示 ----------------------------------------------------------
    def info(self) -> str:
        cls = type(self.backend) if self.backend else None
        caps = sorted(cls.caps) if cls else []
        return t('{_self_backend_name}（能力：{_____join_caps__or____}）',
                 _self_backend_name=self.backend_name,
                 _____join_caps__or____='/'.join(caps) or '-')
