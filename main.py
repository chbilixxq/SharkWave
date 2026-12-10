#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SharkWave —— 程序入口。

一个纯 Python 标准库实现的网易云音乐播放器，
实现全部在 ``ncm_player`` 包内（纯 Python 标准库，无第三方依赖），
本文件只负责把控制权交给包内的 ``ncm_player.cli``。

    python3 main.py            # 启动交互界面
    python3 main.py --help     # 查看全部参数
    python3 main.py --plain    # 纯文本模式（管道 / 脚本友好）
    python3 main.py --lang en  # 显式指定界面语言

语言由终端 locale 决定（LC_ALL → LC_MESSAGES → LANG → LANGUAGE），
也可以用 ``--lang`` 或环境变量 ``NCM_LANG`` 强制指定。

装成 pip 包之后还可以用 ``python -m ncm_player`` 或 ``sharkwave`` 命令，
它们与本文件走同一份 ``ncm_player.cli``。
"""
from __future__ import annotations

import os
import sys

# 允许从仓库根目录直接运行（不依赖 pip 安装）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ncm_player.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
