# 贡献指南

感谢你愿意给 SharkWave 提 PR。这份文档说明**怎么提**，以及**提之前要过哪些检查**。

> ⚠️ 本项目由 AI 辅助生成，代码与文档可能存在不准确之处，请自行核对后再使用。

---

## 目录

- [环境准备](#环境准备)
- [跑一遍检查](#跑一遍检查)
- [代码规范](#代码规范)
- [测试](#测试)
- [提交信息规范](#提交信息规范)
- [国际化（i18n）](#国际化i18n)
- [版本号](#版本号)
- [新增一个音源](#新增一个音源)
- [PR 流程](#pr-流程)
- [安全相关](#安全相关)

---

## 环境准备

只需要 Python 3.8+。开发依赖装在 `dev` extra 里，**运行时仍然是零第三方依赖**：

```bash
git clone https://github.com/chbilixxq/SharkWave.git
cd SharkWave

python3 -m venv .venv
source .venv/bin/activate

pip install -e ".[dev]"
```

可选的加密加速后端（装了就自动启用，密文与纯 Python 实现完全一致）：

```bash
pip install -e ".[accel]"
```

---

## 跑一遍检查

提交前请在本地把下面这几条跑通 —— CI 跑的就是它们：

```bash
# 1. 静态检查
python -m ruff check .
python -m mypy

# 2. 测试（单元测试 + 离线集成测试）
python -m pytest -v

# 3. 离线自检
python main.py --selftest

# 4. 一致性检查
python tools/i18n_check.py        # 消息目录与源码一致
python tools/check_version.py     # 版本号只有一个来源
```

全部通过再推。

---

## 代码规范

风格由 **ruff** 自动判定（配置在 `pyproject.toml`），不需要手动记：

| 规则组 | 管什么 |
|--------|--------|
| `E` / `W` | PEP 8 基本风格（行宽 `E501` 除外，中文长句不硬卡） |
| `F` | pyflakes：未定义名字、未使用变量、未使用导入 |
| `I` | import 排序 |
| `B` | bugbear：常见缺陷（可变默认值、异常链……） |
| `C4` / `SIM` | 推导式与可简化写法 |

```bash
# 大部分问题可以自动修
python -m ruff check . --fix
```

类型注解由 **mypy** 把关（`check_untyped_defs = true`，即**函数体内部也要检查**）。

几条硬性约定：

- **运行时零第三方依赖**。`ncm_player/` 里只允许用标准库。
  需要第三方库的能力，做成**可选后端**并按需 import（参考
  `ncm_player/crypto.py` 里的 `cryptography` / `pycryptodome`），
  装了就自动启用，没装就走纯 Python 实现，两条路径结果必须一致。
- **Python 3.8 兼容**。不要用 `list[str]`、`X | None` 这类 3.9+ 的写法
  （`from __future__ import annotations` 也不保险 —— 运行时求值的场景会炸）；
  用 `typing.List` / `typing.Optional`。
- **不要吞异常**。确实要忽略时写清楚原因并 `# noqa: BLE001`。
- **不要硬编码用户目录**。配置走 `ncm_player/util.py` 的 `config_home()`，
  数据走 `data_home()`，下载走 `audio.default_download_dir()`。

---

## 测试

测试分三层，各管各的：

| 位置 | 类型 | 什么时候跑 | 说明 |
|------|------|-----------|------|
| `tests/` | pytest | 每次 CI | 单元测试，200 项，秒级完成 |
| `ncm_player/selftest.py` | 内置自检 | 每次 CI | 离线核心算法自检，`python main.py --selftest` |
| `tools/*_test.py` | 独立脚本 | `add_test` / `download_test` 每次 CI | 历史脚本，已被 `tests/test_legacy_tools.py` 包进 pytest |

写新测试：

- 放在 `tests/`，命名 `tests/test_<模块>.py`；
- **不要碰用户的真实配置目录** —— `tests/conftest.py` 里的 `isolated_config`
  fixture 已经把 `NCM_CONFIG_DIR` / `XDG_*` 指到临时目录，你不用自己处理；
- 断言写简体中文文案，所以语言已经被 fixture 钉成 `zh_CN`；
- 需要联网 / 需要真实播放内核的测试放 `tools/`，并在
  `tests/test_legacy_tools.py` 的 `FULL_TOOLS` 里登记
  （CI 默认跳过，设 `SHARKWAVE_FULL_TESTS=1` 才跑）。

---

## 提交信息规范

提交信息遵循 **Conventional Commits**，CI 会逐个校验（`tools/check_commit_msg.py`）：

```
<type>(<scope>): <subject>

<body>

<footer>
```

`type` 取自：`feat` / `fix` / `docs` / `style` / `refactor` / `perf` /
`test` / `build` / `ci` / `chore` / `revert`

`scope` 是模块名，可省略：`engine` / `i18n` / `security` / `crypto` / `cli` /
`providers` / `ui` / `download` / `tests` / `docs` / `ci`

示例：

```
feat(engine): 拆分 594 行的 engine.py

把队列、歌词、缓存、播放内核、编排拆成五个独立模块，
公开 API 保持不变。
```

规则：

- `subject` 不超过 72 个字符，句末**不加标点**；
- 首行与正文之间**空一行**；
- 破坏性变更在 `type` 后加 `!`（如 `refactor(api)!: ...`），
  并在正文里说明迁移方式。

### 提交要原子化

**一个提交只做一件事**。评审时能按功能切分、按功能回滚，是这个项目
明确的要求 —— 历史上一次性大批量提交让 review 变得很痛苦。

好的例子（这次 v1.0.2 就是这么切的）：

```
feat(crypto): AES 改用 T 查表实现并增加可选加速后端
fix(security): 凭证不再进入历史记录
refactor(engine): 拆分 594 行的 engine.py
refactor(providers): 抽出音源抽象层
test: 引入 pytest 测试套件（200 项）
ci: 接入静态检查与测试流水线
docs: 补充贡献指南
```

---

## 国际化（i18n）

界面文案走 `ncm_player/i18n.py` 的 `t()`：

```python
from ..i18n import t

print(t('共 {count} 首', count=len(items)))
```

**消息键就是源码里的简体中文原文**。这带来一个必须守住的纪律：

> 改了中文文案，就**必须**同步更新 `ncm_player/locale/en.py` 与 `zh_TW.py`。

忘了会怎样？英文 / 繁中界面会**静默退回中文**，用户完全看不出异常。
所以：

```bash
python tools/i18n_check.py        # 报告缺口、多余条目与占位译文
python tools/i18n_check.py --fix  # 补齐缺失条目（占位译文，仍需人工翻译）
```

CI 里这一步是阻断式的。补齐之后记得把 `TODO(...)` 占位译文换成真正的翻译。

新增语言：在 `ncm_player/i18n.py` 的 `LANGUAGES` / `LOCALE_TO_LANG` /
`CATALOG_MODULE` / `LIST_SEP` 四张表里各加一条，再放一份
`ncm_player/locale/<语言>.py`（格式参考 `en.py`）。

---

## 版本号

**版本号的唯一来源是 `ncm_player/version.py`**：

```python
__version__ = "1.0.3"
```

`constants.py` 从这里转发，`pyproject.toml` 走 `dynamic = ["version"]`，
`CHANGELOG.md` 必须有对应条目。改版本号**只改那一行**：

```bash
python tools/check_version.py --show   # 校验四处一致
```

---

## 新增一个音源

上层（`app` / `engine` / `commands` / `ui` / `downloader`）只认
`MusicProvider` 接口，不认具体是哪家服务。加一个新音源：

1. 在 `ncm_player/providers/` 下新建 `<名字>.py`，
   实现 `ncm_player/providers/base.py` 里的 `MusicProvider`；
2. 在 `ncm_player/providers/__init__.py` 里
   `register_provider("名字", 你的类)`；
3. 在 `ncm_player/config.py` 的 `DEFAULTS` 里确认 `provider` 默认值。

接口里**抽象方法**是必选项（不实现就实例化不了），
可选能力（比如 `import_cookie`）可以给默认实现。

**不要**在命令层直接访问某家服务特有的字段 —— 那是上次评审
「api 与网易云强绑定」要解决的问题。

---

## PR 流程

1. **开分支**：`feat/xxx`、`fix/xxx`、`refactor/xxx`；
2. **本地跑完上面那几条检查**；
3. **推送并开 PR**，PR 模板会提醒你填写该填的东西；
4. **看 CI**：四个 job（静态检查 / 测试 / 一致性 / 提交信息）全绿才会合；
5. **等 review**。

CI 在 Python 3.8 / 3.11 / 3.13 上各跑一遍。

---

## 安全相关

**发现安全问题请不要开公开 Issue**，按 [SECURITY.md](SECURITY.md) 里的方式私下报告。

特别提醒：登录凭证（`MUSIC_U`）**绝不能**出现在：

- 提交历史里；
- Issue / PR 描述与截图里；
- 日志输出里。

项目里已经有一套机制（`ncm_player/security.py`）：
敏感命令整行不进历史、掩码输入、`NCM_MUSIC_U` 环境变量、`login cookie -`。
改动这块请先读那个模块的文档字符串。
