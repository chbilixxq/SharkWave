#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any, List, Optional

from ..ansi import _CSI_RE
from ..commands.helpers import out_width
from ..i18n import t
from ._vendor import _QRCODE_SRC

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

# --------------------------------------------------------------------------
# 二维码渲染（内嵌 python-qrcode）
# --------------------------------------------------------------------------

def _qrcode_install() -> Any:
    """惰性装载内嵌的 python-qrcode（或环境里已安装的同名库）。"""
    import types as _types

    existing = sys.modules.get("qrcode")
    if existing is not None and hasattr(existing, "QRCode"):
        return existing                      # 环境自带 python-qrcode

    pkg = _types.ModuleType("qrcode")
    pkg.__path__ = []                        # type: ignore[attr-defined]
    pkg.__package__ = "qrcode"
    pkg._ncm_embedded = True                 # type: ignore[attr-defined]
    sys.modules["qrcode"] = pkg

    def _load(name: str) -> Any:
        mod = _types.ModuleType(f"qrcode.{name}")
        mod.__package__ = "qrcode"
        sys.modules[mod.__name__] = mod
        src = _QRCODE_SRC[name]
        exec(compile(src, f"<qrcode.{name}>", "exec"), mod.__dict__)
        setattr(pkg, name, mod)
        return mod

    # image 子包：仅满足 main.py 的类型引用，不做真实图像渲染
    img_pkg = _types.ModuleType("qrcode.image")
    img_pkg.__path__ = []                    # type: ignore[attr-defined]
    sys.modules["qrcode.image"] = img_pkg
    pkg.image = img_pkg                      # type: ignore[attr-defined]
    for sub in ("base", "pure"):
        sub_mod = _types.ModuleType(f"qrcode.image.{sub}")
        sub_mod.__package__ = "qrcode.image"
        sys.modules[sub_mod.__name__] = sub_mod
        setattr(img_pkg, sub, sub_mod)

        class _Stub:                         # noqa: N801
            def __init__(self, *a: Any, **kw: Any) -> None:
                raise RuntimeError(t('内嵌二维码库不需要图像渲染'))

        setattr(sub_mod, "BaseImage" if sub == "base" else "PyPNGImage", _Stub)

    _load("constants")
    _load("exceptions")
    _load("LUT")
    _load("base")
    _load("util")
    main_mod = _load("main")
    pkg.QRCode = main_mod.QRCode             # type: ignore[attr-defined]
    return pkg


def qr_matrix(data: str, ec_level: str = "M") -> List[List[bool]]:
    """生成 QR 矩阵（含 quiet zone），True 表示深色模块。"""
    pkg = _qrcode_install()
    ec_map = {
        "L": pkg.constants.ERROR_CORRECT_L,
        "M": pkg.constants.ERROR_CORRECT_M,
        "Q": pkg.constants.ERROR_CORRECT_Q,
        "H": pkg.constants.ERROR_CORRECT_H,
    }
    qr = pkg.QRCode(error_correction=ec_map.get(ec_level, ec_map["M"]),
                    box_size=1, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    return [[bool(c) for c in row] for row in matrix]


def qr_terminal_lines(url: str, app: Application) -> Optional[List[str]]:
    """
    把二维码渲染成终端行（半块字符 + 黑白底色，两行模块合一字符）。
    终端太窄时返回 None，由调用方退化为打印链接。
    """
    if not app.theme.enabled:
        # 二维码靠黑白底色区分深浅，无彩色时打印出来无法识别 → 交给调用方输出链接
        return None
    width = out_width(app)
    matrix: Optional[List[List[bool]]] = None
    # L 级纠错体积最小（更易放进屏幕），放不下再逐级加冗余
    for level in ("L", "M", "Q", "H"):
        try:
            cand = qr_matrix(url, level)
        except Exception:
            continue
        if len(cand[0]) <= max(18, width - 2):
            matrix = cand
            break
    if matrix is None:
        return None
    rows, cols = len(matrix), len(matrix[0])
    theme = app.theme
    lines: List[str] = []
    for y in range(0, rows, 2):
        chars: List[str] = []
        for x in range(cols):
            top = matrix[y][x]
            bot = matrix[y + 1][x] if y + 1 < rows else top
            # fg 控制上半块颜色，bg 控制下半块颜色（30 黑 / 37 白）
            if top and bot:
                seq = "30;40"
            elif not top and not bot:
                seq = "37;47"
            elif top and not bot:
                seq = "30;47"      # 上黑下白
            else:
                seq = "37;40"      # 上白下黑（bg 40=黑，30 是前景色不可用作背景）
            chars.append(f"\x1b[{seq}m▀")
        lines.append("".join(chars) + "\x1b[0m")
    if not theme.enabled:
        lines = [_CSI_RE.sub("", ln) for ln in lines]
    return lines
