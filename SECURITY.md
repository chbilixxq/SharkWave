# 安全策略

## 漏洞报告

**请勿**在公开 Issue 中披露安全漏洞或凭证泄露信息。

请通过 GitHub 仓库页面列出的联系方式私下告知作者，并尽量提供以下信息：

* 受影响版本（`python3 main.py --version` 或可执行程序版本号）
* 复现步骤
* 评估得出的影响范围

## 凭证与敏感信息

本项目通过 `MUSIC_U` cookie 登录网易云音乐账号。以下文件包含个人账号凭证，
禁止提交至仓库、粘贴至 Issue 或对外分享：

| 文件 | 内容 |
| --- | --- |
| `cookies.txt` | 登录凭证（Netscape cookie 格式） |
| `device.json` | 设备标识 |
| `config.json` | 可能包含下载目录等本地路径信息 |

仓库 `.gitignore` 已排除 `*.cookie` / `*.cookies` / `.ncm_*` 等文件，
提交前仍需确认配置目录（默认 `~/.config/ncm-player`）未被纳入版本控制。

**凭证泄露后的处置流程**：在网易云音乐 App 内重新登录（此操作会使旧的
`MUSIC_U` 失效），随后在本地执行 `logout`，或直接删除 `cookies.txt`。

## 支持范围

仅对最新 Release 版本与 `main` 分支的最新提交提供修复。
