## 这个 PR 做了什么

<!-- 一两句话。关联 Issue 请写 "Closes #123"。 -->

## 改动类型

- [ ] 新功能（`feat`）
- [ ] 缺陷修复（`fix`）
- [ ] 重构（`refactor`）
- [ ] 性能（`perf`）
- [ ] 文档（`docs`）
- [ ] 测试（`test`）
- [ ] 构建 / CI（`build` / `ci`）

## 检查清单

提交前请确认（CI 也会跑一遍）：

- [ ] `python -m ruff check .` 通过
- [ ] `python -m mypy` 通过
- [ ] `python -m pytest -v` 通过
- [ ] `python main.py --selftest` 通过
- [ ] `python tools/i18n_check.py` 通过
- [ ] `python tools/check_version.py` 通过

## 需要特别说明的地方

<!--
- 改了界面中文文案？→ 确认 en.py / zh_TW.py 同步更新了（i18n_check 会查）
- 改了配置 / 目录逻辑？→ 说明对老用户的影响
- 加了第三方依赖？→ 必须是**可选**的，运行时仍然零依赖
-->

## 截图

<!-- 界面有变化时贴前后对比。 -->
