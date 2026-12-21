---
name: video-hub
description: 一个入口收素材 + 整理素材。国内七个来源：B站、抖音、小红书、微信公众号、知乎、GitHub（视频号只能读标题/封面，会明确报错），YouTube 等代理。9 个动词：info 元信息、subtitle 字幕或正文、comments 评论、download 下载、search 搜索、user 作者、trending 热榜、digest 整理（清洗正文→抽要点/金句→识别钩子-冲突-反转-落点→打标签→指纹去重→归档 Markdown）、write 写操作。统一 JSON 契约 + 五档错误码，做不到就明确报 UNSUPPORTED 并给替代路径，不返回假数据。
author: WorkBuddy
version: "2.0.0"
tags:
  - video
  - bilibili
  - douyin
  - xiaohongshu
  - wechat
  - zhihu
  - github
  - digest
  - knowledge-base
  - agent-skill
---

# video-hub —— 七个来源，一套动词，附整理

**收 + 整，一个入口。** 平台由链接自动识别，Agent 不用记各家的命令。

```powershell
vh info   "https://www.bilibili.com/video/BV1GJ411x7h7"                 # 收：它是什么
vh digest "https://mp.weixin.qq.com/s/xxx" --to "C:\知识库\原始资料"    # 整：变成能用的东西
vh doctor                                                              # 先跑这个，看谁真能用
```

## 一、七个来源（2026-12-21 实测）

| 平台 | 走什么 | 状态 |
|---|---|---|
| B站 | 桥接 `bilibili-full/scripts/bili.py` | **全量**，含三连/评论/弹幕/投稿 |
| 抖音 | 分享页 `_ROUTER_DATA`（免登录、免签名） | 读全可用（评论/搜索平台不给） |
| 小红书 | 常驻无头 Edge 读 `__INITIAL_STATE__` | 读全可用（评论/发布走 `xhs` CLI） |
| 微信公众号 | 直接抓文章 HTML（`#js_content`） | **正文全可用**，免登录 |
| 知乎 | 无头 Edge 读渲染后 DOM | 单篇可读；热榜/搜索需 `vh login zhihu` |
| GitHub | `api.github.com`（有 token 更稳） | 仓库/README/issues/搜索/热榜全通 |
| 视频号 | 只能拿分享页标题/封面 | **正文和视频拿不到，会明确报错** |
| YouTube | yt-dlp | 代码就绪，本机需代理 |

## 二、9 个动词

| 动词 | 作用 |
|---|---|
| `info` | 标题/作者/时长/播放/简介 |
| `subtitle` | 字幕或正文（`--srt` 存文件） |
| `comments` | 评论（GitHub 上是 issue 流） |
| `download` | 视频/图片/封面/release |
| `search` | 站内搜索（不指定平台时多平台并发） |
| `user` | 作者/频道 |
| `trending` | 热榜/推荐流 |
| **`digest`** | **整理**：清洗→要点→金句→结构→标签→去重→归档 |
| `write` | 写操作，`--action`（B站为主） |

## 三、整理（digest）到底怎么整

收集只是把东西搬回来；**整理是把它变成三个月后还能用的形状**。固定五步，全程本地规则，不调大模型、不花钱、可复现：

**① 清洗**（`adapters/organize.py: clean_text`）
去 emoji / 去 URL / 抽出 `#话题` 单列 / 删掉整行的"点赞关注私信"话术 / 压空行 / 去重复行；Markdown 文档先剥标记（否则要点会抽到 `###` 标题和代码行）。

**② 抽要点**（`keypoints`）
句子打分：结论词（总之/建议/关键是）+3，因果（因为/所以/结果）+2，转折（但/却/没想到）+2，含数字 +1.2，长度 15~70 字 +1，靠前 +0.8；再做相似度去重（字符 bigram Jaccard > 0.55 丢弃），取 top5。

**③ 抽金句**（`quotes`）
6~30 字、含情绪或对比、去重后最多 3 条。

**④ 识别结构**（短剧视角）
按信号词判断 `钩子 / 冲突 / 反转 / 落点` 四段有没有、靠哪些词，并记下开头句、结尾句。这一步是给"这段内容能不能改成短剧"做判断用的。

**⑤ 打标签 + 归档**
13 个类目词典（情感/家庭/职场/悬疑/爽文/美食/旅行/知识/AI/带货/宠物/健康…）；长文要求命中 2 个词才贴标签，避免一个"猫"字就贴上"宠物"。

归档规则：

- 文件名 `<平台>-<标题前24字>-<日期>.md`，同名自动加 `-2`
- 头部 YAML front matter：title / platform / source / author / collected / fingerprint / tags
- 正文分段：**一句话 → 要点 → 金句 → 结构表 → 原文 → 给 AI 的加工提示**
- 去重键 `fingerprint = sha1(平台 + 作品ID + 正文前300字)`，登记在 `~/.video-hub/index.json`；重复整理直接返回原路径，`--force` 才重写

```powershell
vh digest <链接> --to "C:\Users\你\Documents\知识库\原始资料"   # 落盘
vh digest <链接> --dry                                        # 只打印，不写
vh digest <链接> --force                                      # 已存在也重写
```

## 四、登录（扫码一次，长期有效）

```powershell
vh login xiaohongshu   # 小红书：web_session
vh login douyin        # 抖音：可选（读内容其实不需要）
vh login zhihu         # 知乎：z_c0，热榜/搜索要用
```

登录态都在 `~/.video-hub/edge-profile`（独立 Edge 配置，不动你日常浏览器）。
B站不用这条（复用 `~/.bilibili-cli/credential.json`）；公众号和 GitHub 不需要登录。

## 五、输出契约

```json
{"ok": true, "platform": "wechat", "verb": "digest", "target": "...",
 "data": {"keypoints": ["..."], "tags": ["AI", "知识"],
          "structure": {"钩子": {"有": true}},
          "path": "D:\\知识库\\微信公众号-xxx-2026-12-21.md", "duplicate": false}}
```

失败时没有半成品数据：

| code | 含义 | Agent 该做什么 |
|---|---|---|
| `UNSUPPORTED` | 平台不提供 | 换路径，别重试 |
| `NEED_SETUP` | 缺上游工具 | 按 hint 装 |
| `NEED_LOGIN` | 缺登录态 | `vh login <platform>` |
| `NETWORK` | 网络不通 | 代理 / 换网 |
| `PARSE` | 平台改版 | 改对应 adapter |

退出码：`0 / 1 / 3 / 4 / 5 / 6 / 7` = 成功 / 一般错误 / UNSUPPORTED / NEED_SETUP / NEED_LOGIN / NETWORK / PARSE。

## 六、能力矩阵

| 动词 | B站 | 抖音 | 小红书 | 公众号 | 知乎 | GitHub | 视频号 |
|---|---|---|---|---|---|---|---|
| info | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ 只有标题 |
| subtitle | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ README | ❌ |
| comments | ✅ | ❌ | ⚠️ xhs | ❌ | ❌ | ✅ issues | ❌ |
| download | ✅ | ✅ | ✅ | ✅ 图 | ✅ 图 | ✅ release | ❌ |
| search | ✅ | ❌ | ✅ | ❌ | ⚠️ 需登录 | ✅ | ❌ |
| user | ✅ | ❌ | ✅ | ❌ | ✅ | ✅ | ❌ |
| trending | ✅ | ❌ | ✅ | ❌ | ⚠️ 需登录 | ✅ | ❌ |
| digest | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ⚠️ 只有标题 |
| write | ✅ | ❌ | ⚠️ xhs | ❌ | ❌ | ❌ | ❌ |

## 七、六个坑（都踩过）

1. **yt-dlp 的抖音解析已废**（缺 a_bogus 签名），改读分享页 SSR；`playwm` → `play` 会 403，唯一可用的是 `aweme/v1/play/?ratio=1080p`。
2. **Chrome/Edge 的 Cookie 库解不开**（DPAPI + App-Bound 加密），所以登录态靠浏览器自己带着跑，要导出才用 CDP 取明文。
3. **Edge profile 独占**：同一个 `~/.video-hub/edge-profile` 不能被两个 Edge 同时占用。
4. **小红书视频流键名从 h264/h265 换成了 EF4/EF5/EF6/EF7**，认键名就下不到；现在不认键名，按 `defaultStream → avgBitrate` 取最优档。
5. **公众号正文在 `#js_content` 里，但必须用浏览器 UA**，否则拿到的是"环境异常"页。
6. **知乎热榜/搜索要登录**，单篇回答匿名可读。

## 八、加一个新平台

1. 复制 `adapters/wechat.py`（纯 HTTP）或 `adapters/zhihu.py`（走浏览器）当模板
2. 在 `adapters/__init__.py` 的 `ADAPTERS` 加一行，并在 `IMPLEMENTED` 里声明它真做了哪些动词
3. `vh doctor` + 一条真实链接验证，再更新 `references/platforms.md`

`vh.py`、整理逻辑、文档结构都不用改。

## 相关

- `references/platforms.md` —— 每平台实现、实测证据、边界
- `references/troubleshooting.md` —— 报错 → 动作
- `INSTALL.md` —— 从零安装与登录
- 配套：`video-craft`（本地 FFmpeg 加工）、`bilibili-full`（B站底座）
