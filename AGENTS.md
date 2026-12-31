# AGENTS.md —— SharkWave 开发指南

> 面向 AI 编码代理与新贡献者的**工程参考文档**。
> 与面向用户的 `README.md` / `README_EN.md` 定位不同：本文只讲**怎么改这个项目**，
> 不讲怎么用它。
>
> 项目：SharkWave v1.0.9 Release · 纯 Python 3 标准库实现 · 零第三方依赖
> 仓库：https://github.com/chbilixxq/SharkWave

---

## 0. 三十秒速览

| 项目 | 值 |
| --- | --- |
| 入口 | `main.py` / `python -m ncm_player` / 安装后的 `sharkwave` 命令（三者等价） |
| 依赖 | 运行时无。标准库之外不许新增依赖（加密加速后端是**可选**的） |
| Python | 3.8+（用到 `from __future__ import annotations`、dataclasses、f-string） |
| 代码规模 | `ncm_player/` 约 18000 行（实测 18456 行 / 66 个模块，含 `_vendor.py` 与 `locale/`）+ `main.py` + `tests/` 31 个文件 + `tools/` 13 个脚本 |
| 命令数 | 36 条命令 / 67 个别名（语言无关的字面量，见 §2.5） |
| 语言 | 简体中文（源码语言）、繁體中文、英语；未登记 locale 回退英语 |
| 测试 | pytest 812 项（`tests/` 33 个文件；无加速后端时 808 passed + 4 skipped）+ `--selftest` 17 项 + `tools/` 下 2 个离线测试脚本（另有 4 个需联网/真实播放内核/pty 的重工具脚本，默认 skip） |
| 静态检查 | ruff + mypy（`pyproject.toml` 里配置，CI 阻断） |
| CI | `.github/workflows/test.yml`：lint / test（3.8·3.11·3.13）/ consistency / commit-message |
| 打包 | PyInstaller 单文件，~10 MB；`tools/build_exe.py` + `tools/check_isa.py` + `.github/workflows/release.yml` |
| 许可 | 分资源授权（汇总见 `NOTICE`）：代码 GPL-3.0（`LICENSE`）· 文档与预览图 CC BY-NC-SA 4.0（`LICENSES/CC-BY-NC-SA-4.0.txt`）· 应用图标见 `LICENSES/ICON-NOTICE.txt` |

```bash
python3 main.py                  # 启动交互界面
python3 main.py --plain          # 纯文本模式（管道 / 脚本）
python3 main.py --lang en        # 显式指定语言
python3 main.py --selftest       # 离线自检（不需要网络）

python3 -m ncm_player            # 等价入口（打包后依然可用）
```

---

## 1. 项目结构

```
SharkWave/
├── main.py                  # 入口：转发到 ncm_player.cli:main
├── pyproject.toml           # 打包 + ruff / mypy / pytest 配置
├── ncm_player/              # 实现全部在这里（66 个模块）
│   ├── __main__.py          # 支持 `python -m ncm_player`
│   ├── cli.py               # 参数解析 + main()（真正的入口逻辑在这里）
│   ├── version.py           # 版本号的**唯一来源**（__version__）
│   ├── constants.py         # 全局常量：APP_NAME/APP_ROOT/API_HOST/weapi 密钥/音质阶梯
│   ├── textwidth.py         # 全角文本排版：disp_width / pad_disp / slice_disp / fmt_time
│   ├── theme/              # 主题系统（**主题列表的唯一来源** = 本目录的 *.json）
│   │   ├── spec.py        #   主题 JSON 的解析与校验（角色 / 颜色 / 必需角色检查）
│   │   ├── core.py        #   目录扫描、装载、渲染（Theme.paint / strip_ansi）
│   │   ├── __init__.py    #   对外导出
│   │   ├── *.json         #   11 套主题文件（color / mono / amethyst / …）
│   │   └── THEME_DEV.md   #   主题开发说明（格式 / 角色表 / 降级 / 校验清单）
│   ├── util.py              # clamp / ensure_dir / safe_json / config_home / data_home
│   ├── winhost.py           # Windows 宿主判定（conhost / Windows Terminal）+ 启动守卫
│   ├── crypto.py            # AES-CBC/ECB（T 查表）、RSA、weapi_encrypt、md5_hex + 可选加速后端
│   ├── decryptor.py         # NCM 解密的**进程隔离**（子进程解密，不占主进程 GIL）
│   ├── security.py          # 凭证保护：敏感命令判定 / 历史清理 / 掩码输入 / 凭证解析
│   ├── client.py            # NetEaseClient：Cookie 管理 + api/weapi 双通道 + 错误码文案
│   ├── models.py            # 数据类：Song / Playlist / Album / Artist / LyricSheet / ResultSet
│   ├── cover.py             # 封面：mp3(APIC) / flac(PICTURE) 内嵌 + 格式识别
│   ├── audio.py             # 文件名/目录名清洗、音质阶梯、下载目录
│   ├── downloader.py        # DownloadManager：单首/批量下载、封面落盘
│   ├── config.py            # Config：JSON 持久化配置
│   ├── engine/              # 播放引擎（拆自原来 594 行的 engine.py）
│   │   ├── queue.py         # PlaybackQueue：歌曲列表 / 下标 / 已播历史 / 播放模式
│   │   ├── lyrics.py        # LyricState：异步加载（带 token 作废旧请求）+ 当前行定位
│   │   ├── cache.py         # SongCache：本地缓存目录、扩展名推断、清理
│   │   ├── backends.py      # BackendManager：内核选择 / 轮换 / 探测
│   │   ├── player.py        # PlayerEngine：编排层（用 property 代理保持公开 API 不变）
│   │   └── __init__.py      # 再导出 PlayerEngine 等
│   ├── providers/           # 音源抽象层（接第二个音源不用改上层）
│   │   ├── base.py          # MusicProvider：ABC，声明所有能力
│   │   ├── netease.py      # NeteaseProvider：网易云实现
│   │   └── __init__.py      # PROVIDERS 注册表 / register_provider / get_provider
│   ├── metacache.py         # 歌曲附加信息的预取 + TTL/LRU 缓存 + single-flight（P3-27）
│   ├── backends/            # 播放后端
│   │   ├── base.py          # PlaybackBackend 抽象基类 + BackendError
│   │   ├── mpv.py  ffplay.py  mpg123.py  sim.py
│   │   └── __init__.py      # BACKEND_CLASSES / FALLBACK_PATH / detect_backend
│   ├── ansi.py  render.py   # ANSI 度量排版 + 渲染部件（歌曲行、进度条等）
│   ├── app.py               # Application：命令分发、输出缓冲、后台任务队列
│   ├── keys.py              # 原始字节 → KeyEvent（CSI / Ctrl / UTF-8）
│   ├── ui/
│   │   ├── terminal.py      # TUI：宽屏双栏 / 中屏堆叠 / 窄屏极简 + 三个全屏视图
│   │   ├── comment.py       # 评论页的业务逻辑（UI 层与命令层共用，P2-13）
│   │   ├── plain.py         # PlainUI：管道友好
│   │   ├── prompt.py        # prompt_secret：就地输入（密码掩码 / 明文回显）
│   │   └── winconsole.py    # Windows 控制台适配（只在 Windows 上跑）
│   ├── commands/            # 36 条命令，按域分 9 个文件
│   │   ├── registry.py      # @command 装饰器 + COMMANDS/ALIASES + SONG_KINDS
│   │   ├── helpers.py       # 跨命令共用：print_songs / print_playlists / resolve_*_id
│   │   ├── discover.py      # add / album / artist / daily / fm / likes / mine / pl / rec / top
│   │   ├── playback.py      # play / pause / stop / next / prev / seek / vol / mode / list / retry
│   │   ├── account.py       # login / logout / me
│   │   ├── download.py      # download
│   │   ├── comment.py       # comment
│   │   ├── search.py        # search
│   │   ├── info.py          # info / lyric
│   │   ├── misc.py          # backend / provider / quality / theme / clear / view
│   │   └── help.py          # help / about 渲染
│   ├── i18n.py              # locale 解析、语言登记、t()、目录装载、缺失键记录
│   ├── locale/
│   │   ├── en.py            # 英语目录（MESSAGES，991 条）
│   │   └── zh_TW.py         # 繁体目录（zh_TW / zh_HK 共用）
│   ├── qrcode/              # 内嵌 python-qrcode（BSD-3，_vendor.py 逐字节保留）
│   └── selftest.py          # 17 项离线自检
├── tests/                   # pytest 套件（812 项，CI 每次都跑）
│   ├── conftest.py          # 隔离配置目录 / 固定语言的公共夹具
│   ├── test_aliases.py      # 别名一律小写字面量；英文界面下也能命中
│   ├── test_app.py          # 输出裁剪与浏览视口下标 / 退出词表只有一份 / 命令补全
│   ├── test_architecture.py # 依赖方向单向 + 命令层不许捅引擎私有成员
│   ├── test_backends.py     # 播放后端契约（可用性探测 / 能力降级 / 回退链）
│   ├── test_crypto.py       # AES NIST 向量 + 后端一致性 + weapi
│   ├── test_security.py     # 凭证不进历史、脱敏、三条输入通道
│   ├── test_paths.py        # 配置目录 / 数据目录 / 下载目录
│   ├── test_help.py         # 裸 help 的分组表与注册表不许漂移
│   ├── test_i18n.py         # locale 解析 + 消息目录零缺口
│   ├── test_keys.py         # 按键解析 + ESC 两义性 + 评论页输入态能退出
│   ├── test_repo_hygiene.py # 死代码清理 + 测试产物不许落进仓库
│   ├── test_textwidth.py    # 歧义宽度判定 + 边框/进度条按列排版
│   ├── test_render.py       # 面板排版：盒子/面板每行等宽 + 歌词文字对齐 + 列表行等宽
│   ├── test_history.py      # 上下键找回历史命令（浏览视图里 ↑↓ 滚一行，Ctrl-P/Ctrl-N 回填）
│   ├── test_engine.py       # 队列 / 歌词 / 缓存 / 编排层的公开 API
│   ├── test_providers.py    # 音源注册表 / 工厂 / 抽象接口
│   ├── test_cli.py          # 参数解析 + 三种入口 + 版本号单一来源
│   ├── test_selftest.py     # 内置自检的 pytest 包装
│   ├── test_compat.py       # 3.8 源码降级 + stdout/stderr 编码归一化
│   ├── test_client.py      # SSL 上下文（打包版根证书回退）+ 证书失败的提示
│   ├── test_terminal.py     # 全屏视图的按键提示行按优先级整段折叠（P3-16）+ 快捷栏整栏隐藏（v1.0.9）
│   ├── test_comment.py      # 评论页：条目光标 / 点赞 / 楼中楼内联展开 / 回复（v1.0.9）
│   ├── test_login.py        # 登录验证处网络故障 ≠ 凭证无效（P3-20）
│   ├── test_busy.py         # app.busy 的读写与清除
│   ├── test_command_split.py # cmd_download / cmd_login 拆分后接口与行为不变
│   ├── test_theme.py        # 主题目录是唯一来源 + 坏主题自动回退单色 + 反显属性
│   ├── test_winhost.py      # Windows 宿主判定（conhost 守卫 / VT 守卫）与 --conhost 开关
│   ├── test_metacache.py    # 附加信息的预取 / TTL+LRU 缓存 / single-flight / 短兜底（P3-27）
│   ├── test_decryptor.py    # NCM 解密隔离阈值（64 MB）与三种模式的判定
│   └── test_legacy_tools.py # 把 tools/*_test.py 接进 pytest
├── tools/                   # 开发工具（不进运行时）
│   ├── download_test.py     # 28 项：download 命令离线测试
│   ├── add_test.py          # 28 项：add 命令离线测试
│   ├── tui_sim_test.py      # 59 项：TUI 仿真（PTY 模拟）
│   ├── tui_test.py          # PTY 端到端（需真实 pty 设备）
│   ├── backend_test.py  make_shots.py  resize_debug.py  pty_size_test.py
│   ├── build_exe.py         # 打包成单文件可执行程序（见 §12）
│   ├── check_isa.py         # 产物的 CPU 指令集兼容性检查（见 §12.5）
│   ├── i18n_check.py        # 消息目录与源码一致性检查（CI 阻断）
│   ├── check_version.py     # 版本号单一来源校验（CI 阻断）
│   ├── check_commit_msg.py  # Conventional Commits 校验（CI 阻断）
│   └── ffbin/               # 静态 ffmpeg（gitignore，用户自行下载）
├── .github/workflows/       # GitHub Actions
│   ├── test.yml             # lint / test / consistency / commit-message
│   └── release.yml          # 构建三平台可执行程序
├── .github/ISSUE_TEMPLATE/  # 缺陷 / 功能 / 配置 三套模板
├── screenshots/             # 终端截图（.txt 快照 + .html 着色版 + .png 预览）
├── README.md  README_EN.md  # 用户文档（首行必须是 AI 作品警告）
├── CONTRIBUTING.md          # 贡献指南（面向人）
├── AGENTS.md                # 本文件：工程参考（面向 AI 代理与新贡献者）
├── SECURITY.md              # 安全问题私下报告方式
├── LICENSE  NOTICE  LICENSES/  # 代码 GPL-3.0 · 文档与预览图 CC BY-NC-SA 4.0 · 图标见 ICON-NOTICE.txt
├── icon.png  about_icon.txt # 应用图标与生成提示词（AI 生成，见 LICENSES/ICON-NOTICE.txt）
└── PUSH_GUIDE.md            # 发布流程（在仓库外，不入库）
```

### 1.1 依赖方向（单向，禁止反向导入）

```
main.py
  └─> ncm_player.app
        ├─> ncm_player.providers.* ──> client ──> crypto ──> constants
        │     └─> models, audio, cover
        ├─> ncm_player.metacache ──> models
        ├─> ncm_player.engine ──> backends.* , config, providers
        ├─> ncm_player.commands.* ──> registry, helpers, providers, models
        └─> ncm_player.ui.* ──> render, ansi, theme, textwidth
```

- **禁止** `commands/` 反向 import `app.py`；命令只通过传入的 `app` 参数使用应用。
  （现状：10 个命令模块都在 `TYPE_CHECKING` 块里 `from ..app import Application`，
  运行时无环。）
- **禁止** `ui/` 依赖 `commands/`；UI 只调用 `app.execute()`。
  （P2-13 已彻底解耦，**现在零例外**：
  - 评论页的业务逻辑（`comment_view` / `load_comments` / `load_more` / `toggle_floor` /
    `toggle_comment_like` / `send_comment` 等）在 `ui/comment.py`，
    `commands/comment.py` 与 `ui/terminal.py` 都从那里取；
  - `out_width()` 在 `textwidth.py`（`commands/` 与 `qrcode/` 都能用）；
  - Tab 补全需要的命令表通过 `Application.command_candidates()` /
    `Application.resolve_command()` 拿 —— **UI 不许直接 import `commands.registry`**。

  `tests/test_architecture.py` 用 AST 扫描盯着这条规矩，改代码时别把它破掉。）
- `constants.py` 只依赖 `i18n.t`，不依赖任何业务模块。

---

## 2. 命令系统规范

### 2.1 注册机制

```python
# ncm_player/commands/registry.py
COMMANDS: Dict[str, Callable[..., None]] = {}
ALIASES: Dict[str, str] = {}

def command(name, desc, usage="", aliases=(), subcmds=(),
            params=(), detail=(), examples=(), notes=(), see_also=()):
    def deco(fn):
        fn.desc = desc; fn.usage = usage
        fn.subcmds = list(subcmds); fn.params = list(params)
        fn.detail = list(detail); fn.examples = list(examples)
        fn.notes = list(notes); fn.see_also = list(see_also)
        COMMANDS[name] = fn
        for a in aliases:
            ALIASES[a] = name
        return fn
    return deco
```

命令函数签名固定为：

```python
def cmd_xxx(app: Application, args: List[str], raw: str) -> None:
    ...
```

- `args` = 已按空白切分的参数列表（**不含**命令名）
- `raw` = 整行原文
- 返回 `None`；出错请抛 `ApiError` 或调用 `app.error(...)`

> ⚠️ **副作用注册**：`ncm_player/commands/__init__.py` 里的子模块 import **不是**无用导入，
> 它们触发各模块的 `@command` 装饰器。删掉任何一条 import 都会导致对应命令消失。
> 清理未使用导入的脚本必须基于 AST 定位真实 import 语句，不能按文本匹配。

### 2.2 新增一条命令的完整步骤

1. 在 `ncm_player/commands/<域>.py` 里写 `cmd_xxx`，加 `@command(...)` 装饰器
2. 装饰器参数里 **所有面向用户的文案都过 `t()`**
3. `usage` 必须与实际解析行为**逐字一致**（`help <命令>` 直接展示它）
4. 若该命令出现在裸 `help` 的分组里，去 `commands/help.py` 的分组表加一行
5. 补 `en.py` / `zh_TW.py` 消息目录条目（见 §6）
6. 加离线测试到 `tools/` 下对应脚本
7. 更新 `README.md` 与 `README_EN.md` 的命令表

### 2.3 参数解析约定

```python
from .helpers import reject_extra_args, reject_unknown_value

if not reject_extra_args(app, args, "about"):   # 无参命令：拒绝一切多余参数
    return
if not reject_unknown_value(app, token, ("list", "one", "seq", "shuffle"), "mode"):
    return
```

- **无参命令**必须调 `reject_extra_args`（当前 14 条：about / clear / likes / logout / me /
  mine / next / pause / prev / rec / retry / stop / view）
  —— `info` 已有 `--all`，不再属于无参命令
- **枚举参数**必须调 `reject_unknown_value`，并给出合法值列表
- **选项可乱序**：`download` 的 `-q` / `-l` / `--no-cover` 在目标前后任意位置都合法

### 2.4 「序号 vs ID」判定规则（全项目统一）

纯数字且 **> 100000** → 视为网易云 ID；否则视为当前列表的序号。

| 命令 | 序号来源 |
| --- | --- |
| `play <N>` / `download <N>` / `add <N>` / `comment <N>` | 当前列表（搜索结果 / 歌单 / 专辑 / 队列） |
| `pl <N>` | 歌单列表（`top` / `rec` / `mine` / `search -t playlist`） |
| `album <N>` | 专辑列表（`search -t album`） |
| `artist <N>` | 歌手列表（`search -t artist`） |

解析工具在 `commands/helpers.py`：`resolve_playlist_id` / `resolve_album_id` / `resolve_artist_id` / `song_context`。

### 2.5 现有命令一览（36 条 / 67 别名）

| 命令 | 别名 | 用法 |
| --- | --- | --- |
| `about` | `version` | `about` |
| `add` | `添加` `加入` | `add [序号\|歌曲ID]`（**不带参数＝当前正在播放的歌曲**） |
| `album` | `专辑` | `album <序号\|专辑ID>` |
| `artist` | `歌手` | `artist <序号\|歌手ID>` |
| `backend` | `内核` | `backend [auto\|mpv\|ffmpeg\|mpg123\|sim]` |
| `clear` | `cls` `清屏` | `clear` |
| `comment` | `cm` `评论` | `comment [序号]` |
| `daily` | `每日推荐` | `daily [pl]` |
| `download` | `dl` `下载` | `download [目标] [-q <音质>] [-l] [--no-cover]` |
| `fm` | `私人fm` | `fm [trash]` |
| `help` | `h` `?` `帮助` | `help [命令]` |
| `info` | `song` `歌曲信息` | `info [--all]` |
| `likes` | `红心` `love` | `likes` |
| `list` | `queue` `ls` `播放列表` | `list [clear]` |
| `login` | `登录` | `login [qr\|sms <手机号> [验证码]\|pass <手机号>\|email <邮箱>\|cookie <MUSIC_U>]` |
| `logout` | `登出` | `logout` |
| `lyric` | `lrc` `歌词` | `lyric [on\|off\|trans\|roman\|full\|offset <±秒>]` |
| `me` | `whoami` `账号` | `me` |
| `mine` | `my` `我的` | `mine` |
| `mode` | `播放模式` | `mode [list\|one\|seq\|shuffle]` |
| `next` | `n` `skip` | `next` |
| `pause` | `resume` `toggle` `空格` | `pause` |
| `pl` | `playlist` `歌单` | `pl <序号\|歌单ID> [play]` |
| `play` | `p` `播放` | `play [序号\|all\|歌曲ID\|关键词]` |
| `prev` | `previous` `b` | `prev` |
| `provider` | `音源` | `provider [名字]` |
| `quality` | `音质` | `quality [lower\|standard\|higher\|exhigh\|hires\|lossless]` |
| `rec` | `recommend` `推荐` | `rec` |
| `retry` | `reload` | `retry` |
| `search` | `s` `搜索` | `search <关键词> [-t <类型>] [-p <页码>]` |
| `seek` | `跳转` | `seek <+秒\|-秒\|秒\|mm:ss\|百分比>` |
| `stop` | `停止` | `stop` |
| `theme` | `主题` | `theme [主题名]`（主题 id = `ncm_player/theme/*.json` 的文件名主干） |
| `top` | `toplist` `排行榜` | `top [序号]` |
| `view` | `pager` `浏览` | `view` |
| `vol` | `volume` `音量` | `vol [0-100\|+N\|-N]` |

**别名的约定**：别名一律是**小写字面量**，不过 `t()`，也不随界面语言变化。
`registry.command()` 统一按小写注册，`app.execute()` 与 Tab 补全也按小写查，
所以 `Charts` / `CHARTS` / `charts` 都能命中 `top`。

- 中文别名（`排行榜`、`歌单`、`歌词` …）在**任何界面语言**下都照常可用；
- 英文别名（`charts`、`browse`、`lyrics`、`recommended`、`space` …）是固定字面量，
  不会再出现「英文界面下别名被翻译成大写开头、小写化后查不到」的问题；
- 别名不能含空格（`line.split()` 会把它截断），也不要和别的命令名撞车；
- 约束由 `tests/test_aliases.py` 钉住。

---

## 3. 接口规范

### 3.1 双通道

| 通道 | 调用方式 | 端点 | 说明 |
| --- | --- | --- | --- |
| `api` | `self.request("/api/xxx", data)` | `https://music.163.com/api/xxx` | 明文 POST，参数直接 urlencode |
| `weapi` | `self.request("/api/xxx", data, weapi=True)` | `https://music.163.com/weapi/xxx` | 加密通道，自动带 `csrf_token` |

> `/api/xxx` 传 `weapi=True` 时，`request()` 会自动把路径前缀 `/api/` 换成 `/weapi/`。

### 3.2 weapi 加密

`crypto.weapi_encrypt(payload) -> (params, encSecKey)`

- AES-128-CBC，密钥 `WEAPI_PRESET_KEY = b"0CoJUm6Qyw8W8jud"`，IV `WEAPI_IV = b"0102030405060708"`
- `params` = AES-CBC 加密后再 hex 的 `{"params": ..., "encSecKey": ...}` 的 JSON
- `encSecKey` = RSA 加密的 `"0CoJUm6Qyw8W8jud"`，公钥固定在 `constants.WEAPI_RSA_MODULUS`，指数 `0x10001`
- 全部自己实现（`crypto.py`），**不依赖 pycryptodome**

### 3.3 `request()` 参数

```python
def request(self, path, data=None, weapi=False, method=None,
            timeout=15.0, retries=2) -> Dict[str, Any]
```

- 默认 POST；`method="GET"` 走 GET
- `retries=0` 用于「不该重试」的接口（登录、评论发表）
- 失败抛 `ApiError(message, code)`，message 面向用户
- HTTP 405/406 直接抛错不重试；其余网络异常按 `0.6 * (attempt+1)` 秒退避

### 3.4 错误码语义

`client.friendly_code_message(code, raw)` 统一映射（`client._CODE_HINTS`）：

| code | 含义 |
| --- | --- |
| 301 / -100 / -101 | 需要登录 |
| 802 / 803 | 登录确认中 / 登录成功 |
| 405 / 406 | 接口被拒 |
| 500 | 服务端异常 |
| 502 | 账号或密码错误 |
| -460 / -462 | 触发风控 |

`playlist_add_tracks` 有**专属**语义（覆盖通用映射）：
502 = 歌单里已有该歌曲 · 404 = 歌单不存在或无权限 · 400 = 歌曲已下架。

> **`ApiError`（服务端给了应答）vs `NetworkError`（压根没拿到应答）**：
> `client.NetworkError` 是 `ApiError` 的子类，专门表示**传输层失败**
> （DNS / 连接 / 超时 —— 服务端**根本没应答**）。
> 两者必须**分开报**：混在一起会让用户以为凭证失效而**反复重新登录**（P3-20 已修）。
> 提供方层（`providers/netease.py`）不许把网络故障压成 `None`。

### 3.5 端点清单（`providers/netease.py` + `client.py`）

| 方法 | 端点 | 通道 |
| --- | --- | --- |
| `search(kind=song)` | `/api/cloudsearch/pc` | api |
| `search(kind≠song)` | `/api/search/get` | api |
| `search_suggest` | `/api/search/suggest/web` | weapi |
| `song_detail` | `/api/v3/song/detail`（`c` = JSON 数组串，200 一批） | weapi |
| `song_meta` | `/api/v3/song/detail`（`publishTime`）＋ `/api/v1/album/{id}`（首发时间缺失时回退）＋ `/api/song/play/about/block/page`（bpm / 曲风 / 语种 / 推荐标签 / 播放次数）；可选 `budget` 覆盖总时限（前台 `info` 给 5 秒，后台预取用默认 12 秒） | weapi + api |
| `song_urls` | `/api/song/enhance/player/url` | api |
| `song_download_url` | `/api/song/enhance/download/url` | api |
| `lyric_raw` | `/api/song/lyric`（`tv/lv/rv/kv=-1`） | api |
| `cover_url` / `cover_bytes` | 由 `album()` 兜底查 | — |
| `playlist_meta` | `/api/v6/playlist/detail` | api |
| `toplists` | `/api/toplist` | weapi |
| `hot_categories` | `/api/playlist/hot` | GET |
| `playlists_by_cat` | `/api/playlist/list` | GET |
| `personalized_playlists` | `/api/personalized/playlist` | weapi |
| `artist` | `/api/artist/{id}` | GET |
| `artist_top_songs` | `/api/artist/top/song` | GET |
| `album` | `/api/v1/album/{id}` | weapi |
| `account` | `/api/nuser/account/get` | weapi |
| `user_playlists` | `/api/user/playlist` | weapi |
| **`playlist_add_tracks`** | **`/api/playlist/manipulate/tracks`** | **weapi** |
| `likelist` | `/api/song/like/get` | weapi |
| `daily_songs` | `/api/v3/discovery/recommend/songs` | weapi |
| `daily_playlists` | `/api/v1/discovery/recommend/resource` | weapi |
| `personal_fm` | `/api/v1/radio/get` | weapi |
| `fm_trash` | `/api/radio/trash/add` | weapi |
| `like` | `/api/radio/like` | weapi |
| `post_comment` | `/api/resource/comments/add` 或 `/reply` | weapi |
| `comments` | `/api/v2/resource/comments`（v1.0.9 从 v1 换过来；v2 的分页要 `pageNo` **与** 上一页 `cursor`） | 非 weapi |
| `comment_floor` | `/api/v2/resource/comment/floor/get`（v1.0.9；v1 兜底 `/api/resource/comment/floor/get`；分页游标是响应里的 `data.time`） | 非 weapi |
| `like_comment` | `/api/v1/comment/like` 或 `/api/v1/comment/unlike`（v1.0.9；`code=200` **不代表成功** —— 不存在的评论返回 `code=200` + `msg='nexist'`） | weapi |
| `qr_key` | `/api/login/qrcode/unikey` | weapi |
| `qr_check` | `/api/login/qrcode/client/login` | weapi |
| `login_cellphone` | `/api/w/login/cellphone` | weapi |
| `send_captcha` | `/api/sms/captcha/sent` | weapi |
| `login_email` | `/api/w/login` | weapi |
| `logout` | `/api/logout` | weapi |
| 匿名注册 | `/api/register/anonimous` | weapi |

> ### ⚠️ 加歌单端点踩坑记录
> 网易云**已迁移**加歌单端点。旧路径 `/api/playlist/tracks`、`/api/playlist/tracks/add`、
> `/api/playlist/track/add` 一律 404 或 400。
> **唯一可用端点：`/api/playlist/manipulate/tracks`**，参数必须是：
> - `op=add`（`del` 删歌）
> - `pid` = 歌单 ID
> - `trackIds` = **JSON 数组字符串**，如 `"[1357375695]"`（用旧参数名 `tracks` 直接 400）
>
> 另外：`/weapi/*` 路径**一律返回空响应**（连瞎写的路径也是），不能靠它判断端点是否存在；
> 只有 `/api/*` 才有明确的 404 JSON 提示。探测端点时用 `/api/` 通道。

### 3.6 认证

- Cookie 存 `<配置目录>/cookies.txt`（`MozillaCookieJar` 格式）
- 设备指纹存 `<配置目录>/device.json`（`deviceId` / `_ntes_nuid` / `WNMCID` / os / appver …）
- 每个请求额外附加设备 Cookie（`_extra_cookies()`）
- `MUSIC_U` 存在即视为已登录（`client.logged_in`）
- **凭证绝不入库**（`.gitignore` 已排除 `*.cookie` / `*.cookies` / `.ncm_*` / `config_local.*`）

---

## 4. 配置、路径与环境变量

### 4.1 配置项（`config.py` `Config.DEFAULTS`，落盘为 `config.json`）

| 键 | 默认 | 取值 | 含义 |
| --- | --- | --- | --- |
| `backend` | `"auto"` | `auto`/`mpv`/`ffmpeg`/`mpg123`/`sim` | 播放内核（`ffmpeg` 是 `ffplay` 的别名） |
| `provider` | `"netease"` | 音源提供方名 | 音源抽象层，见 `ncm_player/providers/`（`provider` 命令可切换） |
| `quality` | `"exhigh"` | `lower`/`standard`/`higher`/`exhigh`/`hires`/`lossless` | 音质偏好 |
| `volume` | `80` | 0–100 | 音量 |
| `mode` | `"list"` | `list`/`one`/`seq`/`shuffle` | 播放模式 |
| `theme` | `"color"` | 主题 id | 主题；id = `ncm_player/theme/*.json` 的**文件名主干**（`color` / `mono` / `amethyst` / …）。主题文件损坏或丢失时**自动回退单色主题** |
| `translation` | `true` | bool | 显示歌词翻译 |
| `roman` | `false` | bool | 显示罗马音 |
| `page_size` | `30` | int | 搜索每页条数 |
| `show_queue` | `true` | bool | 是否显示队列 |
| `download_dir` | `""` | 路径 | 空 = `APP_ROOT/download/` |

`Config.set(key, value, save=True)` 会立刻落盘。

### 4.2 环境变量

| 变量 | 作用 |
| --- | --- |
| `NCM_CONFIG_DIR` | 强制指定配置目录（测试时用它隔离） |
| `NCM_LANG` | 强制指定语言（`--lang` 就是通过它生效的） |
| `NCM_MUSIC_U` | **登录凭证**：从这里读不会进 shell 历史 |
| `XDG_CONFIG_HOME` | 配置目录候选之一 |
| `XDG_DATA_HOME` | 数据目录基准（下载目录落在它下面） |
| `NCM_CRYPTO_BACKEND` | 加密后端：`auto` / `python` / `cryptography` / `pycryptodome` |
| `NCM_DECRYPT_MODE` | NCM 解密方式：`auto` / `process` / `inline` |
| `NCM_DECRYPT_MIN_BYTES` | 超过多少字节才走进程隔离（默认 8 MB） |
| `NCM_I18N_STRICT` | 设为 1 时，消息键查不到会往 stderr 告警 |
| `NCM_AMBIGUOUS_WIDTH` | 强制歧义宽度字符按几列渲染：`1` 或 `2`。不设时 Windows 按控制台代码页自动探测（CJK 代码页=2），其它平台=1 |
| `COLUMNS` / `LINES` | 终端尺寸（无 TTY 时的兜底） |
| `LC_ALL` / `LC_MESSAGES` / `LANG` / `LANGUAGE` | locale 探测 |

### 4.3 目录约定

配置目录解析顺序（`util.config_home()`，取第一个可写的）：

```
$NCM_CONFIG_DIR  →  $XDG_CONFIG_HOME/ncm-player  →  ~/.config/ncm-player
                 →  $APP_ROOT/.ncm-player        # 便携模式
```

> ⚠️ **候选链里没有临时目录**。以前最后一档是 `$TMPDIR/ncm-player`，
> 系统清理临时目录后配置、Cookie、设备标识会全部消失，用户只看到
> 「突然退出登录、设置全没了」，而且无处可查。宁可启动失败并给出
> 明确指引（提示设置 `NCM_CONFIG_DIR`），也不要静默丢数据。

目录内容：

```
<配置目录>/
├── config.json     # Config
├── cookies.txt     # 登录凭证（勿外传）
├── device.json     # 设备指纹
└── cache/          # 本地歌曲缓存（直连播放失败时兜底）
```

下载目录（`audio.default_download_dir()`）：

```
$XDG_DATA_HOME/sharkwave/download/     # 默认 ~/.local/share/sharkwave/download
```

> ⚠️ **不再落在程序目录**。程序目录可能是只读的（`/Applications`、
> `/usr/local/bin`），打包成单文件运行时还可能是 PyInstaller / Nuitka
> 的临时解压目录，下载的歌会被系统清理。只有数据目录不可写时才退回
> `APP_ROOT/download`。

目录内容：

```
<下载目录>/
├── <歌曲名> - <歌手>.mp3|.flac|.m4a|.ogg|.wav
├── <歌曲名> - <歌手>.jpg          # 旁挂封面（无法内嵌时）
├── <歌曲名> - <歌手>.lrc          # 旁挂歌词（-l 时）
├── <歌曲名> - <歌手>.trans.lrc    # 翻译歌词
├── <歌曲名> - <歌手>.rom.lrc      # 罗马音
└── <歌单名|专辑名>/               # 整单/整专辑落此子目录
```

- **跨 NTFS / ext4 安全**：`audio.sanitize_dirname()` 处理 NTFS 保留设备名
  （`CON`/`PRN`/`AUX`/`NUL`/`COM1-9`/`LPT1-9`）、非法字符、200 字节上限
- `sanitize_filename()` 同理，180 字节上限

### 4.4 路径基准

**源码运行时一律用 `constants.APP_ROOT`**（包目录的上一级），不要直接用 `__file__`。
拆包后 `__file__` 指向 `ncm_player/`，直接用会算错下载目录与便携配置路径。

**打包成可执行程序后**，`APP_ROOT` 由 `constants._app_root()` 计算，规则是：

| 运行环境 | 判定依据 | `APP_ROOT` 取值 |
| --- | --- | --- |
| 源码运行 | `sys.frozen` 为 False 且 `argv[0]` 是 `*.py` | 项目根目录 |
| PyInstaller onefile | `sys.frozen` 为 True | `dirname(sys.executable)` |
| Nuitka onefile | `sys.frozen` 仍为 **False**，但 `argv[0]` 是可执行文件名 | `dirname(argv[0])` |

> ⚠️ Nuitka 的 onefile 模式下 `sys.executable` 指向**解压出来的临时 python**，
> `sys.frozen` 也保持 False —— 只判 `sys.frozen` 会把下载目录指到 `/tmp/onefile_xxx`，
> 每次运行路径都不同，下载的歌会被系统清理。改代码涉及路径时务必覆盖这三种情形。

---

## 5. 播放后端规范

### 5.1 抽象接口（`backends/base.py`）

```python
class PlaybackBackend:
    name: str
    capabilities: set          # exact / pause / seek / volume
    @classmethod
    def available(cls) -> bool         # 二进制是否存在
    @classmethod
    def probe(cls) -> Tuple[bool, str] # (是否可用, 说明)

    def start(self, url, offset=0.0, duration=0.0,
              on_end=None, on_error=None) -> None
    def stop(self) -> None
    def pause(self) -> bool
    def resume(self) -> bool
    def is_playing(self) -> bool
    def seek(self, position: float) -> bool
    def set_volume(self, volume: int) -> bool
    def position(self) -> float
```

### 5.2 内置后端

| 类 | name | 能力 | 适配平台 | 依赖 |
| --- | --- | --- | --- | --- |
| `MpvBackend` | `mpv` | exact / pause / seek / volume | Linux / macOS | `mpv`（IPC 控制，推荐） |
| `FfplayBackend` | `ffplay` | pause / seek | Linux / macOS / Windows | ffmpeg 家族：有 `ffplay` 就用 `ffplay`，无则退回 `ffmpeg` |
| `Mpg123Backend` | `mpg123` | pause / seek | Linux / macOS | `mpg123` |
| `SimBackend` | `sim` | —— | 全平台 | 无（不出声，模拟进度/歌词/队列） |

选择逻辑（`backends/__init__.py` `detect_backend`）：
回退路径固定为 **`mpv → ffmpeg → mpg123 → sim`** —— `auto` 时按这个顺序逐个 `probe()`，
第一个能出声的胜出，全不可用则落 `sim`。
显式指定的后端不可用时返回 `(None, 原因)`，由上层（`BackendManager`）说清楚原因并退回自动探测，
不闷声换成 `sim`。`ffmpeg` 是 `ffplay` 的别名，两者在命令行里等价。

启动参数 `--backend` **只对本次运行生效**（不写进配置）：写进配置就再也回不到「自动探测」了；
要持久化请用界面里的 `backend` 命令。

**平台适配**（`backends/__init__.py` 的 `BACKEND_PLATFORMS`）：这张表是**静态**说明，
回答「这个内核在哪些平台上能用」，**不检测当前机器是什么系统**。切换内核时
（界面里的 `backend` 命令与启动参数 `--backend`）程序会提示所选内核适配哪些平台。

`mpv` 的 JSON IPC 在 Unix 上是 AF_UNIX socket 文件、在 Windows 上是命名管道，
两者是不同的 IPC 机制 —— 本项目的实现只在 Unix 上成立，**Windows 暂不覆盖 mpv**
（已定方案：Windows 上把 mpv 排除出候选池，回退链落到 ffplay）。
`ffmpeg` 家族的 `ffplay` 走 SDL，三个平台都能出声；但「无 `ffplay` 时改用 `ffmpeg`
播放」这条备选路径要探测音频输出设备，当前**只适配 Linux**（`alsa → pulse → null`）。

---

## 6. i18n 规范

### 6.1 机制

**消息键 = 源码里的简体中文原文**。简体中文是源码语言，不需要目录；
`en.py` / `zh_TW.py` 是 `键 → 译文` 的字典。

```python
from .i18n import t
app.println(t('播放失败：{reason}', reason=reason))
```

`t()` 查找顺序：当前语言目录 → 英语目录（`DEFAULT_LANG`）→ 消息键本身。
占位符走 `str.format`，译文缺占位符时**吞掉异常**退回未格式化文本（不让界面崩）。

### 6.2 语言登记表（`i18n.py`）

```python
LANGUAGES      = {"en": "English", "zh_CN": "简体中文", "zh_TW": "繁體中文", "zh_HK": "繁體中文（香港）"}
DEFAULT_LANG   = "en"
LOCALE_TO_LANG = {"zh_cn": "zh_CN", "zh_tw": "zh_TW", "zh_hk": "zh_HK", "en": "en"}
CATALOG_MODULE = {"en": "en", "zh_CN": None, "zh_TW": "zh_TW", "zh_HK": "zh_TW"}
LIST_SEP       = {"en": ", ", "zh_CN": "、", "zh_TW": "、", "zh_HK": "、"}
```

> **刻意不做「非中文即英语」这类硬编码分支**。语言必须通过 `LOCALE_TO_LANG` 显式登记，
> 目录通过 `CATALOG_MODULE` 显式挂载；无法识别的 locale 一律回退 `DEFAULT_LANG`。
> 新增语言 = 两张表各加一条 + 补一份 `ncm_player/locale/<语言>.py`。

locale 优先级：`--lang` → `NCM_LANG` → `LC_ALL` → `LC_MESSAGES` → `LANG` → `LANGUAGE`。
Windows 的 `cmd.exe` / PowerShell 默认不设这些变量，此时改走系统 API：
`GetUserDefaultLocaleName()`（BCP-47，如 `zh-CN`）→ `locale.getdefaultlocale()`
→ ANSI 代码页（`936`/`54936` = 简中，`950` = 繁中）。
`resolve_language()` 静默回退；`resolve_language_strict()` 识别不了返回 `None`（用于 `--lang` 校验）。
`zh_SG` / `zh-Hans-*` / `zh-Hant-*` / `zh-MO` 这些变体都已在 `LOCALE_TO_LANG` 里登记。

> **语言必须在导入任何调用 `t()` 的模块之前定下来。**
> 消息键在**导入期**就定型了（命令注册表的 `@command` 装饰器是典型例子），
> 那一刻 `t()` 会把语言锁死，之后再怎么改都推不动。
> 所以 `ncm_player/__init__.py` 在导入 `.constants` 之前先调
> `i18n.apply_language_option(sys.argv[1:])` 把 `--lang` 吃掉 ——
> `main.py` / `python -m ncm_player` / `sharkwave` 三种入口共用这一条路径。
> 新增「导入期就会调用 `t()`」的模块时，务必确认它在这条引导路径之后才被导入。

### 6.3 新增一条消息的步骤

1. 源码里写 `t('新的消息文本')`
2. 用 AST 扫描全项目 `t('...')` 调用，拿到全部键（**别用正则**）
3. 在 `locale/en.py` 与 `locale/zh_TW.py` 补对应条目
4. 校验：`en` 与 `zh_TW` 对源码键 **零缺口**，且 `zh_TW ⊆ en`

```bash
# 校验脚本要点（AST，不用正则）
python3 - <<'PY'
import ast, os, sys
sys.path.insert(0, '.')
from ncm_player.locale import en, zh_TW
keys = set()
for base, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in {'__pycache__', '.git', 'locale', 'ffbin'}]
    for f in files:
        if not f.endswith('.py'): continue
        try: tree = ast.parse(open(os.path.join(base, f), encoding='utf-8').read())
        except SyntaxError: continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == 't' and n.args:
                a = n.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str): keys.add(a.value)
print('源码键', len(keys), '| en 缺', len(keys - set(en.MESSAGES)), '| zh_TW 缺', len(keys - set(zh_TW.MESSAGES)))
print('zh_TW ⊆ en:', not (set(zh_TW.MESSAGES) - set(en.MESSAGES)))
PY
```

### 6.4 繁体转换规则

繁体目录由「台湾用语词表 → 字形转换」两步生成，**顺序不能反**：

1. 先按词表做词义替换：当前列表→目前清單、软件→軟體、程序→程式、缓存→快取、
   用户→使用者、登录→登入、队列→佇列、默认→預設、内核→核心、信息→資訊、目录→目錄、文件→檔案 …
2. 再做简→繁字形转换（`zhconv`，`zh-hant`）
3. 后处理：`裏` → `裡`

> ⚠️ **禁止用正则重写 `locale/*.py`**。正则会破坏转义序列（`\u3000` 被二次转义）并丢掉
> 含引号 / 换行的条目。必须以 AST 或 `repr()` 重新序列化整个文件。
> 繁体目录必须保持 `zh_TW ⊆ en`。

### 6.5 导入期定型陷阱

类属性如 `label = t('模拟播放')` 在**导入时**就定型了。语言必须在**导入包之前**确定，
所以 `main.py` 用 `_preparse_lang()` 预先写 `NCM_LANG` 环境变量，再 import 包。

---

## 7. 数据模型（`models.py`）

```python
Song       id, name, artists, artist_ids, album, album_id, cover, duration,
           fee, mv_id, alias, privilege, no, reason
Playlist   id, name, creator, track_count, play_count, update_frequency, description, tags, kind
Album      id, name, artist, artist_id, size, publish, kind
SongMeta   publish_time, album_publish_time, publish_from_album, bpm, genres,
           language, tags, play_count, first_listen
Artist     id, name, music_size, album_size, brief, fans_count, kind
LyricLine  time, main, trans, rom
LyricSheet （build / parse_lrc / index_at / text_at / empty）
ResultSet  kind, items, total, page, page_size, query, offset
```

- 每个模型都有 `from_api(raw)` 构造器与 `row()` 渲染器
- `SongMeta` 是**附加信息**模型：这些字段不在搜索结果里，要另外查接口；
  缺字段就留空（界面上显示 `--`），取信息的代码**不许抛异常**
- `SongMeta` 的取用走 `ncm_player/metacache.py`（P3-27）：
  播放时后台预取、TTL 5 分钟 / 最多 64 首的 LRU 缓存、single-flight，
  `info` 未命中时**最多等 5 秒**。新增/改动这条链路时别绕过预取器直接调
  `api.song_meta()` —— 那样会把同步阻塞重新引回来
- 发布日期统一走 `models.format_publish_date(ms)`：网易云的 `publishTime`
  是**北京时间零点**的时间戳，必须按 **UTC+8** 换算，
  用 `time.localtime` 会让非 UTC+8 的用户看到差一天的日期
- `ResultSet.kind_cn` 是类型的中文显示名（走 `t()`）
- `Song.privilege` 保存 VIP / 试听片段信息，影响播放与下载提示

---

## 8. 应用层与 UI

### 8.1 `Application`（`app.py`）

```python
app.api       # MusicProvider 实例（默认 NeteaseProvider）
app.engine    # PlayerEngine
app.cfg       # Config
app.cfg_dir   # 配置目录
app.results   # Optional[ResultSet]  ← 当前列表
app.user      # 账号信息
app.messages  # 输出缓冲（供 view 翻页）

# 输出
app.println(text, *styles)   # styles: **语义角色**（"text" / "muted" / "border" /
                             # "error" / "success" / "warning" / "info" / "focus" …）
                             # 具体颜色由当前主题决定，见 §8.4
app.heading(text)  app.ok(text)  app.warn(text)  app.error(text)  app.info(text)
app.table(rows, header=None, footer=None)  app.blank()

# 任务
app.run_job(name, fn)      # 提交后台任务（单 worker 队列）
app.has_pending_jobs()     # 是否还有任务在跑
app.pump_events()          # 取回后台结果
```

> ⚠️ **`run_job` 是单线程 worker 队列**。耗时超过数秒的任务（如扫码轮询，最长 3 分钟）
> 会独占 worker，期间所有其它后台任务排队——界面看起来「卡住」。
> 长轮询请用 `threading.Thread(target=..., daemon=True).start()`，不要走 `run_job`。

### 8.2 界面

- `ui/terminal.py`：TUI。三种布局随终端宽度自动切换
  - 宽屏双栏（≥ 96 列）/ 中屏堆叠（≥ 64 列）/ 窄屏极简
    （阈值在 `ncm_player/render.py:178` `adaptive_layout()`，**不是** 110 列）
  - 三个全屏视图：浏览（`view` / PgUp）、二维码（`login qr`）、评论（`comment`）
  - **评论页的光标是「条目级」**（v1.0.9）：`app.cm_sel` 是**条目下标**，
    `app.cm_offset` 仍是**行级**视口。一条评论是一条，展开后的一条回复也是一条。
    `j/k/↑/↓` 挪条目并把选中条目的起始行滚进视口；`PgUp/PgDn/空格` 翻的仍是**行**。
    **别把光标退回行级** —— 点赞 / 楼中楼 / 回复都要知道「操作的是哪一条」。
    按键：`s` 展开-收起楼中楼 · `v` 点赞 · `i` 回复当前条目 · `c` 发表新评论 ·
    `l` 按上下文加载更多（展开块内 → 更多回复；否则 → 更多评论） ·
    `Enter` 始终加载更多评论 · `r` 重载主列表**与已展开的回复**。
  - **歧义宽度**：East_Asian_Width=A 的字符（盒绘 `│─╭`、进度条 `█`、`▶`、`…`）
    在 CJK Windows 控制台里占 **2 列**，其它终端占 1 列。判定在
    `textwidth.ambiguous_width()`（Windows 按控制台代码页自动探测，
    `NCM_AMBIGUOUS_WIDTH=1|2` 可覆盖）。画边框 / 进度条 / 分隔线必须用
    `textwidth.repeat_disp()` 按**列数**换算，不能写 `ch * n`。
- `ui/plain.py`：PlainUI，无 ANSI、逐行输出，适合管道与脚本
- `ncm_player/winhost.py`：**Windows 宿主判定 + 启动守卫**
  - 本程序是**重绘型 TUI**（备用屏幕 + 光标定位 + 盒绘边框 + 东亚宽字符），
    在 **conhost**（`cmd.exe` / 传统 PowerShell 的控制台宿主）上渲染问题很多；
  - 判定**只看环境变量**（`WT_SESSION` / `TERM_PROGRAM` / `WT_PROFILE_ID` …），
    **不要**改成调 Win32 API —— 那样 Linux 上的 CI 就测不到这条路径；
  - 检测到 conhost 时 `cli.py::_guard_conhost()` **直接拒绝启动**（连
    `Application` 都不建，**不渲染任何界面**），提示用户装 Windows Terminal；
  - `--conhost` 强制放行（先打印一条醒目警告）——
    **用 conhost 时遇到的任何错误不提供任何支持**；
  - `--plain` 与非 TTY **故意放行**（管道 / 脚本 / 自检不渲染界面，拦了是误伤）；
  - mintty（Git Bash，`MSYSTEM`）与 VS Code 集成终端（`TERM_PROGRAM=vscode`）
    有口子，**别把这两个口子删掉**。
- `ui/prompt.py`：`prompt_secret(app, label, callback, secure=True)`
  - `secure=True` 密码掩码（`login pass`）
  - `secure=False` 明文回显（短信验证码、歌单序号）

### 8.3 按键（`keys.py`）

`parse_input(buffer) -> (List[KeyEvent], 剩余字节)`

- `KeyEvent(kind="kind_char", char=...)` 或 `KeyEvent(kind="key", name=...)`
  （**注意**：字符事件的 kind 是 `"kind_char"`，不是 `"char"`；`keys.py:14` 的 docstring
  仍写着旧的 `char / key`，以代码为准）
- 特殊键名：`up` `down` `left` `right` `home` `end` `delete` `pgup` `pgdn` `insert`
  `shift-tab` `enter` `backspace` `tab` `esc` `eof`
- Ctrl 键：`ctrl-a` `ctrl-b` `ctrl-c` `ctrl-d` `ctrl-e` `ctrl-l` `ctrl-n` `ctrl-p` `ctrl-u` `ctrl-w`

> ✅ **`ctrl-b` 已修**（P2-16）。此前 `_CTRL_KEYS` 映射表**缺 `2: "ctrl-b"`** ——
> `0x02` 不在表里、又 `< 0x20`，于是被「其它控制字符静默丢弃」的分支吞掉，
> 压根不产生按键事件；而 `ui/terminal.py` 的四处 `ctrl-b` 处理因此是
> **永远进不去的死代码**。这是**所有平台共有**的解析层缺口（不是读键层问题）：
> Linux/macOS 走 `os.read()`、Windows 走 `msvcrt.getwch()`，
> 两边最终都汇到同一个 `keys.parse_input()`，Ctrl-B 的字节值在两边都是 `0x02`。
> 也就是说「文档承诺的功能从未真正工作过」（初始提交 `f0e90b5` 就是这样，
> 而初始 README 第 123 行已经在宣传 `Ctrl-B`）。
> 修法：`_CTRL_KEYS` 补一行 `2: "ctrl-b"`；并在 `tests/test_keys.py` 加一条
> **交叉断言**（UI 引用的键名 ⊆ 解析层能产出的键名）—— 此前 23 项按键测试里
> **没有任何一项断言 Ctrl 映射表**，这正是该缺陷逃过 CI 的原因。
> 改键位相关文案前先去 `keys.py` 对一遍，**别默认「文档写了 = 功能有」**。

**ESC 的两义性**（`keys.py`）：`ESC` 既是独立按键，也是 CSI 序列（方向键等）的前缀，
字节层面无法区分。约定是：`parse_input` 遇到**缓冲区末尾的孤立 ESC** 时
**不消费它**，而是留在「未消费的字节」里；调用方（`ui/terminal.py` 的读键线程）
再等 `keys.ESC_TIMEOUT`（0.05 秒）：

- 这段时间内来了后续字节 → 说明它是某个序列的前缀，拼起来重新解析；
- 没来 → 调 `keys.flush_esc()` 判定成 `KeyEvent("key", name="esc")`。

POSIX 端用 `select` 等这 0.05 秒；Windows 端不用等 —— 那边方向键是按扫描码
**合成**出来的完整 ANSI 串（`ui/winconsole.py`），`getwch()` 返回的孤立 `'\x1b'`
只可能是 Esc 键本身。

常用交互键：`q`/`esc` 退出全屏视图 · `PgUp` 回看输出（`ctrl-b` 同义）· `ctrl-l` 重绘 · `g` 跳到最顶部。

**浏览页里 `↑` / `↓` 是「滚一行」**，不是回填历史；
**评论页里 `↑` / `↓` 是「上下挪条目」**（一条评论、或已展开的一条回复）；
**回填历史命令用 `Ctrl-P` / `Ctrl-N`**（在浏览页内同样有效）。
主页面底部还有一行**快捷键栏**：`Ctrl-S` 搜索 · `Ctrl-Space` 播放 / 暂停 ·
`F3` 上一首 · `F4` 下一首 · `+` / `-` 调音量（**输入行为空时**才生效）。
音量键**四个符号都注册**（`-` `_` `=` `+`）—— 没有小键盘时 `+` 要按住 shift，
只注册 `+` 会让人按不出来。

**快捷键栏放不下就整栏不画**（v1.0.9）：宽度按**当前语言的实际显示列宽**算
（整栏：中文 79 列、英文 76 列），**每帧重算**（终端随时会 resize）。
放不下时 `bottom_rows` 从 2 变 1 —— 那一行**还给输出 / 实况区**，
命令行成为**最后一行**，光标落在最后一行。**不留空行**、**不切半句**。
浏览页 / 评论页的 `_fold_hint` 折叠逻辑**不受影响**。

**搜索结果页按 `l` 加载更多**（v1.0.7 起；`more` 命令已移除）：
和评论页同一个手势。`l` 是 `list` / `login` / `logout` / `lyric` 的首字母，
所以吞掉 `l` 之后**必须能把它补回来** —— 紧接着的字符若能拼出某个命令的
前缀（`li` / `ll` / `ly` / `ls`），就把 `l` 还回去
（判断用 `app.command_candidates()`，Tab 补全用的同一个函数，别处**别再抄一份**）。

---

### 8.4 主题（`ncm_player/theme/`）

主题系统从 v1.0.6 起是**文件驱动**的：

| 文件 | 职责 |
| --- | --- |
| `ncm_player/theme/spec.py` | JSON 解析与校验（`parse_color` / `parse_theme` / `load_theme_file`） |
| `ncm_player/theme/core.py` | 目录扫描、装载、渲染（`Theme.paint` / `strip_ansi` / `fallback_spec`） |
| `ncm_player/theme/__init__.py` | 对外导出 |
| `ncm_player/theme/*.json` | **11 套主题文件** —— **主题列表的唯一来源** |
| `ncm_player/theme/THEME_DEV.md` | **主题开发说明**（格式 / 角色表 / 降级 / 限制 / 校验清单） |

规矩（`tests/test_theme.py` 盯着）：

1. **代码里不许再出现主题清单** —— 主题表从目录扫描得来，
   `test_no_hardcoded_theme_table_in_code` 用 AST 扫字典字面量；
2. **界面代码只许喊语义角色**（`text` / `muted` / `border` / `error` / `success` /
   `warning` / `info` / `focus` / `selection` / `accent` / `label` / `symbol` /
   `progress` / `value` / `heading` / `faint` 共 16 个必需角色，
   外加 `directory` / `executable` / `diff_add` / `diff_del` / `copyright` 5 个选填角色），
   **不许喊颜色名** —— 颜色由主题文件决定；
3. **坏 JSON 只跳过**（`scan_themes()` 返回 `(themes, errors)`），不连累其它主题；
4. **用户选的主题读不出来必须回退**到 `core.fallback_spec()`（代码级基础单色主题）
   并给一行警告，**绝不许让程序起不来**；
5. `Theme._ATTRS` 里**有 `reverse`**（SGR 7 反显）—— 输入光标就靠它画
   （`ui/terminal.py` 的 `paint(at, "reverse")`）；v1.0.7 之前这一项**故意没有**，
   于是光标等于没画（1.0.6 已知问题清单 **P3-25**，已修）。
   光标落在行尾（命令行是空的）时**反显一个空格** —— 没有字符可反显时不画，
   光标会整个消失。

---

## 9. 命名约定：给人看的 vs 给机器看的

这是本项目**最重要的一条规矩**。

| 类别 | 例子 | 改名时 |
| --- | --- | --- |
| **给人看的**（显示名、界面文案、README、LICENSE 头） | `APP_NAME` 的值、`about` 页输出、命令的 `desc`、argparse description、locale 里的显示名 | ✅ 随便改 |
| **给机器看的**（稳定标识） | 包名 `ncm_player`、模块名、函数名、变量名、命令名、环境变量 `NCM_*`、配置目录 `ncm-player`、`.ncm-player`、下载目录 `download/`、配置文件名 `config.json` / `cookies.txt`、接口路径 | ❌ **不要改** |

用户可见文案一律过 `t()`，这样改文案时不用同时改三种语言。

---

## 10. 测试

测试分三层，**全部在 CI 里跑**（见 §10.4）。

### 10.1 离线自检

```bash
python3 main.py --selftest          # 17 项，不需要网络
NCM_LANG=en python3 main.py --selftest
NCM_LANG=zh_TW python3 main.py --selftest
```

覆盖：二维码生成与渲染 · 封面内嵌（ID3 APIC / FLAC PICTURE）· 命令选项解析与目录名清洗 ·
locale 解析与语言回退 · 加密 · NCM 解密 · **消息目录零缺口** 等。

### 10.2 pytest 套件

```bash
python3 -m pytest -v                # 812 项
python3 -m pytest tests/test_crypto.py -v
```

> 812 项是**用例总数**；在没有加密加速后端（`cryptography` / `pycryptodome`）的机器上
> 通常是 **808 passed + 4 skipped**，跳过的是需联网/真实播放内核的
> `tools/*_test.py`（装了 `cryptography` 时 crypto 的加速后端参数集也会跑）。
> 想跑满就 `pip install cryptography` 并设 `SHARKWAVE_FULL_TESTS=1`。

| 文件 | 覆盖 |
| --- | --- |
| `tests/test_aliases.py` | 别名全小写 / 无空格 / 指向已注册命令；英文界面下 `charts`、`account`、`lyrics` 等能命中 |
| `tests/test_backends.py` | 播放后端契约：可用性探测、能力降级、回退链；**平台筛选**（Windows 上 mpv / mpg123 不入选，P3-28） |
| `tests/test_crypto.py` | AES NIST 向量、纯 Python 与加速后端逐字节一致、weapi 往返 |
| `tests/test_security.py` | 敏感命令判定、历史清理、掩码输入、`NCM_MUSIC_U` / 标准输入两条通道 |
| `tests/test_paths.py` | 配置目录候选链、数据目录、下载目录；**断言绝不兜底到临时目录** |
| `tests/test_i18n.py` | locale 解析、语言登记、消息目录零缺口、`tools/i18n_check.py` 跑通 |
| `tests/test_keys.py` | 按键解析（CSI / UTF-8 截断 / Ctrl 键）、ESC 两义性判定、Windows 控制台模式位、评论页输入态能退出；**UI 键名 ⊆ 解析层能产出的键名**（交叉断言） |
| `tests/test_help.py` | 裸 `help` 的分组表与命令注册表**不许漂移**：每条命令都必须手工归过组，没归组的落到「其它命令」兜底组；命令一览按**显示列宽**对齐（P3-30，中文别名不再把说明列顶歪） |
| `tests/test_app.py` | 输出裁剪时浏览视口下标跟着挪（P2-8）；退出词表**全项目只有一份**（P2-10）；命令补全所需的命令表走 `Application` |
| `tests/test_architecture.py` | `ui/` / `qrcode/` **不许** import `commands/`（P2-13）；`commands/` **不许**在运行时 import `app.py`；命令层**不许**改引擎私有成员（P2-11） |
| `tests/test_repo_hygiene.py` | 死代码不许留着（P3-14）；测试产物 / 凭证**不许落进仓库**（P3-15）；模块级私有字典常量必须有人引用 |
| `tests/test_engine.py` | 队列 / 歌词 / 缓存 / 编排层的公开 API 语义 |
| `tests/test_providers.py` | 音源注册表、工厂、抽象接口；`ncm_player.api` 兼容垫片**已删**（P3-31） |
| `tests/test_cli.py` | 参数解析、三种入口、版本号单一来源 |
| `tests/test_selftest.py` | 内置自检的 pytest 包装 |
| `tests/test_legacy_tools.py` | 把 `tools/*_test.py` 接进 pytest（2 个离线工具 CI 必跑，4 个联网/重工具默认 skip） |
| `tests/test_compat.py` | 内嵌二维码源码的 3.8 降级、stdout/stderr 编码归一化 |
| `tests/test_client.py` | SSL 上下文：OpenSSL 默认路径失效时仍能从系统加载根证书（打包版的处境）、证书与主机名校验必须开启、客户端必须用显式上下文、证书失败要给出含 `SSL_CERT_FILE` 的提示且不重试 |
| `tests/test_textwidth.py` | 歧义宽度判定（1/2 列切换、Windows 代码页探测）、边框与进度条按列排版 |
| `tests/test_render.py` | 盒子 / 实况面板每行的显示列数一致、内容不被截断、歌词文字左对齐、双栏不溢出、列表行等宽且时长列对齐（1/2 列两种歧义宽度各跑一遍） |
| `tests/test_history.py` | 上/下键找回历史命令；**浏览视图里的上下键滚一行，`Ctrl-P`/`Ctrl-N` 才是回填历史**；`j`/`k`/`g`/`G` 仍能翻行；手输字符后历史位置清零 |
| `tests/test_terminal.py` | 全屏视图的按键提示行**按优先级整段折叠**，窄终端下「怎么退出」永远可见（P3-16）；**快捷键栏放不下就整栏不画**，并把那一行还给内容区（v1.0.9） |
| `tests/test_comment.py` | 评论页的**条目光标**（`j/k` 上下挪条目、视口跟随）、**楼中楼内联展开 / 收起 / 缓存 / 重试**、`l` 的上下文切换、**点赞**（乐观更新 / 失败回滚 / 未登录不发请求）、**回复**（发完重载楼中楼）、脏数据不崩（v1.0.9） |
| `tests/test_login.py` | 登录验证处**网络抖动 ≠ 未登录**（P3-20）：`NetworkError` 与 `ApiError` 分开 |
| `tests/test_command_split.py` | `cmd_download` / `cmd_login` 拆成小函数后**接口与行为不变**（含「命令不许再变胖」的防回退断言） |
| `tests/test_theme.py` | **主题目录是唯一来源**（代码里不许有硬编码主题表）；坏 JSON 只跳过不连累别人；用户选的主题坏了**自动回退单色**并照常启动；默认主题 `color.json` 的角色 → 槽位映射是**金标准**（观感不许变）；`reverse`（SGR 7）**支持**了，输入光标的反显**真的生效**（P3-25 已修） |
| `tests/test_winhost.py` | Windows 宿主判定：conhost 会被拒绝启动；`--conhost` 放行并警告；`--plain` / 非 TTY 放行；mintty 与 VS Code 终端不被误伤；**VT 开不起来时拒绝启动**（P3-29），「判断不了」按支持处理 |
| `tests/test_metacache.py` | 附加信息的预取 + TTL/LRU 缓存 + single-flight + 前台短兜底（P3-27）；接线：`pump_events` 的 `track` 触发预取、`info` 走预取器 |
| `tests/test_decryptor.py` | NCM 解密隔离阈值（默认 64 MB）、环境变量覆盖、`inline` / `process` 模式覆盖阈值 |
| `tests/test_repo_hygiene.py` | 死代码不许留着（P3-14）：模块级私有字典常量**与音源实现里的公有方法**（不在 `MusicProvider` 接口里、又全项目没人调用）都要有人引用 |

`tests/conftest.py` 里的 `isolated_config` fixture 负责把
`NCM_CONFIG_DIR` / `XDG_*` 指到临时目录、固定语言为 `zh_CN`、
把工作目录切到临时目录 —— **测试不会碰用户的真实配置**。

### 10.3 离线测试脚本

| 脚本 | 项数 | 说明 |
| --- | --- | --- |
| `tools/download_test.py` | 28 | download 命令：参数、目录命名、封面/歌词落盘 |
| `tools/add_test.py` | 28 | add 命令：参数解析、当前列表、登录校验、歌单选择、API 参数、错误码 |
| `tools/tui_sim_test.py` | 59 | TUI 仿真：按键流、列表渲染、全屏视图 |
| `tools/tui_test.py` | —— | PTY 端到端（需真实 pty 设备，容器里常跑不了） |
| `tools/backend_test.py` | —— | 真实播放后端端到端（需 ffplay / mpv） |
| `tools/pty_size_test.py` | —— | 裸 PTY 尺寸传播实验（TIOCSWINSZ / SIGWINCH，Linux only） |
| `tools/check_isa.py` | —— | 产物的 CPU 指令集兼容性检查（需先打包，见 §12.5） |
| `tools/i18n_check.py` | —— | 消息目录与源码一致性（AST 扫描，CI 阻断） |
| `tools/check_version.py` | —— | 版本号单一来源校验（CI 阻断） |
| `tools/check_commit_msg.py` | —— | Conventional Commits 校验（CI 阻断） |

**跑测试前用 `NCM_CONFIG_DIR=/tmp/xxx` 隔离配置目录**，别污染用户真实配置。

> ### ⚠️ TUI 仿真测试的两个坑
> 1. 上一步输出过长会触发**全屏浏览**，后续按键会被浏览视图吞掉
>    → 用例开头先 `if app.browse: key("q")` 退出浏览
> 2. 断言前要等 `app.has_pending_jobs()` 变 False，否则后台任务结果还没落到输出区

### 10.4 CI 与静态检查

`.github/workflows/test.yml` 四个 job，全绿才允许合并：

| job | 内容 |
| --- | --- |
| `lint` | `ruff check .` + `mypy` |
| `test` | Python 3.8 / 3.11 / 3.13 上跑 `pytest` + `--selftest` |
| `consistency` | `i18n_check` + `check_version` + 三种入口 |
| `commit-message` | PR 的每个提交按 Conventional Commits 校验 |

静态检查的配置在 `pyproject.toml`：

- **ruff**：`E/F/W/I/B/C4/SIM`。不选 `UP`（pyupgrade）是因为本项目支持
  Python 3.8，`typing.List` → `list` 这类改写在 3.8 的运行时求值场景会炸；
- **mypy**：`check_untyped_defs = true`（函数体内部也要查）。
  不钉 `python_version`（mypy 1.5 之后放弃了 3.8 目标版本）；
  `ncm_player.ui.winconsole` 只在 Windows 上跑，单独关掉。

### 10.5 加测试的约定

- **单元测试**放 `tests/`，命名 `tests/test_<模块>.py`；
- **命令级**测试放在对应的 `tools/*_test.py` 里（历史脚本），
  它们会被 `tests/test_legacy_tools.py` 自动接进 pytest；
- 全部**离线**：用 `FakeApi` 打桩，不联网；
- 断言用户可见输出，不断言内部实现；
- 需要联网 / 真实播放内核的测试登记到 `tests/test_legacy_tools.py` 的
  `FULL_TOOLS`，CI 默认跳过，设 `SHARKWAVE_FULL_TESTS=1` 才跑。

---

## 11. 已知坑清单

| 坑 | 说明 |
| --- | --- |
| `__file__` vs `APP_ROOT` | 拆包后 `__file__` 在包内；路径一律用 `constants.APP_ROOT` |
| 副作用注册 | `commands/__init__.py` 的 import 不能删，删了命令就没了 |
| 正则改 locale | 会破坏转义、丢条目；必须 AST / repr 重写 |
| AST 字节偏移 | `ast` 的 `col_offset` 是 **UTF-8 字节偏移**，不是字符偏移；批量改写要按字节定位 |
| 内嵌二维码源码 | `qrcode/_vendor.py` 是第三方 BSD-3 代码，**逐字节保留**，不要用脚本改写 |
| `run_job` 单 worker | 长任务会堵死其它后台任务；长轮询改用独立线程 |
| `/weapi/*` 全空响应 | 不能用它探测端点存在性，用 `/api/*` |
| 加歌单端点 | 已迁移到 `/api/playlist/manipulate/tracks`，参数 `trackIds` 是 JSON 数组串 |
| 导入期语言定型 | 类属性里的 `t()` 在 import 时求值；语言要在 import 前定 |
| 二维码需要底色 | `NO_COLOR` / `--mono` / `theme mono` 下无法渲染，自动改用登录链接；需 ~45 列 × 22 行 |
| ID3 特殊头 | 带 unsynchronisation(`0x80`) 或扩展头(`0x40`) 的 mp3 **拒绝改写**，改旁挂封面 |
| 打包后路径 | Nuitka onefile 的 `sys.frozen` 是 False、`sys.executable` 指向临时目录；只判 `sys.frozen` 会让 `download/` 落到 `/tmp` |
| 打包体积 | 九成体积是 libpython（约 240 MB）；`--strip` + `--optimize 2` 才能从 68 MB 降到 9.8 MB |
| 打包需干净 venv | 本机装了 numpy / PyQt5 会被依赖分析卷进来，体积暴涨；必须用空 venv 构建 |
| 别名必须是字面量 | 别名是「给机器看的」标识：写成 `aliases=("charts", "排行榜")` 这种小写字面量，**不要**写 `t('排行榜')`。曾经因为别名走了 `t()`，英文界面下变成 `Charts` / `Play mode` 这类大写译文，被 `app.execute()` 小写化后 9 个别名全部失联。注册表现在统一按小写存，中文别名在任何界面语言下都可用 |
| 裸 help 分组表是手工副本 | **已修**（P2-7）：分组表只负责「归组」与「顺序」，**内容以注册表为准** —— 表里有而注册表没有的条目直接忽略；注册表里有而表里没写的自动落到末尾的「其它命令」组（新增命令**绝不静默消失**）。`tests/test_help.py` 用一条更狠的断言强制每条命令都被**手工归过组**。加新命令仍要记得往 `_help_groups()` 里加一行，否则它会落进兜底组（测试会红） |
| `KeyEvent.kind` 的值 | 字符事件是 `kind="kind_char"`，不是 `"char"`；以 `keys.py` 里 `KeyEvent` 的字段注释为准 |
| 布局阈值是 96 列 | `ncm_player/render.py:178` `adaptive_layout()`：≥96 双栏 / ≥64 堆叠 / 否则极简 |
| 歧义宽度字符要按列画 | `East_Asian_Width=A` 的 `│─╭` / `█` / `▶` / `…` 在 CJK Windows 控制台里占 **2 列**。凡是按宽度重复画字符（边框、进度条、分隔线）都必须用 `textwidth.repeat_disp(ch, cols)`，写 `"─" * n` 会在 Windows 上溢出整整一倍、把右栏顶出画面 |
| Windows 没有 POSIX locale 变量 | `cmd.exe` / PowerShell 不设 `LC_ALL` / `LANG`，只读环境变量会永远回退英语。`i18n.detect_locale()` 在 Windows 上改走 `GetUserDefaultLocaleName()` → `locale.getdefaultlocale()` → ANSI 代码页（936/54936→简中，950→繁中） |
| `app.messages` 会裁剪 | 输出区裁到 600 行（`MAX_MESSAGES`）时，`browse_offset` / `browse_pending` 这两个**裸下标**必须跟着前移 —— `app._trim_messages()` 负责这件事（P2-8 已修）。**新写代码不要自己 `del self.messages[:n]`**，绕过它就会让浏览视口跳到错位置 |
| `app.busy` 没人读 | `app.busy` 被写了二十来处，但没有任何 UI 渲染它；别指望它能反映「正在忙」 |
| 死代码别照抄 | **已清理**（P3-14）：`commands/registry.py` 的 `_KIND_ALIAS` 与 `app.py` 的 `_main_lock` 已删除（定义后从未被引用）。注意 **`_KIND_CN` 还在用**（被 `commands/search.py` import），**`app._jobs_lock` 也在用**（保护后台任务队列），别顺手删错。`tests/test_repo_hygiene.py` 会扫出「模块级私有字典常量无人引用」 |
| 类里的公有方法也会是死代码 | **已清理**（P3-23）：`providers/netease.py` 的 `login_status()` 与 `recommend_playlists()` 全项目零调用、也不在 `MusicProvider` 接口里 —— 已删除。**模块级私有常量的那条扫描扫不到公有方法**，所以另加了一条：音源实现（`providers/*.py`）里**不在接口里、又没人调用**的公有方法一律报错。**接口方法不算死代码**（`providers/base.py` 声明过的必须保留）；这条扫描**只管音源实现层**，不是通用死代码检测器 |
| `ctrl-b` 产不出来 | **已修**（P2-16）：`keys.py` 的 `_CTRL_KEYS` 补了 `2: "ctrl-b"` → `0x02` 不再被「其它控制字符静默丢弃」的分支吞掉，**全平台生效**。UI 层原本进不去的四处 `ctrl-b` 处理现在真的能走到了。详见 §8.3 |
| 退出词表只有一份 | 退出词在 **`app.EXIT_WORDS`**（`quit` / `exit` / `q` / `bye`，外加语言相关的 `t('退出')`）。UI 层**不要**再抄一份 —— 终端层以前抄的那份少了 `bye`（P2-10 已修，`tests/test_app.py` 用 AST 盯着只有一份） |
| 命令层别捅引擎私有成员 | `commands/` 只许用 `PlayerEngine` 的**公开方法**：`reload_backend()` / `clear_url_cache()` / `cached_url(id)` / `file_fallback` / `clear_queue()`（P2-11 已加）。要新能力就往引擎上加公开方法，**不要**在命令层写 `engine._xxx` |
| `ui/` 不反向 import `commands/` | **已彻底解耦**（P2-13）：评论页逻辑在 `ui/comment.py`，`out_width` 在 `textwidth.py`，命令表走 `Application.command_candidates()` / `resolve_command()`。`tests/test_architecture.py` 用 AST 扫描盯着这条 |
| 仓库里别留垃圾文件 | 仓库根目录曾被提交过一个空文件 `I HATE WINDOWS`（commit `52e6cc4`）—— 属「产物/杂物不得留在仓库内」的同类问题。提交前先看 `git status` |
| `.pytest-cache` 不在 gitignore | **已修**（P3-15）：`tests/test_legacy_tools.py` 在 `NCM_CONFIG_DIR` 未设时改用 `tempfile.mkdtemp()`（**仓库外**）；`.gitignore` 补上了 `.pytest-cache/` 与 `.pytest_cache/` **两种拼写**（`.mypy_cache` / `.ruff_cache` 是靠工具自带的内部 `.gitignore` 才被忽略的，pytest 不写那个文件，必须自己加）。两道保险：让它**不产生**，再让它**进不去** |
| Windows 上别在 conhost 里跑 | 本程序是**重绘型 TUI**，在 conhost（`cmd.exe` / 传统 PowerShell 的控制台宿主）上渲染问题很多（光标定位不准、宽字符错位、备用屏幕行为不同、滚动区不一致）。`ncm_player/winhost.py` 判定到 conhost 就**直接拒绝启动**（`cli.py::_guard_conhost()`），提示装 Windows Terminal；`--conhost` 可强制放行（先警告），但**用 conhost 遇到的任何错误不提供支持**。判定**只看环境变量**，别改成调 Win32 API（Linux CI 就测不到了）；mintty 与 VS Code 终端有口子，别删 |
| ESC 是两义的 | `ESC` 既是独立按键也是 CSI 序列的前缀，字节层面分不出来。`parse_input` **不能**把末尾的孤立 ESC 直接丢掉 —— 必须留着，由读键线程按 `keys.ESC_TIMEOUT` 判定（见 §8.3）。丢掉了就等于「按 Esc 取消」永远不生效 |
| Windows 上别在读键线程里抛异常 | 读键线程抛 `KeyboardInterrupt` 会让线程直接死掉，表现为「按 Ctrl-C 整个程序退出」。要中断就转成 `ctrl-c` 按键事件交给上层。Windows 控制台的 Ctrl-C 要靠清掉 `ENABLE_PROCESSED_INPUT` 才会进输入缓冲区（POSIX 的 raw 模式同样清了 `ISIG`） |
| Windows 方向键的扫描码 `kbhit()` 看不到 | MSVCRT 读特殊键时**先**返回 `'\x00'` / `'\xe0'`，扫描码由**下一次** `getwch()` 给出，而它缓存在 CRT **内部**、并不排在控制台输入队列里 —— `msvcrt.kbhit()` 看不到。取到前缀后**必须无条件**把扫描码读出来，用 `kbhit()` 判断「还有没有下一个字符」会把整个方向键丢掉（症状：Windows 上上下键找不回历史命令）。另外部分 CRT 的 `kbhit()` 只统计「带 ASCII 字符」的事件，而方向键的 `UnicodeChar` 是 0，会被整条漏掉 —— 判断「有没有键」要自己 `PeekConsoleInput` 数 `KEY_EVENT(bKeyDown)` |
| 主题目录是唯一来源 | 主题列表**只能**从 `ncm_player/theme/*.json` 扫描得来，代码里不许再有「主题名 → 颜色表」的硬编码字典（`tests/test_theme.py` 用 AST 扫）。坏 JSON **只跳过**（`scan_themes()` 返回 `(themes, errors)`），不连累其它主题；用户选的主题丢失 / 损坏 → **自动回退 `core.fallback_spec()`**（代码级基础单色主题）+ 一行警告，**绝不许让程序起不来** |
| 颜色名 vs 语义角色 | 界面代码只许喊**语义角色**（`error` / `muted` / `border` / `success` …，16 个必需 + 5 个选填），**不许喊颜色名**（`red` / `gray`）。颜色由主题文件决定 —— 想改配色只改 JSON，不改 Python |
| 主题文件要 `--add-data` | `ncm_player/theme/*.json` **不是 Python 模块**，PyInstaller 静态分析发现不了。打包时必须 `--add-data "<目录><os.pathsep>ncm_player/theme"`（`tools/build_exe.py` 已加），否则**打包版一个主题都看不到**。`pyproject.toml` 也要把 `ncm_player.theme` 列进 `packages` 并配 `package-data`。**打包参数只有一份**（P3-26 已修）：`tools/build_exe.py` 的 `pyinstaller_args()` 是打包参数的**唯一真值来源**，CI（`.github/workflows/release.yml`）三档打包步骤全部改为调用该脚本，不再有第二份内联命令 —— v1.0.6 的 CI 那份少了 `--add-data`，产物**静默**变成单色模式（程序照常启动，只是没有颜色）；`tests/test_packaging.py` 现在盯着「参数只许出现在 `tools/build_exe.py`、CI 必须调脚本」 |
| `--add-data` 的源路径要写**绝对路径** | PyInstaller 把**相对**的源路径按「spec 文件所在目录」解析 —— 命令行里写了 `--specpath build`，相对路径就会去找 `build/ncm_player/theme`，直接报 `Unable to find ...`。所以 CI 里写 `"$PWD/ncm_player/theme:ncm_player/theme"`，`tools/build_exe.py` 里用 `os.path.join(ROOT, ...)` |
| 自检里不许用 `assert` | 打包用了 `--optimize 2`，那会把所有 `assert` 语句**整条删掉** —— 自检会变成「什么都查不出来」，只剩异常才暴露问题（v1.0.6 的 Linux 构建就是这样挂的：一条 `assert` 被删掉后，错误以 `AttributeError` 的形式冒出来而不是一句人话）。自检的判据一律走 `selftest._check()`（显式抛 `AssertionError`，不受 `-O` 影响）；`tests/test_theme.py` 里有 AST 断言盯着这件事 |
| 打包要真的跑一次自检 | 打包版与源码版的差别**只有打包才看得见**（少了 `--add-data`、被 `-O2` 删掉的 `assert`、onefile 的临时目录……）。所以 CI 的冒烟测试必须跑 `./产物 --selftest`，而且自检得真的有断言力（见上一条）。本地验打包请照抄 CI 的命令，见 §12.3 第 9 条 |
| 提示行不许从右边硬切 | 全屏视图底部的按键提示太长时，要**按优先级整段折叠**（`textwidth.fold_segments()`），优先级 0（「怎么退出」）必留。从右边硬切会把最该看见的那句切掉 |
| 传输层失败不许和业务错误一起吞 | `except Exception` 会把「网络没通」压成「凭证无效」，用户被诱导**反复重新登录**。传输层失败用 `client.NetworkError`（`ApiError` 的子类）单独标出，界面明确区分（P3-20 已修） |
| 命令函数只做分发 | `cmd_download` / `cmd_login` 拆成小函数后，`@command` 的元数据、参数语法、界面文案**一个字都不许动**；改行为要另起一轮（`tests/test_command_split.py` 有「命令不许再变胖」的防回退断言） |
| 打包版可能找不到根证书 | PyInstaller 把**构建容器里的 libcrypto** 一起打进产物，它找根证书靠的是**编译期写死**的默认路径 + 同一份 `openssl.cnf`，这俩都不会被打包 → 用户机器上落到空信任库 → 登录报 `CERTIFICATE_VERIFY_FAILED`。`client.build_ssl_context()` 显式再加载一遍常见发行版的 CA 包路径；**绝不能**改成不校验证书（等于把登录凭证送给中间人） |
| 版权年份不是「当前年份」 | `constants.COPYRIGHT_YEAR` 写的是**作品首个发布年**，不是跑当年的年份 —— 自动滚动等于造假信息。跨年发布写成**年份区间**（如 `2026-2027`），它是**字符串**不是 `int`（`tests/test_help.py` 按 `%s` 拼版权行） |
| about 页的祝福语是用户可见文案 | 「新年快乐」这类问候语**必须过 `t()`**：`en` / `zh_TW` 两条目录都要有对应译文，漏一条就会静默退回中文（`tools/i18n_check.py` 会红，CI 阻断） |

---

## 12. 打包成可执行程序

### 12.1 方式

```bash
python3 tools/build_exe.py              # 当前平台 → dist/
python3 tools/build_exe.py --onedir     # 单目录，启动更快
python3 tools/build_exe.py --upx-dir /path/to/upx   # 再压 20-30%
```

CI 侧见 `.github/workflows/release.yml`：推 `v*` tag → 构建 Linux、
macOS(arm64 + x86_64) 三个产物 → 自动发 Release。

> **Windows 档自 v1.0.4 起暂时下线**（v1.0.4 发版时方向键修复尚未在 Windows
> 真机上验证）。这些修复已于 2026-12-11 在 Windows 真机验证通过
> （方向键、排版与语言识别均正常），
> **下线的前置条件已消除，Windows 档可随时恢复构建**。
> `release.yml` 里 Windows 那一档矩阵与三个 Windows 步骤**以注释原样保留**，
> 恢复构建时去掉注释即可；`ncm_player/ui/winconsole.py` 与
> `tools/build_exe.py` 照常维护，不要因为下线就删代码。

> **Linux 档在 Docker 里构建**（`python:3.12-slim-bookworm`），不是直接在
> runner 上装 Python。原因见 §12.5「CPU 指令集兼容性」——这是 v1.0.1 的关键修复。

> **Windows 档用目录模式（`--onedir`）打包**，产物压成
> `sharkwave-windows-x86_64.zip` 发布，不用单文件。三个理由：
> ① 单文件每次运行都把整包解压到 `%TEMP%\_MEIxxxxxx`，目录名每次都不同，
> Defender 缓存不了扫描结果只能全量重扫（启动慢、NCM 解密子进程更慢）；
> ② 「自解压到临时目录」是杀软启发式规则的重点匹配对象，未签名的单文件产物
> 误报成 `Trojan:Win32/Wacatac` 的概率明显更高；③ 目录模式不需要把安装包
> 附加成 PE 自定义 section，因此这一档完全用不到 binutils。
>
> **Windows 版仍有一处已知限制**：mpv 的 JSON IPC 在 Windows 上走命名管道，
> 本项目的 AF_UNIX 实现只在 Unix 上成立（方案见 CHANGELOG 的 v1.0.3，
> 代码落地排在下一轮）。
>
> 输出编码已在 v1.0.3 修复：`cli.main()` 启动时把 stdout 与 stderr 统一归一化到
> UTF-8（`TextIOWrapper.reconfigure`，Python 3.7+），重定向到文件或管道时不再
> 回落到 cp936 / cp1252。

### 12.2 关键参数

| 参数 | 作用 | 体积影响 |
| --- | --- | --- |
| `--strip` | 剥离符号表 | **68 MB → 9.8 MB 的最大功臣** |
| `--optimize 2` | 去掉 docstring 与 assert | 再省几百 KB |
| `--exclude-module` | 排除无关标准库 | 只省几十 KB（标准库本来就小） |
| `--hidden-import` | 显式声明动态导入的模块 | 无体积影响，防语言目录丢失 |
| `--upx-dir` | UPX 二次压缩 | 再省 20-30%，但杀软可能误报 |
| `--onedir` | 目录模式（运行时不解压） | 体积略大，但启动快、杀软误报率低；Windows 档用它 |

### 12.3 必须注意

1. **干净虚拟环境**：脚本默认建 `.build-venv/`（用完删除）。
   本机若装了 numpy / PyQt5 / scipy 等大包，PyInstaller 的依赖分析可能把它们卷进来。
2. **`--hidden-import`**：`ncm_player/i18n.py` 用 `importlib.import_module` 加载
   `ncm_player.locale.<lang>`。实测 PyInstaller 6.x 能静态发现这类字面量参数，
   但仍显式声明一份作为保险，防止将来版本行为变化导致界面语言静默退化成英文。
3. **排除清单要克制**：排除被间接依赖的模块（如 `email` 被 `urllib` 拉入）
   不会有收益，但排除真正在用的模块会让运行时才崩。清单在 `tools/build_exe.py`。
4. **不要把 `dist/`、`build/`、`.build-venv/`、`*.spec` 提交进仓库**（已在 `.gitignore`）。
5. **macOS 架构**：`macos-latest` 现在是 arm64，产物必须分别命名
   `sharkwave-macos-arm64` / `sharkwave-macos-x86_64`，否则会误导用户。
6. **UPX 只对 Unix 档开放**：Windows 上 UPX 压缩过的可执行文件常被杀毒软件误报，
   而且这一档本来就用目录模式发布（不靠压缩包体积取胜），所以 **Windows 档
   完全不启用 UPX**，无论 `workflow_dispatch` 的 `upx` 开关怎么设。
   Unix 档默认关闭，需要时用 `workflow_dispatch` 的 `upx` 开关打开。
7. **`ctypes` 不能排除**：`ncm_player/ui/winconsole.py` 用它调用
   `kernel32.SetConsoleMode` 打开 Windows 的 `ENABLE_VIRTUAL_TERMINAL_PROCESSING`，
   否则 Windows 上的 ANSI 序列（备用屏幕、颜色）会全部失效。
   排除它只省约 90 KB，代价是 Windows 界面乱码。
8. **`--strip` 只在 Linux / macOS 用**：Windows 的 PE 文件用不了 `strip`，
   加上去只会在日志里刷一堆 "Failed to run strip" 警告，减不了体积。
   Windows 档走 `--onedir`，本来就不需要 `strip` / `objcopy`。
9. **主题文件必须 `--add-data`**：`ncm_player/theme/*.json` 不是 Python 模块，
   静态分析发现不了，必须原样带进产物（`--add-data "<目录><os.pathsep>ncm_player/theme"`，
   见 `tools/build_exe.py`）。少了它**打包版一个主题都看不到** ——
   主题目录是「主题列表的唯一来源」，没有目录就没有主题。

   **两个要点**（v1.0.6 的 Linux 构建就栽在这里）：

   * **打包参数只有一份**（P3-26 已修）：`tools/build_exe.py` 里的纯函数
     `pyinstaller_args()` 是**唯一真值来源**，CI 三档打包步骤全部调用该脚本。
     以前 CI 自己调 PyInstaller，两份命令各写各的 —— CI 那份少了 `--add-data`，
     产物就**静默**退化成单色模式（程序照常启动，只是没有颜色，
     用户与 CI 都不会立刻发现）。`tests/test_packaging.py` 现在断言
     「参数只许出现在 `tools/build_exe.py`」「CI 必须调脚本」「参数值必须对」。
   * **源路径要写绝对的**：PyInstaller 把相对源路径按「spec 所在目录」解析，
     配了 `--specpath build` 就会去找 `build/ncm_player/theme` 并报错。
     CI 写 `"$PWD/ncm_player/theme:ncm_player/theme"`，本地脚本用 `ROOT` 拼绝对路径。

   验证办法（本地照抄 CI 的命令，见 §12.3 上方的命令模板）：
   打包后跑 `./dist/sharkwave --selftest`，必须 **17 项全过**；
   再跑 `./dist/sharkwave --plain --backend sim <<< "theme"`，
   应当看到「当前主题：color」而不是 mono。

---

## 12.4 跨平台兼容性约定

**任何 POSIX 专有的 API 都不能无条件使用**。Windows 上模块缺失会导致打包后的
exe 一启动就 ImportError —— CI 现在构建 Windows 档，源码一旦有这类问题
会立刻变成用户的启动崩溃，所以这条约束现在是硬要求，不是「将来」的事。

| POSIX 专有 | Windows 上的情况 | 本项目的做法 |
| --- | --- | --- |
| `termios` / `tty` | 模块不存在 | `terminal.py` 改成 try/except 可选导入，缺失时降级为非 raw 模式 |
| `signal.SIGWINCH` | 常量不存在 | `hasattr(signal, "SIGWINCH")` 探测，尺寸变化靠每帧轮询 `os.get_terminal_size()` 兜底 |
| `signal.SIGSTOP` / `SIGCONT` | 常量不存在 | `ffplay.py` 用 `_HAS_SIGSTOP` 探测，Windows 上暂停/恢复返回 False（功能缺失但不崩） |
| `select.select(管道)` | 只支持套接字 | `plain.py` 改用后台线程读 stdin + 队列，所有平台行为一致 |
| `os.read(0)` 读控制台 | 不可靠 | `terminal.py` 的 `_reader` 在 Windows 走 `msvcrt.getwch()`（见 `ui/winconsole.py`） |
| Windows Terminal 的判定 | conhost 上渲染 TUI 问题很多 | `ncm_player/winhost.py` **只看环境变量**（`WT_SESSION` / `TERM_PROGRAM` / `WT_PROFILE_ID` …）判定宿主；conhost 直接拒绝启动（`--conhost` 强制放行）。**不调 Win32 API** —— 那样 Linux CI 测不到这条路径 |

**新增代码时的自检**：

- 任何 `import xxx` 若模块在 Windows 上不存在，必须 try/except 包起来；
- 任何 `signal.XXX` 常量，必须先 `hasattr` 判断；
- 不要用 `select` 等 Unix 专有的 I多路复用；
- 改完后用「模拟 Windows」脚本验证导入层不炸：

  ```bash
  # 抹掉 termios/tty 与 POSIX 信号，验证降级路径
  python3 - <<'EOF'
  import sys, builtins, signal
  _ri = builtins.__import__
  def fi(n, *a, **k):
      if n in ("termios", "tty"): raise ImportError(n)
      return _ri(n, *a, **k)
  builtins.__import__ = fi
  for s in ("SIGWINCH", "SIGSTOP", "SIGCONT"):
      if hasattr(signal, s): delattr(signal, s)
  sys.path.insert(0, ".")
  import ncm_player.ui.terminal, ncm_player.ui.plain, ncm_player.backends.ffplay
  print("导入正常")
  EOF
  ```

### 12.5 CPU 指令集兼容性（Linux 产物必须遵守）

**这是 v1.0.1 修复的核心问题，也是最容易再次踩的坑。**

v1.0.0 的 Linux 产物在部分用户机器上**一运行就崩**：无任何输出，退出码 **132**
（= 128 + 4，即 **SIGILL** 非法指令）。

**根因**：`actions/setup-python` 装的是 Actions 官方**预编译**的 CPython，编译时启用了
**x86-64-v3** 微架构（含 AVX2 / BMI2 / FMA）。PyInstaller 会把构建时那个
`libpython3.12.so.1.0` **原封不动**塞进产物，于是产物天然带 AVX2 指令。
在没有 AVX2 的 CPU（2013 年前后的 Xeon / i5 / 笔记本）上，Python 初始化
（`_PyMem_SetupAllocators`，内存分配器初始化）第一条 AVX2 指令就 SIGILL。

**为什么 CI 测不出来**：runner 是新 CPU（支持 AVX2 甚至 AVX-512），
「在 runner 上能跑」**完全不能**证明「在用户机器上能跑」。

**本项目的做法**：

| 环节 | 做法 |
| --- | --- |
| Linux 构建用的 Python | **在官方 `python:3.12-slim-bookworm` 镜像里构建**（Debian 官方构建 = baseline），见 `.github/workflows/release.yml` 的「构建并验证（Linux）」步骤 |
| macOS 构建用的 Python | 保持 `actions/setup-python`（官方构建本就是 baseline，且 macOS 老机器压力小） |
| 产物自检 | 同一步骤内用 `tools/check_isa.py` 扫 AVX2/BMI2/FMA 指令，命中就直接把 job 打红 |
| 冒烟测试 | Linux 档**在同一个容器内**跑（构建环境 = 测试环境 = 用户环境） |
| glibc 依赖 | `tools/check_isa.py` 一并输出产物实际需要的最高 `GLIBC_x.y`，写进 README |
| 本地打包 | `tools/build_exe.py` 用的是**系统 Python**（Ubuntu/Debian 官方构建是 baseline），天然无此问题；脚本打包后会自动做 ISA 扫描 |

**⚠ slim 镜像不含 binutils —— 打包前必须装**：

`python:3.12-slim-bookworm` 基于 `debian:bookworm-slim`，**不含 binutils**。
而 PyInstaller 在 Linux 上硬依赖 binutils 里的三个命令：

| 命令 | 缺失后果 | 出处 |
| --- | --- | --- |
| `objdump` | **直接 `SystemExit`**，报 `ERROR: On Linux, objdump is required.` | `PyInstaller/compat.py` 启动时 `shutil.which("objdump") is None` 检查 |
| `objcopy` | **直接 `SystemError`**：`objcopy Failure` | `PyInstaller/building/api.py`，onefile 模式要把 PKG 附加为 ELF 自定义 section |
| `strip` | **只 warning 不报错**，产物悄悄从 9.8 MB 膨胀到 68 MB | `PyInstaller/building/utils.py`，`--strip` 是体积大头 |

v1.0.1 首次上 CI 就是踩了这个坑：只有「检查指令集兼容性」那一步装了 binutils，
「打包」那一步没装，于是 job 直接挂在 `objdump is required`。

修法（已落地，见 workflow 的「构建并验证（Linux）」）：

```bash
apt-get update -qq
apt-get install -y -qq --no-install-recommends binutils
for t in objdump objcopy strip; do
  command -v "$t" >/dev/null || { echo "构建环境缺少 $t"; exit 1; }
done
```

> 兜底说明：某些包布局下 `objdump` 只会带 `x86_64-linux-gnu-` 前缀，
> 而 PyInstaller 找的是无前缀名字。原生架构上 `binutils` 包会通过
> `binutils-x86-64-linux-gnu` 依赖给出 `/usr/bin/objdump`，
> 但为防镜像变体差异，workflow 里还加了一层软链兜底。

**为什么 Linux 的打包/测试/检查合并成一个步骤**：

1. `apt-get install binutils` 只做一次（拆成三步要重复三次，每次 20-30 秒）；
2. **容器以 root 运行**，产出的 `dist/sharkwave` 属主是 root，
   宿主 runner 用户对它 `chmod` 会 **EPERM**（属主不是自己）——
   所以权限必须在**容器内**设好，宿主步骤只能 `mv` 不能 `chmod`；
3. 构建环境 = 测试环境 = 检查环境，三者一致才能真实反映用户机器的启动情况。

**⚠ Linux 档已不再有独立的「检查 glibc 依赖」步骤** —— 它与「检查指令集兼容性」
跑的是同一个 `tools/check_isa.py`（该脚本已同时输出 glibc 依赖），
原先两份完全重复的配置已合并，避免多跑一遍容器。

**为什么选 Docker 镜像而不是「在 runner 上源码编译 CPython」**：

源码编译在 CI 上可行，但有两个真实风险：

1. **`_ssl` 模块与 OpenSSL 版本耦合**。CPython 3.12 的 `Modules/_ssl/cert.c` 用了
   `X509_get_subject_name`，在 OpenSSL 3.x 里返回 `X509_NAME *`（非 const）能编过，
   但 OpenSSL **4.x** 改成返回 `const X509_NAME *` → 直接编译失败。
   GitHub runner 今天是 OpenSSL 3.0.13（能编过），但 `ubuntu-latest` 即将切到
   Ubuntu 26.04（OpenSSL 3.5），届时是否还兼容无法保证。**用官方镜像就没有这个变量** ——
   镜像里的 CPython 与它的 OpenSSL 是配套的，Debian 官方构建已知可用。
2. **编译耗时 3-5 分钟**，且要装一堆 `-dev` 包，任何一步失败都会让整个 job 挂掉。

**为什么选 `python:3.12-slim-bookworm` 而不是 `ubuntu-latest` 的系统 Python**：

runner 的系统 Python 版本随镜像漂移（24.04 是 3.12，26.04 是 3.14），
而 Docker 镜像的版本是钉死的。同时 Debian bookworm 的 glibc 2.36 正好对应
「产物需要 glibc 2.35」这一档，覆盖 Ubuntu 22.04 / Debian 12 / RHEL 9。

**实测数据**（`objdump` 扫描内嵌 libpython）：

| 构建用的 Python | AVX2 专属指令 | 最高 glibc 依赖 |
| --- | --- | --- |
| `actions/setup-python` 3.12 | **47 处** ❌ | 2.38 |
| `python:3.12-slim-bookworm` | **0 处** ✓ | **2.35** |
| 本机系统 libpython3.11 / 3.14 | 0 处 ✓ | 2.38 |
| 旧 macOS runner（macos-13）系统 Python 3.12 | 0 处 ✓ | 2.35 |

**改打包流程时的自检**（任何时候换了 Python 来源都要跑）：

```bash
# 一条命令搞定：解包内嵌 .so → 逐个反汇编 → 分级判定
python3 tools/check_isa.py dist/sharkwave
```

这个脚本会输出：Python 运行时是否干净（致命项）、系统库副本的情况（仅提示）、
以及内嵌 CPython 的最高 glibc 依赖（写进 README 用）。

**⚠ 检查方法的关键点**：PyInstaller 把 `libpython` 与扩展模块 **zlib 压缩**后存进产物
（TOC 里 `flag=1`），直接对产物跑 `objdump -d` **扫不到里面的 AVX2 指令**。
必须先用 `CArchiveReader` 解包出内嵌的 `.so` 再逐个扫。
早先的检查直接扫产物，等于永远绿灯 —— 这种"看起来有检查、其实没生效"的坑很隐蔽。

**已实测验证过这个坑**（2026-12-09）：

1. 用汇编造一个真含 AVX2 的 `libbad.so`（`vpbroadcastd %eax,%ymm0`），打进
   一个 PyInstaller onefile 产物；
2. 旧方法 `objdump -d <产物> | grep -c '%ymm'` → **0**（假绿灯）；
3. 新方法 `python3 tools/check_isa.py <产物>` → 正确报出
   `libbad.so: ymm=4`，同时报出内嵌的
   `libpython3.13.so.1.0: ymm=42535`（WorkBuddy 自带的 x86-64-v3 Python，
   **正是原始 SIGILL 故障的根因**）。

`tools/build_exe.py` 里原先的 `check_isa()` 用的就是旧方法（直接扫产物），
现已改为复用 `tools/check_isa.py` 的解包扫描，两处检查口径一致。

**分级判定**（脚本已实现）：

| 类别 | 例子 | 判定 |
| --- | --- | --- |
| Python 运行时（`libpython*.so`、`*.cpython-*.so`） | 解释器本体与扩展模块 | 有 AVX2 即 **失败**（启动必经，无兜底） |
| 系统库副本（`libcrypto.so.3` 等） | OpenSSL、bzip2 | 仅**提示**。这些库用运行时 CPU 检测（IFUNC）选实现，实测在无 AVX2 机器上正常 |

**实测**：在无 AVX2 的机器上，用 Debian 官方镜像构建的产物完成了 HTTPS 请求
（网易云搜索返回 332 条结果），证实系统库副本的 AVX2 路径不会被触发。

**判断某个二进制能否在目标机器上跑**（本机实测过的例子）：

```bash
# 本机 CPU 支持哪些 ISA
grep -m1 '^flags' /proc/cpuinfo | tr ' ' '\n' | grep -E '^(avx|avx2|avx512f|bmi1|fma)$'
# 本机 glibc 版本
ldd --version | head -1
```

**另一个必须记住的教训**：CI 里「在 runner 上能跑」**不能**证明「在用户机器上能跑」——
runner 是新 CPU，用户的机器可能很老。凡是涉及**运行时环境假设**（CPU 指令集、glibc、
内核版本），都要在 CI 里加一道**静态检查**，而不是只靠"跑通了"。

---

## 13. 硬性禁止

1. ❌ 新增第三方依赖（项目定位是纯标准库）
2. ❌ 提交凭证、Cookie、`device.json`、真实 `config.json`
3. ❌ 修改「给机器看的」标识（见 §9）
4. ❌ 在 `t()` 之外硬编码面向用户的中文文案
5. ❌ 改动 `qrcode/_vendor.py` 的任何字节
6. ❌ 用正则批量改写 Python / locale 文件
7. ❌ 在 README 首行去掉 AI 作品警告（中英文两份都要保留）
8. ❌ 用带第三方大包的解释器打包（体积会暴涨）

---

---

## 14. 工作流程与 commit 文档规范

### 14.1 改动流程（当前约定）

**改动不直接写进 `CHANGELOG.md` / `README.md`，先写进 commit 文档；所有代码改动做完后，再按 commit 文档统一同步文档。**

```
读取文档 → 改动代码 → 写 commit 文档 → 解决下一个问题 → 写 commit 文档 → …… →
根据 commit 文档同步 README / CHANGELOG / AGENTS 等文档 → 用户 git commit → 用户 git push
```

| 阶段 | 谁做 | 产出 |
| --- | --- | --- |
| 改动代码 | 代理 | 代码 + 测试（验证一律在**仓库外副本**里做，见 §10.5） |
| 写 commit 文档 | 代理 | `SharkWave Documents/Commit Documents/commit_*.md` |
| 同步 README / CHANGELOG / AGENTS | 代理（**全部代码改动做完之后**） | 文档改动 |
| `git commit` / `git push` | **用户本人** | 提交与推送 |

> ❌ **代理不代用户 `git commit` / `git tag` / `git push`**。
> ❌ 改动写进 commit 文档**之前**，不要顺手改 `CHANGELOG.md` —— 文档同步是**最后一步**。

### 14.2 commit 文档

- 位置：`SharkWave Documents/Commit Documents/`，命名 `commit_<版本>_<主题>.md`
  （例：`commit_1.0.5-fix-ctrl-b.md`、`commit_1.0.5-fix-help-groups.md`、
  `commit_1.0.5-version-bump-and-handoff.md`）；
- **版本号升级也要写一份** —— `ncm_player/version.py` 是代码文件，要进版本库，
  所以升版本不能绕过 commit 文档流程（见 `commit_1.0.5-version-bump-and-handoff.md`）；
- 一份文档对应**一个改动主题**，内容至少包含：
  1. 一句话结论（改了什么、为什么）；
  2. 改动清单（文件 + 增删行数）；
  3. 关键代码 / 文案 diff 与**为什么这么改**；
  4. 验证记录（pytest / ruff / mypy / `--selftest` / `tools/i18n_check.py` 的实测结果）；
  5. **反向验证**（把修复拿掉，新测试必须红）；
  6. 待同步清单（README / CHANGELOG / AGENTS 各自要改哪几处）；
  7. 留给下一位的提醒（顺手发现、但**本轮没动**的问题）。

### 14.3 commit 文档的最后一节（硬性要求）

**每份 commit 文档的最后一节，必须直接给出「更改的文件」与「`commit -m` 的内容」**，
让人不用翻别处就能照着敲：

````markdown
## N. 提交信息与涉及文件

```
"fix: 修复了Ctrl-B无法打开列表栏的问题"　涉及到：ncm_player/keys.py
```
````

- `commit -m` 遵循 §13 之外的 Conventional Commits 约定：**冒号后有空格**、
  subject **≤72 字符**、句末**不加句号**；
- 「涉及到」一行列出**全部**改动文件（相对仓库根的路径）；
- 文档里的示例以实际改动为准，**不要照抄**。

