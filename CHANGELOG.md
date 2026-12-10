# 更新日志


## v1.0.3

### Windows

- **有了 Windows 构建产物**：`.github/workflows/release.yml` 的构建矩阵新增第四档
  `windows-latest`，产物是 `sharkwave-windows-x86_64.zip`（解压后根目录直接是
  `sharkwave.exe`）。这一档用**目录模式**打包而不是单文件：单文件模式每次运行
  都要把整包解压到 `%TEMP%\_MEIxxxxxx`，目录名每次都不同，Windows Defender
  缓存不了扫描结果只能全量重扫（启动慢、NCM 解密子进程更慢）；而且「自解压到
  临时目录」正是杀软启发式规则的重点匹配对象，未签名的单文件产物被误报成
  `Trojan:Win32/Wacatac` 的概率明显高于目录模式。目录模式还不需要把安装包
  附加成 PE 自定义 section，因此 Windows 档完全用不到 binutils。
- **数据存储路径改用 Windows 惯例**：配置目录落在 `%APPDATA%\ncm-player`
  （漫游），用户数据目录落在 `%LOCALAPPDATA%\sharkwave`（本地），与 Windows
  其它软件的存放习惯一致。此前两处都落在 `~/.config` 与 `~/.local/share` ——
  能写，但不符合 Windows 用户的预期（在「下载」文件夹里找不到歌）。
  `NCM_CONFIG_DIR` / `XDG_CONFIG_HOME` / `XDG_DATA_HOME` 的优先级不变，
  Linux 与 macOS 的落点完全不变。
- **切换播放内核时给出平台提示**：界面内 `backend <内核>` 与启动参数
  `--backend <内核>` 都会多出一行提示，说明该内核适配哪些平台
  （mpv 与 mpg123 只适配 Linux / macOS，ffmpeg 家族三个平台都能用，sim 全平台）。
  这是**静态说明**，不做当前系统探测 —— 目的是让用户在 Windows 上选内核时
  能直接看见 mpv 不适用，而不是等它探测失败才发现。
- **mpv 内核暂不覆盖 Windows（方案已定，代码落地排在下一轮）**：mpv 的 JSON IPC
  在 Unix 上是 AF_UNIX socket 文件、在 Windows 上是命名管道 `\\.\pipe\...`，
  两者是不同的 IPC 机制，本项目的实现只在 Unix 上成立。已确定的做法是
  **Windows 上把 mpv 排除出内核候选池**，回退链自动落到 ffplay
  （ffplay 在 Windows 上走 SDL 直接出声）。本轮先把方案与文档定下来。
- **输出编码统一到 UTF-8，重定向不再中断**：此前在 Windows 上把输出重定向到
  文件或管道时，stdout 会回落到系统 ANSI 代码页（中文机器 cp936、英文机器
  cp1252）。这两个代码页编不了本程序输出的部分符号（进度条、播放状态图标、
  二维码等），于是一句普通的输出就能抛 `UnicodeEncodeError` 把整个程序打断 ——
  受影响的是**脚本化 / 重定向用法**，交互式控制台不受影响（Python 3.6 起
  控制台的输出编码已经是 UTF-8）。
  现在进程启动时会把 stdout 与 stderr 统一归一化到 UTF-8，与 Linux / macOS
  的行为一致；Windows CI 的冒烟测试也显式声明了 UTF-8 预期。

### 修复

- **Python 3.8 上二维码相关功能崩溃**：内嵌的 python-qrcode 源码用了
  PEP 585（`list[...]`）与 PEP 604（`X | Y`）这两种新式类型写法，它们在
  3.8 上无法求值。`from __future__ import annotations` 只保护**注解**，
  模块级的类型别名赋值仍会真的算一遍，于是在 3.8 上 `import ncm_player`
  就会抛 `TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'`，
  二维码两项自检与依赖它的用例全部失败。
  现在会在**内存里**对即将编译的那份源码做一次 3.8 兼容降级
  （`list[list[bool | None]]` → `List[List[Optional[bool]]]`，
  并去掉 3.10 才有的 `zip(..., strict=)`），**内嵌源码文件一个字节都没动**
  （第三方 BSD-3 代码逐字节保留，见 AGENTS.md）。
  这条是历史遗留问题：v1.0.3 修好 `setup-python` 之后，3.8 这条流水线
  第一次真正跑到 pytest 才暴露出来。

- **Windows 冒烟测试不再是摆设**：冒烟测试原来只把输出丢进管道、不看退出码，
  PowerShell 也不会因为上一条命令非零就中断脚本 —— 于是程序崩了 CI 照样绿。
  现在三种语言各自单独跑一遍并**显式检查退出码**，非零即让 job 失败；
  同时显式声明 UTF-8 预期，避免受 runner 的系统代码页影响。

### 安全

- **手机号 / 邮箱 / 短信验证码不再进入历史记录**：`login pass 13800138000` /
  `login sms 13800138000 123456` / `login email someone@example.com`
  这类命令会把个人信息明文写进 `history.txt`。现在只要**带参数**就整行不落盘，
  旧版本留下的明文也会在升级后被自动清理。
  不带参数时（`login pass`、`login sms`）是交互式输入 —— 密码走掩码、
  验证码在程序内单独一行输入，都不经过命令历史，因此照常保留。

### 工程化

- **修好报错的 CI**：Python 3.8 的 job 之前挂在 `setup-python` 阶段，
  根因是 `ubuntu-latest` 已经指向 **Ubuntu 26.04**，而 setup-python 的 3.8
  预编译构建只做到 24.04。现在把 3.8 单独钉在 `ubuntu-22.04` 上跑，
  3.11 / 3.13 仍跟随 `ubuntu-latest`
- **一致性检查补齐第三种入口**：job 名叫「三种入口都能跑」但实际只跑了两条，
  漏了 `sharkwave --version`。现在补上，并**比对三种入口打印的版本号是否一致**
  （`tools/check_version.py` 只校验文件，不校验运行时输出）

### 文档

- **预编译产物的资产名更正**：README 写的是 `.zip` 并要求 `unzip`，
  但 CI 实际发布的是**裸二进制**（`softprops/action-gh-release` 直接上传，
  中间没有打包步骤），照着 README 做会失败。现在文档向 CI 靠拢
- **目录树里的 `download/` 一行已过期**：v1.0.2 起默认下载目录改到了
  用户数据目录（`~/.local/share/sharkwave/download`），只有这一行还写着「默认」
- **环境变量表补齐三项**：`NCM_DECRYPT_MODE` / `NCM_DECRYPT_MIN_BYTES` /
  `NCM_I18N_STRICT` 之前只在源码里有，文档没写
- **`tools/` 目录树补齐四个文件**：`check_isa.py` / `make_shots.py` /
  `resize_debug.py` / `pty_size_test.py`
- **注明 wheel 不含许可证全文**：PEP 639 的 `license-files` 要求 setuptools ≥ 77，
  而它已不支持 Python 3.8，与本项目的 3.8 支持互斥，因此没有声明该字段。
  现已在 `NOTICE` 与 README 中说明：安装包以源码仓库内的 `LICENSE` 与
  `LICENSES/` 全文为准

### 仓库
- **`api.py` 兼容层补上说明**：目前只有 `tools/add_test.py` 与
  `tests/test_providers.py` 两处在 import 它，本次更新补全文档。
- **`screenshots`程序内截图改为实机截图**

## v1.0.2

这一版集中处理了一轮代码评审提出的 15 个问题，从「安全」「性能」「播放内核」
「可维护性」「工程化」五个方向收口。

### 安全

- **凭证不再进入历史记录**：`login cookie` / `login token` 这类命令整行不落盘，
  旧版本已经写进 `history.txt` 的明文凭证在启动时自动清理；
  新增 `NCM_MUSIC_U` 环境变量与 `login cookie -`（标准输入）两条不进 shell 历史的通道，
  `-c` 里带凭证时会给出提示
- **配置目录不再兜底到临时目录**：候选链全部不可写时明确报错并提示设置
  `NCM_CONFIG_DIR`，不再让配置、Cookie、设备标识随临时目录清理一起消失

### 性能

- **AES 改用 T 查表实现**：纯 Python 后端从 0.017 MB/s 提升到 0.753 MB/s（约 43 倍）；
  新增可选的 C 加速后端（`cryptography` / `pycryptodome`，装了就自动启用，
  密文与纯 Python 实现逐字节一致），后端可用 `NCM_CRYPTO_BACKEND` 显式指定
- **NCM 解密进程隔离**：解密放到子进程里做，不再占用主进程的 GIL 把 TUI 卡住；
  可用 `NCM_DECRYPT_MODE` 切换进程 / 进程内模式

### 播放内核

- **自动探测有固定的回退路径**：`mpv → ffmpeg → mpg123 → sim` —— 逐个做能力探测
  （播一小段静音 WAV），第一个能出声的内核胜出；启动时把当前生效的内核显示在界面上
- **显式指定但本机没有**：说清楚原因并退回自动探测，不再闷声不响地换成模拟播放
- **`--backend` 只对本次运行生效**：不再写进配置（写进去就再也回不到「自动探测」），
  要持久化请用界面里的 `backend` 命令
- **`ffmpeg` 可以直接指定**：ffplay 家族在命令行与 `backend` 命令里都叫 `ffmpeg`，
  界面上显示的仍是真正被调起来的那个可执行程序（`ffplay` 或 `ffmpeg`）
- **修掉 mpg123 自称 ffplay**：内核显示名跟真正跑的进程对得上

### 可维护性

- **播放引擎拆分**：594 行的 `engine.py` 拆成 `queue` / `lyrics` / `cache` /
  `backends` / `player` 五个模块，公开 API 保持不变
- **音源抽象层**：新增 `providers/` 包与 `MusicProvider` 接口，
  `app` / `engine` / `commands` / `ui` 不再与网易云强绑定，接第二个音源不用改上层；
  `ncm_player.api.NcmApi` 保留为兼容垫片
- **i18n 漂移检测**：新增 `tools/i18n_check.py`，用 AST 扫描源码里的消息键并与
  `en` / `zh_TW` 目录比对，缺口在 CI 里变红；运行时查不到的键会被记录，
  `NCM_I18N_STRICT=1` 时还会告警 —— 不再静默退回中文

### 工程化

- **测试接进 CI**：新增 `tests/`（pytest）与 `.github/workflows/test.yml`，
  离线自检、tools 里的旧测试脚本、目录一致性检查全部纳入阻断式流水线
- **静态检查**：引入 ruff 与 mypy，配置见 `pyproject.toml`
- **版本号单一来源**：真值只在 `ncm_player/version.py`，`constants.py` 转发，
  `pyproject.toml` 走 `dynamic`，`tools/check_version.py` 校验一致性
- **`python -m ncm_player` 入口**：补上 `__main__.py`，打包后还能用 `sharkwave` 命令
- **下载目录改用用户数据目录**：默认落在 `~/.local/share/sharkwave/download`，
  不再往只读的程序目录里写
- **贡献指南**：新增 `CONTRIBUTING.md`、Issue 模板与 PR 模板，
  确立 Conventional Commits 规范与原子化提交要求

### 文档

- **两份 README 都加了目录**：中文版 `README.md` 与英文版 `README_EN.md`
  在开头补上两级目录，覆盖全部 7 个章节及其子节；锚点按 GitHub 的
  slug 规则逐一校验过，中英目录一一对应

## v1.0.1

- 修复 Linux 产物的 CPU 指令集兼容性：改用 baseline Python 构建，
  不再包含 AVX2 / BMI2 / FMA，2013 年前后的老机器也能运行

## v1.0.0

- 显示名统一为 SharkWave
- 单文件脚本重构为 `ncm_player/` 包，`main.py` 为唯一入口
- 多语言：按终端 locale 自动选择简体中文 / 繁体中文 / 英语，`--lang` 可显式指定
- 新增 `add <序号|歌曲ID>`：把歌曲加入自己的歌单
- `download` 支持封面旁挂、歌词旁挂、指定音质、歌单 / 专辑独立目录
