#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING, List

from ..backends import FALLBACK_PATH, available_backends, backend_platforms
from ..i18n import list_sep, t
from ..theme import scan_themes
from .helpers import reject_extra_args, reject_unknown_value
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

@command("view", t('全屏浏览输出历史（翻页）'), "view", aliases=("pager", "浏览", "browse"),
         detail=[t('进入全屏浏览视图，回看之前的输出内容。'),
                 t('按键：j/k/Up/Down 翻行 · PgUp/PgDn/空格 翻页 · g/G 首尾 · q 返回。'),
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


@command("clear", t('清空输出区'), "clear", aliases=("cls", "清屏"),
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


@command("theme", t('主题切换'), "theme [主题名]", aliases=("主题",),
         params=[
             (t('（省略）'), t('显示当前主题与全部可用主题')),
             (t('主题名'), t('切换到指定主题（主题目录里的文件名主干）')),
         ],
         detail=[t('设置写入配置，下次启动继续生效。'),
                 t('环境变量 NO_COLOR 或启动参数 --mono 也会强制关闭颜色。'),
                 t('主题文件损坏或丢失时会自动回退到单色主题，程序照常启动。')],
         examples=["theme", "theme mono", "theme amethyst"],
         notes=[t('mono 下二维码无法靠底色渲染，login qr 会自动改用登录链接。')],
         see_also=["backend", "quality", "about"])
def cmd_theme(app: Application, args: List[str], raw: str) -> None:
    # 重新扫一遍目录：用户刚放进来的主题文件不用重启就能看到
    themes, errors = scan_themes()
    current = app.theme.spec.id
    if not args:
        app.println(t('当前主题：{name}', name=current))
        for one in sorted(themes.values(), key=lambda item: item.id):
            mark = t('（当前）') if one.id == current else ""
            app.println("  %-12s %s%s" % (one.id, one.label(), mark), "muted")
        for err in errors:
            app.warn(err)
        return
    val = args[0].lower()
    spec = themes.get(val)
    if spec is None:
        app.error(t('未知主题：{name}', name=val))
        app.println(t('可用主题：') + list_sep().join(sorted(themes)), "muted")
        for err in errors:
            app.warn(err)
        return
    app.cfg.set("theme", val)
    app.theme.set_spec(spec)
    app.println(t('主题已切换为 {name}', name=val))
    if spec.is_light:
        app.warn(t('这是浅色终端主题，请把终端背景调成浅色（建议 {bg}），否则正文看不清',
                   bg=spec.terminal.get("background", "#FFFFFF")))


@command("backend", t('查看/切换播放内核'), "backend [auto|mpv|ffmpeg|mpg123|sim]",
         subcmds=["auto", "mpv", "ffplay", "ffmpeg", "mpg123", "sim"],
         aliases=("内核",),
         params=[
             (t('（省略）'), t('显示当前内核（含能力集）与本机可用的内核列表')),
             ("auto", t('自动探测（默认）：按 mpv → ffmpeg → mpg123 → sim 顺序选第一个能出声的')),
             ("mpv", t('推荐：支持暂停 / 跳转 / 音量 / 精确进度，通过 IPC 控制')),
             ("ffmpeg", t('ffmpeg 家族：有 ffplay 就用 ffplay（能暂停），没有就用 ffmpeg')),
             ("mpg123", t('轻量后备：支持暂停与跳转')),
             ("sim", t('模拟播放：进度、歌词、队列照常工作，但不出声')),
         ],
         detail=[t('切换时会停止当前播放并对新内核做一次能力探测。'),
                 t('探测失败会自动退回自动探测结果并给出警告。'),
                 t('切换后会提示该内核适配的平台，请确认与当前系统是否匹配。'),
                 t('播放过程中某个内核连续出错时会自动降级到下一个内核。'),
                 t('设置写入配置，下次启动继续生效；启动参数 --backend 只对本次运行生效。')],
         examples=["backend", "backend mpv", "backend sim", "backend auto"],
         notes=[t('本机没有任何可用内核时会自动落到 sim，并提示安装命令。')],
         see_also=["quality", "theme", "about", "play"])
def cmd_backend(app: Application, args: List[str], raw: str) -> None:
    if not args:
        app.println(t('当前：') + app.engine.backend_info())
        pool = [c.label for c in available_backends()]
        app.println(t('可用：') + list_sep().join(pool) if pool else t('（无）'), "muted")
        app.println(t('回退顺序：{_path}', _path=" → ".join(FALLBACK_PATH)), "muted")
        app.println(t('切换：backend mpv / ffmpeg / mpg123 / sim / auto'), "muted")
        return
    name = args[0].lower()
    if not reject_unknown_value(
            app, name, ("auto", "mpv", "ffplay", "ffmpeg", "mpg123", "sim"),
            t('播放内核')):
        return
    app.engine.stop()
    app.cfg.set("backend", name)
    # 命令行的 --backend 优先级更高：界面里改内核要先把它让开
    app.engine.set_backend_override("")
    app.engine.reload_backend()
    chosen = type(app.engine.backend)
    ok, reason = chosen.probe()
    if not ok and chosen.name != "sim":
        app.warn(t('探测失败：{reason}', reason=reason))
        app.engine.reload_backend()
    # 提示该内核适配的平台：这是静态说明，不检测当前系统
    platforms = backend_platforms(name)
    if platforms:
        app.warn(t('内核 {name} 适配的平台：{platforms}',
                   name=name, platforms=platforms))
    app.ok(t('已切换播放内核：{_app_engine_backend_info__}', _app_engine_backend_info__=app.engine.backend_info()))


@command("provider", t('查看/切换音源'), "provider [名字]",
         aliases=("音源",),
         detail=[t('程序通过统一的音源接口取数据，网易云只是其中一个实现。'),
                 t('设置写入配置，下次启动生效（切换音源需要重建登录态与播放地址缓存）。')],
         examples=["provider", "provider netease"],
         notes=[t('当前内置的音源：netease（网易云音乐）。')],
         see_also=["about", "backend", "quality"])
def cmd_provider(app: Application, args: List[str], raw: str) -> None:
    from ..providers import DEFAULT_PROVIDER, available_providers
    pool = available_providers()
    if not args:
        current = str(app.cfg.get("provider", DEFAULT_PROVIDER) or DEFAULT_PROVIDER)
        app.println(t('当前音源：{name}', name=current))
        app.println(t('可用：') + list_sep().join(pool) if pool else t('（无）'), "muted")
        return
    name = args[0].lower()
    if not reject_unknown_value(app, name, tuple(pool), t('音源')):
        return
    app.cfg.set("provider", name)
    app.ok(t('音源已设为 {name}，下次启动生效', name=name))


@command("quality", t('音质偏好'), "quality [lower|standard|higher|exhigh|hires|lossless]",
         subcmds=["lower", "standard", "higher", "exhigh", "hires", "lossless"],
         aliases=("音质",),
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
    app.engine.clear_url_cache()
    app.ok(t('音质偏好：{val}（实际以账号权限与歌曲可用性为准）', val=val))
