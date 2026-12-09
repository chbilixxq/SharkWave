#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""内嵌 python-qrcode（BSD-3-Clause，仅纯标准库部分）与终端二维码渲染。

注意：包名与第三方 ``qrcode`` 库同名但互不冲突 —— 本包是
``ncm_player.qrcode``，第三方库是顶层的 ``qrcode``。
"""
from __future__ import annotations

from .render import qr_matrix, qr_terminal_lines

__all__ = ["qr_matrix", "qr_terminal_lines"]
