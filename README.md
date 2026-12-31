> ⚠️ 本项目在 AI 辅助下开发，代码与文档可能存在不准确之处，使用前请自行核对。
> 通过本项目获取的音乐内容，版权归原版权方所有，请勿传播或用于商业用途。

> ⚠️ **Windows 用户注意**：从 v1.0.4 起**不再发布 Windows 预编译包**；Windows 用户请改用源码运行
> （`git clone` 后 `python main.py`）。需要Python 3.8+与提供ffplay的ffmpeg均加入PATH。Windows仅适配ffmpeg，在Windows上使用mpv或mpg123将不提供任何支持。Windows 支持在可预见的未来仍将保持实验性。
>
> ⚠️ **Windows 上必须在 Windows Terminal 里运行**：程序检测到当前跑在 **conhost**
> （`cmd.exe` / 传统 PowerShell 的控制台宿主）时，会**直接拒绝启动**并提示你安装
> Windows Terminal（<https://aka.ms/terminal>）—— 本程序是重绘型 TUI，在 conhost 上
> 渲染会有很大的问题。确实要用 conhost 可以加 `--conhost` 强制启动（会先显示一条
> 醒目警告），**但由此遇到的任何错误不提供任何支持**。

# SharkWave

<p align="center"><img src="icon.png" alt="SharkWave" width="110"></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue.svg" alt="License: GPL-3.0"></a>
  <img src="https://img.shields.io/badge/python-3.8%2B-3C873A.svg" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg" alt="Linux | macOS | Windows">
</p>

**简体中文** | [English](README_EN.md)

由**Python**牛力驱动的网易云终端播放器。扔掉你的鼠标，使用命令和导航完成所有操作。
支持多种尺寸，从角落里的小窗，到全屏沉浸享受，SharkWave用各具特性的TUI完美适配。
没有推着人往前走的大数据信息流，它简朴到像互联网拓荒时代的软件。
程序主体**没有任何一个第三方Python库**。功能全自主。扔掉那一堆沉重的pip依赖，你只需要源码、Python和mpv,然后就能跑起来。

> 程序主体仅使用`python-qrcode`纯标准库部分生成扫码登录二维码，源码内嵌。这是本程序唯一的第三方代码。

![SharkWave 窄屏极简界面](screenshots/preview-narrow.png)

![SharkWave 宽屏双栏界面](screenshots/preview-wide.png)

**当前版本：v1.0.9**

**许可协议：代码 GPL-3.0，文档与预览图 CC BY-NC-SA 4.0**
代码可自由使用、修改与再分发（含商业用途），但衍生作品须同样以 GPL-3.0 发布；
本文档与终端预览图适用于 CC BY-NC-SA 4.0（仅限非商业用途）。
详见 [许可证与免责声明](#7-许可证与免责声明) 与 [LICENSE](LICENSE)。

```bash
python3 main.py
```

> 运行仅需 Python 3.8+。音频输出依赖系统中安装 mpv / ffmpeg / mpg123 之一；
> 若均未安装，程序将降级为「模拟播放」：进度、歌词与队列功能正常，但不产生音频输出。

---

## 目录

- **[0.前言：为什么选择它](#0-前言)**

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
  - [3.1 主题](#31-主题)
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

## 0. 前言

### 为什么选择它
为什么选择它。
我知道，它不是最优秀的 `网易云` `终端` `播放器`。事实上，我仍不推荐你使用它，除非你是这样的用户：
- 你喜欢终端软件
- 你喜欢干净的界面
- 你讨厌花里胡哨的东西
- 你只想一个人安静地听歌
- 你不想被网易云的信息流裹着走，想自己决定要听什么
如果你恰好是这样的人，或许可以试着往下看

### 因为——它纯
- 这是一个纯Python的程序。没有一行C++，Go，Java，Rust或者别的语言的代码。你看到的一切——窗口跳动的字符，复古浪潮的进度条，熟悉的滚动歌词，都是Python完成的。
- 这是一个纯为**音乐**而生的程序。没有扑面而来的信息流，没有裹挟着你往前走的推荐歌单，没有花里胡哨的动效。这里的一切，是为了听音乐而设计的。
- 这是一个纯**键盘操作**的程序。不需要鼠标，一行输入框，你能掌握一切。我知道这在很多人眼里不是优点，这就像Vim和VSCode一样，我做的，是给用前者的人的软件。
- 这是一个纯**服务性质**的程序。没有杂乱的Config，没有散落各处的文件。一切，都在这个小小的文件夹，和守规矩的存配置的地方。你能花两分钟装上它，也能花一分钟删掉它，不留痕迹地、完全地删掉它。

### 因为——它快
Python写的程序似乎天生都和快没关系。论绝对速度，Python和Rust、C++这类天生差几个数量级。程序是给人用的，在人面前，差的不是100ms和1000ms,而是1秒和5秒。不留缓存，干净素雅。

### 因为——它是AI写的
这是最招笑的一个理由。AI写的程序就是乱、烂、不可维护——吗？这也是我做这个项目的初衷之一，我想看看AI到底能写出多烂的代码， 能不能写出不说好，至少一般水平的代码。

没有为什么。喜欢就去，不喜欢就接着坐车往前走。我不是说软件，我是说人。


（P.S.：这一段是本人突发恶疾中二脑爆棚所作，由于十分招笑，便留存于此供诸位逗乐。）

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

# 4.5) Windows：强制在 conhost（传统控制台宿主）里启动（默认会拒绝启动，见首屏提示）
python main.py --conhost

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
| `ffmpeg` | 暂停 / 跳转 / 音量（重启生效） | Linux / macOS / Windows | ffmpeg 家族：有 `ffplay` 时优先使用，否则使用 `ffmpeg` |
| `mpg123` | 暂停 / 跳转 | Linux / macOS | 轻量后备 |
| `sim`  | 全部 | 全平台 | 模拟播放：适用于无音频环境与自动化测试 |

> **平台适配**：`mpv` 与 `mpg123` 仅适配 Linux / macOS；`ffmpeg` 家族在三个平台上
> 均可使用。切换内核时，程序会提示所选内核支持的平台。该提示为**静态说明**，
> 不探测当前系统：在 Windows 上选择内核时即可确认 mpv 不适用，无需等待探测失败。
>
> `mpv` 的播放控制通过 JSON IPC 实现：Unix 上为 AF_UNIX socket 文件，Windows 上为
> 命名管道 `\\.\pipe\...`，两者属于不同的 IPC 机制 —— **Windows 上暂不支持 mpv**，
> 回退链会自动落到 `ffplay`（在 Windows 上通过 SDL 直接输出音频）。
>
> **`ffmpeg` 家族的平台差异**：`ffplay` 自带 SDL，三个平台均可直接输出音频；
> 但「无 `ffplay` 时改用 `ffmpeg` 播放」这一备选路径需要探测音频输出设备，
> 当前**仅适配 Linux**（按 `alsa → pulse → null` 顺序查找输出设备）。
> 在 Windows 上该备选路径会退化为 `null`（静音），不影响 `ffplay` 主路径。

> 自动回退机制：① 直连流地址播放失败时，**自动下载到本地缓存**后播放（同时规避
> 地址过期、CDN 拒绝 UA、个别 ffmpeg 实例对网络流崩溃等问题）；② 播放内核连续出错时，
> 自动降级至下一个内核。缓存目录 `cache/`（位于配置目录内）保留最近 30 首。

```bash
python3 main.py --backend mpv      # 启动时指定内核（仅对本次运行生效）
backend ffmpeg                             # 界面内切换（写入配置，下次启动继续生效）
backend auto                               # 自动探测（默认）
```

自动探测的回退顺序固定为 **mpv → ffmpeg → mpg123 → sim**：依次对候选内核执行一次
**能力探测**（播放一小段静音 WAV），首个成功输出音频的内核被采用，当前内核在启动界面中显示。
若显式指定的内核在本机不可用，程序会说明原因并退回自动探测，不会静默切换到模拟播放。
`mpv` 会先尝试系统音频输出，失败时回退到 `--ao=null`（无音频设备的机器或容器中同样可以运行）。

### 预编译可执行程序

如不希望安装 Python，可直接下载预编译版本（**无需 Python 环境**）：

| 平台 | 文件 | 形式 |
| ---- | ---- | ---- |
| Linux x86_64 | `sharkwave-linux-x86_64` | 单文件，~10 MB |
| macOS (Apple Silicon) | `sharkwave-macos-arm64` | 单文件，~10 MB |
| macOS (Intel) | `sharkwave-macos-x86_64` | 单文件，~10 MB |

从 [Releases](https://github.com/chbilixxq/SharkWave/releases) 页面下载。
三个 Unix 平台的产物均为**单个可执行文件**，赋予执行权限后直接运行：

```bash
chmod +x sharkwave-linux-x86_64
./sharkwave-linux-x86_64
```

> **Windows 预编译包从 v1.0.4 起暂时不再发布**：
> **Windows 的源码运行不受影响**，功能完全一致：
>
> ```bash
> git clone https://github.com/chbilixxq/SharkWave.git
> cd SharkWave
> python main.py
> ```
>
> 下面的 Windows 说明同样适用于源码运行（预编译包恢复发布后也适用）：
>
> **Windows 构建曾采用 zip 而非单个 exe 的原因**：Windows 构建使用**目录模式**打包。
> 单文件模式每次运行都会把整个包解压到 `%TEMP%\_MEIxxxxxx`，且目录名每次不同，
> 导致 Windows Defender 无法缓存扫描结果、只能全量重扫；同时「自解压到临时目录」
> 是杀毒软件启发式规则的重点匹配行为，未签名的单文件产物被误报为
> `Trojan:Win32/Wacatac` 的概率显著高于目录模式。目录模式也无需将安装包作为
> PE 自定义 section 附加，因此 Windows 构建不需要 binutils。
>
> **输出编码**：程序启动时将 stdout 与 stderr 统一归一化为 UTF-8，
> 重定向到文件或管道时不会因编码问题中断，行为与 Linux / macOS 一致。
>
> **Windows 必须在 Windows Terminal 里运行**：本程序是**重绘型 TUI**（备用屏幕、
> 光标定位、盒绘边框、东亚宽字符），在 **conhost**（`cmd.exe` / 传统 PowerShell 的
> 控制台宿主）上渲染会有很大的问题 —— 光标定位不准、宽字符占位错位、
> 备用屏幕行为不同、滚动区处理不一致。
> 因此程序检测到 conhost 时会**直接拒绝启动**，提示你安装 Windows Terminal
> （<https://aka.ms/terminal>）。
> 确实要用 conhost 的，可以加 `--conhost` 强制启动 —— 届时会先显示一条醒目警告，
> **使用 conhost 时遇到的任何错误不提供任何支持**。
> 判定只看环境变量（`WT_SESSION` / `TERM_PROGRAM` 等），
> 因此 mintty（Git Bash）与 VS Code 集成终端不受影响。
>
> **Windows 语言与排版**：程序按系统区域自动识别界面语言
> （简体中文 / 繁体中文 / English），在 `cmd.exe` / PowerShell 下无需手动设置
> `LANG`；同时按控制台代码页调整盒绘边框与进度条的字符宽度，
> CJK 环境下列表栏与歌词栏不会错位，右边框也不会超出可视区域。
> 若终端配置特殊，可用 `NCM_AMBIGUOUS_WIDTH=1|2` 指定歧义宽度字符所占列数。

> **Linux 最低系统要求**：glibc 2.35 或更高（Ubuntu 22.04 / Debian 12 / Fedora 39
> 及以上）。Linux 产物按 x86-64 **baseline** 指令集编译，不含 AVX2 / BMI2 / FMA，
> 2013 年前后的硬件同样可以运行。
>
> 若运行后**无任何输出并直接退出（退出码 132）**，说明当前 CPU 不支持所下载的
> 早期版本产物 —— 请重新下载最新版本，或改用源码运行。

> macOS 首次运行时可能提示「无法验证开发者」，在「系统设置 → 隐私与安全性」中
> 选择「仍要打开」即可。这是未签名应用的常见提示，与程序本身无关。
>
> 可执行程序**不内置** mpv / ffmpeg，音频输出仍依赖系统中已安装这些程序。

也可以自行编译（需要 Python 3.9+）：

```bash
python3 tools/build_exe.py              # 当前平台，产物在 dist/
python3 tools/build_exe.py --onedir     # 单目录模式，启动更快
```

构建由 GitHub Actions 完成（见 `.github/workflows/release.yml`）：

| 触发方式 | 行为 |
| -------- | ---- |
| 推送 `v*` tag（如 `v1.0.3`） | 构建后自动发布到 Releases，附带完整说明 |
| 手动触发（Actions 页面） | 仅构建，可选开启 UPX 压缩 |
| 提交 Pull Request | 构建并运行冒烟测试，确认未破坏 CI |

构建在 Actions 页面进行，当次构建的产物可直接在运行页面下载。

**关于体积**：打包后的约 10 MB 中，**约九成为 CPython 解释器本身**（libpython 未剥离时
约 240 MB），业务代码仅约 600 KB。因此主要压缩手段为 `--strip`（剥离符号表）
与 `--optimize 2`（去除 docstring / assert），两者合计可将 68 MB 降至 9.8 MB；
排除无关标准库模块仅能再减少数十 KB。如需进一步压缩，可启用 UPX
（再减少约 20–30%，通过 `--upx-dir`），代价是部分杀毒软件可能误报。

---

## 2. 命令一览

进入界面后输入 `help` 查看命令一览；输入 `help <命令>` 查看该命令的**详细帮助**
（用法、参数、说明、示例、注意事项、相关命令）。支持 Tab 补全、上下方向键翻历史、PgUp/PgDn 翻输出
（在浏览页里 `↑`/`↓` 改为滚一行；**评论页里 `↑`/`↓` 改为上下挪条目**，
回填历史用 `Ctrl-P` / `Ctrl-N`）。

### 播放控制
| 命令 | 说明 |
| ---- | ---- |
| `search <关键词> [-t <类型>] [-p <页码>]` | 搜索，别名 `s`。**默认搜索单曲**；类型用 `-t` 指定 |
| `play <序号｜all｜歌曲ID｜关键词>` | 播放；不带参数时继续播放 |
| `pause` / `next` / `prev` / `stop` | 暂停·继续 / 下一首 / 上一首 / 停止 |
| `seek <+秒｜-秒｜秒｜mm:ss｜百分比>` | 跳转进度 |
| `vol <0-100｜+N｜-N>` | 调节音量 |
| `mode <list｜one｜seq｜shuffle>` | 列表循环 / 单曲循环 / 顺序 / 随机 |
| `list` | 查看播放队列**全部歌曲**（▶ 为当前曲目；超出窗口时自动进入全屏浏览） |
| `list clear` | 清空播放队列并停止播放 |
| `retry` | 重新加载当前歌曲（换源 / 换音质） |

#### 搜索类型

`search` 默认仅搜索单曲，其它类型必须显式指定：

| 写法 | 效果 |
| ---- | ---- |
| `search 周杰伦` | 搜索单曲（默认） |
| `search 周杰伦 -t artist` | 搜索歌手（`-t` / `--type`） |
| `search 稻香 -t album` | 搜索专辑 |
| `search 纯音乐 -t playlist` | 搜索歌单 |
| `search 周杰伦 -t lyric` | 按歌词搜索单曲 |
| `search 周杰伦 --artist` | 类型简写开关，等价于 `-t artist` |
| `search 周杰伦 -t artist -p 2` | 指定页码（`-p` / `--page`） |

> 类型可选值：`song`（默认）/ `artist` / `album` / `playlist` / `lyric`；
> `-t` 也接受中文（单曲 / 歌手 / 专辑 / 歌单 / 歌词）。

> **结果多了按 `l` 加载更多**（和评论页同一个手势）：搜到结果后直接按 `l`，
> 下一页会**追加**在当前列表后面（序号连续，`play <序号>` 能播到新加载出来的歌）。
> 想直接跳到第 N 页用 `search <关键词> -p <页码>`。
> 关键词中的数字与类型词**不会**被识别为选项：`search 50`、`search 歌手`、`search 1989` 均按关键词处理。

搜索结果的后续操作：单曲 `play <序号>`，歌手 `artist <序号>`，专辑 `album <序号>`，歌单 `pl <序号>`。

### 下载
| 命令 | 说明 |
| ---- | ---- |
| `download`（`dl`） | **下载当前播放歌曲**到下载目录（已存在时自动跳过） |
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

封面优先使用接口返回的专辑图，失败时回退到 NCM 容器内嵌封面。
封面获取失败仅产生警告，不影响歌曲下载。

#### 歌词

需指定 `-l`（或 `--lyric`）才会下载，**默认不下载**。歌词以旁挂文件形式落盘：

| 文件 | 内容 |
| ---- | ---- |
| `<文件名>.lrc` | 原文歌词 |
| `<文件名>.trans.lrc` | 翻译（服务端提供翻译时生成） |
| `<文件名>.rom.lrc` | 罗马音（服务端提供罗马音时生成） |

#### 音质

`-q` 可选值与 `quality` 命令完全一致：`lower` / `standard` / `higher` / `exhigh`（默认）/ `hires` / `lossless`。
不加 `-q` 时沿用 `quality` 命令设置的播放音质。音质仅为偏好，服务端按账号权限实际下发，不可用时自动逐级回退。

#### 歌单 / 专辑的目录结构

下载歌单或专辑时，全部歌曲保存到 `download/<歌单或专辑名>/` 子目录，
并将**歌单 / 专辑封面**另存为该目录下的 `.jpg` / `.png`：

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

子目录名会做 **NTFS / ext4 兼容**处理：移除 `/ \ : * ? " < > |` 与控制字符、
规避 `CON` / `PRN` / `AUX` / `NUL` / `COM1-9` / `LPT1-9` 等保留设备名、按字节裁剪长度（≤200 字节）。

> 下载默认保存到**用户数据目录下的 `download/`**（`~/.local/share/sharkwave/download`），
> 文件名形如 `歌手 - 歌名.mp3`。若服务端下发网易云**专有 NCM 加密容器**，程序会先解密再落盘，
> 并按真实内容输出 `.mp3` / `.flac` 等可直接播放的文件；无损音频保留 FLAC，不进行二次转码。

### 发现音乐
| 命令 | 说明 |
| ---- | ---- |
| `top [序号]` | 排行榜列表 / 直接打开某榜曲目 |
| `pl <序号｜歌单ID> [play]` | 打开歌单（`top/rec/mine` 的结果可使用序号） |
| `artist <序号｜歌手ID>`、`album <序号｜专辑ID>` | 歌手热门歌曲 / 专辑曲目 |
| `daily [pl]` | 每日推荐歌曲（默认）或推荐歌单 |
| `fm`（`fm trash`） | 私人 FM（垃圾桶丢弃当前曲） |
| `rec` | 推荐歌单 |
| `mine`、`likes` | 我的歌单 / 我喜欢的音乐（需登录） |
| `add [序号｜歌曲ID]` | **将当前列表中的歌曲加入歌单**（需登录）；**不带参数＝当前正在播放的那首** |

#### add：加入歌单

`add` 先按序号（或歌曲 ID）选中歌曲，随后列出全部歌单。
**此步骤不返回主界面**，在下方输入歌单序号即可完成添加：

```text
search 海阔天空     # 当前列表变为搜索结果，第 1 首为《海阔天空》
add 1               # 选中第 1 首，列出「我的歌单」
                    # ↓ 输入行显示「请输入歌单序号：」
1                   # 1 = 歌单列表中的第 1 个（歌单名为「老歌」）
✓ 已把「海阔天空」加入歌单「老歌」，现有 12 首
```

```text
play 1              # 正在播放《海阔天空》
add                 # 不带参数 → 默认选中当前正在播放的那首
```

| 约定 | 说明 |
| ---- | ---- |
| `<序号>` | 当前列表（`search` / `pl` / `likes` 等）中的第 N 首 |
| `<歌曲ID>` | 大于 100000 的纯数字，直接按网易云歌曲 ID 添加 |
| 省略 | **默认选中当前正在播放的歌曲**（没在播放时会提示先播放一首） |
| 输入 | 歌单序号，对应 `mine` 列表的顺序；输入为空或按 Esc 表示取消 |

* 需要登录，且只能修改**自己创建**的歌单。
* 歌单中已存在该歌曲时会提示重复；歌曲已下架时也会给出明确提示。

### 歌词与信息
| 命令 | 说明 |
| ---- | ---- |
| `info` | 当前歌曲详情（歌名 / 作者 / 所属专辑 / 时长 / 歌曲发布日期 / bpm / 曲风 / 播放次数） |
| `info --all` | 完整信息：上面几项之外，再显示语种 / 推荐标签 / 首次收听 / 歌曲 ID / MV / 播放内核 / 音量 / 模式 / 进度 / 版权 |
| `lyric` | 打印当前歌词上下文 |
| `lyric on/off` `lyric trans` `lyric roman` | 翻译开关 / 罗马音开关 |
| `lyric offset <±秒>` | 歌词时间轴微调 |
| `comment`（`cm`） | **全屏评论页**：浏览全部评论（按推荐排序），`v` 点赞、`s` 展开楼中楼、`i` 回复、`c` 发表评论（需登录） |

> 如需将歌词保存到本地，请使用 `download -l`，而非 `lyric`。

### 账号
| 命令 | 说明 |
| ---- | ---- |
| `login qr` | **扫码登录**：进入**全屏二维码视图**（独占整屏，不会被输出窗口截断）；按 `q` 返回后后台继续轮询，再次执行 `login qr` 可重新打开；终端尺寸不足或禁用彩色时自动给出登录链接 |
| `login pass <手机号>` | 手机号登录（密码掩码输入；整行命令不写入历史记录） |
| `login email <邮箱>` | 邮箱登录（同上，带参数的整行不写入历史记录） |
| `login sms <手机号> [验证码]` | **应用内短信验证码登录**：未携带验证码时先发送短信，在程序内输入验证码完成登录（支持 `+852` 等国际号码） |
| `login cookie <MUSIC_U>` | 导入**浏览器已登录的凭证**（通过开发者工具复制 `MUSIC_U`，可整段粘贴），使程序直接登录 |
| `me` / `logout` | 账号信息 / 退出登录 |

> **凭证与个人信息均不会写入历史记录**。`login cookie` 这类命令整行不落盘，
> 掩码输入也不回显。在脚本中使用凭证时，可通过环境变量
> `NCM_MUSIC_U='...'`，或用 `login cookie -` 从标准输入读入 ——
> 两种方式都不会写入 shell 历史文件。
>
> 手机号、邮箱、短信验证码同理：`login pass 13800138000` 这类**带参数**的
> 命令整行不写入 `history.txt`（旧版本遗留的明文记录会在升级后自动清理）。
> 不带参数时（`login pass`、`login sms`）整行不含个人信息，正常保留。
>
> **网络故障 ≠ 凭证无效**：`login cookie` 导入凭证时若**网络压根没通**，
> 程序会明确提示**网络错误**并说明**不必重新登录** —— 只有服务端真的答复了
> 「凭证无效」才需要你重新登录。扫码登录途中遇到网络抖动会**继续轮询**，
> 而不是「扫码登录中断」。

### 界面与其它
`clear`、`view`、`theme [主题名]`（列出 / 切换主题，见 §3.1）、`backend auto|mpv|ffmpeg|mpg123|sim`、
`provider [名字]`（查看 / 切换音源）、`quality lower|standard|higher|exhigh|hires|lossless`、
`about`、`quit`

> `about` 的输出**最后一行是标红的版权声明**，方便一眼看到；
> 程序简介下面还有一行**新年祝福**（跟随界面语言变化）。

### 命令参数约定

为避免歧义，所有命令遵循同一套写法：

| 约定 | 说明 |
| ---- | ---- |
| `<必填>` | 尖括号表示必填参数 |
| `[可选]` | 方括号表示可选参数 |
| `a｜b｜c` | 竖线分隔表示「多选一」 |
| `-x <值>` / `--long <值>` | 带值选项，两种写法等价；也支持 `--long=<值>` |
| `-x` | 不带值的开关 |
| `<序号>` | 当前列表中的第 N 项，从 1 开始 |
| `<xxxID>` | 大于 100000 的纯数字，按网易云 ID 直接请求 |

命令的校验行为同样统一：

* 不接受参数的命令被带参数时，提示「这条命令不接受参数」并给出用法；
* 子命令 / 枚举取值非法时，提示「未知 xxx：<值>」并列出可选值；
* 需要参数的命令缺参数时，给出用法与示例。

> 单独执行 `help` 仅显示精简的命令一览；详细信息请使用 `help <命令>`。
> 命令名也可使用别名，`help dl` 等价于 `help download`。

---

## 3. 交互细节

* **布局自适应**：宽度 ≥96 列时，左侧显示「正在播放 + 队列」，右侧显示「歌词」，构成双栏；
  64–95 列上下堆叠；更窄时退化为两行状态 + 歌词行。高度不足时自动压缩面板。
  终端尺寸同时使用「SIGWINCH + 逐帧 ioctl 轮询」两种方式检测，在不投递
  SIGWINCH 的终端复用器 / 容器环境中同样可以跟随窗口变化。
* **输出缓冲与翻页**：列表类命令（`list`/`search`/`likes`/`top`/`pl`/`daily`…）
  一律**完整列出所有条目**；输出超过窗口高度时，会**自动进入全屏浏览**
  并定位到本次输出的开头，`j/k` 翻行、`↑`/`↓` **也翻一行**、`PgUp/PgDn/空格` 翻页、
  `g/G` 首尾、`q` 返回。任何时候也可以手动 `PgUp` / `Ctrl-B`（或命令 `view`）进入浏览，
  `Ctrl-L` 重绘。**回填历史命令改用 `Ctrl-P` / `Ctrl-N`**（在浏览页内同样有效）。
* **快捷键**：`↑↓` 历史、`Tab` 补全、`Ctrl-A/E` 行首行尾、`Ctrl-U` 清空、
  `Ctrl-W` 删词、`Ctrl-C` 清空输入、`Ctrl-D` 退出、`quit/exit/q` 退出。
* **快捷键栏**：主页面底部有一行**快捷键提示**，列出
  `Ctrl-S` 搜索 · `Ctrl-Space` 播放 / 暂停 · `F3` 上一首 · `F4` 下一首 ·
  `+` / `-` 调音量（**仅在输入行为空时生效**）。
  因此主页面底部是**两行**：命令行（倒数第二行）+ 快捷键栏（最后一行），光标仍落在命令行那行。
* **快捷键栏放不下时整栏隐藏**：终端宽度不够放下**整栏**快捷键时，
  快捷键栏**整行不画**（不是切半句、也不留空行），命令行成为**最后一行**，
  被占掉的那一行**还给输出 / 实况区**（总行数不变）。
  宽度按**当前语言的实际显示列宽**算（中文整栏需 **79 列**、英文 **76 列**），
  并**随终端 resize 每帧重算**。
* **窄终端下的提示行**：全屏视图底部那行按键提示太长时，会**按优先级整段折叠**
  （不是从右边硬切）——「怎么退出」永远可见。
* **全角宽度**：中文 / 日文按 2 列计算，表格、进度条、面板边框在中英混排下保持对齐。
* **就地选择**：`add` 列出歌单后**不返回主界面**，输入行变为「请输入歌单序号：」，
  回车确认后回到主界面；输入为空或按 `Esc` 表示取消。

### 3.1 主题

主题是**一组 JSON 文件**，放在程序目录下的 `ncm_player/theme/` 里 ——
**这个目录就是主题列表的唯一来源**，把合法的 JSON 丢进去即可使用，不必改任何代码。

```bash
theme                  # 列出当前主题与全部可用主题
theme mono             # 切换到单色主题（整个界面不着色）
theme amethyst         # 切换到任意一套内置主题
```

内置 **11 套**主题：

| id | 说明 |
| --- | --- |
| `color` | 默认主题。跟随终端自己的调色板，观感与旧版一致 |
| `mono` | 单色主题（整个界面不着色），适合无障碍 / 重定向到文件 |
| `amethyst` 💎 / `ember` 🔥 / `foundry` ⚙ / `hearth` 🕯 / `marlin` 🐟 / `nebula` 🌌 / `slate` 🪨 / `solar` 🌅 | 深色主题 |
| `sorbet` 🍧 | **浅色**主题，需要把终端背景也调成浅色 |

**主题坏了不会让程序起不来**：

* 某个主题文件损坏 → **只跳过它**，其余主题照常可用（`theme` 命令里能看到错误信息）；
* 你选的主题丢失 / 损坏 → **自动回退到单色主题**并给出一行警告，程序照常启动；
* 即使整个目录都坏掉，代码里还保留着一套**基础单色主题**作为最后一道保险。

其它约定：

* 环境变量 `NO_COLOR` 或启动参数 `--mono` 会**强制关闭颜色**；
* 主题颜色支持 `#RRGGBB`（真彩）/ `#RGB` / `ansi:N`（16 色槽位）/ `none`；
  终端不支持真彩时按主题自带的 `palette` 找**色距最近**的槽位降级；
* 界面代码只喊**语义角色**（`error` / `muted` / `border` / `success` …），
  具体用哪个颜色由主题文件决定 —— 因此**做自己的主题不需要改 Python 代码**；
* 主题格式、角色表与校验清单见 `ncm_player/theme/THEME_DEV.md`；
* 预编译版（Linux / macOS 单文件程序）里**内置了全部主题**，不需要另外拷贝目录。

---

## 4. 配置与数据

配置目录（自动创建，按优先级）：

1. `$NCM_CONFIG_DIR`（显式指定）
2. `$XDG_CONFIG_HOME/ncm-player`
3. `%APPDATA%\ncm-player`（Windows 惯例，漫游）
4. `~/.config/ncm-player`
5. 程序目录下 `.ncm-player`（便携模式）

> 候选链中**不包含临时目录**：系统清理临时目录时，配置、Cookie 与设备标识会一并丢失，
> 表现为「突然退出登录、设置丢失」。若所有候选位置均不可写，程序会明确报错并提示
> 设置 `NCM_CONFIG_DIR`，不会静默更换位置。

| 文件 | 内容 |
| ---- | ---- |
| `config.json` | 音质 / 音量 / 播放模式 / 主题 / 内核偏好 / 下载目录 |
| `cookies.txt` | 登录凭证（Netscape cookie 格式，**请勿外传**） |
| `device.json` | 设备标识（模拟客户端所需） |
| `history.txt` | 命令历史 |

> 包名 `ncm_player`、配置目录 `ncm-player`、环境变量 `NCM_*` 是项目早期确定的名称，
> 现统一作为**开发代号**保留，与对外显示名 SharkWave 无关，也不会再改名。

下载目录默认为**用户数据目录下的 `download/`**
（Linux / macOS 为 `~/.local/share/sharkwave/download`，可用 `XDG_DATA_HOME` 修改；
Windows 为 `%LOCALAPPDATA%\sharkwave\download`），
可通过 `download dir <路径>` 修改（保存为 `config.json` 的 `download_dir`；
该目录已加入 `.gitignore`）。程序目录可能是只读的，单文件运行时还是解压生成的临时目录，
将下载内容存放在其中并不可靠。

环境变量：`NCM_CONFIG_DIR`（指定配置目录，便于便携部署 / 测试隔离）、
`NO_COLOR`（禁用颜色）、`COLUMNS`/`LINES`（管道模式的布局）、
`NCM_DEBUG`（命令出错时打印堆栈、输出 resize 调试信息）、
`NCM_LANG`（强制指定界面语言，等价于 `--lang`）、
`NCM_MUSIC_U`（登录凭证，从这里读取**不会**写入 shell 历史）、
`NCM_CRYPTO_BACKEND`（加密后端：`auto` / `python` / `cryptography` / `pycryptodome`）、
`NCM_DECRYPT_MODE`（NCM 解密的位置：`auto` / `process` / `inline`）、
`NCM_DECRYPT_MIN_BYTES`（触发子进程解密的最小文件字节数，默认 8 MB）、
`NCM_I18N_STRICT`（设为 `1` 时，运行时查不到的消息键会告警）、
`NCM_AMBIGUOUS_WIDTH`（歧义宽度字符按 `1` 或 `2` 列渲染；默认在 Windows 上按控制台代码页自动探测）。

---

### 各平台的数据存储路径

| 用途 | Linux / macOS | Windows |
| ---- | ------------- | ------- |
| 配置目录 | `~/.config/ncm-player`（可用 `XDG_CONFIG_HOME` 修改） | `%APPDATA%\ncm-player`（漫游） |
| 用户数据目录 | `~/.local/share/sharkwave`（可用 `XDG_DATA_HOME` 修改） | `%LOCALAPPDATA%\sharkwave`（本地） |
| 下载目录 | `<用户数据目录>/download` | `<用户数据目录>\download` |
| 播放缓存 | `<配置目录>/cache` | `<配置目录>\cache` |
| 配置文件 | `config.json` / `cookies.txt` / `device.json` / `history.txt` | 同左 |

> Windows 上 `%APPDATA%` 通常为 `C:\Users\<用户名>\AppData\Roaming`，
> `%LOCALAPPDATA%` 为 `C:\Users\<用户名>\AppData\Local`。
> 配置位于漫游目录（更换机器后保持同步），数据位于本地目录（大文件不随漫游同步）。
>
> 三个环境变量均可显式覆盖默认路径：`NCM_CONFIG_DIR` 指定配置目录，
> `XDG_CONFIG_HOME` / `XDG_DATA_HOME` 指定 XDG 风格根目录。
> `NCM_CONFIG_DIR` 优先级最高，在任何平台上均一致。

## 4.1 界面语言

程序在启动时读取终端的 locale 环境变量决定界面语言，优先级从高到低：
`--lang` → `NCM_LANG` → `LC_ALL` → `LC_MESSAGES` → `LANG` → `LANGUAGE`。

Windows 的 `cmd.exe` / PowerShell 默认不设置这些变量，此时程序会直接向系统查询
用户默认语言（`GetUserDefaultLocaleName`），取不到时回退到 ANSI 代码页 ——
因此 Windows 上通常**无需**手动设置 `LANG` 即可显示中文界面。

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
  不存在「非中文即英语」式的硬编码分支 —— 无法识别的 locale
  一律回退到 `DEFAULT_LANG`（英语）。
* 消息键即源码中的简体中文原文，简体中文因此不需要消息目录；
  其它语言各有一份 `locale/<语言>.py`（`en.py`、`zh_TW.py`）。
* 查找顺序：当前语言目录 → 默认语言（英语）目录 → 消息键本身，
  因此新增语言时未翻译的条目会自动显示英文。
* 新增语言仅需三步：在 `i18n.LANGUAGES` / `LOCALE_TO_LANG` / `CATALOG_MODULE`
  中登记，再补充一份 `locale/<语言>.py`。
* 命令别名是与**语言无关的小写字面量**：中文别名（`下载`、`播放列表`、`排行榜` …）
  在任何界面语言下均可使用，英文别名（`dl`、`playlist`、`charts`、`browse` …）同样固定，
  不会随界面语言变化而被翻译或失效。

---

## 5. 常见问题

**无音频输出**：先检查启动时显示的「播放内核」。安装以下任一后端即可：

```bash
sudo apt install mpv        # 推荐
sudo apt install ffmpeg     # 提供 ffplay
sudo apt install mpg123
```

**Windows 界面语言不正确（始终为英文）**：新版本直接读取 Windows 系统语言
（不再依赖 `LANG` / `LC_ALL`），简体中文系统显示简体中文，繁体系统显示繁体中文。
若仍不正确，请检查「设置 → 时间和语言 → 语言和区域」中的首选语言，
或用 `--lang zh_CN` / `NCM_LANG=zh_CN` 强制指定。

**Windows 下列表栏 / 歌词栏错位、歌词栏边缘消失**：原因是 CJK 控制台将盒绘符号
（`│─╭`）、进度条（`█`）等「歧义宽度」字符渲染为 **2 列**。新版本已按控制台代码页
自动适配。若在 Windows Terminal 中启用了 `experimental.rendering.forceAmbiguousWidth`，
可用 `NCM_AMBIGUOUS_WIDTH=2`（或 `1`）手动指定字符宽度。

**提示「无法播放 / 暂无版权 / VIP 专享」**：部分歌曲受版权或会员限制。
可用 `quality standard` 降为 128k 后执行 `retry`；若仍然失败，说明当前账号或地区
无该曲目的播放权限。

**进度条仅显示 30 秒**：该歌曲对当前账号为 **VIP 试听**（接口仅下发 30 秒片段），
程序按实际可播放长度显示进度。登录并开通会员后可播放完整版本（`login qr`）。

**提示「直连播放失败，改为下载到本地后播放」**：这是正常回退流程 —— 音频先下载到
缓存目录再播放，日志中显示 `使用本地缓存播放：xxxx.mp3`。

**下载文件是什么格式，是否可能为加密的 NCM**：普通下载接口通常直接返回 mp3 / flac。
若服务端返回 NCM 加密容器，程序会识别 `CTENFDAM` 文件头，使用内置的
纯标准库 AES-128-ECB 解密，并按真实音频内容保存为 `.mp3` / `.flac`（无损不转码）。
因此下载目录中的文件均可直接播放，不会残留 `.ncm` 加密文件。
下载目录可用 `download dir` 查看、`download dir <路径>` 修改。

**下载速度慢 / 批量下载歌单**：`download` 在后台任务中执行，不阻塞播放与界面
（脚本模式下会等待下载完成后退出）。下载歌单可通过 `pl <序号>` 打开后执行
`download all`，或直接执行 `download pl <歌单ID>`；专辑同理，可用 `album <序号>`
打开后执行 `download all`，或直接执行 `download al <专辑ID>`。已下载的同名歌曲会自动跳过。

**封面未写入音频文件的原因**：仅 `mp3`（ID3v2 `APIC`）与 `flac`（`METADATA_BLOCK_PICTURE`）
支持内嵌封面；`m4a` / `aac` / `ogg` / `wav` 不支持，程序会在同目录生成同名 `.jpg` 旁挂文件。
歌曲本身无封面图时会给出警告，音频文件仍正常保存。可通过 `--no-cover` 关闭封面下载。

**如何将歌词保存到本地**：使用 `download -l`（或 `--lyric`），歌词默认不下载。
下载后生成 `<文件名>.lrc`，存在翻译时另生成 `.trans.lrc`，存在罗马音时另生成 `.rom.lrc`。
`lyric` 命令仅负责界面显示，不写入文件。

**单次下载使用其它音质（不修改全局设置）**：使用 `download -q <音质>`，
可选值与 `quality` 命令一致；不加 `-q` 时沿用 `quality` 命令设置的播放音质。

**下载的歌单 / 专辑为什么位于子目录中**：歌单与专辑的歌曲保存在
`download/<歌单或专辑名>/`，歌单 / 专辑封面也存放在该目录。目录名经过
NTFS / ext4 兼容处理（移除非法字符、规避 `CON` / `PRN` / `COM1` 等保留名、限制长度）。
单曲、序号、歌曲 ID 与关键词下载仍平铺在 `download/` 下。

**`search` 的类型参数写法**：默认搜索单曲。搜索歌手 / 专辑 / 歌单 / 歌词时使用
`-t <类型>` 或对应的简写开关：`search 周杰伦 -t artist`、`search 稻香 --album`、
`search 纯音乐 -t playlist -p 2`。关键词中的数字与类型词不会被识别为选项，
`search 50`、`search 歌手` 均按关键词处理。

**`help` 与 `help <命令>` 的区别**：`help` 显示精简的命令一览；`help <命令>`
输出该命令的详细帮助（别名、用法、子命令、参数、说明、示例、注意事项、相关命令）。
命令名也可使用别名。

**接口返回「操作过于频繁，被风控拦截」**：短时间内大量请求会触发限流，请稍后重试；
程序已内置指数退避重试。

**Linux 打包版登录报「SSL 证书校验失败」**：打包版自带的是构建容器里的
`libcrypto`，它查找根证书靠的是**编译期写死**的默认路径，在部分发行版上会落空，
于是一个根证书都加载不到。v1.0.4 起程序会显式加载系统里真实存在的 CA 证书包
（`/etc/ssl/certs/ca-certificates.crt` 等常见路径），一般无需处理
（v1.0.4 的 Linux 打包产物已在真实发行版上验证登录正常）；
若仍报错，可用环境变量指定 CA 证书包后重试：

```bash
SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt ./sharkwave-linux-x86_64
```

> 程序**不会**关闭证书校验或主机名校验 —— 关掉等于把登录凭证送给中间人。

**扫码登录无法打开**：优先使用网易云音乐 App 扫码（视图底部实时显示
等待 / 已扫码 / 成功状态）。二维码同时提供链接
`https://music.163.com/login?codekey=…`：在**手机**上打开可完成确认；
在**电脑浏览器**中打开登录的是网页版（登录态保留在浏览器内）。若需在程序内登录，
执行 `login cookie <MUSIC_U>` 导入浏览器凭证。

**评论页的使用方法**：输入 `cm`（或 `comment`）进入全屏评论页：

- `j/k` / `↑` `↓` **上下挪条目**（一条评论、或已展开的一条回复），视口自动跟随；
- `PgUp/PgDn/空格` **按行翻页**、`g/G` 跳转首尾；
- `l` **加载更多** —— 光标在展开的楼中楼里就加载更多**回复**，否则加载更多**评论**；
  `Enter` 始终是加载更多评论；
- `s` **展开 / 收起楼中楼**（内联展开在父评论下面，收起后再展开不重新请求）；
- `v` **点赞 / 取消点赞**当前条目（评论或回复都可以）；
- `i` **回复**当前条目，`c` 对歌曲**发表新评论**；
- `r` 刷新（主列表 + 已展开的回复）；
- `q` 返回。

发表 / 回复需先通过 `login qr` / `login sms` / `login cookie` 登录，未登录时会有提示；
`Esc` 取消输入。评论按**推荐排序**（v2 接口，没有独立的「热评置顶」字段）。

**短信验证码未送达 / 登录被拒绝**：常见原因为发送过于频繁或触发风控，
稍后重试即可；若服务端要求图形验证码（终端中不便完成），提示中会说明，
可改用 `login qr` 或 `login cookie`。国际号码使用 `login sms +852xxxxxxxx` 形式。

**关闭二维码视图后能否重新打开**：可以。执行 `login qr` 会生成新的二维码并
取代原有的等待（旧轮询自动结束）；也可按 `q` 返回，后台继续等待扫码。

**终端尺寸不足以显示二维码**：二维码需要约 45 列 × 22 行；无法容纳时，
程序会给出明确提示与可直接打开的登录链接，放大终端后重新执行 `login qr` 即可。
二维码依赖黑白底色区分明暗，在 `NO_COLOR=1`、`--mono` 或 `mono` 主题下无法渲染，
程序会自动改用链接登录（提示中会说明原因）。

**能否退出扫码视图**：按 `q` / `Esc` 返回提示行，后台继续等待扫码，
结果照常打印；扫码成功后会退出视图并保存凭证。

---

## 6. 项目结构与测试

```
main.py                  # 程序入口（转发到 ncm_player.cli:main）
ncm_player/              # 全部实现（纯标准库，按职责分模块，见下表）
tests/                   # pytest 测试套件（755 项）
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

依赖方向自下而上，不存在循环导入（跨模块的类型注解一律通过 `TYPE_CHECKING`）。

| 模块 | 职责 |
| ---- | ---- |
| `constants` | 应用名 / 接口地址 / 通用请求头 / weapi 固定参数 / 音质阶梯 / `APP_ROOT`（版本号转发自 `version`） |
| `version` | 版本号的**唯一来源**（`__version__`），`constants` 与 `pyproject.toml` 均从此处读取 |
| `cli` | 命令行参数解析 + `main()`（`main.py` 与 `python -m ncm_player` 都走这里） |
| `textwidth` | 全角字符宽度、显示宽度截断 / 补齐 / 居中、时间与体积格式化、控制字符清洗 |
| `theme/` | 主题系统：`spec.py` 解析校验 · `core.py` 装载渲染 · `*.json` 主题文件（**主题列表的唯一来源**）· `THEME_DEV.md` 开发说明 |
| `util` | `clamp` / `ensure_dir` / `now_ms` / `safe_json` / 配置目录解析 / 用户数据目录 |
| `crypto` | AES-128-CBC / ECB（T 查表实现）、RSA 模幂、weapi 加密 + 可选的 C 加速后端 |
| `decryptor` | NCM 解密的进程隔离：≥ 64 MB 的文件放到子进程里算，不占用主进程 GIL |
| `security` | 凭证保护：敏感命令判定、历史清理、掩码输入、凭证解析 |
| `providers/` | 音源抽象层：`base` 定义 `MusicProvider` 接口，`netease` 是网易云实现，注册表与工厂 |
| `audio` | NCM（`CTENFDAM`）解密、音频格式识别、文件名与目录名清洗、音质回退阶梯 |
| `cover` | 图片格式识别；mp3 写 ID3v2 `APIC`、flac 写 `METADATA_BLOCK_PICTURE` |
| `client` | HTTP 客户端：Cookie 管理 + api / weapi 双通道、风控退避重试 |
| `models` | `Song` / `Playlist` / `Artist` / `Album` / `ResultSet` / `LyricSheet` |
| `metacache` | 歌曲附加信息的预取 + TTL/LRU 缓存 + single-flight（`info` 不再同步阻塞） |
| `backends/` | 播放后端：`base` 抽象、`mpv` / `ffplay` / `mpg123` / `sim` 四种实现；按系统筛选（`mpv` / `mpg123` 仅 Linux / macOS） |
| `config` | 持久化配置（`config.json`） |
| `engine/` | 播放引擎（拆自原先 594 行的 `engine.py`）：`queue` 队列 / `lyrics` 歌词 / `cache` 缓存 / `backends` 内核 / `player` 编排 |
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
python3 -m pytest -v                    # pytest 测试套件（755 项，CI 每次都运行）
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
  `download -l` 时将原文 / 翻译 / 罗马音旁挂为 `.lrc` / `.trans.lrc` / `.rom.lrc`。
* **下载**：`download` 支持当前歌曲 / 序号 / 歌曲 ID / 关键词 / 搜索结果 / 歌单 / 专辑；
  内置纯标准库 AES-128-ECB 与 NCM（`CTENFDAM`）解密，按解密后的真实文件头输出
  `.mp3` / `.flac` 等可直接播放的格式；`-q` 单次指定音质；歌单 / 专辑保存到同名子目录
  并另存容器封面；下载在后台任务中执行。
* **封面**：纯标准库写入 —— mp3 解析 / 重建 ID3v2 并追加 `APIC` 帧（兼容 v2.3 大端帧长
  与 v2.4 syncsafe，保留原有帧，重复写入为替换而非叠加）；flac 解析 metadata blocks
  并插入 `METADATA_BLOCK_PICTURE`（type=6，保持 STREAMINFO 在首位）。
  标签带 unsynchronisation / 扩展头标志时放弃改写、改为旁挂，避免破坏文件。
  不支持内嵌的格式统一旁挂同名图片。
* **目录名清洗**：歌单 / 专辑子目录名同时兼容 NTFS 与 ext4 —— 过滤非法字符与控制字符、
  规避 `CON` / `PRN` / `AUX` / `NUL` / `COM1-9` / `LPT1-9` 保留设备名、按字节裁剪长度。
* **加入歌单**：`add <序号|歌曲ID>` 选中歌曲后列出「我的歌单」，在输入行直接输入歌单序号
  完成添加（不返回主界面）。底层走 `/api/playlist/manipulate/tracks`（weapi 通道），
  `trackIds` 必须是 JSON 数组字符串；服务端以 502 / 404 / 400 区分「歌曲重复」/
  「无权限」/「歌曲已下架」。
* **二维码**：扫码登录的 QR 矩阵由内嵌的 `python-qrcode`（BSD-3-Clause，
  Copyright (c) 2011, Lincoln Loop）生成，使用半块字符 `▀` + 黑白底色两行合一渲染。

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

仓库根目录的 `LICENSE` **仅针对源代码**；文档、预览图与图标适用各自的说明，
请勿将 `LICENSE` 视为整个仓库的统一授权。汇总见 [NOTICE](NOTICE)。

> `screenshots/` 下的 `tui-*.txt` / `tui-*.html` 是测试输出，不作为项目资源发布，
> 也不在 CC BY-NC-SA 4.0 的授权范围内（同样不入库）。

> **wheel / PyPI 安装包不包含许可证全文**。PEP 639 的 `license-files` 字段要求
> setuptools ≥ 77，而 setuptools 77 已不支持 Python 3.8；本项目仍承诺支持 3.8，
> 两者互斥，因此未声明该字段。安装包请以**源码仓库内的 `LICENSE` 与
> `LICENSES/` 全文**为准。

### 源代码：GPL-3.0

源代码以 **GNU General Public License v3.0** 发布。

| 条款 | 说明 |
| ---- | ---- |
| 允许 | 自由使用、复制、修改、再分发，**包括商业用途** |
| 允许 | 在 GPL-3.0 协议下发布衍生作品（**相同方式共享**） |
| 需要 | 再分发时**必须**附带本仓库的 `LICENSE` 与版权声明，并注明原始作者 |
| 禁止 | 将代码集成进闭源专有产品后整体发布（作为独立库按 GPL 调用则可以） |
| 禁止 | 声称原创，或移除版权与许可声明 |

署名建议写法（可按需调整）：

> 基于 SharkWave 的二次开发。
> 原作者：SharkeyWafu，以 GPL-3.0 许可协议发布。

GPL 的**传染性**意味着：修改后的版本必须同样以 GPL-3.0 发布，不得闭源；
但与 CC 协议不同，**GPL 并不禁止商业使用** —— 可以收费销售、可以集成进商业产品，
前提是同样公开修改部分。

完整法律文本见 [LICENSE](LICENSE)。

### 文档与预览图：CC BY-NC-SA 4.0

本仓库的文档（`README.md` / `README_EN.md` / `CHANGELOG.md` 等）与
`screenshots/` 下的界面预览图（`preview-*.png`），
以 **CC BY-NC-SA 4.0**
（Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International，
署名-非商业性使用-相同方式共享 4.0 国际）发布，完整法律文本见
[LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt)。

| 条款 | 说明 |
| ---- | ---- |
| 允许 | 个人学习、研究等**非商业**目的自由使用、复制、修改、再分发 |
| 允许 | 二次开发后以相同协议（CC BY-NC-SA 4.0）发布衍生版本 |
| 禁止 | 任何商业用途（售卖、付费课程 / 服务、捆绑商业产品等） |
| 禁止 | 修改后以与原协议不兼容的条款（尤其专有 / 商业条款）发布 |
| 需要 | 再分发时**署名**：保留版权信息并注明原始作者 |

> CC 系列协议不是 OSI 认证的开源协议，因为它限制了商业使用。

### 应用图标

`icon.png` 由 AI 图像生成模型生成（提示词记录见 `about_icon.txt`），
不适用 GPL-3.0，也不在 CC BY-NC-SA 4.0 的授权范围内。

* 允许：自由使用该图标指代或标识本项目，包括在本项目的衍生作品中一并分发；
* 禁止：修改该图标（裁剪、加字、拼接等）后用于其它产品、服务或商业用途。

需要其它授权请通过 GitHub 仓库页面联系作者。

### 第三方组件

| 组件 | 许可证 | 说明 |
| ---- | ---- | ---- |
| [python-qrcode](https://github.com/lincolnloop/python-qrcode) | BSD-3-Clause | 仅使用其纯标准库部分生成扫码登录二维码，源码内嵌于 `ncm_player/qrcode/_vendor.py`，版权声明保留在 `_QRCODE_LICENSE` 中，副本见 `LICENSES/python-qrcode-BSD-3-Clause.txt` |

### 免责声明

* 上述许可协议**仅覆盖本项目自身的代码与资源**，不涉及网易云音乐的内容、商标或接口授权；
  音乐内容的版权归原版权方所有。
* 本项目通过网易云音乐的公开 Web 接口获取数据，请遵守网易云音乐服务条款，
  不要用于批量抓取或违反服务条款的使用。
* 本项目按「现状」提供，不附带任何明示或暗示的担保；因使用本项目产生的任何
  后果（含账号风控、封禁、数据损失等）由使用者自行承担。
* 登录凭证（`cookies.txt` 等）属于账号机密，请勿外传或随代码分发。
* 应用图标由 AI 生成，可能与既有形象或商标近似，使用者应自行评估可用性。
* 本项目需要粘贴账号登录凭证（MUSIC_U cookie）才能登录；凭证泄露等同于账号被盗，
  报告方式见 [SECURITY.md](SECURITY.md)。

---

> SharkWave Copyright (C) 2026-2027 SharkWave contributors.

> GitHub：https://github.com/chbilixxq
