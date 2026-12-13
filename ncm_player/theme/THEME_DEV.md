# SharkWave 主题开发说明

本目录（`ncm_player/theme/`）里的 **`*.json` 就是 SharkWave 的主题文件**，
**主题列表的唯一来源就是这个目录** —— 代码里没有任何硬编码的主题表。
把一个合法的 JSON 丢进来，重启（或执行 `theme` 命令）即可使用。

- 目录内的文件：
  - `*.json` —— 主题本体（本文档描述的格式）
  - `THEME_DEV.md` —— 本文档（格式说明 + 角色表 + 开发指引）
  - `spec.py` / `core.py` —— 解析、校验与渲染（**不需要改**就能加主题）

---

## 1. 快速上手

```bash
cp ncm_player/theme/color.json ncm_player/theme/mytheme.json
# 编辑 mytheme.json：改 id、name、以及 roles 里各个角色的颜色
```

```bash
python3 main.py -c "theme mytheme"   # 立刻应用
python3 main.py -c "theme"            # 列出全部可用主题
```

`id` **必须等于文件名主干**（`mytheme.json` → `id` 必须是 `mytheme`），
否则该文件会被判为坏文件并跳过。

---

## 2. 文件格式

```json
{
  "schema": 1,
  "id": "amethyst",
  "name": "Amethyst",
  "description": {
    "zh_CN": "品红与宝蓝",
    "en": "Magenta and royal blue",
    "zh_TW": "品紅與寶藍"
  },
  "author": "SharkWave",
  "version": "1.0",
  "appearance": "dark",
  "mono": false,
  "terminal": {
    "background": "#14121E",
    "surface": "#1C1929"
  },
  "palette": {
    "black": "#14121E", "red": "#FF4FA0", "...": "#000000"
  },
  "roles": {
    "text": "#EDE6F2",
    "heading": "#CDA8E8",
    "...": "#000000"
  }
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `schema` | 否 | 格式版本号，固定 `1` |
| `id` | **是** | 主题标识，**必须等于文件名主干**（`amethyst.json` → `amethyst`） |
| `name` | **是** | 显示名（`theme` 命令里展示的那一行）。**不要用 emoji**（见下） |
| `description` | 否 | 一句话说明。**不要用 emoji**（见下） |
| `author` | 否 | 作者署名 |
| `version` | 否 | 主题版本 |
| `appearance` | 否 | `dark`（默认）/ `light`。浅色主题会提示用户把终端背景调成浅色 |
| `mono` | 否 | `true` = 单色主题：**整个界面不着色**（等价于旧版的 mono 模式） |
| `terminal` | 否 | 给用户的终端配色建议（`background` / `surface`），只用于提示，不参与渲染 |
| `palette` | 否 | ANSI 16 槽位 → hex。**仅在终端不支持真彩时用来做「最近色」降级** |
| `roles` | **是** | 语义角色 → 颜色，详见 §4 |

> `roles` 里出现**不认识的角色名**会被忽略（留给以后扩展用）；
> 但**缺少任何必需角色**（§4）会让整个文件被判为坏文件。

### 2.1 ⚠️ 不要用 emoji

主题名与描述是**直接打在终端里**的文字。终端字体未必装得下 emoji，
缺字体的终端会把它显示成方块（豆腐），观感很差。
因此约定：**主题文件里的 `name` 与 `description` 一律不用 emoji**
（`tests/test_theme.py` 有一条断言盯着这件事）。

### 2.2 多语言写法

`name` 与 `description` 都支持两种写法：

| 写法 | 含义 |
| --- | --- |
| `"Amethyst"` | 纯文本，**所有语言共用** |
| `{"zh_CN": "...", "en": "...", "zh_TW": "..."}` | 每种语言各一条 |

多语言表按当前界面语言取值，取不到时依次退到 **英语 → 简体中文 → 原文**；
`zh_HK` 与 `zh_TW` 共用同一份繁体文案。

> 主题的文案住在 **JSON 数据文件**里，不在源码里，
> 因此它**不进消息目录**（`locale/en.py` / `zh_TW.py` 只放源码里的文案）。
> 想换文案，改 JSON 就行，不用动任何 Python 文件。

---

## 3. 颜色值的写法

角色与调色板的颜色值有三种写法：

| 写法 | 含义 | 渲染出来的序列 |
| --- | --- | --- |
| `"#RRGGBB"` | 真彩（24 位） | `ESC[38;2;R;G;Bm` |
| `"#RGB"` | 真彩的三位简写（`#F0A` = `#FF00AA`） | 同上 |
| `"ansi:5"` | ANSI 16 色槽位（数字 0–15） | `ESC[35m` |
| `"ansi:magenta"` | 同上，用槽位名 | `ESC[35m` |
| `"none"` | 不着色 | （无转义序列） |

槽位名与编号：

| 名 | 编号 | 名 | 编号 |
| --- | --- | --- | --- |
| `black` | 0 | `bright_black` | 8 |
| `red` | 1 | `bright_red` | 9 |
| `green` | 2 | `bright_green` | 10 |
| `yellow` | 3 | `bright_yellow` | 11 |
| `blue` | 4 | `bright_blue` | 12 |
| `magenta` | 5 | `bright_magenta` | 13 |
| `cyan` | 6 | `bright_cyan` | 14 |
| `white` | 7 | `bright_white` | 15 |

用 `"ansi:N"` 的好处是**跟随终端自己的调色板**：用户在终端设置里改了配色，
主题也跟着变，不会出现「主题说蓝色、终端渲染成土黄」的割裂感。
内置的 `color.json` 与 `mono.json` 就全部使用 `ansi:N`。

用十六进制则能精确控制颜色，但**依赖终端支持真彩**；不支持时会按 §6 降级。

---

## 4. 语义角色表

界面不再直接说「用黄色画」，而是说「这是**警告**」；具体用哪个颜色由主题决定。

### 必需角色（缺一个就是坏文件）

| 角色 | 用在哪 |
| --- | --- |
| `text` | 正文 |
| `heading` | 标题（配合 `bold` 属性） |
| `muted` | 次要说明、页脚、提示行 |
| `faint` | 极弱的元素（进度条空槽等） |
| `border` | 面板边框、分隔线 |
| `focus` | 当前聚焦项（光标所在行） |
| `accent` | 强调色（程序名徽标等） |
| `selection` | 选中项 |
| `success` | 成功提示 |
| `error` | 错误提示 |
| `warning` | 警告提示 |
| `info` | 信息提示 |
| `label` | 标签、字段名 |
| `symbol` | 符号、图标（`▶` 等） |
| `progress` | 进度条已播放部分 |
| `value` | 数值（音量、时长等） |

### 选填角色（缺失时自动回落到指定角色）

| 角色 | 回落到 |
| --- | --- |
| `directory` | `info` |
| `executable` | `success` |
| `diff_add` | `success` |
| `diff_del` | `error` |
| `copyright` | `error` |

### 属性（不属于主题，是 ANSI 标准）

`bold`（1）· `dim`（2）· `underline`（4）· `reset`（0）。
属性由界面代码写死，主题文件不能改。

> ⚠️ `reverse`（SGR 7，反显）**目前还不支持** —— 输入光标的反显因此一直没生效
> （改前就有的老问题，见 1.0.6 已知问题清单 **P3-25**）。
> 主题文件里写 `reverse` 不会报错，只是不会生效。

---

## 5. 调色板 `palette`（可选）

`palette` 把 ANSI 16 槽位映射成 hex，**只在终端不支持真彩时**起作用：
真彩主题降级到 16 色时，会在 `palette` 里找**色距最近**的槽位。

```json
"palette": {
  "black": "#14121E", "red": "#FF4FA0", "green": "#3FBF9F",
  "yellow": "#C9A227", "blue": "#5A93E0", "magenta": "#B08BD1",
  "cyan": "#7EC8D8", "white": "#EDE6F2",
  "bright_black": "#332B4D", "bright_red": "#FF7FB8",
  "bright_green": "#6FE3C4", "bright_yellow": "#E8C64A",
  "bright_blue": "#8FB6F0", "bright_magenta": "#CDA8E8",
  "bright_cyan": "#A8E4EE", "bright_white": "#FFFFFF"
}
```

不写 `palette` 时，降级用内置的 xterm 默认调色板（`DEFAULT_PALETTE`）。
`palette` 里的槽位名写错会被忽略，不会让整个主题失效。

---

## 6. 真彩与 16 色降级

终端是否支持真彩由环境变量决定（`COLORTERM=truecolor|24bit`、`WT_SESSION`、
`TERM` 里含 `truecolor` / `direct`）。

| 终端 | 主题里的颜色是 hex | 主题里的颜色是 `ansi:N` |
| --- | --- | --- |
| 支持真彩 | 原样输出 24 位色 | 原样输出槽位号（跟随终端调色板） |
| 不支持真彩 | **降级**成色距最近的 16 色槽位 | 原样输出槽位号 |

降级算法：把 hex 与 `palette`（或内置调色板）里的每个槽位按 sRGB 平方距离比较，
取最近的一个。所以**深色背景主题在 16 色终端上要避免用太暗的颜色**，
否则会被降级成几乎看不见的 `black`（`bright_black` 通常更安全）。

---

## 7. 两条必须知道的限制

1. **程序不画背景色。**
   整个界面只设置**前景色**（`ESC[38;2;...m`），没有设置背景色
   （`ESC[48;2;...m`）。所以浅色主题（`appearance: "light"`）的正文是**深色**，
   必须搭配浅色终端背景使用；用深色终端打开浅色主题，正文会看不见。
   程序在切换到浅色主题时会提示这一点。
2. **单色主题（`mono: true`）会关掉所有颜色。**
   此时界面只剩终端默认色，`text` / `border` 等角色不再有区别 ——
   这是刻意的（无障碍 / 极简 / 重定向到文件）。
   想要「有颜色但只有两个色」，请用普通主题 + `ansi:N`。

---

## 8. 校验清单（提交前自查）

- [ ] 文件名主干 == `id`（`foo.json` → `"id": "foo"`）
- [ ] `name` 非空
- [ ] `name` / `description` 里**没有 emoji**（§2.1）
- [ ] `roles` 里 **16 个必需角色齐全**
- [ ] 每个颜色值都是 `#RGB` / `#RRGGBB` / `ansi:N` / `ansi:名字` / `none`
- [ ] JSON 能被标准库 `json.load()` 直接解析（**不要加注释、不要加尾逗号**）
- [ ] 文件是 UTF-8 编码
- [ ] 在浅色终端上试过 `appearance: "light"` 的主题没有看不清的地方

自检命令（在仓库根目录执行）：

```bash
python3 -c "
import json,glob,sys
for p in sorted(glob.glob('ncm_player/theme/*.json')):
    d=json.load(open(p,encoding='utf-8'))
    assert d['id']==p.rsplit('/',1)[1][:-5], p
print('全部主题文件 id 与文件名一致')
"
```

---

## 9. 内置主题一览

| id | 说明 | 描述（简体 / English / 繁體） |
| --- | --- | --- |
| `color` | 默认主题。全部使用 `ansi:N`，跟随终端调色板，观感与旧版一致 | 跟随心的方向 / Follow your heart / 跟隨心的方向 |
| `mono` | 单色主题（`mono: true`），等价于旧版的 mono 模式 | 淳朴，简单 / Simple and plain / 淳樸，簡單 |
| `amethyst` | 品红 × 宝蓝 | 品红与宝蓝 / Magenta and royal blue / 品紅與寶藍 |
| `ember` | 暖橙 × 深红 | 炽热橘玫 / Blazing orange and rose / 熾熱橘玫 |
| `foundry` | 工业灰 × 钢蓝 | 水泥灰与钢铁橙 / Concrete grey and steel orange / 水泥灰與鋼鐵橙 |
| `hearth` | 暖棕 × 烛光黄 | 麦芒金与暮霭蓝 / Wheat gold and dusk blue / 麥芒金與暮靄藍 |
| `marlin` | 海蓝 × 浅青 | 青绿与浅蓝 / Teal and pale blue / 青綠與淺藍 |
| `nebula` | 深紫 × 星蓝 | 彼即星辰 / Where the stars are / 彼即星辰 |
| `slate` | 石板灰 × 冷白 | 降彩度的红绿黄 / Desaturated red, green and yellow / 降彩度的紅綠黃 |
| `solar` | 日落橙 × 暮紫 | 橘与霓虹 / Orange and neon / 橘與霓虹 |
| `sorbet` | **浅色**主题（需要浅色终端背景） | 蜜桃与抹茶 / Peach and matcha / 蜜桃與抹茶 |

---

## 10. 坏了会怎样

程序**永远不会因为主题文件坏掉而起不来**：

1. 启动时扫描本目录，把**能读**的主题收进主题表；
2. 坏文件只记一条错误信息（`theme` 命令里能看到），**不影响其它主题**；
3. 用户选的主题读不出来（丢失 / 损坏 / 格式不对）→ **自动回退到单色主题**，
   并在启动时给出一行警告；
4. 即使**整个目录**都坏掉，代码里还保留着一套**基础单色主题**作为最后一道保险。

---

## 11. 相关代码

| 文件 | 职责 |
| --- | --- |
| `ncm_player/theme/spec.py` | JSON 解析与校验（`parse_color` / `parse_theme` / `load_theme_file`） |
| `ncm_player/theme/core.py` | 目录扫描、装载、渲染（`Theme.paint` / `strip_ansi`） |
| `ncm_player/commands/misc.py` | `theme` 命令（列出 / 切换） |
| `ncm_player/app.py` | 启动时扫描主题目录 + 失败回退 |

加主题**不需要**改上面任何一个文件。
