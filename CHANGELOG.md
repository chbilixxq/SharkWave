# 更新日志

## v1.0.9

> 本节记录 v1.0.8 发布之后的全部改动。版本号已在 `ncm_player/version.py`
> （版本号的**唯一真值来源**）升到 `1.0.9`。
>
> 本轮共 **7 组**代码改动，分两批：
>
> **第一批（v1.0.9 原定）**：**1 条性能修复**（`info` 的附加信息改为
> 预取 + 缓存 + 短兜底，**P3-27**）、**1 组平台与清理**
> （Windows 排除 mpv/mpg123、解密阈值 8 MB → 64 MB、PR 只跑 Linux 冒烟、
> 删掉 `api.py` 兼容垫片、help 中文列宽对齐）、**1 条兜底**
> （Windows 上 VT 开不起来时明确拒绝启动）。
>
> **第二批（本轮追加）**：**评论页条目光标 + 点赞 + 楼中楼内联展开 + 回复**
> （主评论列表同时从 v1 接口换成 v2 接口，顺带修掉 **P3-35** / **P3-36**）、
> **终端宽度不够时整栏隐藏底部快捷栏**（并把那一行还给内容区）、
> **评论页脏数据容错**。
>
> 全部改动**有测试钉住**（pytest **812 项**：808 passed + 4 skipped），
> 并逐条做过**反向验证**（把修复拿掉，新测试必须红）。
> 离线自检 `--selftest` 仍为 **17 项**。
>
> 配套文档：`Commit Documents/commit_1.0.9-feat-comment-like-floor.md`、
> `Commit Documents/commit_1.0.9-feat-about-new-year.md`、
> `Commit Documents/commit_1.0.9-fix-shortcut-bar-auto-hide.md`、
> `Handoff Documents/SHARKWAVE-1.0.9-已知问题清单.md`。

### 新增

- **about 页多了一句新年祝福**：程序简介下面一行 `新年快乐`
  （英文界面 `Happy New Year!`、繁体 `新年快樂`），跟着界面语言走；
  **版权年份改成区间 `2026-2027`**（`constants.COPYRIGHT_YEAR` 由整数改成字符串），
  README / README_EN / NOTICE 里的版权行同步。

- **评论页有了「条目级光标」**：
  以前 `j/k` 翻的是**渲染行**，一条长评论折成七八行时「光标在哪一条」是**猜**出来的 ——
  点赞和楼中楼都回答不了「操作的是哪一条」。现在光标落在**条目**上：
  一条评论是一条，展开后的一条回复也是一条。

  | 键 | 作用 |
  | --- | --- |
  | `j` `k` `↑` `↓` | 上一条 / 下一条（评论**或**已展开的回复），视口自动跟随 |
  | `PgUp` `PgDn` `空格` | 按**行**翻页（语义不变） |
  | `g` `G` `Home` `End` | 首条 / 末条 |
  | `l` | 加载更多（光标在展开块内 → 更多**回复**；否则 → 更多**评论**） |
  | `Enter` | 加载更多评论（语义不变） |
  | `s` | 展开 / 收起楼中楼 |
  | `v` | 点赞 / 取消点赞当前条目 |
  | `i` | **回复**当前条目（评论或回复） |
  | `c` | 对歌曲**发表新评论** |
  | `r` | 刷新（主列表 + 已展开的回复） |

- **点赞 / 取消点赞**：
  - **未登录** → 只在状态行提示，**不发请求**；
  - **乐观更新**：本地先翻转 `liked`、`likedCount ± 1`，成功即定；
  - **失败回滚**到原值，并在状态行显示真实原因；
  - 不整页刷新（否则丢滚动位置与展开状态）；
  - **回复也能点赞**（光标落在回复上时 `v` 作用在回复上）。
  - ⚠️ 点赞端点 `code=200` **不代表成功**：不存在的评论返回 `code=200` + `msg='nexist'`。
    实现按 `code` **与** `message`/`msg` 双判，`msg` 非空即视为失败。

- **楼中楼（内联展开）**：
  - `s` 就地展开 / 收起，**回复直接插在父评论后**，保留当前页，**不进入独立子视图**；
  - 回复按**父评论 id 缓存**，收起后再展开**不重新请求**；
  - `replyCount == 0` 且没有缓存 → 直接提示「没有回复」，**不发请求**；
  - 加载中 / 失败都记在**父块**上：失败**不缓存**，状态行报错，按 `s` 重试；
  - `r` 重载主列表时，把**当前展开着的回复**一起重载（未展开的不请求）。

- **回复**：走现成的 `post_comment(song_id, content, reply_to=comment_id)`
  （weapi `/api/resource/comments/reply`）。
  成功后：回复 → 展开所属父评论并重载它的回复；新评论 → 重载主列表。
### 修复

- **终端宽度不够时整栏隐藏底部快捷栏，并把那一行还给内容区**：
  以前快捷键栏会按优先级**整段折叠**，窄到最后**一行是空的，但那一行仍然占着** ——
  内容区白白少一行。现在：**六段全放下才画快捷键栏；放不下就整栏不画**，
  且 `bottom_rows` 从 2 切到 1，命令行成为最后一行、光标落在最后一行。
  - 宽度按**当前语言的实际显示列宽**算（CJK 按 2 列）：简体中文整栏 **79 列**、英文 **76 列**；
  - **每帧重算** —— 终端随时会 resize，不能只在启动时算一次；
  - 总行数**不变**，**不留空行**。
  - 仅影响**主页面**；浏览页 / 评论页的 `_fold_hint` 折叠逻辑**不变**。

- **主评论列表从 v1 接口换成 v2 接口**（顺带修掉两个缺陷）：
  v1（`/api/v1/resource/comments/R_SO_4_{id}`）实测有两个问题：
  `replyCount` **恒为 `None`**、且把**楼中楼回复混进主列表**。
  v2（`/api/v2/resource/comments`）字段完整且不混入。

  - **P3-35**（新登记）：评论页那句「回复N」读的是 `replyCount`，v1 恒为 `None` → **从来没显示过**；
  - **P3-36**（新登记）：v1 主列表里混入的楼中楼回复被当成普通评论渲染，没有任何「回复 @X」标记。

  v2 的分页**不是 offset**：**必须 `pageNo` 递增 + 传上一页返回的 `cursor`**
  （实测只传 `cursor` 会原样重复上一页；只传 `pageNo` 会拿到错误的大页）。
  排序固定用 `sortType=99`。⚠️ v2 **没有** `hotComments` 独立字段 ——
  「热评置顶」变成「按推荐排序，点赞高的自然靠前」，这是**行为变化**。

- **楼中楼接口：v2 优先、v1 兜底**：
  实测 v1（`/api/resource/comment/floor/get`）对某些父评论直接返回 `code=400 参数错误`，
  v2（`/api/v2/resource/comment/floor/get`）两种都正常。
  分页游标用响应里的 `data.time`（不是 offset），实测翻页**零重复**。

- **评论页的脏数据不再能把页面搞崩**：
  接口字段类型不保证（`likedCount` 可能是 `"很多"`、`user` 可能是 `null`、
  `beReplied` 可能不是列表），现在统一走 `_int()` 之类的安全取值，
  脏数据只影响该条显示，不影响整页。

- **`info` 的附加信息不再同步阻塞界面（P3-27）**：
  `info` 要显示的发布日期 / bpm / 曲风 / 播放次数**不在搜索结果里**，
  得另外发两三个请求；v1.0.8 里这三步是**同步**跑的 ——
  网络极慢时界面最多干等 **12 秒**（虽有总时限兜住，但「等 12 秒」本身就很糟）。
  现在改成**预取 + TTL/LRU 缓存 + single-flight + 短兜底**：

  - **后台预取**：开始播放一首歌（`track` 事件）时就在后台把附加信息取回来；
  - **TTL + LRU 缓存**：同一首歌的结果留 **5 分钟**、最多 **64 首**，
    反复 `info` 不再发请求；
  - **single-flight**：同一首歌**同时只有一个请求在飞**，
    预取与 `info` 共用同一次请求，不会重复发；
  - **短兜底**：`info` 缓存未命中时**最多等 5 秒**，
    等不到就显示 `--`（与接口失败的表现一致），而**后台那次请求继续跑完并入缓存**
    —— 下一次 `info` 立刻就有。

  `info` 的**输出结构一个字没改**：还是那一整块固定的八项，**没有追加第二段**。
  新增 `ncm_player/metacache.py` 与 `tests/test_metacache.py`（23 条）。

  预取**不走 `run_job`**：那是一条单 worker 的任务队列，
  一个十几秒的元数据请求会把下载 / 解密任务全堵在后面；
  这里起的是独立的 daemon 线程，缓存命中时直接返回、不发请求。

- **Windows 上不再选中 mpv / mpg123（P3-28）**：
  `BACKEND_PLATFORMS` 原来只是**给用户看的说明**，不参与筛选 ——
  于是 Windows 上只要装了 mpv，自动探测就会选中它（回退顺序
  `mpv → ffmpeg → mpg123 → sim`），而 mpv 在 Windows 上的 IPC 控制
  并不是本程序适配过的路径。现在新增 `BACKEND_OS_SUPPORT` 与
  `backend_os_supported()` 真正参与筛选：mpv / mpg123 仅 Linux / macOS，
  Windows 走 ffplay；显式指定当前系统**不支持**的内核时，
  原因会说真话（「不支持当前系统」）而不是含糊的「未找到可执行程序」，
  随后退回自动探测。

- **Windows 上 VT 开不起来时不再静默渲染乱码（P3-29）**：
  界面靠 VT（ANSI 转义序列）渲染，以前 `WinConsole._enable_vt()` 返回 `False`
  就完事，界面照样渲染，出来的是**一片转义乱码**，用户根本不知道出了什么事。
  现在启动前先探一次 VT，**开不了就明确拒绝启动**并告诉用户怎么办
  （装 Windows Terminal，或加 `--plain` 走纯文本模式）。
  判定是**三态**的：`True` / `False` / **判断不了**（`None`）——
  mintty 与 VS Code 集成终端的 stdout 不是 Windows 控制台，
  `GetConsoleMode` 必然失败，但那些终端**完全支持 ANSI**，
  把它们当成「不支持」会把一大票正常用户挡在门外。
  `--conhost` 仍然放行（警告 + 继续），与既有的 conhost 策略一致。

- **help 命令一览按显示列宽对齐（P3-30）**：
  原来那一行是 `f"  {left:<14}{desc}"` —— `{left:<14}` 按**字符个数**补齐，
  而中文一个字占 **2 个显示列**；中文界面下别名是中文（「每日推荐」占 8 列），
  于是说明文字被顶得参差不齐。现在用 `disp_width()` 算真实的显示列数，
  **同一分组内**每行的说明都从同一列开始。

- **删掉 `ncm_player/api.py` 兼容垫片（P3-31）**：
  该文件只剩 `NcmApi = NeteaseProvider` 一行，仓库里最后两处引用
  （`tools/add_test.py` 与 `tests/test_providers.py`）已改到 `providers.netease`，
  仓库所有者也确认过**没有外部用户** —— 整文件删除。
  新增仓库卫生断言：垫片**不得重新出现**，仓库自己的代码里**不得再引用它**。
### 变更

- **评论页的 `i` 与 `c` 拆开**：`i` 现在是**回复当前条目**，`c` 是**对歌曲发表新评论**
  （以前两者同义）。
- 评论页进入时重置新增状态（`cm_sel` / `cm_expanded` / `cm_replies` 等）。

---

- **NCM 解密的隔离阈值 8 MB → 64 MB**：
  这个阈值只决定「**要不要起子进程**」，与「怎么判断文件是不是加密流」无关。
  子进程要重新拉起一个 Python 解释器（打包版里就是重新启动整个可执行程序），
  启动开销固定；而解密本身对几十兆的文件并不慢 —— 原先 8 MB 就隔离，
  等于把绝大多数文件都赶进了「付启动开销」的那条路。
  **这是性能取舍，不是 bug 修复**：8~64 MB 的文件现在在**进程内**解密，
  期间会占住 GIL，界面可能有极短停顿（已登记为 **P3-32**）。
  想退回旧行为不用改代码，设 `NCM_DECRYPT_MIN_BYTES=8388608` 即可。

- **PR 的 CI 只跑 Linux 冒烟**：
  改前 `pull_request` 会进 `release.yml` 的**三平台矩阵**，
  而 macOS runner 的计价是 Linux 的 10 倍 —— 一个 PR 跑三遍全量构建，
  成本花在重复验证同一件事上。现在拆成两个 job：
  `pr-smoke`（只在 PR 上跑，只做 Linux）与 `build`（三平台矩阵，
  **只在 tag 推送 / 手动触发时跑**）。PR 冒烟调的仍是同一个
  `tools/build_exe.py`（P3-26 之后打包参数只有那一份），
  所以它验的就是真要发布的那份产物。

- **ffmpeg dshow / wasapi 那条撤销为「不适用」**：
  dshow 是**录音**用的设备捕获，wasapi 的设备选择要先枚举输出设备再让用户挑；
  **SharkWave 只播放、不录音**，也没有多输出设备的选择需求。
  若以后真要做「Windows 上选音频输出设备」，建议**另立项目条目**
  （要动播放内核那一层，不在 UI 层）。
### 测试

- 新增 `tests/test_metacache.py`（**23 条**）：TTL 过期、LRU 淘汰、容量上限、
  线程安全、single-flight、并发只发一次请求、缓存命中零请求、
  预取不阻塞、前台超时兜底但后台继续跑、失败不缓存且立刻唤醒等待方、
  接线（`pump_events` 触发预取 / `info` 走预取器）。
- 新增 `tests/test_decryptor.py`（**8 条**）：默认阈值 64 MB、
  环境变量仍可覆盖、阈值上下两侧的隔离判定、`inline` / `process` 模式覆盖阈值。
- `tests/test_info.py` +3（连敲两次只发一次请求、网络极慢时不干等、
  `track` 事件触发后台预取）、`tests/test_backends.py` +10（平台筛选）、
  `tests/test_help.py` +4（显示列宽对齐）、`tests/test_winhost.py` +10（VT 守卫）、
  `tests/test_packaging.py` +3（PR 只跑 Linux 冒烟）、
  `tests/test_repo_hygiene.py` +2（垫片已删）。

- `tests/test_help.py` +2：about 页的新年祝福存在、三种界面语言下祝福语都跟着变。

- 新增 `tests/test_comment.py`（**31 条**）：条目光标与视口跟随、
  楼中楼内联展开 / 收起 / 缓存 / 重试、`l` 的上下文切换、
  点赞（乐观更新 / 失败回滚 / 未登录不发请求）、回复（发完重载楼中楼）、
  脏数据不崩。
- `tests/test_providers.py` +12（v2 主列表与分页、楼中楼 v2 优先 / v1 兜底、
  点赞端点与「`code=200` 不代表成功」）、`tests/test_keys.py` +8
  （评论页新按键接线）、`tests/test_terminal.py` +5（快捷栏整栏隐藏 / 回收一行）、
  `tests/test_architecture.py` +1（`ui/comment.py` 导出名单）。
### 文档

- `AGENTS.md`：pytest 用例数同步（810 → 812）、新增两条坑（版权年份不是「当前年份」、
  about 页的祝福语必须过 `t()`）。
- `README.md` / `README_EN.md`：about 页的新年祝福说明、版权年份 `2026-2027`；
  `NOTICE`：版权年份同步。

- `AGENTS.md`：架构图里的 `ncm_player.api` 一层删除、新增 `metacache.py`、
  端点与数据模型、测试用例数同步。
- `README.md` / `README_EN.md`：用例数同步。
- `Handoff Documents/SHARKWAVE-1.0.9-已知问题清单.md`：P3-27 ~ P3-31 标记已修，
  新登记 P3-32 ~ P3-34。

- `README.md` / `README_EN.md`：评论页用法（条目光标 / `s` / `v` / `i` / `c` / `l`）、
  快捷键栏放不下时整栏隐藏、命令一览同步。
- `AGENTS.md`：评论页的**条目级光标**规矩、v2 主列表与楼中楼端点、
  快捷栏整栏隐藏的判定规则、测试用例数同步。
- `Handoff Documents/SHARKWAVE-1.0.9-已知问题清单.md`：
  P3-27 ~ P3-31 标记已修，**新登记 P3-35 ~ P3-37**。

---

## v1.0.8

> 本节记录 v1.0.7 发布之后的全部改动。版本号已在 `ncm_player/version.py`
> （版本号的**唯一真值来源**）升到 `1.0.8`。
>
> 本轮共 **2 轮**代码改动：**1 条功能改进**（`info` 页新增歌曲发布日期、
> bpm、曲风与播放次数）、**1 处构建修复**（打包命令收敛为一份，
> 并修掉本地指令集检查的假绿灯），外加本节的文档同步。
> 全部改动**有测试钉住**（pytest **686 passed + 5 skipped**，共 **691 项**）。
> 离线自检 `--selftest` 仍为 **17 项**。

### 功能

- **`info` 页新增四个字段：歌曲发布日期 / bpm / 曲风 / 播放次数**：
  默认 `info` 按**固定顺序**显示这八项 ——
  **歌名、作者、所属专辑、时长、歌曲发布日期、bpm、曲风、播放次数**，
  其中**歌名 / 作者 / 所属专辑用三种不同的主题颜色**区分
  （`heading` / `accent` / `label`，在全部 11 套主题里两两不同）。
  `info --all` 在这八项之外再显示语种、推荐标签、首次收听、歌曲 ID、MV、
  播放内核、音量、播放模式与进度等完整信息。

  这四个字段**不在搜索结果里** —— 搜索结果只有歌名、歌手、专辑与时长，
  所以要另外查两个接口：发布日期来自 `/api/v3/song/detail` 的 `publishTime`，
  bpm / 曲风 / 语种 / 推荐标签 / 播放次数来自网易云「歌曲详情」页
  （`/api/song/play/about/block/page`）。**接口没给的字段显示 `--`**，
  拿不到就拿不到，不转圈、不报错（单次请求超时 8 秒、不重试）。

- **发布日期缺失时回退到专辑日期并标注**：部分歌曲没有首发时间，
  这时日期取**所属专辑的发行时间**，并在后面标注「（专辑日期）」——
  专辑的发行时间可能是重录版本，直接当成歌曲首发日期会误导人。

- **播放次数取自网易云「回忆坐标」**：网易云**没有对外公开全站播放量**，
  唯一能拿到的播放次数是**当前账号自己的累计播放次数**
  （`musicTotalPlayDto.playCount`），未登录或没听过时显示 `--`。

### 修复

- **打包命令收敛为一份**（P3-26）：`tools/build_exe.py` 抽出纯函数
  `pyinstaller_args()` 作为打包参数的**唯一真值来源**，
  `.github/workflows/release.yml` 的三档打包步骤（Linux / macOS / Windows 注释态）
  全部改为调用该脚本，删掉了内联的第二份 PyInstaller 命令
  —— 两份命令迟早会漂移。新增 `tests/test_packaging.py`（16 条）：
  参数只许出现在 `tools/build_exe.py`、CI 必须调脚本、参数值必须对。

- **本地指令集检查曾是假绿灯**：旧流程是「先删掉 venv，再去查指令集」，
  而检查脚本要 import 只装在 venv 里的 PyInstaller —— venv 一删就必然失败，
  失败又被当成「跳过检查」。现在改成**用 venv 的解释器起子进程去查**，
  并且**在删 venv 之前查**，不通过就**非零退出**。
  顺带修：Windows 档不加 `--strip`、venv 缺 PyInstaller 时补装。

### 变更

- **专辑发行日期的时区修正**：网易云的 `publishTime` 是**北京时间零点**
  对应的时间戳，旧代码用 `time.localtime` 换算 —— 用户机器不在 UTC+8 时，
  显示的日期会差一天。现在统一按 **UTC+8** 换算（`models.format_publish_date`），
  无论用户在哪个时区，看到的日期都一样。

### 测试

- 新增 `tests/test_info.py`（**17 条**）：日期换算、字段解析、
  专辑日期回退与标注、接口全挂时不抛异常、结构对不上时不崩、
  八项字段的固定顺序、缺字段显示 `--`、`--all` 的额外字段、
  三种颜色互不相同、未知参数被拒、总时限不会让人干等。

### 文档

- `AGENTS.md`：无参命令列表（15 → 14，`info` 不再无参）、
  命令一览的用法（`info [--all]`）、端点清单、数据模型、测试用例数同步。
- `README.md` / `README_EN.md`：命令表与用例数同步。

## v1.0.7

> 本节记录 v1.0.6 发布之后的全部改动。版本号已在 `ncm_player/version.py`
> （版本号的**唯一真值来源**）升到 `1.0.7`。
>
> 本轮共 **6 轮**代码改动：3 条功能改进（conhost 守卫、音量符号、
> 按 `l` 加载更多）、1 条改进（主题描述多语言）、**7 个问题修复**
> （Windows 上的 `Ctrl-Space`、国际号码国家码、启动读账号、短信登录提示、
> 两个死方法、输入光标反显），外加若干次 README 修订与本节的文档同步。
> 全部改动**有测试钉住**（pytest **654 passed + 4 skipped**，共 **658 项**），
> 并逐条做过**反向验证**（把修复拿掉，新测试必须红）。
> 离线自检 `--selftest` 共 **17 项**。

### 功能

- **Windows 上拒绝在 conhost 中启动，并提供 `--conhost` 强制启动开关**：
  本程序是**重绘型 TUI**（备用屏幕 + 光标定位 + 盒绘边框 + 东亚宽字符），
  在 **conhost**（`cmd.exe` / 传统 PowerShell 的控制台宿主）上渲染会有很大的问题
  —— 光标定位不准、宽字符占位错位、备用屏幕行为不同、滚动区处理不一致。
  现在检测到 conhost 就**直接拒绝启动**（连界面都不渲染），提示用户安装
  **Windows Terminal**；确实要用 conhost 的可以加 `--conhost` 强制启动，
  但会先显示一条醒目警告，**用 conhost 时遇到的任何错误不提供任何支持**。
  判定**只看环境变量**（`WT_SESSION` / `TERM_PROGRAM` …），
  因此 mintty（Git Bash）与 VS Code 集成终端不受影响；
  `--plain` 与非 TTY 故意放行（管道 / 脚本 / 自检不渲染界面）。
  新增 `ncm_player/winhost.py` 与 `tests/test_winhost.py`（8 条）。

- **音量快捷键同时注册 `-` `_` `=` `+` 四个符号**：
  没有小键盘时 `+` 要按住 shift 才能打出来，只注册 `+` 意味着
  很多键盘根本按不出这个快捷键。现在四个符号都能直接按。
  这四个符号**仍然不能作为命令的开头**（输入行为空时才生效），
  所以照样能在命令里打 `+` / `-`。

- **移除 `more` 命令，搜索结果页按 `l` 加载更多**：
  评论页早就是按 `l` 加载更多了，同一个程序里两套做法不一致。
  现在 `more`（别名 `nextpage`）**不再是命令**（命令表里彻底没有它），
  搜索结果页按 `l` 加载更多 —— 不用记命令名。
  加载是**追加**：新的一页接在旧列表后面，**序号连续**，
  `play <序号>` 能播到刚加载出来的那几首（以前的 `more` 是**替换**，序号从头开始）。
  想直接跳到第 N 页仍然可以用 `search <关键词> -p <页码>`。

- **主题描述去 emoji 并支持多语言显示**：
  主题 JSON 里的描述原来带 emoji，在不支持的终端里会显示成乱码方块。
  现在描述走 `t()`，随界面语言切换；主题文件里的描述字段也支持多语言写法。

### 修复

- **Windows 上 `Ctrl-Space`（播放 / 暂停）无效**：
  MSVCRT 在读特殊键时会**跳过修饰键的 keydown 事件**，
  于是 `Ctrl-Space` 的 `'\x00'` 前缀被当成了方向键那一类的前缀，
  程序把**下一个按键**当成了扫描码吃掉 —— 按一次 `Ctrl-Space` 会「吃掉」后面一个键。
  现在读键层会跳过修饰键记录、只取真正的目标键，并用虚拟键码白名单
  区分「方向键」与「Ctrl-Space」。`tests/test_keys.py` 新增 **5 条**。

- **启动时读账号失败不再被静默吞掉（P3-21）**：
  以前 `app.py::_load_profile_quiet()` 写的是 `except Exception: pass` ——
  失败被吞掉，`app.user` 一直为空，**界面上一个字都没有**。
  现在启动时读取失败**必须让用户看见**：网络故障 / 凭证失效 / 其它异常分别说清楚，
  并给出「不必重新登录」或「怎么重新登录」的提示；
  没登录时启动也会有一行「未登录：可执行 login qr …」。
  登录成功后的那次读取保持安静，不刷屏。

- **短信登录遇网络故障时不再说「登录失败」（P3-22）**：
  前半截「登录失败」会把人往「验证码打错了 / 号码不对」上引，
  真相（网络）只占后半截。现在前半截改成**「网络故障」**，
  措辞与 P3-20 的凭证校验拉齐；发验证码那一步同理。

- **`login sms +852…` 走程序内输入验证码时国家码不再丢（P3-24）**：
  那条路上 `do_sms_login()` 收不到 `country`，退回默认的 `86` ——
  国际号码被当成中国大陆号码提交，登不进去。
  （命令行直接带验证码的那条路本来就是对的，大陆号码也不受影响。）

- **输入光标的反显**终于生效了（P3-25）：
  `Theme._ATTRS` 里**没有** `reverse`（SGR 7），于是 `paint(at, "reverse")`
  原样返回字符 —— **光标跟旁边的字长得一模一样，等于没画**。
  现在补上了 `"reverse": "7"`；光标落在行尾（命令行还是空的）时**反显一个空格**，
  任何时候都看得见。

- **删掉两个没人调用的音源方法（P3-23）**：
  `providers/netease.py::login_status()` 与 `recommend_playlists()` 全项目零调用、
  也不在 `MusicProvider` 接口里 —— 纯负担。
  同时**补了一条扫描防复发**：音源实现里「不在接口里、又没人调用」的公有方法一律报错
  （原来那条死代码扫描只看模块级私有字典常量，扫不到公有方法）。

### 已知问题（**本轮只记录、未修**）

详见 `SharkWave Documents/Handoff Documents/SHARKWAVE-1.0.7-已知问题清单.md`：

| 编号 | 一句话 |
| --- | --- |
| **P3-26** | **CI 的打包命令与 `tools/build_exe.py` 是两份**，参数各写各的 —— v1.0.6 的 Linux 构建就因为 CI 那份漏了 `--add-data` 而挂了（已修，但**没根治**）。根治办法：让 CI 直接调 `tools/build_exe.py` |

## v1.0.6

> 本节记录 v1.0.5 发布之后的全部改动。版本号已在 `ncm_player/version.py`
> （版本号的**唯一真值来源**）升到 `1.0.6`。
>
> 本轮共 **11 轮**改动：4 条功能改进、6 个问题修复（P3-16 ~ P3-20 与
> **Linux 构建冒烟测试崩溃**）、1 轮纯重构、一次**主题系统重做**，
> 以及一轮**打包修复**。
> 全部改动**有测试钉住**（pytest **598 passed + 5 skipped**），并逐条做过**反向验证**
> （把修复拿掉，新测试必须红）。
> 离线自检 `--selftest` 共 **17 项**。

### 功能

- **`add` 无参时默认添加当前正在播放的歌曲**：
  以前 `add` 必须带序号或歌曲 ID，忘记参数就得到一句「请指定序号」。
  现在不带参数时**默认选中当前正在播放的那首**（`commands/discover.py`）。

- **浏览页 / 评论页的上下键改为「滚一行」，回填历史改用 `Ctrl-P` / `Ctrl-N`**：
  以前在全屏浏览视图里按 `↑` / `↓` 会**直接退出浏览**并回填历史命令 ——
  想在长输出里翻两行都得先退出浏览，行为很别扭。
  现在 `↑` / `↓` 在浏览页与评论页里**滚一行**，`PgUp` / `PgDn` / 空格照旧翻页；
  回填历史命令改用 `Ctrl-P` / `Ctrl-N`（**在浏览页内同样有效**）。

- **`about` 页输出末端增加一行标红的版权行**：
  版权声明原来混在普通文本里容易被划过去，现在单独一行并**标红**
  （新的语义角色 `copyright`；默认主题下与旧版的 `red` 渲染逐字节一致）。

- **主页面底部新增快捷键栏（P3-19）**：
  注册并展示 `Ctrl-S`（搜索）、`Ctrl-Space`（播放 / 暂停）、`F3`（上一首）、
  `F4`（下一首）、`+` / `-`（音量，**仅在输入行为空时生效**）。
  主页面底部因此变成两行：命令行（倒数第二行）+ 快捷键栏（最后一行），
  光标仍落在命令行那行。

### 修复

- **窄终端下提示行按优先级整段折叠（P3-16）**：
  全屏视图底部的按键提示行太长时以前是**从右边硬切**，结果最该看见的
  「怎么退出」恰好被切掉。现在按**优先级整段丢弃**（优先级 0 =「怎么退出」必留），
  新增 `textwidth.fold_segments()`。

- **窄屏极简模式下进度条后面不再显示数字（P3-17）**：
  那个位置挂的其实是**音量**（常量），看着像卡在 100% 的进度条。

- **非简体中文界面下 help 页面不再显示中文别名（P3-18）**：
  别名是**不过 `t()` 的固定字面量**，翻译过的界面里混着简体原文就是「半截中文」。
  本条**只影响展示**：中文别名在任何语言下**照常可用**，Tab 补全也没动。

- **登录验证处区分「网络故障」与「凭证无效」（P3-20）**：
  以前一次 `except Exception` 把「网络压根没通」压成了「凭证无效」，
  用户被诱导**反复重新登录**。现在传输层失败有**自己的异常类型**
  （`client.NetworkError`，是 `ApiError` 的子类），界面明确区分两者；
  扫码登录遇网络抖动会**继续轮询**而不是「扫码登录中断」。

- **Linux 预编译版的构建冒烟测试崩溃（打包修复）**：
  v1.0.6 的 CI 在 Linux 上打包后跑 `./sharkwave --selftest`，结果**挂了**：

  ```
  [ERROR] QR code generation and rendering：AttributeError: 'NoneType' object has no attribute 'group'
  Self-test finished: 15 passed, 1 failed
  ```

  根因有**两层**，缺一不可：

  1. **CI 的打包命令没带 `--add-data`** —— 主题 JSON 没进产物。
     运行时主题目录整个找不到，于是**回退到代码里保留的基础单色主题**：
     程序照常启动，只是**没有颜色** —— 这件事本身是**静默**的，
     没有报错、没有日志，CI 与用户都不会立刻发现。
  2. **单色主题下二维码渲染器自相矛盾** —— 它先按「有颜色」把二维码画出来，
     回头又按「没颜色」把颜色序列剥掉，剩下的是**扫不出来**的半块字符。
     自检里那条 `assert` 恰好因为打包用了 `--optimize 2` 被**整条删掉**，
     于是错误以 `AttributeError` 的形式冒出来，而不是一句人话。

  修复：

  * `.github/workflows/release.yml` 的 Linux / macOS 打包命令补上
    `--add-data "$PWD/ncm_player/theme:ncm_player/theme"`（Windows 档的注释块也补了），
    源路径写**绝对路径** —— PyInstaller 把相对路径按「spec 所在目录」解析，
    写相对路径会直接报 `Unable to find ...`；
  * `theme.Theme.enabled` 改为先解析主题再判断：以前它读的是「还没解析」的空值，
    同一个对象前后会给出**两个不同的答案**（先 True 后 False）；
  * `qrcode.render.qr_terminal_lines()` 只认**一份**主题，
    单色 / 浅色主题**直接放弃渲染**（返回 None，退回打印登录链接），
    不再画完再剥色；
  * `selftest.py` 里的 `assert` 全部换成显式抛错的 `_check()` ——
    打包的 `--optimize 2` 会删掉 `assert`，自检不能因此变成「什么都查不出来」；
  * 自检新增一项「主题文件可加载」：主题没进产物时**当场报出来**，
    不再等二维码那一项用一句 `AttributeError` 替它说话。

  已用**真实 PyInstaller 打包**验证：修好的产物 `--selftest` **17 项全过**；
  拿旧代码 + 旧打包命令复现，**逐字复现** CI 上那条
  `AttributeError: 'NoneType' object has no attribute 'group'`（15 passed / 1 failed）。

### 纯重构（**接口与行为一字未变**）

- **`cmd_download` / `cmd_login` 按功能拆成小函数**：
  两条命令原本都是上百行的大函数。拆分后
  `commands/download.py` 拆出 7 个、`commands/account.py` 拆出 6 个
  （含国家码常量 `_LOGIN_COUNTRY_CODES`）。
  验证方式是**行为等价对照**：拿旧版源码在两份副本里跑**同一组 45 组输入**，
  比对「界面文案 + 后台任务名 + 接口调用」→ 输出**逐字节相同**。
  新文件 `tests/test_command_split.py`（20 条）里含「命令不许再变胖」的防回退断言。

### 重做

- **主题系统重做 —— 主题从「代码里写死的两套配色」变成「JSON 主题文件」**：
  - 主题列表的**唯一来源**是 `ncm_player/theme/` 目录 —— 代码里不再有任何
    硬编码的主题表（`tests/test_theme.py` 用 AST 扫描盯着）；
  - 界面代码不再直接说「用黄色画」，改喊**语义角色**
    （`text` / `muted` / `border` / `error` / `success` … 共 **16 个必需角色**
    + 5 个选填角色），颜色由主题文件决定；
  - 颜色值三种写法：`#RRGGBB`（真彩）/ `#RGB` / `ansi:N`（16 色槽位）/ `none`；
    终端不支持真彩时按主题自带的 `palette` 找**色距最近**的槽位降级；
  - 内置 **11 套主题**：`color`（默认，渲染与旧版**逐字节一致**）、
    `mono`（单色，不着色）+ 9 套新配色
    （`amethyst` `ember` `foundry` `hearth` `marlin` `nebula` `slate` `solar`
    `sorbet`（浅色））；
  - 新命令 `theme`（列出 / 切换）；浅色主题下二维码自动改用登录链接；
  - **容错**：坏 JSON 只**跳过**不连累别人；用户选的主题丢失或损坏 →
    **自动回退到代码级基础单色主题**并给一行警告，**程序照常启动**；
  - 新增 `ncm_player/theme/THEME_DEV.md` —— **主题开发说明**
    （格式 / 角色表 / 降级规则 / 限制 / 校验清单），**加主题不需要改任何代码**；
  - 打包：`pyproject.toml` 增加 `ncm_player.theme` 包与 package-data，
    `tools/build_exe.py` 增加 `--add-data` 把主题目录带进产物。

### 已知问题（**本轮只记录、未修**）

详见 `SharkWave Documents/Handoff Documents/SHARKWAVE-1.0.6-已知问题清单.md`：

| 编号 | 一句话 |
| --- | --- |
| **P3-21** | 启动时读账号失败被**静默吞掉**（`app.user` 一直为空，界面上一个字都没有） |
| **P3-22** | 短信登录遇网络故障时，提示前半截仍写「登录失败」 |
| **P3-23** | `providers/netease.py::login_status()` 是死代码（CI 扫不到） |
| **P3-24** | `login sms +852…` 走程序内输入验证码那条路时**国家码丢了** |
| **P3-25** | 输入光标的**反显**一直没生效（`reverse` / SGR 7 属性缺失） |
| **P3-26** | **CI 的打包命令与 `tools/build_exe.py` 是两份**，参数各写各的 —— v1.0.6 的 Linux 构建就因为 CI 那份漏了 `--add-data` 而挂了（已修，但**没根治**）。根治办法：让 CI 直接调 `tools/build_exe.py` |

## v1.0.5

> 本节记录 v1.0.4 发布之后的全部改动。版本号已在 `ncm_player/version.py`
> （版本号的**唯一真值来源**）升到 `1.0.5`。
>
> 本轮共修 **8 个问题**（P2-7 / P2-8 / P2-10 / P2-11 / P2-13 / P2-16 / P3-14 / P3-15），
> 全部**有测试钉住**，并逐条做过**反向验证**（把修复拿掉，新测试必须红）。

### 修复

- **Ctrl-B 快捷键在所有平台都无效（P2-16）**：
  README 从初始提交起就在宣传「`Ctrl-B` 打开列表栏」，但 `keys.py` 的 `_CTRL_KEYS`
  映射表**缺 `2: "ctrl-b"`** —— `0x02` 不在表里、又 `< 0x20`，于是被
  「其它控制字符静默丢弃」的分支吞掉，压根不产生按键事件；
  `ui/terminal.py` 的四处 `ctrl-b` 处理因此是**永远进不去的死代码**。
  这是**所有平台共有**的解析层缺口（Linux/macOS 走 `os.read()`、Windows 走
  `msvcrt.getwch()`，两边最终都汇到同一个 `keys.parse_input()`，Ctrl-B 的字节值都是 `0x02`）。
  修法：`_CTRL_KEYS` 补一行 `2: "ctrl-b"`，并补一条**交叉断言测试**
  （UI 引用的键名 ⊆ 解析层能产出的键名）—— 此前 23 项按键测试**没有任何一项
  断言 Ctrl 映射表**，这正是该缺陷逃过 CI 的原因。

- **裸 `help` 的命令一览与命令注册表漂移（P2-7）**：
  `commands/help.py` 里那张**手抄的**分组表早就和注册表对不上了：
  **漏了** `help` / `more` / `provider` 三条已注册的命令，
  **多写了** `"n"`（其实是 `next` 的别名）和 `"quit"`（压根没注册）。
  以前渲染时那句 `if not fn or name in seen: continue` 会把多出来的条目**悄悄吞掉** ——
  界面上看不出任何异常，所以它能一路活到 v1.0.4。
  修法：分组表只负责「归组」和「顺序」，**内容以注册表为准** ——
  没注册的条目忽略；注册表里有而表里没写的命令自动落到末尾的「其它命令」组
  （新增命令**绝不静默消失**）。另加一条更狠的断言强制每条命令都被**手工归过组**。

- **输出区裁剪时不同步浏览视口下标（P2-8）**：
  输出缓冲超过 600 行会从头裁剪，而 `browse_offset` / `browse_pending` 是
  `messages` 的**裸下标** —— 以前不跟着挪，浏览视口会跳到错位置，
  `browse_pending` 甚至指向**已被删掉**的行号。
  修法：新增 `app._dropped_lines` 累计被裁掉的行数，`_trim_messages()` 一处
  同时修正两个下标；顺带修正「本次输出行数」的统计口径 ——
  **被裁掉的行也算本次输出**，否则长命令会被算短了、该进浏览模式时没进。

- **退出词表写了两份，且内容不一致（P2-10）**：
  `app.py` 有一份（`quit` / `exit` / `q` / `bye`），
  `ui/terminal.py` 另抄了一份 —— **少了 `bye`**。两份真相迟早分叉。
  修法：退出词只保留 **`app.EXIT_WORDS`** 一处，终端层不再自己判断退出词；
  `tests/test_app.py` 用 AST 扫描盯着「全项目只允许有一份退出词表字面量」。

- **命令层直接改引擎私有成员（P2-11）**：
  `commands/` 把 `engine._init_backend()` / `engine._url_cache` / `engine._op_lock` /
  `engine._file_fallback` 当公共 API 用 —— 引擎一重构就断。
  修法：引擎把这些收成**公开方法**（`reload_backend()` / `clear_url_cache()` /
  `cached_url(id)` / `file_fallback` / `clear_queue()`），
  `tests/test_architecture.py` 用 AST 扫描盯着「命令层不许出现 `engine._xxx`」。

- **`ui/` → `commands/` 反向导入 3 处（P2-13）**：
  依赖方向必须是单向的（`app → commands`），而 `ui/terminal.py` 与
  `qrcode/render.py` 直接 import 了 `commands/` —— 三处例外：
  终端层拿评论页逻辑与命令表、二维码拿 `out_width`。
  修法：评论页的三个函数下沉到 **`ui/comment.py`**（命令层与 UI 层都从那里取），
  `out_width()` 挪到 **`textwidth.py`**（`commands/` 与 `qrcode/` 都能用），
  Tab 补全需要的命令表通过 **`Application.command_candidates()` /
  `resolve_command()`** 拿 —— **UI 不许直接 import `commands.registry`**。
  现在这条规矩**零例外**，并由 `tests/test_architecture.py` 扫描盯着。

- **两处死代码（P3-14）**：
  `commands/registry.py` 的 `_KIND_ALIAS`（15 条别名表）与 `app.py` 的
  `app._main_lock`（一把没人用的 `RLock`）**定义后从未被引用** ——
  它们看起来像在用，实际上纯是负担（读者会以为有别名映射、有锁在保护什么）。
  修法：删掉。真正在用的 `_KIND_CN`（被 `commands/search.py` 用着）与
  `_jobs_lock` **保持不动**。

- **测试产物（尤其是凭证）会落进仓库（P3-15）**：
  `tests/test_legacy_tools.py` 在 `NCM_CONFIG_DIR` 未设时，把子进程的配置目录
  默认指向**仓库内**的 `ROOT/.pytest-cache/config` —— 而配置目录里可能写着
  `cookies.txt`（**真实登录凭证**）；`.gitignore` 里又**没有** `.pytest-cache` 这一条
  （`.mypy_cache` / `.ruff_cache` 只是靠工具自带的内部 `.gitignore` 才被忽略的）。
  修法：默认改成 **`tempfile.mkdtemp()`**（仓库外），
  `.gitignore` 补上 `.pytest-cache/` 与 `.pytest_cache/` **两种拼写** ——
  **两道保险**：一道让它不产生，一道让它进不去。

### 变更

- **依赖方向单向**：`ui/` 与 `qrcode/` **不再** import `commands/`（P2-13）；
- **引擎公开 API**：新增 `reload_backend()` / `clear_url_cache()` / `cached_url(id)` /
  `file_fallback` / `clear_queue()`（P2-11）；
- **应用层公开 API**：新增 `resolve_command()` / `command_candidates()`（P2-13）、
  `EXIT_WORDS` 常量（P2-10）；
- **新增模块**：`ncm_player/ui/comment.py`（评论页逻辑）；
- **`out_width()` 搬家**：从 `commands/helpers.py` 挪到 `textwidth.py`（P2-13）；
- **i18n 消息目录 889 → 890 条**：新增兜底组标题「其它命令」，
  另有一处占位符名随源码表达式同步改名（`if_eng__file_fallback_else` →
  `if_eng_file_fallback_else`）。en / zh_TW 同步，缺 0 多 0。

### 测试

- pytest **401 → 449 项**（+48）：`tests/` 由 18 个文件增至 **22 个**，
  新增 `test_help.py`（7）、`test_app.py`（17）、`test_architecture.py`（7）、
  `test_repo_hygiene.py`（9）；
- 无加密加速后端时通常为 **445 passed + 4 skipped**；
- `--selftest` 仍是 **16 项**；
- 每一条修复都做过**反向验证**：把修复改回去，对应的新测试必须红。

### 文档

- **AGENTS.md**：§0 速览的代码规模（15957 → 16093 行 / 62 → 63 个模块）与
  用例数（401 → 449）；§1 项目结构补 `ui/comment.py` 与 4 个新测试文件；
  §1.1 依赖方向改成「**零例外**」；§6 i18n 目录数 889 → 890；
  §8.3 删掉「`ctrl-b` 目前产不出来」的警告，改成「已修」；
  §10.2 pytest 行数同步并补 4 行新测试的说明；
  §11「已知坑清单」里 P2-7 / P2-16 / P3-14 / P3-15 四行改写为「已修」，
  P2-8 / P2-10 / P2-11 / P2-13 四行补上修法；
- **AGENTS.md §14 新增「工作流程与 commit 文档规范」**：明确「改动先写 commit 文档、
  所有代码改动做完后才统一同步 README / CHANGELOG / AGENTS」，
  并规定**每份 commit 文档的最后一节必须直接给出 `commit -m` 与涉及文件**；
- **CHANGELOG.md**：新增本节；
- **README.md / README_EN.md**：Ctrl-B 的承诺现在**是真的**了，无需改动宣传文案。

### 仍未修（留待后续）

| 编号 | 等级 | 一句话 |
| --- | --- | --- |
| P2-9 | P2 | `app.busy` 被写了 26 处，`ui/` 下零处读取 —— 用户看不到「正在做什么」 |
| P2-12 | P2 | `render.py` 里局部变量 `t` 遮蔽了 i18n 的 `t()` |

> 另有若干**观感 / 架构**类 backlog：命令一览里 `{left:<14}` 按**字符数**补齐，
> 而中文别名在 CJK 终端占 **2 列** —— `stop/停止`、`login/登录` 这几行的简介会**错位**；
> mpv 排除出 Windows 候选池 · 解密阈值 8MB→64MB · VT 失败兜底 · `api.py` 垫片去留。
>
> 发布面：两个预发布 Release（v1.0.4-Pre-Release / -2）仍挂着 Windows 包，
> 待项目方决定处置。

## v1.0.4

> v1.0.4 Pre-Release 1 / 2 的内容全部并入本节。

### 修复

- **Windows 上上下键仍然找不回历史命令 —— 方向键的扫描码被读键线程丢掉了**：
  v1.0.3.1 修的是「全屏浏览把上下键吃掉」（那是所有平台都有的问题），
  但 Windows 上症状依旧：上下键按下去毫无反应。
  根因在 Windows 特有的按键读取路径：MSVCRT 读方向键时**先**返回 `'\x00'`
  或 `'\xe0'`，**扫描码由下一次 `getwch()` 给出** —— 而扫描码是缓存在
  MSVCRT **内部**的，并不排在控制台输入队列里，所以 `msvcrt.kbhit()`
  根本看不到它。原来的读法在拿到前缀字节之后，又用 `kbhit()` 判断
  「还有没有下一个字符」，判定没有就 `break` —— 扫描码连同整个方向键
  被丢掉，按键事件压根到不了上层，上下键自然什么也不会发生。
  现在：
  - 拿到前缀字节后**无条件**把扫描码读出来（MSVCRT 契约保证下一个
    `getwch()` 立刻返回，不会阻塞）；
  - 判断「输入缓冲区里还有没有键」不再用 `msvcrt.kbhit()`，改成自己
    `Peek` 控制台输入记录：只要还有 `KEY_EVENT`（`bKeyDown`）就算有键 ——
    有 CRT 实现的 `kbhit()` 只统计「带 ASCII 字符」的事件，而方向键的
    `UnicodeChar` 是 0，会被整条漏掉；
  - 没收录的扫描码不再塞空串（空串等于静默吞键，排障时看不到任何线索），
    改成 `NCM_DEBUG=1` 时打印出来；
  - 顺带修掉 `GetStdHandle` 没有设置 `restype` 的问题（64 位下句柄会被
    截断，`ENABLE_VIRTUAL_TERMINAL_PROCESSING` 可能开不起来）。
  Windows 源码运行与打包运行走的是同一条读键路径，两边同时修好。

- **Linux 打包版登录报 SSL 证书校验失败（源码版正常）**：
  现象是打包出来的 Linux 程序一登录就报
  `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain`，
  而同一台机器上源码运行完全正常。
  根因在打包：PyInstaller 会把**构建容器里的 libcrypto** 一起打进产物，
  而 libcrypto 找根证书靠的是**编译期写死**的默认路径（Debian 是
  `/usr/lib/ssl/certs`）加上同一份 `openssl.cnf` —— 这两样打包时都不会
  被带上。到了用户机器上（发行版不同：Fedora 是 `/etc/pki/tls/certs`、
  Arch 只有 `/etc/ssl/certs`）默认路径落空，一个根证书都加载不到，
  证书校验必然失败；源码版用的是系统 libcrypto，所以没事。
  现在：
  - 新增 `client.build_ssl_context()`：在标准默认上下文
    （`ssl.create_default_context()`，会读 `SSL_CERT_FILE` / `SSL_CERT_DIR`）
    之外，把常见发行版的 CA 证书包路径**显式再加载一遍**，
    让打包版和源码版信任同一份根证书；
  - `opener` 改用 `HTTPSHandler(context=...)` 带上这个上下文；
  - **证书校验与主机名校验一律保持开启** —— 绝不降级成「不校验」，
    那等于把登录凭证送给中间人；
  - 证书校验失败时不再无谓重试（重试没有意义），直接给出可操作的提示：
    若系统缺少受信任的根证书，可用环境变量 `SSL_CERT_FILE` 指定
    CA 证书包路径后重试。

### 变更

- **Windows 构建暂时下线**（v1.0.4 起 `release.yml` 不再构建/发布
  Windows 产物）：v1.0.4 发版时方向键的修复**尚未在 Windows 真机上验证**，
  先不发布，免得用户拿到一个「上下键不能用」的包。
  **Windows 相关的代码与脚本全部保留**：
  - `ncm_player/ui/winconsole.py`（Windows 控制台适配）照常维护；
  - `tools/build_exe.py`（打包脚本）不动；
  - `release.yml` 里 Windows 那一档矩阵与三个 Windows 步骤
    **以注释原样保留**，恢复构建时去掉注释即可。

  Windows 用户暂时改用源码运行（`git clone` 后 `python main.py`），
  功能与源码版一致。

  > **后续（2026-12-11）**：方向键、排版、语言识别均已在 Windows 真机验证通过
  > （见本节末尾「真机验证」），下线的前置条件已经消除 ——
  > Windows 档随时可以恢复构建（去掉 `release.yml` 里的注释即可）。

### 测试

- **新增 `tests/test_client.py`（5 项）**：钉住 SSL 上下文 ——
  把 `SSL_CERT_FILE` / `SSL_CERT_DIR` 指到不存在的路径来模拟打包版的处境，
  此时 `ssl.create_default_context()` 一张根证书都加载不到，
  而 `build_ssl_context()` 仍能从系统路径加载到根证书；
  另外钉住「证书校验与主机名校验必须都是开的」、
  「客户端必须使用显式构造的 SSL 上下文」、
  「证书校验失败要给出含 `SSL_CERT_FILE` 的可操作提示且不重试」。
- **`tests/test_keys.py` 新增 5 项**：钉住 Windows 方向键 ——
  用一个「扫描码缓存在 CRT 内部、`kbhit()` 看不到」的假 msvcrt
  模拟真实 MSVCRT，断言上/下方向键分别还原成 `up` / `down` 按键事件；
  另外钉住「未收录的扫描码被丢弃而不是塞空串」与「普通字符不受影响」，
  以及 `INPUT_RECORD` / `KEY_EVENT_RECORD` 的内存布局必须与 Windows SDK
  一致（字段用定宽 ctypes 类型，不能用 `wintypes.BOOL` / `DWORD` ——
  它们在 LP64 平台上宽度不同，偏移会对不上）。
  pytest 用例总数从 391 增加到 **401**（无加速后端时 397 passed + 4 skipped）。

### 文档

- **CHANGELOG 与两个 README 同步本轮改动**：README.md / README_EN.md 的
  版本号改为 `v1.0.4`，下载表里去掉 Windows 预编译包并说明
  「Windows 暂时只提供源码运行」，另外补充打包版遇到 SSL 证书校验失败时
  可以用 `SSL_CERT_FILE` 指定 CA 证书包。
- **`release.yml` 的 Release 页面模板同步**：下载表去掉 Windows 一行、
  删掉 Windows 解压运行小节、系统要求里去掉 Windows 那条，
  改为一句「Windows 预编译包暂时不再发布，请用源码运行」的说明。
- **AGENTS.md 用例数与 i18n 条目数同步**：测试用例 391 → 401，
  i18n 消息条目 888 → 889（新增一条 SSL 错误提示）。

### 真机验证（2026-12-11）

由项目方在真实机器上逐项确认：

**Windows 真机**

- **方向键正常**：上下键可以正常找回历史命令 ——
  v1.0.4 修的「扫描码被读键线程丢弃」已不复现；
- **排版正常**：列表栏与歌词栏排版正常 ——
  v1.0.3.1 修的「歧义宽度字符在 CJK 控制台按 2 列渲染」已不复现；
- **语言识别正常**：界面按系统语言正确显示，不再一律回退英语 ——
  v1.0.3.1 修的「Windows 上 `GetUserDefaultLocaleName()` → `locale.getdefaultlocale()`
  → ANSI 代码页」这条回退链在真实 Windows 上生效。

> 这三项是 Windows 档下线时缺的前置条件，现在都补齐了 ——
> **Windows 档可以随时恢复构建**
> （把 `release.yml` 里注释掉的矩阵行与三个 Windows 步骤去掉注释即可）。

**Linux 真机（打包产物）**

- **登录正常**：v1.0.4 的 `sharkwave-linux-x86_64` 打包产物登录不再报
  「SSL 证书校验失败」—— 本节开头修的「打包版信任库为空」已不复现；
  显式加载系统 CA 证书包的改动在真实发行版上生效。

## v1.0.3.2
>本节即「v1.0.4 Pre-Release 2」一节

### 修复
- 完善了v1.0.4 Pre-Release 1

## v1.0.3.1

> 本节即「v1.0.4 Pre-Release」一节：版本号是唯一的真值来源
> （`ncm_player/version.py`），本轮发布定在 **v1.0.3.1**，
> 标题随之改成与 `version.py` 一致（`tools/check_version.py` 会校验这一点）。

### 修复

- **列表栏 / 歌词栏排版错乱 —— 内容按「面板宽」排版，实际可用宽度要减掉边框**：
  宽屏双栏下「正在播放」与「歌词」两个面板的盒子里，进度条右侧的百分比、
  队列里的时长、专辑名都被截成省略号，上下边框又比内容行少一列，
  右边缘参差不齐；歌词当前行的 `›` 标记与普通行的缩进列数不一致，
  歌词文字一行深一行浅。
  根因有两层：
  ① 盒绘字符（`│─╭╮╰╯`）在 CJK Windows 控制台里占 **2 列**，
     而内容是按**面板总宽**排的，没有减去两条边框占掉的列，
     于是内容比盒子能容纳的宽度多出几列，只能被截断；
  ② 两个边框之间能画横线的列数必须是「边框字符宽」的整数倍，
     否则最后几格画不满，上下边框比内容行窄一列。
  现在：
  - 新增 `render.box_metrics()`，一次性算出「边框字符列宽 / 盒子总列数 /
    内容可用列数」，盒子总宽**向下取整**到能画满的宽度；
  - `build_box()` 的每一行（上边框、内容行、下边框）列数完全一致；
  - `render_player_panel()` / `render_lyric_panel()` 改为按**盒子内部的可用列数**
    排版（歌名与歌手按 2:1 分预算，进度条宽度扣掉时间与百分比的列数），
    百分比与时长不再被挤掉；
  - 歌词的 `›` 标记占位按 `disp_width()` 计算，当前行与普通行的歌词文字
    左对齐到同一列；
  - `progress_bar()` 改为按**字符个数**分配 `█` / `░`（两者列宽相同），
    进度条宽度不再随比例抖动；
  - `adaptive_layout()` 宽屏分支把左栏宽度**向下取整到偶数**，
    两个面板拼起来正好等于终端宽度，中间不多出一道缝。
  另外 `models.Song.row()` 在歌手被截断时整行会少一列，时长列跟着上下错开，
  现在每一行的总列数完全一致（`Playlist` / `Artist` / `Album` 同样补齐）。

- **上下键不能找回历史命令 —— 长输出自动切入的全屏浏览把上下键吃掉了**：
  `app.execute()` 在输出超过 `max(8, 输出区高度 - 2)` 行时会自动切入全屏浏览，
  而浏览视图的 `_handle_browse_event()` 把上下键当成了「上下翻行」，
  输入行同时被隐藏 —— 于是用户一旦执行了输出较长的命令（比如 `search`），
  就再也按不上键找回历史命令，只能重新手打。
  现在上下键（含 `Ctrl-P` / `Ctrl-N`）在**任何界面**下都只做一件事：
  **退出浏览视图并回填历史命令**；浏览视图的翻页改用 `j` / `k`、
  `PgUp` / `PgDn` / 空格、`g` / `G`，状态栏相应地写明「Up/Down 历史」。
  另外补了一个 shell 一样的行为：手输过字符之后历史位置会清零，
  再按上键从最新的一条历史开始，而不是跳到很久以前。

- **评论页退不出输入评论 —— Esc 键从来没生效过**：在评论页按 `i` 进入
  「发表评论」的输入态之后**没有任何办法退出**，界面提示明明写着「Esc 取消」，
  按 Esc 却什么都不会发生。
  根因在按键解析层：`ESC` 字节既是一个独立按键，也是方向键等 CSI 序列
  （`\x1b[A`）的前缀，字节层面分不出来；而解析器此前把**末尾的孤立 ESC
  直接丢掉**。结果是全项目没有任何地方能产生 `esc` 按键事件 ——
  界面里有五处写着「按 esc 退出」（二维码视图 / 评论输入态 / 评论页 /
  输出浏览 / 密码输入），全是死代码。
  现在改成一个明确的协议：解析器遇到**缓冲区末尾的孤立 ESC 不消费它**，
  而是留在「未消费的字节」里；读键线程再等 50 毫秒 —— 这段时间内来了后续
  字节就说明它是某个序列的前缀（拼起来继续解析），没来才判定成用户按下的
  Esc 键。POSIX 端用 `select` 等这 50 毫秒；Windows 端不用等 —— 那边方向键
  是按扫描码**合成**出来的完整 ANSI 串，控制台返回的孤立 `'\x1b'`
  只可能是 Esc 键本身。
  评论页的输入态现在用 Esc 或 Ctrl-C 都能取消；正文里的字母 `q` 仍然
  是正文（不当作「退出」）。

- **Windows 上按 Ctrl-C 不再直接退出整个程序**：Windows 控制台的 Ctrl-C
  此前是在**读键线程**里 `raise KeyboardInterrupt` 抛出去的 —— 线程一死，
  程序也就跟着退出了；想取消一个操作反而把整个程序关掉。
  现在 Ctrl-C 被转成一个普通的 `ctrl-c` 按键事件交给上层处理
  （取消输入 / 清空命令行 / 退出全屏视图），与 POSIX 的行为一致。
  为此 raw 模式现在会清掉控制台的 `ENABLE_PROCESSED_INPUT` ——
  否则 Ctrl-C 由系统截获成 `CTRL_C_EVENT`，根本进不了输入缓冲区，
  也就读不成一个按键（POSIX 的 raw 模式同样清了 `ISIG`，两边行为对齐）。

- **Windows 歌词栏 / 列表栏排版错乱、歌词栏边缘消失**：盒绘边框（`│─╭`）、
  进度条（`█`）、状态图标（`▶`）和省略号（`…`）都是 `East_Asian_Width=A`
  的「歧义宽度」字符 —— 在 CJK 区域的 Windows 控制台里占 **2 列**，
  在 Linux / macOS 和 Windows Terminal 里占 1 列。程序此前一律按 1 列计算，
  于是 Windows 上每行实际宽度是预算的两倍，右栏（歌词栏）被顶出画面。
  现在宽度判定做成统一的 `textwidth.ambiguous_width()`：Windows 按控制台
  代码页自动探测（936 / 54936 / 950 等 CJK 代码页 = 2 列；Windows Terminal
  按自己的 Unicode 宽度表 = 1 列），其它平台默认 1 列，也可以用
  `NCM_AMBIGUOUS_WIDTH=1|2` 强制覆盖。边框、进度条、分隔线都改为按**列数**
  重复字符（`repeat_disp()`），不再写 `"─" * n`，行宽在两种模式下都精确对齐。

- **Windows 上语言永远回退英语**：`detect_locale()` 此前只读
  `LC_ALL` / `LANG` 这类 POSIX 环境变量，而 `cmd.exe` / PowerShell 默认
  不设置它们，于是 Windows 上必定落到默认语言（英语）。现在 Windows 上改走
  系统 API：`GetUserDefaultLocaleName()`（BCP-47，如 `zh-CN`）→
  `locale.getdefaultlocale()` → ANSI 代码页（`936` / `54936` = 简体中文，
  `950` = 繁体中文）。同时补齐了 `zh_SG` / `zh-Hans-*` / `zh-Hant-*` /
  `zh-MO` 等 locale 变体的登记。

- **英文界面下大批命令别名失效**：别名此前写成 `aliases=(t('排行榜'),)`，
  英文界面下会被翻译成 `Charts` / `Play mode` 这类大写开头的文本，
  而 `app.execute()` 会把输入小写化 —— 于是 9 个别名（`Charts` `Account`
  `Browse` `Comments` `Log in` `Log out` `Lyrics` `Recommended` `Space`）
  彻底查不到，`Playlist` / `Play mode` 还会落到错误的命令上。
  别名是「给机器看的」标识，现在一律改成**小写字面量**，注册表统一按小写
  保存，`app.execute()` 与 Tab 补全按小写查找；中文别名（`排行榜`、`歌单`、
  `歌词` …）在任何界面语言下都能用。随之清掉了 17 个只被别名使用的翻译条目
  （消息目录仍是 888/888、缺 0 多 0）。

### 测试

- **新增 `tests/test_keys.py`（19 项）**：钉住按键解析（CSI 序列、跨读边界的
  半个 UTF-8 字符、Ctrl 键、Alt 组合）、ESC 两义性的判定协议、
  Windows 控制台的模式位与 Ctrl-C 行为，以及评论页输入态能被 Esc / Ctrl-C
  取消、正文里的 `q` 不会被误当成退出。
- **新增 `tests/test_textwidth.py` 与 `tests/test_aliases.py`**：
  前者覆盖歧义宽度的 1/2 列切换、Windows 代码页探测，以及边框 / 进度条
  在两种模式下的列宽；后者钉住别名全小写、无空格、指向真实命令，
  并验证英文界面下 `charts` / `account` / `lyrics` 等别名能命中。
  pytest 用例总数从 295 增加到 **361**（无加速后端时 356 passed + 5 skipped）。
- **新增 `tests/test_render.py`（11 项 × 两种歧义宽度）**：钉住排版修复 ——
  盒子里每一行的显示列数完全一致、盒子总宽不超过给定宽度、内容不被截成
  省略号、百分比与时长不被挤掉、歌词当前行与普通行的文字左对齐到同一列、
  双栏布局两个面板拼起来不超出终端宽度、进度条宽度不随比例抖动、
  列表行（`Song.row()`）每行等宽且时长列对齐。
  每个用例都在「歧义宽度 = 1 列」与「= 2 列」两种模式下各跑一遍，
  覆盖 Linux 终端与 CJK Windows 控制台两种真实情况。
- **新增 `tests/test_history.py`（8 项）**：钉住历史命令修复 ——
  提示符下上/下键（及 `Ctrl-P` / `Ctrl-N`）能找回历史命令、
  **浏览视图里的上下键会退出浏览并回填历史**、浏览视图仍然能用
  `j` / `k` 翻行、`g` / `G` 跳首尾、手输字符后历史位置清零。
  pytest 用例总数从 361 增加到 **391**（无加速后端时 387 passed + 4 skipped）。

### 文档

- **AGENTS.md 与代码实际对齐**：本轮之前 AGENTS.md 有多处与代码不符 ——
  目录树漏了 `tests/test_backends.py`、配置项表漏了 `provider`、
  布局阈值写成「≥ ~110 列」实为 96、`KeyEvent.kind` 写成 `"char"`
  实为 `"kind_char"`、别名数写成 60 实为 61、`tools/` 的离线测试脚本数
  写成 5 实为 2 个离线 + 4 个联网、§2.5「中文别名不走 `t()`」与代码相反
  （代码走的是「走 `t()`」，英文界面下有 9 个别名因此失效）——
  已按实测数据逐条改正，并补上了 ESC 两义性的协议说明与两条新的已知坑。
  本轮又补上：别名必须是语言无关的小写字面量、歧义宽度字符必须按列排版、
  `NCM_AMBIGUOUS_WIDTH` 的用法、Windows 上的语言探测路径，以及新的测试
  文件与用例数。
- **README.md / README_EN.md 同步本轮修复**：补充 Windows 自动识别系统语言、
  CJK 控制台字符宽度适配（含 `NCM_AMBIGUOUS_WIDTH`）、语言无关的别名规则，
  并更新测试用例数（295 → 391）。

### 发布

- **重写自动 Release 页面的 body 模板**：`release.yml` 现在给出完整的
  下载表、各平台运行步骤、系统要求、Windows 杀软误报说明、播放内核说明、
  文档与反馈链接；更新日志不再在 workflow 里手写第二份，由
  `generate_release_notes` 自动生成并追加在模板之后（真值仍是 `CHANGELOG.md`）。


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
