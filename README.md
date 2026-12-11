> ⚠️ 本项目由 AI 辅助生成，代码与文档可能存在不准确之处，请自行核对后再使用。
> 使用本项目获取的音乐内容，版权归原版权方所有，请勿传播或用于商业用途。

>⚠️Windows用户请注意：当前构建版本不保证对Windows的支持，对Windows的支持在未来很长一段时间内都将是实验性的。不推荐Windows用户使用构建版本！

# SharkWave

<p align="center"><img src="icon.png" alt="SharkWave" width="110"></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue.svg" alt="License: GPL-3.0"></a>
  <img src="https://img.shields.io/badge/python-3.8%2B-3C873A.svg" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg" alt="Linux | macOS | Windows">
</p>

**简体中文** | [English](README_EN.md)

一个**纯 Python 标准库**实现的网易云音乐命令行播放器
在终端里完成 **搜索、歌单、排行榜、每日推荐、私人 FM、扫码/密码登录、逐行歌词、播放队列、歌曲下载** 等完整功能，
根据终端尺寸自动在「宽屏双栏 / 中屏堆叠 / 窄屏极简」之间切换布局。

![SharkWave 宽屏双栏界面](screenshots/preview-wide.png)

**当前版本：v1.0.3 Release**

**许可协议：代码 GPL-3.0，文档与预览图 CC BY-NC-SA 4.0**
代码可自由使用、修改与再分发（含商业用途），但衍生作品须同样以 GPL-3.0 发布；
本文档与终端预览图适用于 CC BY-NC-SA 4.0（仅限非商业用途）。
详见 [许可证与免责声明](#7-许可证与免责声明) 与 [LICENSE](LICENSE)。

```bash
python3 main.py
```

> 只需要 Python 3.8+。播放出声需要系统里有 mpv / ffmpeg / mpg123 中的任意一个
> （都没有时会自动降级为“模拟播放”：进度、歌词、队列照常工作，只是不出声）。

---

## 目录

- **[1. 快速开始](#1-快速开始)**
  - [播放内核](#播放内核)
  - [预编译可执行程序](#预编译可执行程序)
- **[2. 命令一览](#2-命令一览)**
  - [播放控制](#播放控制)
    - [搜索类型](#搜索类型)
  - [下载](#下载)
    - [封面](#封面)
    - [歌词](#歌词)
    - [音质](#音质)
    - [歌单 / 专辑的目录结构](#歌单--专辑的目录结构)
  - [发现音乐](#发现音乐)
    - [add：加入歌单](#add加入歌单)
  - [歌词与信息](#歌词与信息)
  - [账号](#账号)
  - [界面与其它](#界面与其它)
  - [命令参数约定](#命令参数约定)
- **[3. 交互细节](#3-交互细节)**
- **[4. 配置与数据](#4-配置与数据)**
  - [各平台的数据存储路径](#各平台的数据存储路径)
  - [4.1 界面语言](#41-界面语言)
- **[5. 常见问题](#5-常见问题)**
- **[6. 项目结构与测试](#6-项目结构与测试)**
  - [模块划分](#模块划分)
- **[7. 许可证与免责声明](#7-许可证与免责声明)**
  - [许可证概览](#许可证概览)
  - [源代码：GPL-3.0](#源代码gpl-30)
  - [文档与预览图：CC BY-NC-SA 4.0](#文档与预览图cc-by-nc-sa-40)
  - [应用图标](#应用图标)
  - [第三方组件](#第三方组件)
  - [免责声明](#免责声明)

---

## 1. 快速开始

```bash
# 1) 直接启动（交互界面）
python3 main.py
#    等价写法：python3 -m ncm_player
#    安装后：sharkwave

# 2) 查看参数
python3 main.py --help

# 3) 离线自检（不需要联网：加密 / NCM 解密 / 封面内嵌 / 排版 / 歌词 / 布局 / 二维码 / 按键解析 / 选项解析）
python3 main.py --selftest

# 4) 脚本 / 管道模式
echo "search 海阔天空" | python3 main.py --plain
python3 main.py -c "search 海阔天空" -c "play 1" --plain

# 5) 指定界面语言（默认按终端 locale 自动选择）
python3 main.py --lang en
python3 main.py --lang zh_TW
python3 main.py --list-languages     # 列出全部可用语言

# 6) 下载当前歌曲 / 歌单 / 专辑（默认保存到用户数据目录下的 download/）
python3 main.py -c "search 海阔天空" -c "play 1" -c "download" --plain
python3 main.py -c "download pl 123456789" --plain
python3 main.py -c "download al 260499608 -l -q lossless" --plain
```

### 播放内核

| 内核 | 能力 | 适配平台 | 说明 |
| ---- | ---- | -------- | ---- |
| `mpv` | 暂停 / 跳转 / 音量 / 精确进度 | Linux / macOS | **推荐**，通过 IPC 精确控制 |
| `ffmpeg` | 暂停 / 跳转 / 音量（重启生效） | Linux / macOS / Windows | ffmpeg 家族：有 `ffplay` 就用 `ffplay`，没有就用 `ffmpeg` |
| `mpg123` | 暂停 / 跳转 | Linux / macOS | 轻量后备 |
| `sim`  | 全部 | 全平台 | 模拟播放：无音频环境、自动化测试用 |

> **平台适配**：`mpv` 与 `mpg123` 只适配 Linux / macOS；`ffmpeg` 家族在三个平台上
> 都能用。切换内核时程序会直接提示所选内核适配哪些平台 —— 这是一句**静态说明**，
> 不做当前系统探测，目的就是让你在 Windows 上选内核时能一眼看见 mpv 不适用，
> 而不是等它探测失败才发现。
>
> `mpv` 的播放控制走 JSON IPC：Unix 上是 AF_UNIX socket 文件，Windows 上是
> 命名管道 `\\.\pipe\...`，两者是不同的 IPC 机制 —— **Windows 暂不覆盖 mpv**，
> 回退链会自动落到 `ffplay`（在 Windows 上走 SDL 直接出声）。
>
> **`ffmpeg` 家族的平台差异**：`ffplay` 自带 SDL，三个平台上都能直接出声；
> 但「没有 `ffplay` 时改用 `ffmpeg` 播放」这条备选路径要探测音频输出设备，
> 当前**只适配 Linux**（按 `alsa → pulse → null` 顺序找输出设备）。
> 在 Windows 上这条备选路径会退到 `null`（静音），不影响 `ffplay` 主路径。

> 自动兜底：① 直连流地址播放失败 → **自动下载到本地缓存**再播（顺带解决地址过期、
> CDN 拒绝 UA、个别 ffmpeg 对网络流崩溃等问题）；② 播放内核连续出错 → 自动降级到下一个内核。
> 缓存目录 `cache/`（配置目录内）自动保留最近 30 首。

```bash
python3 main.py --backend mpv      # 启动时指定内核（只对本次运行生效）
backend ffmpeg                             # 界面内切换（写入配置，下次启动继续生效）
backend auto                               # 自动探测（默认）
```

自动探测的回退顺序固定为 **mpv → ffmpeg → mpg123 → sim**：逐个做一次**能力探测**
（播一小段静音 WAV），第一个能出声的内核胜出，启动时把当前内核显示在界面上。
显式指定的内核本机没有时，会说清楚原因并退回自动探测，而不是闷声换成模拟播放。
`mpv` 还会先试系统音频输出、不行再退回 `--ao=null`（无音频设备的机器/容器也能跑）。

### 预编译可执行程序

不想装 Python 的话，可以直接下载编译好的程序（**无需 Python 环境**）：

| 平台 | 文件 | 形式 |
| ---- | ---- | ---- |
| Linux x86_64 | `sharkwave-linux-x86_64` | 单文件，~10 MB |
| macOS (Apple Silicon) | `sharkwave-macos-arm64` | 单文件，~10 MB |
| macOS (Intel) | `sharkwave-macos-x86_64` | 单文件，~10 MB |
| Windows x86_64 | `sharkwave-windows-x86_64.zip` | **zip**，解压后约 30 MB |

在 [Releases](https://github.com/chbilixxq/SharkWave/releases) 页面下载。
Unix 三个平台下载得到的是**单个可执行文件**，赋执行权限后直接运行：

```bash
chmod +x sharkwave-linux-x86_64
./sharkwave-linux-x86_64
```

Windows 下载得到的是 **zip**，解压后根目录直接是 `sharkwave.exe`，双击或命令行运行：

```powershell
Expand-Archive sharkwave-windows-x86_64.zip -DestinationPath sharkwave
.\sharkwave\sharkwave.exe
```

> **为什么 Windows 是 zip 而不是单个 exe**：Windows 档用**目录模式**打包。
> 单文件模式每次运行都要把整包解压到 `%TEMP%\_MEIxxxxxx`，目录名每次都不同，
> Windows Defender 缓存不了扫描结果只能全量重扫；而且「自解压到临时目录」正是
> 杀软启发式规则的重点匹配对象，未签名的单文件产物被误报成 `Trojan:Win32/Wacatac`
> 的概率明显高于目录模式。目录模式还不需要把安装包附加成 PE 自定义 section，
> 因此 Windows 档的构建完全用不到 binutils。
>
> **Windows 杀软误报**：产物**未做代码签名**，部分杀毒软件（Defender / 火绒 / 360）
> 可能把 `sharkwave.exe` 误报成 `Trojan:Win32/Wacatac` —— 这是 PyInstaller 引导程序
> 的特征匹配，与程序代码无关。遇到误报请把文件加白名单，或改用源码运行。
>
> **输出编码**：程序启动时会把 stdout 与 stderr 统一归一化到 UTF-8，
> 所以重定向到文件或管道也不会因编码失败而中断 —— 与 Linux / macOS 行为一致。
>
> **Windows 语言与排版**：程序会按系统区域自动识别界面语言
> （简体中文 / 繁体中文 / English），`cmd.exe` / PowerShell 下无需手动设置
> `LANG`；同时会按控制台代码页调整盒绘边框与进度条的字符宽度，
> CJK 环境下列表栏 / 歌词栏不会再错位或把右边框顶出画面。
> 若终端设置特殊，可用 `NCM_AMBIGUOUS_WIDTH=1|2` 手动指定歧义宽度字符占几列。

> **Linux 最低系统要求**：glibc 2.35 或更高（Ubuntu 22.04 / Debian 12 / Fedora 39
> 及以上）。Linux 产物按 x86-64 **baseline** 指令集编译，不含 AVX2 / BMI2 / FMA，
> 2013 年前后的老机器同样能跑。
>
> 如果运行后**没有任何输出、直接退出（退出码 132）**，说明你的 CPU 太老、
> 而下载到的是早期版本的产物 —— 请重新下载最新版，或改用源码运行。

> macOS 首次运行可能提示「无法验证开发者」——去「系统设置 → 隐私与安全性」里点
> 「仍要打开」即可。这是未做代码签名的通病，不是程序问题。
>
> 可执行程序**不自带** mpv / ffmpeg，播放出声仍需系统里有这些。

也可以自己编译（需要 Python 3.9+）：

```bash
python3 tools/build_exe.py              # 当前平台，产物在 dist/
python3 tools/build_exe.py --onedir     # 单目录模式，启动更快
```

编译用 GitHub Actions 完成（见 `.github/workflows/release.yml`）：

| 触发方式 | 行为 |
| -------- | ---- |
| 推送 `v*` tag（如 `v1.0.3`） | 构建后自动发布到 Releases，附带完整说明 |
| 手动触发（Actions 页面） | 只构建，可选开启 UPX 压缩 |
| 提交 Pull Request | 构建并跑冒烟测试，确认没有把 CI 弄坏 |

构建在 Actions 页面进行，当次构建的产物可以直接在运行页面里下载。

**关于体积**：打包后的 ~10 MB 里，**九成是 CPython 解释器本身**（libpython 未剥离时
约 240 MB），业务代码只占 ~600 KB。所以真正有效的手段是 `--strip`（剥离符号表）
与 `--optimize 2`（去掉 docstring / assert），两者合计把 68 MB 压到 9.8 MB；
再排除无关标准库模块只能再省几十 KB。若还想更小，可以启用 UPX 再压 20–30%
（`--upx-dir`），代价是部分杀毒软件会误报。

---

## 2. 命令一览

进入界面后输入 `help` 查看命令一览；输入 `help <命令>` 查看该命令的**详细帮助**
（用法、参数、说明、示例、注意事项、相关命令）。支持 Tab 补全、上下方向键翻历史、PgUp/PgDn 翻输出。

### 播放控制
| 命令 | 说明 |
| ---- | ---- |
| `search <关键词> [-t <类型>] [-p <页码>]` | 搜索，别名 `s`。**默认搜单曲**；类型用 `-t` 指定 |
| `more` | 搜索结果翻下一页 |
| `play <序号｜all｜歌曲ID｜关键词>` | 播放；不带参数=继续播放 |
| `pause` / `next` / `prev` / `stop` | 暂停·继续 / 下一首 / 上一首 / 停止 |
| `seek <+秒｜-秒｜秒｜mm:ss｜百分比>` | 跳转进度 |
| `vol <0-100｜+N｜-N>` | 调节音量 |
| `mode <list｜one｜seq｜shuffle>` | 列表循环 / 单曲循环 / 顺序 / 随机 |
| `list` | 查看播放队列**全部歌曲**（▶ 为当前曲目；超出窗口自动全屏浏览） |
| `list clear` | 一键清空播放队列并停止播放 |
| `retry` | 重新加载当前歌曲（换源 / 换音质） |

#### 搜索类型

`search` 默认只搜单曲，其它类型必须显式指定：

| 写法 | 效果 |
| ---- | ---- |
| `search 周杰伦` | 搜单曲（默认） |
| `search 周杰伦 -t artist` | 搜歌手（`-t` / `--type`） |
| `search 稻香 -t album` | 搜专辑 |
| `search 纯音乐 -t playlist` | 搜歌单 |
| `search 周杰伦 -t lyric` | 按歌词搜单曲 |
| `search 周杰伦 --artist` | 类型简写开关，等价于 `-t artist` |
| `search 周杰伦 -t artist -p 2` | 指定页码（`-p` / `--page`） |

> 类型可选值：`song`（默认）/ `artist` / `album` / `playlist` / `lyric`；
> `-t` 也接受中文（单曲 / 歌手 / 专辑 / 歌单 / 歌词）。
> 关键词里的数字、类型词**不会**被误当成选项——`search 50`、`search 歌手`、`search 1989` 都按关键词处理。

搜索结果的后续操作：单曲 `play <序号>`，歌手 `artist <序号>`，专辑 `album <序号>`，歌单 `pl <序号>`。

### 下载
| 命令 | 说明 |
| ---- | ---- |
| `download`（`dl`） | **下载当前播放歌曲**到下载目录（已存在会自动跳过） |
| `download <序号>` | 下载当前搜索结果 / 歌单 / 播放队列中的第 N 首 |
| `download <歌曲ID>` / `download <关键词>` | 按歌曲 ID / 关键词下载单曲 |
| `download all` | **下载当前歌单 / 搜索结果 / 播放队列中的全部歌曲** |
| `download pl <序号｜歌单ID>` | 打开并下载指定歌单的全部歌曲 |
| `download al <序号｜专辑ID>` | 打开并下载指定专辑的全部歌曲 |
| `download dir [路径]` | 查看 / 修改下载目录；`download dir default` 恢复默认 |
| `-q, --quality <音质>` | 本次下载音质（默认沿用 `quality` 的设置） |
| `-l, --lyric` | 同时下载歌词（默认不下载） |
| `--no-cover` | 不下载封面（默认会下载） |

> 选项可以出现在目标前后任意位置，例如 `download all -q lossless`、`download -l 3`。

#### 封面

**默认下载封面**，并尽量合并进音频文件：

| 音频格式 | 封面处理 |
| ---- | ---- |
| `mp3` | 写入 ID3v2 的 `APIC` 帧（已有标签会保留其它帧） |
| `flac` | 写入 `METADATA_BLOCK_PICTURE`（type=6）元数据块 |
| `m4a` / `aac` / `ogg` / `wav` | 不支持内嵌，改为**旁挂**同名 `.jpg` |

封面来源优先用接口返回的专辑图，失败时用 NCM 容器内嵌的封面兜底。
封面获取失败只给警告，不影响歌曲本身的下载。

#### 歌词

加 `-l`（或 `--lyric`）才下载，**默认不下载**。歌词以旁挂文件形式落盘：

| 文件 | 内容 |
| ---- | ---- |
| `<文件名>.lrc` | 原文歌词 |
| `<文件名>.trans.lrc` | 翻译（服务端有翻译时才有） |
| `<文件名>.rom.lrc` | 罗马音（服务端有罗马音时才有） |

#### 音质

`-q` 可选值与 `quality` 命令完全一致：`lower` / `standard` / `higher` / `exhigh`（默认）/ `hires` / `lossless`。
不加 `-q` 时沿用 `quality` 命令设置的播放音质。音质只是偏好，服务端按账号权限实际下发，不可用时自动逐级回退。

#### 歌单 / 专辑的目录结构

下载歌单或专辑时，全部歌曲落到 `download/<歌单或专辑名>/` 子目录，
并把**歌单 / 专辑封面**另存为该目录下的 `.jpg` / `.png`：

```
download/
├── 周杰伦 - 晴天.mp3            # 单曲下载：平铺
├── 周杰伦 - 晴天.jpg            # m4a 等不支持内嵌时的旁挂封面
├── 周杰伦 - 晴天.lrc            # -l 时的歌词
└── 我喜欢的音乐/                 # 歌单 / 专辑：独立子目录
    ├── 我喜欢的音乐.jpg          # 歌单 / 专辑封面
    ├── 周杰伦 - 晴天.mp3
    └── 周杰伦 - 七里香.flac
```

子目录名会做 **NTFS / ext4 兼容**处理：去掉 `/ \ : * ? " < > |` 与控制字符、
规避 `CON` / `PRN` / `AUX` / `NUL` / `COM1-9` / `LPT1-9` 等保留设备名、按字节裁剪长度（≤200 字节）。

> 下载默认保存到**用户数据目录下的 `download/`**（`~/.local/share/sharkwave/download`），文件名形如 `歌手 - 歌名.mp3`。
> 如果服务端下发的是网易云**专有 NCM 加密容器**，程序会先解密再落盘，并按真实内容
> 输出 `.mp3` / `.flac` 等可直接播放的文件；无损音乐会保留 FLAC，不会二次转码。

### 发现音乐
| 命令 | 说明 |
| ---- | ---- |
| `top [序号]` | 排行榜列表 / 直接打开某榜曲目 |
| `pl <序号｜歌单ID> [play]` | 打开歌单（`top/rec/mine` 的结果用序号即可） |
| `artist <序号｜歌手ID>`、`album <序号｜专辑ID>` | 歌手热门歌曲 / 专辑曲目 |
| `daily [pl]` | 每日推荐歌曲（默认）或推荐歌单 |
| `fm`（`fm trash`） | 私人 FM（垃圾桶丢弃当前曲） |
| `rec` | 推荐歌单 |
| `mine`、`likes` | 我的歌单 / 我喜欢的音乐（需登录） |
| `add <序号｜歌曲ID>` | **把当前列表里的歌曲加入歌单**（需登录） |

#### add：加入歌单

`add` 先按序号（或歌曲 ID）选中歌曲，然后列出你的全部歌单，
**这一步不返回主界面**，直接在下方输入歌单序号即可完成添加：

```text
search 海阔天空     # 当前列表变成搜索结果，第一首就是《海阔天空》
add 1               # 选中第 1 首，列出「我的歌单」
                    # ↓ 界面下方出现「请输入歌单序号：」，直接输入
1                   # 1 = 歌单列表里的第 1 个（歌单名为「老歌」）
✓ 已把「海阔天空」加入歌单「老歌」，现有 12 首
```

| 约定 | 说明 |
| ---- | ---- |
| `<序号>` | 当前列表（`search` / `pl` / `likes` 等）里的第 N 首 |
| `<歌曲ID>` | 大于 100000 的纯数字，直接按网易云歌曲 ID 添加 |
| 输入 | 歌单序号，对应 `mine` 列表的顺序；输入为空或按 Esc 表示取消 |

* 需要登录，且只能修改**自己创建**的歌单。
* 歌单里已有该歌曲时会提示重复；歌曲已下架时也会给出明确提示。

### 歌词与信息
| 命令 | 说明 |
| ---- | ---- |
| `info` | 当前歌曲详情（专辑 / ID / 播放内核 / 音量 / 模式 / 进度 / 版权） |
| `lyric` | 打印当前歌词上下文 |
| `lyric on/off` `lyric trans` `lyric roman` | 翻译开关 / 罗马音开关 |
| `lyric offset <±秒>` | 歌词时间轴微调 |
| `comment`（`cm`） | **全屏评论页**：翻页浏览全部评论（热评置顶），`i` 发表评论（需登录） |

> 想把歌词存到本地请用 `download -l`，不是 `lyric`。

### 账号
| 命令 | 说明 |
| ---- | ---- |
| `login qr` | **扫码登录**：进入**全屏二维码视图**（整屏独占、不会被输出窗口截断），`q` 返回后后台仍继续等待，再次 `login qr` 可重新打开；终端放不下或禁用彩色时自动给出登录链接 |
| `login pass <手机号>` | 手机号登录（密码掩码输入；整行命令不进历史记录） |
| `login email <邮箱>` | 邮箱登录（同上，带参数的整行不进历史记录） |
| `login sms <手机号> [验证码]` | **应用内短信验证码登录**：不带码先发短信，程序内输入验证码完成登录（支持 `+852` 等国际号码） |
| `login cookie <MUSIC_U>` | 导入**浏览器已登录的凭证**（F12 复制 MUSIC_U，可整段粘贴），让程序内直接登录 |
| `me` / `logout` | 账号信息 / 退出登录 |

> **凭证与个人信息都不会进历史记录**。`login cookie` 这类命令整行不落盘，
> 掩码输入也不回显。想在脚本里用凭证，用环境变量
> `NCM_MUSIC_U='...'`，或者 `login cookie -` 从标准输入喂进来 ——
> 两种方式都不会写进 shell 的历史文件。
>
> 手机号、邮箱、短信验证码同理：`login pass 13800138000` 这类**带参数**的
> 命令整行不写入 `history.txt`（旧版本留下的明文会在升级后被自动清理）。
> 不带参数时（`login pass`、`login sms`）整行不含个人信息，正常保留。

### 界面与其它
`clear`、`view`、`theme color|mono`、`backend auto|mpv|ffmpeg|mpg123|sim`、
`provider [名字]`（查看 / 切换音源）、`quality lower|standard|higher|exhigh|hires|lossless`、
`about`、`quit`

### 命令参数约定

为了避免歧义，所有命令遵循同一套写法：

| 约定 | 说明 |
| ---- | ---- |
| `<必填>` | 尖括号表示必填参数 |
| `[可选]` | 方括号表示可选参数 |
| `a｜b｜c` | 竖线分隔表示「多选一」 |
| `-x <值>` / `--long <值>` | 带值选项，两种写法等价；也支持 `--long=<值>` |
| `-x` | 不带值的开关 |
| `<序号>` | 当前列表中的第 N 项，从 1 开始 |
| `<xxxID>` | 大于 100000 的纯数字，按网易云 ID 直接请求 |

命令的校验行为也是统一的：

* 不接受参数的命令被带参数时提示「这条命令不接受参数」并给出用法；
* 子命令 / 枚举取值非法时提示「未知 xxx：<值>」并列出可选值；
* 需要参数的命令缺参数时给出用法与示例。

> 裸 `help` 只显示精简的命令一览；细节一律用 `help <命令>`。
> 命令名也可以用别名，`help dl` 等价于 `help download`。

---

## 3. 交互细节

* **布局自适应**：宽度 ≥96 列时左侧“正在播放 + 队列”、右侧“歌词”双栏；
  64–95 列上下堆叠；更窄时退化为两行状态 + 歌词行。高度不足时自动压缩面板。
  终端尺寸用「SIGWINCH + 每帧轮询 ioctl」双保险检测——在不投递 SIGWINCH 的
  终端复用器 / 容器环境里也能正常跟随窗口变化。
* **输出缓冲与翻页**：列表类命令（`list`/`search`/`likes`/`top`/`pl`/`daily`…）
  一律**完整列出所有条目**；输出一旦超过窗口高度，会**自动切入全屏浏览**
  并定位到本次输出的开头，`j/k` 翻行、`PgUp/PgDn/空格` 翻页、`g/G` 首尾、
  `q` 返回。任何时候也可以手动 `PgUp` / `Ctrl-B`（或命令 `view`）进入浏览，
  `Ctrl-L` 重绘。
* **快捷键**：`↑↓` 历史、`Tab` 补全、`Ctrl-A/E` 行首行尾、`Ctrl-U` 清空、
  `Ctrl-W` 删词、`Ctrl-C` 清空输入、`Ctrl-D` 退出、`quit/exit/q` 退出。
* **全角宽度**：中文/日文按 2 列计算，表格、进度条、面板边框在中英混排下对齐。
* **就地选择**：`add` 列出歌单后**不返回主界面**，输入行直接变成「请输入歌单序号：」，
  回车确认后回到主界面；输入为空或按 `Esc` 表示取消。

---

## 4. 配置与数据

配置目录（自动创建，按优先级）：

1. `$NCM_CONFIG_DIR`（显式指定）
2. `$XDG_CONFIG_HOME/ncm-player`
3. `%APPDATA%\ncm-player`（Windows 惯例，漫游）
4. `~/.config/ncm-player`
5. 程序目录下 `.ncm-player`（便携模式）

> 候选链里**没有临时目录**：系统清理临时目录后配置、Cookie、设备标识会
> 一起消失，用户只看到「突然退出登录、设置全没了」。全部候选都不可写时
> 程序会明确报错并提示设置 `NCM_CONFIG_DIR`，而不是悄悄换个地方。

| 文件 | 内容 |
| ---- | ---- |
| `config.json` | 音质 / 音量 / 播放模式 / 主题 / 内核偏好 / 下载目录 |
| `cookies.txt` | 登录凭证（Netscape cookie 格式，**请勿外传**） |
| `device.json` | 设备标识（模拟客户端所需） |
| `history.txt` | 命令历史 |

> 包名 `ncm_player`、配置目录 `ncm-player`、环境变量 `NCM_*` 是项目早期定下的名字，
> 现在统一作为**开发代号**保留，与对外显示名 SharkWave 无关，也不会再改名。

下载目录默认是**用户数据目录下的 `download/`**
（Linux / macOS 是 `~/.local/share/sharkwave/download`，可用 `XDG_DATA_HOME` 改；
Windows 是 `%LOCALAPPDATA%\sharkwave\download`），
可用 `download dir <路径>` 修改（保存为 `config.json` 的 `download_dir`；
该目录已加入 `.gitignore`）。程序目录可能是只读的，打包成单文件运行时
还是解压出来的临时目录 —— 落在那里迟早出问题。

环境变量：`NCM_CONFIG_DIR`（指定配置目录，便于便携部署 / 测试隔离）、
`NO_COLOR`（禁用颜色）、`COLUMNS`/`LINES`（管道模式的布局）、
`NCM_DEBUG`（命令出错时打印堆栈、输出 resize 调试信息）、
`NCM_LANG`（强制指定界面语言，等价于 `--lang`）、
`NCM_MUSIC_U`（登录凭证，从这里读**不会**进 shell 历史）、
`NCM_CRYPTO_BACKEND`（加密后端：`auto` / `python` / `cryptography` / `pycryptodome`）、
`NCM_DECRYPT_MODE`（NCM 解密的位置：`auto` / `process` / `inline`）、
`NCM_DECRYPT_MIN_BYTES`（触发子进程解密的最小文件字节数，默认 8 MB）、
`NCM_I18N_STRICT`（设为 `1` 时，运行时查不到的消息键会告警）、
`NCM_AMBIGUOUS_WIDTH`（歧义宽度字符按 `1` 或 `2` 列渲染；默认在 Windows 上按控制台代码页自动探测）。

---

### 各平台的数据存储路径

| 用途 | Linux / macOS | Windows |
| ---- | ------------- | ------- |
| 配置目录 | `~/.config/ncm-player`（可用 `XDG_CONFIG_HOME` 改） | `%APPDATA%\ncm-player`（漫游） |
| 用户数据目录 | `~/.local/share/sharkwave`（可用 `XDG_DATA_HOME` 改） | `%LOCALAPPDATA%\sharkwave`（本地） |
| 下载目录 | `<用户数据目录>/download` | `<用户数据目录>\download` |
| 播放缓存 | `<配置目录>/cache` | `<配置目录>\cache` |
| 配置文件 | `config.json` / `cookies.txt` / `device.json` / `history.txt` | 同左 |

> Windows 上 `%APPDATA%` 通常是 `C:\Users\<用户名>\AppData\Roaming`，
> `%LOCALAPPDATA%` 是 `C:\Users\<用户名>\AppData\Local`。
> 配置放漫游盘（换机器会跟着同步），数据放本地盘（大文件不会跟着同步）。
>
> 三个环境变量都能显式覆盖：`NCM_CONFIG_DIR` 指定配置目录，
> `XDG_CONFIG_HOME` / `XDG_DATA_HOME` 指定 XDG 风格的根目录。
> `NCM_CONFIG_DIR` 优先级最高，在任何平台上都一样。

## 4.1 界面语言

程序在启动时读取终端的 locale 环境变量决定界面语言，优先级从高到低：
`--lang` → `NCM_LANG` → `LC_ALL` → `LC_MESSAGES` → `LANG` → `LANGUAGE`。

Windows 的 `cmd.exe` / PowerShell 默认不设置这些变量，此时程序会直接向系统查询
用户默认语言（`GetUserDefaultLocaleName`），取不到再回退到 ANSI 代码页 ——
所以 Windows 上通常**不需要**手动设 `LANG` 也能显示中文界面。

| locale | 语言 |
| ------ | ---- |
| `zh_CN` / `zh_SG` | 简体中文 |
| `zh_TW` / `zh_HK` / `zh-Hant-*` | 繁體中文 |
| `en` / `en_*` | English |
| 其它任何取值 | 回退到 English |

也可以用 `--lang` 或环境变量 `NCM_LANG` 强制指定：

```bash
python3 main.py --lang en
python3 main.py --lang zh_TW
python3 main.py --lang zh_CN.UTF-8      # 也接受带编码后缀的 locale
NCM_LANG=en python3 main.py --plain -c "help download"
```

查看全部可用语言（列出后退出，便于脚本查询）：

```bash
python3 main.py --list-languages
```

```
可用语言：
  en     English  (en / en_US / en_GB)
  zh_CN  简体中文  (zh_CN / zh_CN.UTF-8)
  zh_TW  繁體中文  (zh_TW / zh_TW.UTF-8)
  zh_HK  繁體中文（香港）  (zh_HK / zh_HK.UTF-8)
```

`--lang` 显式指定了**尚未实现**的语言时，程序不会静默回退，而是在 stderr
给出提示并列出可用语言：

```
Language not implemented, falling back to English: ja
Available languages:
  ...
```

实现位于 `ncm_player/i18n.py` 与 `ncm_player/locale/`：

* 语言通过 `LOCALE_TO_LANG` 与 `CATALOG_MODULE` **显式登记**，
  没有任何「不是中文就是英语」之类的硬编码分支 —— 无法识别的 locale
  一律回退到 `DEFAULT_LANG`（英语）。
* 消息键就是源码里的简体中文原文，简体中文因此不需要消息目录；
  其它语言各有一份 `locale/<语言>.py`（`en.py`、`zh_TW.py`）。
* 查找顺序：当前语言目录 → 默认语言（英语）目录 → 消息键本身，
  所以新增语言时未翻译的条目会自动显示英文。
* 新增语言只需三步：在 `i18n.LANGUAGES` / `LOCALE_TO_LANG` / `CATALOG_MODULE`
  里登记，再补一份 `locale/<语言>.py`。
* 命令别名是**语言无关的小写字面量**：中文别名（`下载`、`播放列表`、`排行榜` …）
  在任何界面语言下都能用，英文别名（`dl`、`playlist`、`charts`、`browse` …）也是固定的，
  不会再随界面语言被翻译或失效。

---

## 5. 常见问题

**没有声音？**
先看启动提示里的“播放内核”。三选一安装即可：

```bash
sudo apt install mpv        # 推荐
sudo apt install ffmpeg     # 提供 ffplay
sudo apt install mpg123
```

**Windows 上界面语言不对、总是英语？**
新版本会直接读取 Windows 的系统语言（不再依赖 `LANG` / `LC_ALL`），
简体中文系统显示简体、繁体系统显示繁体。如果仍不对，检查「设置 → 时间和语言 →
语言和区域」里的首选语言，或用 `--lang zh_CN` / `NCM_LANG=zh_CN` 强制指定。

**Windows 上列表栏 / 歌词栏错位、歌词栏边缘消失？**
这是 CJK 控制台把盒绘符号（`│─╭`）、进度条（`█`）等「歧义宽度」字符渲染成
**2 列**导致的，新版本已按控制台代码页自动适配。若在 Windows Terminal 里
自行开启过 `experimental.rendering.forceAmbiguousWidth`，可用
`NCM_AMBIGUOUS_WIDTH=2`（或 `1`）手动对齐字符宽度。

**提示“无法播放 / 暂无版权 / VIP 专享”？**
部分歌曲受版权或会员限制。可用 `quality standard` 降到 128k 再 `retry`；
仍然失败说明该账号/地区确实无权播放本曲。

**进度条只有 30 秒？**
该歌曲对当前账号是 **VIP 试听**（接口只下发 30 秒片段），程序会按真实可听长度显示进度；
登录并开通会员即可播放完整版（`login qr`）。

**提示“直连播放失败，改为下载到本地后播放”？**
正常兜底：先把音频下载到缓存目录再播放，日志里会显示
`使用本地缓存播放：xxxx.mp3`。

**下载下来的文件是什么格式？会不会是加密的 NCM？**
普通下载接口一般直接返回 mp3 / flac。若服务端返回的是 NCM 加密容器，
程序会自动识别 `CTENFDAM` 文件头、用内置的纯标准库 AES-128-ECB 解密，
并按真实音频内容保存为 `.mp3` / `.flac`（无损不转码）。因此下载目录里
得到的都是可以直接双击播放的文件，不会留下 `.ncm` 加密文件。
下载目录可用 `download dir` 查看、`download dir <路径>` 修改。

**下载很慢 / 想批量下载歌单？**
`download` 在后台任务里执行，不阻塞播放和界面（脚本模式的下载会等待完成再退出）。
下载歌单用 `pl <序号>` 打开后 `download all`，或直接 `download pl <歌单ID>`；
下载专辑用 `album <序号>` 打开后 `download all`，或直接 `download al <专辑ID>`。
已经下载过的同名歌曲会自动跳过。

**封面为什么没有写进音频文件？**
只有 `mp3`（ID3v2 `APIC`）和 `flac`（`METADATA_BLOCK_PICTURE`）支持内嵌封面。
`m4a` / `aac` / `ogg` / `wav` 不支持，程序会改为在同目录旁挂一张同名 `.jpg`。
歌曲本身没有封面图时会给出警告，音频文件照常保存。
不想下载封面可以加 `--no-cover`。

**歌词怎么存到本地？**
用 `download -l`（或 `--lyric`），默认不下载歌词。
下载后会生成 `<文件名>.lrc`，有翻译时另有 `.trans.lrc`，有罗马音时另有 `.rom.lrc`。
`lyric` 命令只负责界面显示，不写文件。

**只想这一次用别的音质下载，不想改全局设置？**
用 `download -q <音质>`，可选值与 `quality` 命令一致。
不加 `-q` 时沿用 `quality` 命令设置的播放音质。

**下载的歌单 / 专辑为什么多了个子目录？**
歌单和专辑会落到 `download/<歌单或专辑名>/`，并把歌单 / 专辑封面也存进去。
目录名会做 NTFS / ext4 兼容处理（去掉非法字符、规避 `CON` / `PRN` / `COM1` 等保留名、限制长度）。
单曲、序号、歌曲 ID、关键词下载仍然平铺在 `download/` 下。

**`search` 的类型参数怎么写？**
默认搜单曲。要搜歌手 / 专辑 / 歌单 / 歌词，用 `-t <类型>` 或简写开关：
`search 周杰伦 -t artist`、`search 稻香 --album`、`search 纯音乐 -t playlist -p 2`。
关键词里的数字和类型词不会被误当成选项，`search 50`、`search 歌手` 都按关键词处理。

**`help` 和 `help <命令>` 有什么区别？**
`help` 是精简的命令一览；`help <命令>` 输出该命令的详细帮助
（别名、用法、子命令、参数、说明、示例、注意事项、相关命令）。命令名也可以用别名。

**接口返回“操作过于频繁，被风控拦下了”？**
短时间大量请求会被限流，稍等片刻再试；本程序已内置指数退避重试。

**扫码登录打不开？** 首选用网易云音乐 App 扫码（视图底部会实时显示
等待/已扫码/成功状态）。二维码同时给出链接
`https://music.163.com/login?codekey=…`：在**手机**上打开可完成确认；
在**电脑浏览器**打开登录的是网页版（登录态留在浏览器里），若想让程序内也登录，
执行 `login cookie <MUSIC_U>` 把浏览器凭证导入即可。

**评论页怎么用？** 输入 `cm`（或 `comment`）进入全屏评论页：
`j/k` 翻行、`PgUp/PgDn/空格` 翻页、`g/G` 首尾、`l` 加载下一页、`r` 刷新、
`q` 返回；按 `i` 写评论、回车发表（需先 `login qr` / `login sms` /
`login cookie` 登录，未登录会提示），`Esc` 取消输入。热评排在最前。

**短信验证码发不出去/登录被拒？** 常见原因是发送过于频繁或触发风控：
稍等片刻重试即可；若服务端要求图形验证码（终端里不便完成），
提示里会说明，可改用 `login qr` 或 `login cookie`。国际号码用
`login sms +852xxxxxxxx` 形式。

**关掉二维码视图后还能再打开吗？** 可以：输入 `login qr` 会生成新的二维码并
取代旧的等待（旧轮询自动结束）；也可以直接 `q` 返回，后台继续等扫码。

**终端太窄 / 行数不够显示不了二维码？** 二维码需要约 45 列宽 × 22 行高，
放不下时程序会给出明确提示和可直接打开的登录链接；放大终端后重新 `login qr` 即可。
注意二维码靠黑白底色区分深浅：`NO_COLOR=1`、`--mono` 或主题 `mono` 下无法渲染，
会自动改用链接登录（提示里会说明原因）。

**扫码视图能退出吗？** 按 `q`/`Esc` 即可返回提示行，后台仍会继续等待扫码，
结果照常打印；扫码成功会自动退出视图并保存凭证。

---

## 6. 项目结构与测试

```
main.py                  # 程序入口（转发到 ncm_player.cli:main）
ncm_player/              # 全部实现（纯标准库，按职责分模块，见下表）
tests/                   # pytest 测试套件（361 项）
LICENSE                  # GPL-3.0 完整法律文本（仅针对源代码）
NOTICE                   # 分资源授权说明（哪类文件适用哪种许可证）
LICENSES/
  CC-BY-NC-SA-4.0.txt              # 文档与预览图的许可全文
  ICON-NOTICE.txt                  # 应用图标的来源与使用说明
  python-qrcode-BSD-3-Clause.txt   # 内嵌第三方组件的许可证副本
icon.png                 # 应用图标（AI 生成，见 LICENSES/ICON-NOTICE.txt）
about_icon.txt           # 图标的生成提示词记录
README.md                # 本文档（简体中文）
README_EN.md             # 英文版文档
CHANGELOG.md             # 更新日志
SECURITY.md              # 安全问题与凭证泄露的报告方式
pyproject.toml           # 项目元数据
download/                # 旧版默认位置（现默认在用户数据目录，见第 4 节；已 gitignore）
tools/
  backend_test.py        # 真实播放后端测试（mpv / ffplay，各 11 项）
  download_test.py       # 下载功能离线测试（NCM 解密/封面/歌词/目录，28 项）
  add_test.py            # add 加入歌单离线测试（选歌/选歌单/错误码，28 项）
  tui_sim_test.py        # 进程内 TUI 仿真测试（布局/命令/翻页/登录，59 项断言）
  tui_test.py            # 伪终端(PTY)驱动的端到端测试（26 项，需 /dev/ptmx）
  build_exe.py           # 打包成单文件可执行程序（PyInstaller，产物 ~10 MB）
  i18n_check.py          # 消息目录与源码一致性检查（CI 阻断）
  check_version.py       # 版本号单一来源校验（CI 阻断）
  check_commit_msg.py    # Conventional Commits 校验（CI 阻断）
  check_isa.py           # 校验产物不含 AVX2/BMI2/FMA（发布前检查）
  make_shots.py          # 生成终端截图（screenshots/tui-*.html）
  resize_debug.py        # 诊断：resize 时子进程的输出
  pty_size_test.py       # 诊断：PTY 尺寸传播与信号送达
  ffbin/                 # 可选：静态 ffmpeg（用于本地验证 ffplay 后端）
  asoundrc               # 可选：无声环境的 ALSA null 设备配置
.github/
  workflows/
    test.yml             # GitHub Actions：静态检查 + 测试 + 一致性 + 提交信息
    release.yml          # GitHub Actions：构建三平台可执行程序并发布 Release
  ISSUE_TEMPLATE/        # 缺陷 / 功能 / 配置 三套 Issue 模板
screenshots/             # 项目资源：preview-*.png（tui-* 是测试输出，不入库）
```

### 模块划分

依赖方向自下而上，不存在循环导入（跨模块的类型注解一律走 `TYPE_CHECKING`）。

| 模块 | 职责 |
| ---- | ---- |
| `constants` | 应用名 / 接口地址 / 通用请求头 / weapi 固定参数 / 音质阶梯 / `APP_ROOT`（版本号转发自 `version`） |
| `version` | 版本号的**唯一来源**（`__version__`），`constants` 与 `pyproject.toml` 都从这儿取 |
| `cli` | 命令行参数解析 + `main()`（`main.py` 与 `python -m ncm_player` 都走这里） |
| `textwidth` | 全角字符宽度、显示宽度截断 / 补齐 / 居中、时间与体积格式化、控制字符清洗 |
| `theme` | 配色主题（彩色 / 单色）与 ANSI 颜色包装 |
| `util` | `clamp` / `ensure_dir` / `now_ms` / `safe_json` / 配置目录解析 / 用户数据目录 |
| `crypto` | AES-128-CBC / ECB（T 查表实现）、RSA 模幂、weapi 加密 + 可选的 C 加速后端 |
| `decryptor` | NCM 解密的进程隔离：放子进程里算，不占主进程 GIL |
| `security` | 凭证保护：敏感命令判定、历史清理、掩码输入、凭证解析 |
| `providers/` | 音源抽象层：`base` 定义 `MusicProvider` 接口，`netease` 是网易云实现，注册表与工厂 |
| `audio` | NCM（`CTENFDAM`）解密、音频格式识别、文件名与目录名清洗、音质回退阶梯 |
| `cover` | 图片格式识别；mp3 写 ID3v2 `APIC`、flac 写 `METADATA_BLOCK_PICTURE` |
| `client` | HTTP 客户端：Cookie 管理 + api / weapi 双通道、风控退避重试 |
| `models` | `Song` / `Playlist` / `Artist` / `Album` / `ResultSet` / `LyricSheet` |
| `api` | 兼容垫片：`api.NcmApi` 现在指向 `NeteaseProvider`（老脚本仍能 import） |
| `backends/` | 播放后端：`base` 抽象、`mpv` / `ffplay` / `mpg123` / `sim` 四种实现 |
| `config` | 持久化配置（`config.json`） |
| `engine/` | 播放引擎（拆自原来 594 行的 `engine.py`）：`queue` 队列 / `lyrics` 歌词 / `cache` 缓存 / `backends` 内核 / `player` 编排 |
| `ansi` | 带 ANSI 序列的宽度度量、截断、补齐、折行 |
| `render` | 渲染部件：播放面板、歌词面板、进度条、边框盒、自适应布局 |
| `app` | 应用核心：消息缓冲、事件队列、后台任务、命令分发 |
| `keys` | 原始终端按键序列解析 |
| `ui/` | 界面层：`terminal` 全屏 TUI、`plain` 纯文本模式、`prompt` 行内输入 |
| `downloader` | 下载器：落盘、NCM 解密、封面内嵌/旁挂、歌词旁挂、歌单/专辑子目录 |
| `commands/` | 命令系统：`registry` 注册表 + `playback` / `search` / `discover` / `download` / `info` / `comment` / `account` / `misc` / `help` |
| `qrcode/` | 内嵌 python-qrcode（`_vendor`）与终端二维码渲染（`render`） |
| `i18n` | 多语言：locale 解析、语言登记表、`t()` 翻译入口 |
| `locale/` | 消息目录：`en.py`（英语）、`zh_TW.py`（繁体，zh_TW / zh_HK 共用） |
| `selftest` | 离线自检（16 项） |

> 命令通过 `@command` 装饰器在导入时注册进 `commands.registry.COMMANDS` / `ALIASES`，
> 因此入口 `main.py` 会显式 `import ncm_player.commands`。

```bash
python3 -m pytest -v                    # pytest 测试套件（361 项，CI 每次都跑）
python3 main.py --selftest              # 离线自检（16 项）
python3 tools/i18n_check.py             # 消息目录与源码一致性（CI 阻断）
python3 tools/check_version.py          # 版本号单一来源（CI 阻断）
python3 tools/download_test.py          # 下载功能离线测试（28 项）
python3 tools/add_test.py               # add 加入歌单离线测试（28 项）
python3 tools/tui_sim_test.py           # TUI 仿真：布局/命令/翻页/登录/加歌单（59 项）
python3 tools/backend_test.py           # 真实后端：推进/暂停/跳转/自动切歌（11 项）
python3 tools/tui_test.py               # PTY 端到端：真实终端/翻页/resize（26 项）
python3 tools/make_shots.py             # 生成彩色终端截图（screenshots/*.html）
python3 tools/resize_debug.py           # 诊断：resize 时子进程的输出
python3 tools/pty_size_test.py          # 诊断：PTY 尺寸传播与信号送达
```

界面预览：

| 64×22 中屏堆叠 | 全屏翻页回看长输出 | `login qr` 全屏二维码 |
| --- | --- | --- |
| ![](screenshots/preview-narrow.png) | ![](screenshots/preview-browse.png) | ![](screenshots/preview-qr.png) |

（宽屏双栏的效果见页面顶部。）

实现要点：

* **weapi 加密**：内置纯标准库 AES-128-CBC（S 盒由有限域构造，含 NIST 测试向量自检）
  与 RSA 模幂，登录、每日推荐、私人 FM 等加密接口可直接调用。
* **播放引擎**：队列 / 四种播放模式 / 地址缓存与音质回退 / 预取下一首 /
  连续失败自动切换内核；后端通过统一抽象接入，`mpv` 走 IPC，`ffplay` 走
  SIGSTOP 暂停 + `-ss` 重启跳转 + 墙钟进度。
* **歌词**：LRC 解析（多时间戳、offset 标签）、翻译/罗马音合并、按播放位置滚动高亮；
  `download -l` 时把原文 / 翻译 / 罗马音旁挂成 `.lrc` / `.trans.lrc` / `.rom.lrc`。
* **下载**：`download` 支持当前歌曲 / 序号 / 歌曲 ID / 关键词 / 搜索结果 / 歌单 / 专辑；
  内置纯标准库 AES-128-ECB 与 NCM（`CTENFDAM`）解密，按解密后的真实文件头输出
  `.mp3` / `.flac` 等可直接播放的格式；`-q` 单次指定音质；歌单 / 专辑落到同名子目录
  并另存容器封面；下载在后台任务中执行。
* **封面**：纯标准库写入 —— mp3 解析 / 重建 ID3v2 并追加 `APIC` 帧（兼容 v2.3 大端帧长
  与 v2.4 syncsafe，保留原有帧，重复写入是替换而非叠加）；flac 解析 metadata blocks
  并插入 `METADATA_BLOCK_PICTURE`（type=6，保持 STREAMINFO 在首位）。
  标签带 unsynchronisation / 扩展头标志时放弃改写、改为旁挂，避免破坏文件。
  不支持内嵌的格式统一旁挂同名图片。
* **目录名清洗**：歌单 / 专辑子目录名同时兼容 NTFS 与 ext4 —— 过滤非法字符与控制字符、
  规避 `CON` / `PRN` / `AUX` / `NUL` / `COM1-9` / `LPT1-9` 保留设备名、按字节裁剪长度。
* **加入歌单**：`add <序号|歌曲ID>` 选中歌曲后列出「我的歌单」，在输入行直接输入歌单序号
  完成添加（不返回主界面）。底层走 `/api/playlist/manipulate/tracks`（weapi 通道），
  `trackIds` 必须是 JSON 数组字符串；服务端用 502 / 404 / 400 区分「歌曲重复」/
  「无权限」/「歌曲已下架」。
* **二维码**：扫码登录的 QR 矩阵由内嵌的 `python-qrcode`（BSD-3-Clause，
  Copyright (c) 2011, Lincoln Loop）生成，用半块字符 `▀` + 黑白底色两行合一渲染。

---

## 7. 许可证与免责声明

### 许可证概览

本项目采用**分资源授权**：不同类型的文件适用不同的许可协议。

| 资源 | 范围 | 许可协议 | 全文 |
| ---- | ---- | ---- | ---- |
| **源代码** | `main.py` / `ncm_player/` / `tools/` | **GPL-3.0** | [LICENSE](LICENSE) |
| **文档与预览图** | `README*.md` 等文档，以及 `screenshots/preview-*.png` | **CC BY-NC-SA 4.0** | [LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt) |
| **应用图标** | `icon.png` | 见 [LICENSES/ICON-NOTICE.txt](LICENSES/ICON-NOTICE.txt) | 同左 |
| **第三方组件** | 内嵌的 `python-qrcode` | BSD-3-Clause | [LICENSES/python-qrcode-BSD-3-Clause.txt](LICENSES/python-qrcode-BSD-3-Clause.txt) |

仓库根目录的 `LICENSE` **只针对源代码**；文档、预览图与图标适用各自的说明，
请勿把 `LICENSE` 当作整个仓库的统一授权来理解。汇总见 [NOTICE](NOTICE)。

> `screenshots/` 下的 `tui-*.txt` / `tui-*.html` 是测试输出，不作为项目资源发布，
> 也不在 CC BY-NC-SA 4.0 的授权范围内（也不入库）。

> **wheel / PyPI 安装包不含许可证全文**。PEP 639 的 `license-files` 字段要求
> setuptools ≥ 77，而 setuptools 77 已不支持 Python 3.8；本项目仍承诺支持 3.8，
> 两者互斥，因此没有声明该字段。安装包请以**源码仓库内的 `LICENSE` 与
> `LICENSES/` 全文**为准。

### 源代码：GPL-3.0

源代码以 **GNU General Public License v3.0** 发布。

| | 说明 |
| ---- | ---- |
| ✅ 可以 | 自由使用、复制、修改、再分发，**包括商业用途** |
| ✅ 可以 | 在 GPL-3.0 协议下发布你的衍生作品（**相同方式共享**） |
| ⚠️ 需要 | 再分发时**必须**附带本仓库的 `LICENSE` 与版权声明，并注明原始作者 |
| ❌ 不可以 | 把代码集成进闭源专有产品后整体发布（作为独立库按 GPL 调用则可以） |
| ❌ 不可以 | 声称原创、或抹去版权与许可声明 |

署名建议写法（可按需调整）：

> 基于 SharkWave 的二次开发。
> 原作者：SharkeyWafu，以 GPL-3.0 许可协议发布。

→ GPL 的**传染性**意味着：修改后的版本必须同样以 GPL-3.0 发布，
不能闭源；但与 CC 不同的是，**GPL 并不禁止商业使用** ——
你可以收费销售、可以集成进商业产品，前提是同样公开你的修改部分。

完整法律文本见 [LICENSE](LICENSE)。

### 文档与预览图：CC BY-NC-SA 4.0

本仓库的文档（`README.md` / `README_EN.md` / `CHANGELOG.md` 等）与
`screenshots/` 下的界面预览图（`preview-*.png`），
以 **CC BY-NC-SA 4.0**
（Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International，
署名-非商业性使用-相同方式共享 4.0 国际）发布，完整法律文本见
[LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt)。

| | 说明 |
| ---- | ---- |
| ✅ 可以 | 个人学习、研究等**非商业**目的自由使用、复制、修改、再分发 |
| ✅ 可以 | 二次开发后以相同协议（CC BY-NC-SA 4.0）发布你的衍生版本 |
| ❌ 不可以 | 任何商业用途（售卖、付费课程/服务、捆绑商业产品等） |
| ❌ 不可以 | 修改后以与原协议不兼容的条款（尤其专有/商业条款）发布 |
| ⚠️ 需要 | 再分发时**署名**：保留版权信息并注明原始作者 |

> CC 系列协议不是 OSI 认证的开源协议，因为它限制了商业使用。

### 应用图标

`icon.png` 由 AI 图像生成模型生成（提示词记录见 `about_icon.txt`），
不适用 GPL-3.0，也不在 CC BY-NC-SA 4.0 的授权范围内。

* 可以：自由使用该图标指代或标识本项目，包括在本项目的衍生作品中一并分发；
* 请不要：修改该图标（裁剪、加字、拼接等）后用于其它产品、服务或商业用途。

需要其它授权请通过 GitHub 仓库页面联系作者。

### 第三方组件

| 组件 | 许可证 | 说明 |
| ---- | ---- | ---- |
| [python-qrcode](https://github.com/lincolnloop/python-qrcode) | BSD-3-Clause | 仅使用其纯标准库部分生成扫码登录二维码，源码内嵌于 `ncm_player/qrcode/_vendor.py`，版权声明保留在 `_QRCODE_LICENSE` 中，副本见 `LICENSES/python-qrcode-BSD-3-Clause.txt` |

### 免责声明

* 上述许可协议**只覆盖本项目自身的代码与资源**，不涉及网易云音乐的内容、商标或接口授权；
  音乐内容的版权归原版权方所有。
* 本项目通过网易云音乐的公开 Web 接口获取数据，请遵守网易云音乐服务条款，
  不要用于批量抓取或违反服务条款的使用。
* 本项目按"现状"提供，不附带任何明示或暗示的担保；因使用本项目产生的任何
  后果（含账号风控、封禁、数据损失等）由使用者自行承担。
* 登录凭证（`cookies.txt` 等）属于你的账号机密，请勿外传或随代码分发。
* 应用图标由 AI 生成，可能与既有形象或商标近似，使用者应自行评估可用性。
* 本项目需要粘贴账号登录凭证（MUSIC_U cookie）才能登录；凭证泄露等同于账号被盗，
  报告方式见 [SECURITY.md](SECURITY.md)。

---

> 本项目由 SharkeyWafu 开发，Copyright (c) 2026 SharkWave contributors.

> 我的 GitHub 主页：https://github.com/chbilixxq
