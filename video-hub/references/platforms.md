# 平台实现方式、实测证据与边界

结论来自 2026-12-21 本机逐条实测。平台改版后请重跑文末"复验命令"。

---

## 1. B站 —— 桥接 bilibili-full，深度不打折

**实现**：`adapters/bilibili.py` 用 subprocess 调 `bilibili-full/scripts/bili.py`，只做
"统一动词 → 子命令"的翻译，B 站的 wbi 签名、设备指纹、风控退避、字幕解压全在那边，已验证。

**查找顺序**：`VH_BILI` → `~/.workbuddy/skills/bilibili-full/…` → `~/.agents/skills/…` → 同级 `../bilibili-full/…`

**映射**：`info→video --pages`、`subtitle→video --subtitle/--srt`、`comments→video --comments`、
`download→download --qn/--out/--audio-only/--cover`、`search→search --type video`、`user→user`、
`trending→hot`、`write→like/coin/fav/triple/share/watchlater-set/rel/comment add/danmaku send/dynamic post/upload`

**实测通过**：info（完整元信息）、comments（真实评论含楼中楼数）、trending、subtitle `--srt`（187 行）、
search、user（LV3 账号）、write 的 like 开/关与 watchlater 增/删闭环。

**已实现未实测**：投币、一键三连、关注/拉黑、发评论、发弹幕、发动态、投稿建稿（有公开后果，需先确认）。

---

## 2. 抖音 —— 分享页 SSR，免签名免登录

**为什么不用 yt-dlp**：yt-dlp 2026.12 的 `DouyinIE` 调 `/aweme/v1/web/aweme/detail/`，
该接口必须 a_bogus 签名，登录了也返回空，源码里自己写着
`TODO: Run verification challenge code to generate signature cookies`。实测用真实登录 Cookie 也一样失败。

**现在的做法**：GET `https://www.iesdouyin.com/share/video/<id>/`（移动 UA），
页面内嵌 `_ROUTER_DATA`，取 `loaderData['video_(id)/page'].videoInfoRes.item_list[0]`。
里面有 desc、author、statistics、video.play_addr、cover、text_extra（话题）、images（图文）。

**下载的关键坑**：
- 分享页给的 `playwm` 地址直接改 `/play/` → **403**
- 实测可用：`https://aweme.snssdk.com/aweme/v1/play/?video_id=<vid>&ratio=1080p&line=0` → **206 video/mp4，无水印**
- `ratio=720p` 同样 403，所以适配器按 `1080p → 720p → 540p` 逐个探测

**实测**：`info` 返回完整字段；`download` 25 秒拉完 163 MB mp4；`subtitle` 取到完整文案。

**做不到**（要 a_bogus 签名或开放平台，签名随前端版本变，固化必失效）：

| 能力 | 原因 / 替代 |
|---|---|
| comments | 评论接口不在 SSR 里，需签名 → 浏览器 GUI |
| search | 站内搜索无公开接口 → GUI |
| user / trending | 同上 → GUI |
| write（点赞/评论/发布） | 抖音开放平台，需企业资质 + 应用审核 |

---

## 3. 小红书 —— 无头 Edge 读页面状态

**为什么这么绕**：小红书所有接口都要 `x-s`/`x-t` 签名（页面 JS 生成）+ 登录 Cookie；
纯 Python 复刻签名必然随版本失效。所以适配器**不签名**，而是让浏览器自己渲染页面，
再从 `window.__INITIAL_STATE__` 里把结构化数据取出来——浏览器已经登录、已经签好名。

**实现**：`adapters/_browser.py` 是常驻无头 Edge（`--headless=new`）+ CDP 桥，
profile 在 `~/.video-hub/edge-profile`（扫码登录一次长期有效）。
`state()` 用 WeakSet 去掉循环引用后 `JSON.stringify` 再取回（直接 stringify 会抛错）。

**实测可用**：
- `info`：标题/正文/作者/点赞/收藏/评论数/图片列表/视频地址/话题
- `subtitle`：正文（小红书没有字幕轨，正文就是"字幕"）
- `download`：图文逐张下载；视频取 `note.video.media.stream.h264[0].masterUrl`
- `search`：`search_result?keyword=` 页的 `state.search.feeds`
- `trending`：`/explore` 发现页推荐流
- `user`：`/user/profile/<id>` 页

**做不到 / 走另一条路**：

| 能力 | 说明 |
|---|---|
| comments | 评论是独立接口，不在 SSR 里 → `xhs read <id> --comments`（xhs-cli 自带签名浏览器） |
| write（发图文/评论/点赞） | 走 `xhs post` / `xhs comment` / `xhs like`；本适配器显式 UNSUPPORTED 并给出命令 |

**为什么不用 xhs-cli 的 `--qrcode` 登录**：它要下载 Camoufox/Camoucat 浏览器（GitHub releases，
本机首次 404、后来能下但 1.4 GB），且它的 search 实测 15 秒超时。
读取全部改走自己的无头 Edge，更快也更可控。

---

## 4. YouTube —— 代码就绪，等网络

**实现**：yt-dlp（`-J` 取 JSON、`--write-auto-subs` 取字幕、`bv*+ba` 下载、`ytsearch` 搜索）。
VTT 会去时间轴/标签/重复行；`--srt` 时重建合法 SRT。

**实测**：本机 `www.youtube.com` TCP 可连但 TLS 被重置（`WinError 10054`），
`vh doctor` 因此报 `network: false`、`vh info <YT链接>` 报 `NETWORK` —— **这是正确行为**。

**边界**：comments 需 Data API Key；write 需 Google OAuth + 上传权限审核。

---

## 5. 跨平台注意

1. **登录态位置**：B站 `~/.bilibili-cli/credential.json`；小红书 `~/.video-hub/edge-profile`；
   抖音不需要。Cookie 明文导出（`vh login`）落在 `~/.video-hub/cookies/<platform>.txt`。
2. **Edge profile 独占**：同一 profile 不能被两个 Edge 进程同时占用。
3. **风控**：抖音/小红书自动化易触发限流，建议用小号。
4. **下载目录**：`~/Downloads/video-hub/<platform>/`，`VIDEO_HUB_DIR` 可改根目录。
5. **适配器要薄**：平台改版只改 `adapters/<platform>.py` 一个文件。

---

## 6. 复验命令

```powershell
python scripts/vh.py doctor
python scripts/vh.py info   BV1GJ411x7h7
python scripts/vh.py subtitle BV1GJ411x7h7 --srt D:\tmp\t.srt
python scripts/vh.py comments BV1GJ411x7h7 --max 2
python scripts/vh.py trending --platform bilibili --max 2
python scripts/vh.py info "https://www.douyin.com/video/7577614489533680959"
python scripts/vh.py trending --platform xiaohongshu --max 3
python scripts/vh.py info "https://www.youtube.com/watch?v=dQw4w9WgXcQ"   # 预期 NETWORK
```

---

## 5. 微信公众号（mp.weixin.qq.com）—— 纯 HTTP，免登录

**做法**：直接用浏览器 UA 抓文章 HTML，正文在 `id="js_content"` 容器里；
标题取 `#activity-name`，作者取 `var nickname`，时间取 `var ct`（unix 秒）。
正文图片在 `data-src`（不是 `src`，`src` 是占位图）。

**实测**：抓《AI正在血洗短剧行业》成功，标题/作者/3783 字正文，`digest` 出的要点与金句可用。

**做不到**：搜索（要搜狗微信或公众号后台）、评论（要微信环境）、发布（后台）。

**坑**：非浏览器 UA 会被替换成"环境异常"页；文章被删/违规时要能识别并报 `UNSUPPORTED`。

---

## 6. 知乎 —— 无头 Edge 读 DOM

**做法**：裸 HTTP 会 403/风控页，签名随时变，所以让浏览器加载，再用 JS 读
`.RichText.ztext` 正文、`.QuestionHeader-title` 标题、`.AuthorInfo-name` 作者。

**实测**：`https://www.zhihu.com/question/19550225` 读到标题 + 3352 字正文（匿名可读）。
热榜 `/hot` 与站内搜索会弹登录框 —— 适配器现在会明确报 `NEED_LOGIN` 并提示 `vh login zhihu`，
不再返回空列表冒充成功。

**做不到**：评论（签名接口）、发布。

---

## 7. GitHub —— api.github.com

**做法**：`api.github.com` 国内直连可用（`github.com` 网页会超时）。设 `GITHUB_TOKEN`
把限流从 60/小时提到 5000/小时。

**实测**：仓库 info（星数/语言/topics）、README 正文（3194 字）、热榜（高星且近半年有推送）、
搜索、issues 全部通。

**映射说明**：`comments` 在 GitHub 上映射成"open issues 列表"（GitHub 没有传统评论）；
`download` 优先下最新 release 资产，没有就下 `codeload` 的仓库 zip。

**做不到**：写（Issue/Star/Release 需要写权限 token，本适配器只读）。

---

## 8. 视频号 —— 只能读标题/封面，其余明确报错

**结论（2026-12-21 实测）**：`channels.weixin.qq.com` 分享页在公开浏览器里只返回
"请在微信客户端打开"，既没有正文也没法解出视频地址；即使拿到 `og:video`，
地址带时效签名，离开微信环境就 403。

所以适配器只做 `info / subtitle`（能读到时），并且**在 doctor 里就把 `capability` 标成 false**，
`download/search/comments/user/trending/write` 全部显式 `UNSUPPORTED` 并给出可行替代：
手机微信分享到「文件传输助手」→ 电脑端落盘 → 交给 `video-craft`。

不伪装成"能抓"，这是刻意的。

---

## 9. 整理层（digest）—— 与平台解耦

整理逻辑不在适配器里，在 `adapters/organize.py` + `adapters/store.py` + `adapters/digest.py`：

- 适配器只负责"吐 info 和正文"，整理对所有平台一视同仁
- 五步：清洗 → 要点 → 金句 → 结构（钩子/冲突/反转/落点）→ 标签
- 指纹 `sha1(平台+ID+正文前300字)` 去重，索引在 `~/.video-hub/index.json`
- 落盘为带 front matter 的 Markdown，末尾附"给 AI 的加工提示"

新增平台时**不需要**动整理层；只有当正文来源变化（比如要接视频字幕）才需要实现 `subtitle`。
