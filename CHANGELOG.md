# 更新日志

本项目的重要改动都记录在这里。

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
