#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NCM 解密的**进程隔离**。

问题
----
NCM 解密是 CPU 密集型的纯 Python 计算。即使优化过 AES 查表，它仍然是
Python 代码 —— **不会释放 GIL**。而下载任务跑在 ``app.py`` 的后台线程里，
主线程同时要渲染 TUI、响应按键。大文件解密期间主线程拿不到 GIL，
界面就会「卡住」。

解决
----
把解密放到**独立进程**里做。主进程只等结果，界面全程可响应。

* 何时隔离：文件 ≥ 阈值（默认 64 MB，默认走 ``auto`` 模式）；
* 怎么隔离：起一个 ``python -m ncm_player --decrypt-worker`` 子进程
  （打包成单文件后 ``sys.executable`` 就是可执行程序本身，仍是同一个入口）；
* 出错了怎么办：任何一步失败都**自动退回进程内解密**，
  功能不受影响，只是慢一点。

环境变量：

``NCM_DECRYPT_MODE``      ``auto``（默认）/ ``process`` / ``inline``
``NCM_DECRYPT_MIN_BYTES`` 触发隔离的最小字节数（默认 64 MB）

阈值为什么是 64 MB（v1.0.9 从 8 MB 调高）
----------------------------------------
这个阈值只决定「**要不要起子进程**」，与「怎么判断文件是不是加密流」无关。
子进程要重新拉起一个 Python 解释器（打包版里就是重新启动整个可执行程序），
启动开销是固定的；而解密本身对几十兆的文件并不慢。
原先 8 MB 就隔离，等于把绝大多数文件都赶进了「付启动开销」的那条路 ——
抬高到 64 MB 后，**多数文件在进程内解密反而更快**。

代价：8~64 MB 的文件在进程内解密时会占住 GIL，界面可能有极短停顿。
想退回旧行为不用改代码，设 ``NCM_DECRYPT_MIN_BYTES=8388608`` 即可。
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

MODE_ENV = "NCM_DECRYPT_MODE"
MIN_BYTES_ENV = "NCM_DECRYPT_MIN_BYTES"
#: 触发进程隔离的最小字节数（默认 64 MB）。
#: 这是一条**性能取舍**，不是 bug 修复 —— 见模块文档。
DEFAULT_MIN_BYTES = 64 * 1024 * 1024

#: 子进程工作超时（秒）；超大文件在慢机器上也够用
WORKER_TIMEOUT = 900.0


def _mode() -> str:
    value = str(os.environ.get(MODE_ENV, "auto") or "auto").strip().lower()
    return value if value in ("auto", "process", "inline") else "auto"


def _min_bytes() -> int:
    try:
        value = int(os.environ.get(MIN_BYTES_ENV, "") or DEFAULT_MIN_BYTES)
    except (TypeError, ValueError):
        return DEFAULT_MIN_BYTES
    return max(0, value)


def should_isolate(src_path: str) -> bool:
    """这个文件要不要放到子进程里解密。"""
    mode = _mode()
    if mode == "inline":
        return False
    if mode == "process":
        return True
    try:
        size = os.path.getsize(src_path)
    except OSError:
        return False
    return size >= _min_bytes()


def _package_root() -> str:
    """``ncm_player`` 包的上一级目录（源码运行时用来构造 PYTHONPATH）。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _worker_command() -> List[str]:
    if getattr(sys, "frozen", False):
        # 打包成单文件：可执行程序本身就是入口
        return [sys.executable, "--decrypt-worker"]
    return [sys.executable, "-m", "ncm_player", "--decrypt-worker"]


def _worker_env() -> Dict[str, str]:
    env = dict(os.environ)
    if not getattr(sys, "frozen", False):
        root = _package_root()
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = root + (os.pathsep + existing if existing else "")
    return env


def _decrypt_in_subprocess(src_path: str, dst_path: str) -> Tuple[Dict[str, Any], bytes]:
    """在子进程里解密，返回 (元数据, 内嵌封面字节)。"""
    job = json.dumps({"src": src_path, "dst": dst_path}).encode("utf-8")
    proc = subprocess.run(
        _worker_command(),
        input=job,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_worker_env(),
        timeout=WORKER_TIMEOUT,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or b"").decode("utf-8", "replace").strip()
        raise RuntimeError(detail or f"解密子进程退出码 {proc.returncode}")
    text = (proc.stdout or b"").decode("utf-8", "replace").strip()
    if not text:
        raise RuntimeError("解密子进程没有返回结果")
    payload = json.loads(text)
    if not payload.get("ok"):
        raise RuntimeError(str(payload.get("error") or "解密子进程报错"))
    meta = payload.get("meta") or {}
    cover_raw = payload.get("cover") or ""
    cover = base64.b64decode(cover_raw) if cover_raw else b""
    return (meta if isinstance(meta, dict) else {}, cover)


def decrypt_ncm(src_path: str, dst_path: str,
                 cover_out: Optional[List[bytes]] = None) -> Dict[str, Any]:
    """把 NCM 文件解密成音频文件，返回元数据。

    大文件自动走子进程（不占主进程的 GIL），小文件与任何失败情形都退回
    进程内解密。``cover_out`` 传入列表时会追加 NCM 内嵌的封面字节。
    """
    if should_isolate(src_path):
        try:
            meta, cover = _decrypt_in_subprocess(src_path, dst_path)
            if cover_out is not None and cover:
                cover_out.append(cover)
            return meta
        except Exception:
            # 子进程不可用（容器里没有解释器 / 权限受限 / 超时）→ 退回进程内
            pass
    from .audio import ncm_extract
    return ncm_extract(src_path, dst_path, cover_out=cover_out)


def run_worker() -> int:
    """``--decrypt-worker`` 的实现：从 stdin 读任务，向 stdout 写结果。"""
    try:
        raw = sys.stdin.read()
        job = json.loads(raw or "{}")
    except Exception:
        sys.stdout.write(json.dumps({"ok": False, "error": "任务格式错误"}))
        return 2
    src = str(job.get("src") or "")
    dst = str(job.get("dst") or "")
    if not src or not dst:
        sys.stdout.write(json.dumps({"ok": False, "error": "缺少 src / dst"}))
        return 2
    try:
        from .audio import ncm_extract
        covers: List[bytes] = []
        meta = ncm_extract(src, dst, cover_out=covers)
    except Exception as exc:      # noqa: BLE001
        sys.stdout.write(json.dumps({"ok": False, "error": str(exc)},
                                    ensure_ascii=False))
        return 1
    payload = {
        "ok": True,
        "meta": meta,
        "cover": base64.b64encode(covers[0]).decode("ascii") if covers else "",
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    return 0
