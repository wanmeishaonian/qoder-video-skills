# 排错手册：报错文本 → 处理动作

## 先跑这个

```powershell
python scripts/vh.py doctor
```

输出里 `ready: false` 的那一项就是根因，不要急着看别的。

---

## NEED_SETUP（退出码 4）

| 提示 | 处理 |
|---|---|
| `bilibili-full 不在` | 装到 `~/.workbuddy/skills/bilibili-full`，或设 `$env:VH_BILI` |
| `缺少 websocket-client` | `python -m pip install websocket-client` |
| `yt-dlp 不在` | `uv tool install yt-dlp`（仅 YouTube） |
| `Edge 找不到` | 装 Edge；或设 `$env:VH_EDGE_BIN` 指向 msedge.exe |
| `ffmpeg 不在` | `winget install Gyan.FFmpeg`（B站音视频合并） |

---

## NEED_LOGIN（退出码 5）

| 平台 | 动作 |
|---|---|
| B站 | `bili.py login`（扫码，凭据存 `~/.bilibili-cli`） |
| 小红书 | `python scripts/vh.py login xiaohongshu`，扫弹出的二维码 |
| 抖音 | **不需要登录**；`info/subtitle/download` 都走匿名分享页 |

登录态为什么会"自己失效"：Cookie 大约 30 天滚动过期；`vh doctor` 里
`logged_in: false` 就是需要重扫。

---

## UNSUPPORTED（退出码 3）—— 不是 bug，是平台不给

| 请求 | 现实 | 替代 |
|---|---|---|
| 抖音 comments/search/user/trending | 需 a_bogus 签名，签名随前端版本变 | 浏览器 GUI 打开页面读 |
| 抖音 write | 需抖音开放平台企业资质 | 官方开放平台申请 |
| 小红书 comments | 评论接口不在 SSR，需签名 | `xhs read <id> --comments` |
| 小红书 write | 发布/评论需专用签名浏览器 | `xhs post` / `xhs comment` / `xhs like` |
| YouTube comments | 需 Data API Key | 申请 Key 后扩展适配器 |
| YouTube write | 需 Google OAuth + 上传审核 | 同上 |

**遇到 UNSUPPORTED 不要重试、不要换参数、不要加 Cookie** —— 一定是另一个路径的事。

---

## NETWORK（退出码 6）

| 现象 | 原因 | 处理 |
|---|---|---|
| YouTube `WinError 10054` | TLS 被重置 | 挂代理，`$env:HTTPS_PROXY` |
| 抖音/小红书超时 | 出口 IP 被限 | 换网络/等一会/小号 |
| `SSLError` | 系统证书问题 | 检查系统时间；代理证书 |

---

## PARSE（退出码 7）—— 平台改版了

| 现象 | 定位 |
|---|---|
| 抖音 `_ROUTER_DATA` 取不到 | 分享页结构变了，改 `adapters/douyin.py:info` |
| 小红书 `__INITIAL_STATE__` 空 | 页面改版或未登录，先 `vh doctor --platform xiaohongshu` |
| B站 `-352` | 风控，`bili.py` 会自动退避；频繁出现就慢下来 |
| B站 `-403` | 权限不足（大会员/充电专属） |

---

## Edge / 浏览器类

| 现象 | 原因 | 处理 |
|---|---|---|
| `profile is already in use` | 同一 profile 被两个 Edge 占用 | 关掉残留 `msedge.exe` 再跑 |
| `CDP 连不上 9411` | 端口被占或 Edge 启动失败 | 换 `$env:VH_EDGE_PORT`；`VH_DEBUG=1` 看堆栈 |
| `state() 返回空` | 页面还没渲染完 | 适配器已带 `wait`；网络慢时调大 |
| 登录窗口不弹二维码 | 页面被拦或 UA 不对 | 看 `~/.video-hub/login-<platform>.png` 截图 |

---

## 抖音下载

| 现象 | 原因 | 处理 |
|---|---|---|
| `403 Forbidden` | 用了 `playwm` / `ratio=720p` | 用适配器的 `_pick_play_url()`，别手拼 |
| 下到 0 字节 | 探测通过但写入失败 | 检查磁盘/路径；重跑会覆盖 |
| 无音轨 | 图文作品 | 抖音图文只有图片，用 `--images` |

---

## Cookie 相关（已废弃的老办法，别再试）

- `yt-dlp --cookies-from-browser edge` → `Could not copy Chrome cookie database`（数据库被占用 + App-Bound 加密）
- `yt-dlp --cookies-from-browser chrome` → `Failed to decrypt with DPAPI`
- 手工复制 `Cookies` 文件 → 解不开
- **正确做法**：让浏览器自己带登录态跑（`vh login` + `~/.video-hub/edge-profile`），需要导出时走 CDP

---

## 还是不行

1. `$env:VH_DEBUG=1` 重跑，拿到完整堆栈
2. 把 `doctor` 输出 + 报错原文贴出来
3. 平台监督：改版通常先坏 `info`，`info` 挂了就是结构变了

---

## 新增渠道的常见报错（v2.0）

| 现象 | 原因 | 处理 |
|---|---|---|
| 公众号返回"环境异常" | UA 被识别成非浏览器 | 适配器已带浏览器 UA；仍失败就是文章限制 |
| 公众号 `PARSE: 没找到正文容器` | 文章被删/需验证 | 浏览器里确认能打开 |
| 知乎 `NEED_LOGIN: 热榜要登录` | 未登录知乎 | `vh login zhihu` 扫码（`z_c0`） |
| 知乎正文只有几百字 | 回答被折叠 / 需展开 | 换回答链接，或人工展开后重跑 |
| GitHub `NEED_LOGIN: API 限流` | 未设 token（60/h） | `setx GITHUB_TOKEN <PAT>` |
| GitHub `UNSUPPORTED: 找不到资源` | 私有仓库/已删除 | 确认仓库存在；私有要 token 权限 |
| 视频号 `UNSUPPORTED: 请在微信客户端打开` | 平台限制 | 手机分享到文件传输助手，再本地处理 |
| `digest` 要点抽到标题/代码 | 文档是 Markdown | 已在 `strip_markdown` 处理；若仍出现，检查正文是否含未闭合的 ``` 代码块 |
| `digest` 返回 `duplicate: true` | 这条整理过 | 正常，返回的是首次路径；要重写加 `--force` |
| `digest` 标签贴错类目 | 词典命中太宽 | 调 `adapters/organize.py` 的 `CATS`；长文已要求命中 2 个词 |
