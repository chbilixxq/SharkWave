#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from typing import List, TYPE_CHECKING

from ..backends import available_backends
from .helpers import reject_extra_args, reject_unknown_value
from .registry import command
from ..i18n import list_sep, t
if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

@command("view", t('全屏浏览输出历史（翻页）'), "view", aliases=("pager", t('浏览')),
         detail=[t('进入全屏浏览视图，回看之前的输出内容。'),
                 t('按键：j/k 翻行 · PgUp/PgDn/空格 翻页 · g/G 首尾 · q 返回。'),
                 t('列表类命令输出超过窗口高度时会自动切入浏览，无需手动执行。')],
         examples=["view"],
         notes=[t('管道 / 无 TTY 模式不支持，改用重定向把输出存成文件。'),
                t('不接受参数。也可以直接按 PgUp 或 Ctrl-B。')],
         see_also=["clear", "list", "search"])
def cmd_view(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "view"):
        return
    if not getattr(app, "supports_browse", False):
        app.error(t('当前模式不支持全屏浏览（管道模式下可直接重定向输出到文件）'))
        return
    app.browse = True
    app.browse_offset = None        # 由界面定位到最新内容


@command("clear", t('清空输出区'), "clear", aliases=("cls", t('清屏')),
         detail=[t('清空屏幕上的历史输出，不影响播放、队列与当前列表。'),
                 t('想回看被清掉的内容已经来不及，建议先 view 浏览。')],
         examples=["clear"],
         notes=[t('不接受参数。也可以按 Ctrl-L 重绘界面。')],
         see_also=["view"])
def cmd_clear(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "clear"):
        return
    app.messages = []
    app.scroll = 0


@command("theme", t('主题切换'), "theme [color|mono]", subcmds=["color", "mono"],
         aliases=(t('主题'),),
         params=[
             (t('（省略）'), t('显示当前主题')),
             ("color", t('彩色输出（默认）')),
             ("mono", t('单色输出：禁用所有 ANSI 颜色')),
         ],
         detail=[t('设置写入配置，下次启动继续生效。'),
                 t('环境变量 NO_COLOR 或启动参数 --mono 也会强制关闭颜色。')],
         examples=["theme", "theme color", "theme mono"],
         notes=[t('mono 下二维码无法靠底色渲染，login qr 会自动改用登录链接。')],
         see_also=["backend", "quality", "about"])
def cmd_theme(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.println(t('当前主题：') + app.cfg.get("theme", "color") + "（color/mono）")
        return
    val = args[0].lower()
    if not reject_unknown_value(app, val, ("color", "mono"), t('主题')):
        return
    app.cfg.set("theme", val)
    app.theme.enable(val == "color" and not os.environ.get("NO_COLOR"))
    app.println(t('主题已切换为 {val}', val=val))


@command("backend", t('查看/切换播放内核'), "backend [auto|mpv|ffplay|mpg123|sim]",
         subcmds=["auto", "mpv", "ffplay", "mpg123", "sim"], aliases=(t('内核'),),
         params=[
             (t('（省略）'), t('显示当前内核（含能力集）与本机可用的内核列表')),
             ("auto", t('自动探测（默认）：按 mpv → ffplay → mpg123 顺序选第一个可用的')),
             ("mpv", t('推荐：支持暂停 / 跳转 / 音量 / 精确进度，通过 IPC 控制')),
             ("ffplay", t('ffmpeg 自带播放器；没有 ffplay 时自动改用 ffmpeg')),
             ("mpg123", t('轻量后备：支持暂停与跳转')),
             ("sim", t('模拟播放：进度、歌词、队列照常工作，但不出声')),
         ],
         detail=[t('切换时会停止当前播放并对新内核做一次能力探测。'),
                 t('探测失败会自动退回自动探测结果并给出警告。'),
                 t('播放过程中某个内核连续出错时会自动降级到下一个内核。'),
                 t('设置写入配置，下次启动继续生效；也可以用启动参数 --backend 指定。')],
         examples=["backend", "backend mpv", "backend sim", "backend auto"],
         notes=[t('本机没有任何可用内核时会自动落到 sim，并提示安装命令。')],
         see_also=["quality", "theme", "about", "play"])
def cmd_backend(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.println(t('当前：') + app.engine.backend_info())
        pool = [c.label for c in available_backends()]
        app.println(t('可用：') + list_sep().join(pool) if pool else t('（无）'), "gray")
        app.println(t('切换：backend mpv / ffplay / mpg123 / sim / auto'), "gray")
        return
    name = args[0].lower()
    if not reject_unknown_value(
            app, name, ("auto", "mpv", "ffplay", "mpg123", "sim"), t('播放内核')):
        return
    app.engine.stop()
    app.cfg.set("backend", name)
    app.engine._init_backend()
    chosen = type(app.engine.backend)
    ok, reason = chosen.probe()
    if not ok and chosen.name != "sim":
        app.warn(t('探测失败：{reason}', reason=reason))
        app.engine._init_backend()
    app.ok(t('已切换播放内核：{_app_engine_backend_info__}', _app_engine_backend_info__=app.engine.backend_info()))


@command("quality", t('音质偏好'), "quality [lower|standard|higher|exhigh|hires|lossless]",
         subcmds=["lower", "standard", "higher", "exhigh", "hires", "lossless"],
         aliases=(t('音质'),),
         params=[
             (t('（省略）'), t('显示当前音质偏好')),
             ("lower", "96 kbps"),
             ("standard", "128 kbps"),
             ("higher", "192 kbps"),
             ("exhigh", t('320 kbps（默认）')),
             ("hires", t('320 kbps（高解析标记）')),
             ("lossless", t('无损 FLAC，约 999 kbps')),
         ],
         detail=[t('设置写入配置，是播放与下载的默认音质。'),
                 t('偏好只是上限：服务端按账号权限与歌曲可用性实际下发，不可用时自动逐级回退。'),
                 t('切换后会清空播放地址缓存；对当前歌曲用 retry 立即生效。'),
                 t('单次下载想用别的音质不必改这里，用 download -q <音质>。')],
         examples=["quality", "quality standard", "quality lossless",
                   "quality lossless && retry"],
         notes=[t('无损需要 VIP 权限；普通账号会回退到可用的最高音质。')],
         see_also=["download", "retry", "backend"])
def cmd_quality(app: Application, args: List[str], raw: str) -> None:
    names = ["lower", "standard", "higher", "exhigh", "hires", "lossless"]
    if not args:
        app.println(t('当前音质偏好：') + str(app.cfg.get("quality", "exhigh")))
        return
    val = args[0].lower()
    if not reject_unknown_value(app, val, tuple(names), t('音质')):
        return
    app.cfg.set("quality", val)
    app.engine._url_cache.clear()
    app.ok(t('音质偏好：{val}（实际以账号权限与歌曲可用性为准）', val=val))
