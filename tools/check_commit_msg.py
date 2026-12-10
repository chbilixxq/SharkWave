#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提交信息检查（Conventional Commits）。

评审第 11 条：提交历史是「一次大批量」，看不出每一步改了什么，
review 时也没法按功能切分回滚。

本脚本校验提交信息符合 Conventional Commits::

    <type>(<scope>)!: <subject>

    type  必填，取自 feat / fix / docs / style / refactor / perf /
          test / build / ci / chore / revert
    scope 可选，模块名（engine / i18n / security / crypto ...）
    !     可选，破坏性变更标记
    subject 必填，不超过 72 字符，句末不加句号

用法::

    python3 tools/check_commit_msg.py <message-file>   # 检查单个文件
    python3 tools/check_commit_msg.py -                # 从标准输入读
    git log --format=%B -n 20 | ...                    # 手工检查历史
"""
from __future__ import annotations

import argparse
import re
import sys
from typing import List, Optional

#: 允许的类型
TYPES = (
    "feat", "fix", "docs", "style", "refactor", "perf",
    "test", "build", "ci", "chore", "revert",
)

#: 头部格式：type(scope)!: subject
HEADER_RE = re.compile(
    r"^(?P<type>%s)"
    r"(?:\((?P<scope>[a-z0-9\-_/]+)\))?"
    r"(?P<breaking>!)?"
    r":\s+(?P<subject>.+)$" % "|".join(TYPES)
)

#: subject 长度上限
MAX_SUBJECT = 72

#: 允许跳过的提交（合并、还原等由工具生成）
SKIP_PREFIXES = (
    "Merge ", "Revert ", "Merge branch", "Merge remote",
)


def check_message(message: str) -> List[str]:
    """返回问题列表（空列表 = 通过）。"""
    problems: List[str] = []
    text = (message or "").strip()
    if not text:
        return ["提交信息为空"]

    for prefix in SKIP_PREFIXES:
        if text.startswith(prefix):
            return []

    first_line = text.splitlines()[0].strip()
    match = HEADER_RE.match(first_line)
    if not match:
        problems.append(
            "提交信息首行不符合 Conventional Commits：%r" % first_line)
        problems.append(
            "应写成 '<type>(<scope>): <subject>'，"
            "type 从 %s 里选" % (" / ".join(TYPES),))
        return problems

    subject = match.group("subject").strip()
    if len(subject) > MAX_SUBJECT:
        problems.append(
            "subject 超过 %d 个字符（%d）：%r"
            % (MAX_SUBJECT, len(subject), subject))
    if subject.endswith((".", "。", "!", "！")):
        problems.append("subject 末尾不要加标点：%r" % subject)
    if not subject[0].isupper() and subject[0].isascii():
        # 英文 subject 用首字母大写；中文不受此限
        problems.append("subject 建议首字母大写：%r" % subject)

    # 有 body / footer 时，正文与页脚之间要空一行
    lines = text.splitlines()
    if len(lines) > 1 and lines[1].strip():
        problems.append("首行与正文之间要空一行")

    return problems


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="检查提交信息是否符合规范")
    parser.add_argument("file", help="提交信息文件；用 - 表示从标准输入读")
    args = parser.parse_args(argv)

    if args.file == "-":
        message = sys.stdin.read()
    else:
        try:
            with open(args.file, encoding="utf-8") as fh:
                message = fh.read()
        except OSError as exc:
            print("读不到提交信息文件：%s" % exc, file=sys.stderr)
            return 2

    problems = check_message(message)
    if problems:
        print("提交信息不符合规范：")
        for item in problems:
            print("  [问题] %s" % item)
        return 1
    print("提交信息符合规范")
    return 0


if __name__ == "__main__":
    sys.exit(main())
