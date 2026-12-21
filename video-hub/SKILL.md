---
name: video-hub
description: 用一个入口操作 B站 / 抖音 / 小红书 三个国内视频平台（YouTube 代码已就绪，等代理）。统一 8 个动词：info 元信息、subtitle 字幕或文案、comments 评论、download 下载、search 搜索、user 作者、trending 热榜、write 写操作（B站三连/评论/弹幕/动态/投稿，小红书图文发布）。统一 JSON 输出契约 + 五档错误码（UNSUPPORTED/NEED_SETUP/NEED_LOGIN/NETWORK/PARSE），做不到的能力显式报错并给替代路径，不返回假数据。当用户贴了 B站/抖音/小红书链接，要查信息、取字幕文案、下素材、搜内容、看热榜、发内容时使用；不再按平台切 skill。
author: WorkBuddy
version: "1.1.0"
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

# video-hub —— 国内三平台，一套动词

**一个入口，三个平台（YouTube 备用），同一份输出格式。** 平台由链接自动识别。

```powershell
python scripts/vh.py info      "https://www.bilibili.com/video/BV1GJ411x7h7"
python scripts/vh.py info      "https://www.douyin.com/video/7577614489533680959"
python scripts/vh.py info      "https://www.xiaohongshu.com/explore/6b23ad2a000000000c00ce2e?xsec_token=..."
python scripts/vh.py search    "comfyui 教程" --max 5
python scripts/vh.py doctor
```

Windows 可直接用 `scripts\vh.cmd`。**干活前先跑 `vh doctor`**，它会告诉你哪些平台现在真能用。

## 一、当前范围（按你的选择：只做国内版）

| 平台 | 状态 | 靠什么跑 |
|---|---|---|
| B站 | **全量可用**，含写操作与投稿 | 桥接 `bilibili-full` 的 `bili.py`（零重复实现） |
| 抖音 | **读全可用**（无需登录），写不可用 | 分享页 `_ROUTER_DATA` SSR 数据 |
| 小红书 | **读全可用**，写限图文 | 常驻无头 Edge 读页面 `__INITIAL_STATE__` |
| YouTube | 代码就绪，本机不通 | yt-dlp；需代理后启用 |

## 二、8 个动词

| 动词 | 作用 | 用法 |
|---|---|---|
| `info` | 元信息：标题/作者/时长/播放/简介 | `vh info <链接或ID>` |
| `subtitle` | 字幕或文案正文（`--srt` 存文件） | `vh subtitle <链接> --srt a.srt` |
| `comments` | 评论列表（`--max N`） | `vh comments <链接> --max 30` |
| `download` | 下载视频/图片/封面 | `vh download <链接> --out D:\素材` |
| `search` | 平台内搜索 | `vh search "关键词" --platform bilibili` |
| `user` | 作者资料 / 频道近期作品 | `vh user <mid 或 主页链接>` |
| `trending` | 热榜 / 热门 / 发现页 | `vh trending --platform xiaohongshu` |
| `write` | 写操作，`--action` 指定动作 | `vh write --action like <链接>` |

**`search` / `trending` 不指定 `--platform` 时三平台一起跑**，结果按平台分组，各自 `ok` 独立。

平台识别：`bilibili.com`/`b23.tv`/`BV…`/`av…`、`douyin.com`/`v.douyin.com`、`xiaohongshu.com`/`xhslink.com`、`youtube.com`/`youtu.be`。

## 三、能力矩阵（本机实测，2026-12-21）

| 动词 | B站 | 抖音 | 小红书 | YouTube |
|---|---|---|---|---|
| info | ✅ | ✅ 免登录 | ✅ | ⚠️ 需代理 |
| subtitle | ✅ 字幕+SRT | ✅ 取文案 | ✅ 取正文 | ⚠️ 需代理 |
| comments | ✅ | ❌ 需签名 | ⚠️ 用 `xhs` CLI | ❌ 需 API Key |
| download | ✅ DASH 合并 | ✅ 无水印 | ✅ 图片/视频 | ⚠️ 需代理 |
| search | ✅ | ❌ | ✅ | ⚠️ 需代理 |
| user | ✅ | ❌ | ✅ | ⚠️ 需代理 |
| trending | ✅ 热门 | ❌ | ✅ 发现页 | ⚠️ 需代理 |
| write | ✅ 三连/评论/弹幕/动态/投稿 | ❌ 需开放平台 | ⚠️ 用 `xhs post` | ❌ 需 OAuth |

✅ = 实测通过　⚠️ = 代码就绪、走另一条路　❌ = 平台不提供，永久做不到

## 四、输出契约

成功：

```json
{"ok": true, "platform": "xiaohongshu", "verb": "info", "target": "...",
 "data": {"title": "...", "author": "...", "like": "523", "...": "..."}, "elapsed_ms": 5200}
```

失败（**没有 half data**）：

```json
{"ok": false, "platform": "douyin", "verb": "comments", "code": "UNSUPPORTED",
 "error": "抖音评论接口需要 a_bogus 签名…", "hint": "需要评论：用浏览器打开该视频页"}
```

| code | 含义 | Agent 该做什么 |
|---|---|---|
| `UNSUPPORTED` | 平台本身没这能力 | 换路径（蝴蝶 CLI / GUI / 开放平台），别重试 |
| `NEED_SETUP` | 缺上游工具 | 按 `hint` 装 |
| `NEED_LOGIN` | 缺登录态 | 跑 `vh login <platform>` 扫码，别猜 |
| `NETWORK` | 网络不通 | YouTube 需代理；其余重试 |
| `PARSE` | 上游结构变了 | 平台改版，检查 `adapters/<platform>.py` |

退出码：`0` 成功 / `1` 一般错误 / `3` UNSUPPORTED / `4` NEED_SETUP / `5` NEED_LOGIN / `6` NETWORK / `7` PARSE。

## 五、登录（扫码一次，长期有效）

```powershell
python scripts/vh.py login xiaohongshu   # 弹窗出二维码，扫码后自动收 Cookie
python scripts/vh.py login douyin
```

- 登录态保存在 `~/.video-hub/edge-profile`（独立 Edge 配置，不碰你平时用的浏览器）。
- **B站不需要这条**：它复用 `bilibili-full` 的 `~/.bilibili-cli/credential.json`。
- **抖音也不需要**：`info/subtitle/download` 走分享页，免登录即可。

## 六、写操作

```powershell
# B站（点赞/收藏/稍后再看已实测闭环）
python scripts/vh.py write --action like    <链接>
python scripts/vh.py write --action coin    <链接> --n 2
python scripts/vh.py write --action fav     <链接>
python scripts/vh.py write --action triple  <链接>
python scripts/vh.py write --action follow  <链接> --mid <UID>
# B站（有公开后果，先确认）
python scripts/vh.py write --action comment <链接> --text "…"
python scripts/vh.py write --action danmaku <链接> --text "…" --at 12.5
python scripts/vh.py write --action dynamic --text "…"
python scripts/vh.py write --action upload  --file D:\a.mp4 --title "标题" --tid 21 --check
```

小红书发图文走 `xhs` CLI（它自带签名浏览器）：

```powershell
xhs post "标题" --image a.jpg --image b.jpg --content "正文"
```

## 七、四个坑（都踩过）

1. **yt-dlp 的抖音解析已经废了**：它调 `/aweme/v1/web/aweme/detail/`，必须 a_bogus 签名，登录了也空。本 skill 改读分享页 SSR，绕开签名。
2. **抖音 `playwm` 改成 `play` 会 403**：实测只有 `aweme/v1/play/?video_id=…&ratio=1080p&line=0` 能给无水印 206/200（`ratio=720p` 也 403）。
3. **Chrome/Edge 的 Cookie 数据库解不开**（DPAPI + App-Bound 加密）。所以登录态不走"读 Cookie 文件"，而是让无头 Edge 自己带着登录态跑，需要导出时才用 CDP 取明文。
4. **Edge profile 是独占的**：同一个 `~/.video-hub/edge-profile` 不能被两个 Edge 同时占用，调试时要先关掉前一个。

## 八、加一个新平台

1. 复制 `adapters/douyin.py`（纯 HTTP）或 `adapters/xiaohongshu.py`（走浏览器）作模板。
2. 在 `adapters/__init__.py` 的 `ADAPTERS` 加一行。
3. `vh doctor` + 一条真实链接验证，再更新 `references/platforms.md`。

`vh.py` 与本文档不用改。

## 九、逃生口

```powershell
python scripts/vh.py raw bilibili status       # 透传 bili.py
python scripts/vh.py raw xiaohongshu ...       # 透传上游 CLI
```

## 相关文件

- `references/platforms.md` —— 每平台实现方式、实测证据、边界
- `references/troubleshooting.md` —— 报错文本 → 处理动作
- `INSTALL.md` —— 从零安装与登录
