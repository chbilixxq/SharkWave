#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""``python -m ncm_player`` 入口。

以前包外没有 ``__main__.py``，装成 pip 包之后既不能 ``python -m ncm_player``，
也没有 ``[project.scripts]`` 提供的命令行入口。本文件补上这两块。
"""
from __future__ import annotations

import sys


def _main() -> int:
    from .cli import main
    return main()


if __name__ == "__main__":
    sys.exit(_main())
