# 贡献指南

本文档说明 SharkWave 的贡献流程、提交前检查项与代码规范要求。

> ⚠️ 本项目在 AI 辅助下开发，代码与文档可能存在不准确之处，使用前请自行核对。

---

## 目录

- [环境准备](#环境准备)
- [提交前检查](#提交前检查)
- [代码规范](#代码规范)
- [测试](#测试)
- [提交信息规范](#提交信息规范)
- [国际化（i18n）](#国际化i18n)
- [版本号](#版本号)
- [扩展音源](#扩展音源)
- [Pull Request 流程](#pull-request-流程)
- [安全相关](#安全相关)

---

## 环境准备

运行环境要求 Python 3.8 及以上。开发依赖通过 `dev` extra 安装，运行时依赖仍为零第三方库：

```bash
git clone https://github.com/chbilixxq/SharkWave.git
cd SharkWave

python3 -m venv .venv
source .venv/bin/activate

pip install -e ".[dev]"
```

加密加速后端为可选依赖，安装后自动启用，其输出与纯 Python 实现保持一致：

```bash
pip install -e ".[accel]"
```

---

## 提交前检查

提交前须在本地通过以下检查项，CI 执行同样的检查：

```bash
# 1. 静态检查
python -m ruff check .
python -m mypy

# 2. 测试（单元测试 + 离线集成测试）
python -m pytest -v

# 3. 离线自检
python main.py --selftest

# 4. 一致性检查
python tools/i18n_check.py        # 消息目录与源码一致性
python tools/check_version.py     # 版本号单一来源校验
```

全部检查通过后方可推送。

---

## 代码规范

代码风格由 **ruff** 自动判定，规则配置于 `pyproject.toml`：

| 规则组 | 覆盖范围 |
|--------|--------|
| `E` / `W` | PEP 8 基本风格（`E501` 行宽除外，长句不做硬性限制） |
| `F` | pyflakes：未定义名称、未使用变量、未使用导入 |
| `I` | import 排序 |
| `B` | bugbear：常见缺陷（可变默认值、异常链等） |
| `C4` / `SIM` | 推导式与可简化写法 |

```bash
# 可自动修复的问题
python -m ruff check . --fix
```

类型注解由 **mypy** 校验，配置 `check_untyped_defs = true`，函数体内部同样参与类型检查。

强制约定：

- **运行时零第三方依赖**。`ncm_player/` 目录下仅允许使用标准库。依赖第三方库的能力须实现为**可选后端**并按需导入（参考 `ncm_player/crypto.py` 中对 `cryptography` / `pycryptodome` 的处理）：依赖存在时自动启用，缺失时回退至纯 Python 实现，两条路径的结果必须一致。
- **保持 Python 3.8 兼容**。禁止使用 `list[str]`、`X | None` 等 3.9+ 语法（`from __future__ import annotations` 在运行时求值场景下并不安全），统一使用 `typing.List` / `typing.Optional`。
- **禁止吞掉异常**。确需忽略时须注释说明原因，并添加 `# noqa: BLE001`。
- **禁止硬编码用户目录路径**。配置读写使用 `ncm_player/util.py` 的 `config_home()`，数据目录使用 `data_home()`，下载目录使用 `audio.default_download_dir()`。

---

## 测试

测试分为三层，各自独立执行：

| 位置 | 类型 | 执行时机 | 说明 |
|------|------|-----------|------|
| `tests/` | pytest | 每次 CI | 单元测试，276 项，秒级完成 |
| `ncm_player/selftest.py` | 内置自检 | 每次 CI | 离线核心算法自检，通过 `python main.py --selftest` 触发 |
| `tools/*_test.py` | 独立脚本 | `add_test` / `download_test` 每次 CI | 历史脚本，已由 `tests/test_legacy_tools.py` 纳入 pytest |

新增测试的约定：

- 存放于 `tests/`，文件命名为 `tests/test_<模块>.py`；
- **禁止访问用户真实配置目录** —— `tests/conftest.py` 的 `isolated_config` fixture 已将 `NCM_CONFIG_DIR` / `XDG_*` 指向临时目录，无需自行处理；
- 断言使用简体中文文案，语言环境已由 fixture 固定为 `zh_CN`；
- 需要联网或依赖真实播放内核的测试置于 `tools/`，并在 `tests/test_legacy_tools.py` 的 `FULL_TOOLS` 中登记（CI 默认跳过，设置 `SHARKWAVE_FULL_TESTS=1` 后执行）。

---

## 提交信息规范

提交信息遵循 **Conventional Commits**，CI 会逐条校验（`tools/check_commit_msg.py`）：

```
<type>(<scope>): <subject>

<body>

<footer>
```

`type` 取值范围：`feat` / `fix` / `docs` / `style` / `refactor` / `perf` /
`test` / `build` / `ci` / `chore` / `revert`

`scope` 为模块名，可省略：`engine` / `i18n` / `security` / `crypto` / `cli` /
`providers` / `ui` / `download` / `tests` / `docs` / `ci`

示例：

```
feat(engine): 拆分 594 行的 engine.py

将队列、歌词、缓存、播放内核、编排拆分为五个独立模块，
公开 API 保持不变。
```

校验规则：

- `subject` 不超过 72 个字符，末尾**不加标点**；
- 首行与正文之间**空一行**；
- 破坏性变更在 `type` 后附加 `!`（如 `refactor(api)!: ...`），
  并在正文中说明迁移方式。

### 提交原子性

**单个提交仅完成一项变更**，以便按功能切分评审、按功能回滚。v1.0.2 的提交序列为符合该要求的示例：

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

界面文案通过 `ncm_player/i18n.py` 的 `t()` 获取：

```python
from ..i18n import t

print(t('共 {count} 首', count=len(items)))
```

**消息键即源码中的简体中文原文**，由此产生一条必须遵守的纪律：

> 修改中文文案时，必须同步更新 `ncm_player/locale/en.py` 与 `zh_TW.py`。

缺失翻译不会报错，英文与繁中界面会静默回退至简体中文。因此：

```bash
python tools/i18n_check.py        # 报告缺失项、多余项与占位译文
python tools/i18n_check.py --fix  # 补齐缺失项（占位译文，仍需人工翻译）
```

该步骤在 CI 中为阻断项。补齐后须将 `TODO(...)` 占位译文替换为正式译文。

新增语言：在 `ncm_player/i18n.py` 的 `LANGUAGES` / `LOCALE_TO_LANG` /
`CATALOG_MODULE` / `LIST_SEP` 四张表中各增加一条条目，并新增
`ncm_player/locale/<语言>.py`（格式参考 `en.py`）。

---

## 版本号

**版本号的唯一来源为 `ncm_player/version.py`**：

```python
__version__ = "1.0.3"
```

`constants.py` 从该模块转发，`pyproject.toml` 采用 `dynamic = ["version"]`，
`CHANGELOG.md` 须有对应条目。版本号变更仅限修改该行：

```bash
python tools/check_version.py --show   # 校验四处一致性
```

---

## 扩展音源

上层模块（`app` / `engine` / `commands` / `ui` / `downloader`）仅依赖
`MusicProvider` 接口，不感知具体服务实现。新增音源的步骤：

1. 在 `ncm_player/providers/` 下新建 `<名字>.py`，
   实现 `ncm_player/providers/base.py` 中的 `MusicProvider`；
2. 在 `ncm_player/providers/__init__.py` 中调用
   `register_provider("名字", 你的类)`；
3. 在 `ncm_player/config.py` 的 `DEFAULTS` 中确认 `provider` 默认值。

接口中的**抽象方法**必须实现，否则无法实例化；
可选能力（如 `import_cookie`）可提供默认实现。

**禁止**在命令层直接访问特定服务的专有字段 —— 该耦合是此前评审中
「api 与网易云强绑定」问题的整改目标。

---

## Pull Request 流程

1. **创建分支**：`feat/xxx`、`fix/xxx`、`refactor/xxx`；
2. **在本地通过上述全部检查**；
3. **推送并提交 PR**，PR 模板会提示需要填写的内容；
4. **确认 CI 状态**：四个 job（静态检查 / 测试 / 一致性 / 提交信息）全部通过后方可合入；
5. **等待 review**。

CI 在 Python 3.8 / 3.11 / 3.13 三个版本上分别执行。

---

## 安全相关

**发现安全问题请勿创建公开 Issue**，应按 [SECURITY.md](SECURITY.md) 所述方式私下报告。

特别说明：登录凭证（`MUSIC_U`）**禁止**出现在以下位置：

- 提交历史；
- Issue / PR 描述与截图；
- 日志输出。

项目已提供相关防护机制（`ncm_player/security.py`）：敏感命令不写入历史记录、
输入掩码、`NCM_MUSIC_U` 环境变量、`login cookie -`。修改该模块前须先阅读其文档字符串。
