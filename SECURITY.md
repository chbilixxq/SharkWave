# 安全策略

## 报告问题

请**不要**在公开 Issue 中披露安全漏洞或凭证泄露。

请通过 GitHub 仓库页面上列出的联系方式私下告知作者，并尽量附上：

* 受影响的版本（`python3 main.py --version`，或可执行程序的版本号）
* 复现步骤
* 你认为的影响范围

## 凭证与敏感信息

本项目通过 `MUSIC_U` cookie 登录网易云音乐账号。以下文件属于个人账号凭证，
请勿提交到仓库、粘贴到 Issue，或分享给任何人：

| 文件 | 内容 |
| --- | --- |
| `cookies.txt` | 登录凭证（Netscape cookie 格式） |
| `device.json` | 设备标识 |
| `config.json` | 可能包含下载目录等本地路径信息 |

仓库的 `.gitignore` 已经排除了 `*.cookie` / `*.cookies` / `.ncm_*` 等文件，
但请自行确认没有把配置目录（默认 `~/.config/ncm-player`）提交上去。

**如果你的凭证已经泄露**：立刻在网易云音乐 App 内重新登录（这会使旧的
`MUSIC_U` 失效），然后在本地执行 `logout` 或删除 `cookies.txt`。

## 支持范围

仅对最新 Release 版本与 `main` 分支的最新提交提供修复。
