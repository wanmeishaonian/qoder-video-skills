---
name: video-hub
description: 用一个入口操作 B站 / 抖音 / 小红书 / YouTube 四个视频平台：元信息、字幕与文案、评论、下载、搜索、作者、热榜，以及写操作（点赞投币收藏关注、发评论弹幕动态、B站投稿）。统一 JSON 输出契约 + 五档错误码（UNSUPPORTED / NEED_SETUP / NEED_LOGIN / NETWORK / PARSE），平台做不到的能力显式报错并给替代方案，绝不返回假数据。当用户贴了视频链接、要查视频信息/取字幕文案/下载素材/搜视频/看热榜/发内容时使用；不必再按平台切换不同 skill。
author: WorkBuddy
version: "1.0.0"
tags:
  - video
  - bilibili
  - douyin
  - xiaohongshu
  - youtube
  - download
  - subtitle
  - agent-skill
---

# video-hub —— 四个视频平台，一套动词

**一个入口，四种平台，同一份输出格式。** 你不用再记"B站用 bilibili-full、抖音用 xxx、YouTube 用 yt-dlp"，
统一用 `vh <动词> <链接>`，平台自动识别。

```powershell
python scripts/vh.py info      "https://www.bilibili.com/video/BV1GJ411x7h7"
python scripts/vh.py subtitle  "https://www.bilibili.com/video/BV1GJ411x7h7" --srt out.srt
python scripts/vh.py search    "comfyui 教程" --max 5
python scripts/vh.py doctor
```

Windows 可直接用 `scripts\vh.cmd`。**每次干活前先跑一次 `vh doctor`**，它会告诉你四个平台哪些现在真能用。

## 一、设计取向（为什么长这样）

| | Agent Reach | **video-hub** |
|---|---|---|
| 定位 | 安装器 + 配置器 + 诊断器，给你装一堆上游 CLI | **运行时统一层**，把四平台收敛成 8 个动词 |
| 输出 | 各 CLI 各说各话 | **统一 JSON 契约**，Agent 不需要为每个平台写解析 |
| 深度 | 广而浅（多数只读） | B站深到投稿，抖音/YouTube 到下载，小红书到图文发布 |
| 失败 | 抛原始报错 | **五档错误码**，直接告诉 Agent 下一步干什么 |

两者不冲突：Agent Reach 负责"把工具装上"，video-hub 负责"装上之后怎么统一调用"。
Agent Reach 的 B站字幕通道在本机报 `NEED_LOGIN`，而 video-hub 走 bilibili-full 的登录态，字幕正常。

## 二、8 个动词

| 动词 | 作用 | 典型用法 |
|---|---|---|
| `info` | 元信息：标题/作者/时长/播放/简介 | `vh info <链接或ID>` |
| `subtitle` | 字幕或文案正文（`--srt` 存文件） | `vh subtitle <链接> --srt a.srt` |
| `comments` | 评论列表（`--max N`） | `vh comments <链接> --max 30` |
| `download` | 下载视频/音频/封面 | `vh download <链接> --out D:\素材` |
| `search` | 平台内搜索 | `vh search "关键词" --platform bilibili` |
| `user` | 作者资料 / 频道近期作品 | `vh user 3706964464896074` |
| `trending` | 热榜 / 热门 | `vh trending --platform bilibili` |
| `write` | 写操作，`--action` 指定动作 | `vh write --action like <链接>` |

**`search` / `trending` 不指定 `--platform` 时会四平台一起跑**（关键词推不出平台，这正好是统一的收益）。
结果按平台分组，每组的 `ok` 独立，一个平台失败不影响其他。

平台识别规则：`bilibili.com` / `b23.tv` / `BV…` / `av…`、`douyin.com` / `v.douyin.com`、
`xiaohongshu.com` / `xhslink.com`、`youtube.com` / `youtu.be`。认不出就 `--platform` 显式指定。

## 三、能力矩阵（真实实现情况，不含宣传）

| 动词 | B站 | 抖音 | 小红书 | YouTube |
|---|---|---|---|---|
| info | ✅ 实测 | ⚠️ 需 Cookie | ⚠️ 需 xhs-cli + Cookie | ⚠️ 需代理 |
| subtitle | ✅ 实测（含 SRT） | ⚠️ 需 Cookie（取文案/自动字幕） | ⚠️ 需 Cookie（取正文） | ⚠️ 需代理 |
| comments | ✅ 实测 | ❌ 需签名 | ⚠️ 需 Cookie | ❌ 需 Data API Key |
| download | ✅ 实测 | ⚠️ 需 Cookie | ⚠️ 需 Cookie | ⚠️ 需代理 |
| search | ✅ 实测 | ❌ | ⚠️ 需 Cookie | ⚠️ 需代理 |
| user | ✅ 实测 | ❌ | ⚠️ 需 Cookie | ⚠️ 需代理 |
| trending | ✅ 实测 | ❌ | ❌ | ⚠️ 需代理 |
| write | ✅ 三连/评论/弹幕/动态/投稿 | ❌ 需开放平台 | ⚠️ 仅图文发布 | ❌ 需 OAuth |

✅ = 本机实测通过　⚠️ = 代码已就绪、缺外部条件（凭据/代理/上游 CLI）　❌ = 平台不提供，永久做不到

**"✅/⚠️/❌" 不是估算，是逐条跑出来的结论**，细节与证据见 `references/platforms.md`。

## 四、输出契约

成功：

```json
{"ok": true, "platform": "bilibili", "verb": "info", "target": "BV1GJ411x7h7",
 "data": {"title": "...", "up": "...", "view": 109766217, "...": "..."}, "elapsed_ms": 420}
```

失败（**没有 data**，绝不返回半截数据）：

```json
{"ok": false, "platform": "douyin", "verb": "info", "code": "NEED_LOGIN",
 "error": "抖音 需要登录态/Cookie", "hint": "把浏览器 Cookie 导出为 Netscape 格式…"}
```

| code | 含义 | Agent 该做什么 |
|---|---|---|
| `UNSUPPORTED` | 平台本身没这能力 | 换路径：浏览器 GUI / 官方开放平台，不要重试 |
| `NEED_SETUP` | 缺上游工具 | 按 `hint` 装（如 `uv tool install yt-dlp`） |
| `NEED_LOGIN` | 缺登录态/Cookie | 让用户导出 Cookie 或扫码登录，不要猜 |
| `NETWORK` | 网络不通 | YouTube 需代理；其余重试或换网络 |
| `PARSE` | 上游结构变了 | 多半平台改版，先升上游工具版本 |

退出码：`0` 成功 / `1` 一般错误 / `3` UNSUPPORTED / `4` NEED_SETUP / `5` NEED_LOGIN / `6` NETWORK / `7` PARSE。

## 五、写操作怎么用

```powershell
# B站（已实测）：点赞、投币、收藏、关注
python scripts/vh.py write --action like   <链接>
python scripts/vh.py write --action coin   <链接> --n 2
python scripts/vh.py write --action fav    <链接>
python scripts/vh.py write --action follow <链接> --mid 3706964464896074
# B站（已实现未实测：有公开后果，先确认再执行）
python scripts/vh.py write --action comment <链接> --text "…"
python scripts/vh.py write --action danmaku <链接> --text "…" --at 12.5
python scripts/vh.py write --action dynamic --text "…"
# B站投稿（--check 只校验不建稿）
python scripts/vh.py write --action upload --file D:\a.mp4 --title "标题" --tid 21 --check
# 小红书发图文（需已登录的 xhs-cli）
python scripts/vh.py write --action post --images a.jpg,b.jpg --title "标题" --text "正文"
```

**写操作默认就是真实执行**，不可撤销的（评论、弹幕、动态、投稿）请先跟用户确认。

## 六、四个坑

1. **抖音/小红书真实接口要签名**（`a_bogus`/`x-s`），签名随版本变。所以本 skill 不自己签名，抖音交给 yt-dlp（缺 Cookie 时明确报 `NEED_LOGIN`），小红书交给上游 CLI。别试图用纯 Python 硬刚签名。
2. **`--cookies-from-browser` 在本机不可用**：Edge 数据库被占用，Chrome 是 App-Bound 加密（DPAPI 解不开）。只能用扩展导出 Netscape 格式 cookie 文件，放到 `~/.video-hub/cookies/<platform>.txt`。
3. **网络是反向的**：YouTube 国内直连被墙（需代理），B站反过来海外 IP 会被限制。`vh doctor` 会分别探测。
4. **越高层的封装越容易碎**：所以适配器都很薄，`adapters/<platform>.py` 单独可替换，改版只动一个文件。

## 七、加一个新平台

1. 复制 `adapters/youtube.py` 或 `adapters/bilibili.py` 作模板，改 `name` / `domains` / 动词实现。
2. 在 `adapters/__init__.py` 的 `ADAPTERS` 里加一行。
3. 跑 `vh doctor` 和至少一条真实链接，再更新 `references/platforms.md`。

`vh.py` 和本文档都不用改 —— 这是"统一外壳"的全部意义。

## 八、逃生口

上游 CLI 有、但本 skill 还没包装的命令，直接透传：

```powershell
python scripts/vh.py raw bilibili status
python scripts/vh.py raw bilibili fav list
```

## 相关文件

- `references/platforms.md` —— 每平台实现方式、授权前提、实测证据、能力边界
- `references/troubleshooting.md` —— 具体报错文本 → 处理动作
- `INSTALL.md` —— 从零安装与凭据准备
