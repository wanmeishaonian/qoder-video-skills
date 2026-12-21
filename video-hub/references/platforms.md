# 平台能力、实现方式与实测证据

本文件记录每个平台"为什么只能做到这一步"。能力结论来自本机 2026-12-21 的逐条实测，
不是根据文档推测。平台改版后请重新跑 `vh doctor` 与本文件末尾的验收命令。

---

## 1. B站（bilibili）—— 深到底，全部可写

**实现方式**：不重复实现，直接桥接 `bilibili-full` 的 `scripts/bili.py`（subprocess + JSON 直通）。
好处是 B 站的 wbi 签名、设备指纹、风控退避、字幕解压这些脏活都已经在里面验证过，
video-hub 只做"统一动词 → 子命令"的翻译，零重复代码。

**依赖**：
- `bili.py`。查找顺序：环境变量 `VH_BILI` → `~/.workbuddy/skills/bilibili-full/scripts/bili.py` →
  `~/.agents/skills/bilibili-full/scripts/bili.py` → 同级目录 `../bilibili-full/scripts/bili.py`
- 登录态：`~/.bilibili-cli/credential.json`（SESSDATA / bili_jct / buvid 系列）

**动词映射**：

| 统一动词 | 实际子命令 |
|---|---|
| info | `video <id> --pages` |
| subtitle | `video <id> --subtitle` / `--srt <path>` |
| comments | `video <id> --comments --max N` |
| download | `download <id> --out <dir> --qn 80`（`--audio-only` / `--cover`） |
| search | `search <kw> --type video --max N --page P` |
| user | `user <mid>` |
| trending | `hot --max N` |
| write | `like` / `coin` / `fav` / `rel` / `comment add` / `danmaku send` / `dynamic post` / `upload` |

**实测通过**（2026-12-21）：
`info BV1GJ411x7h7` 返回完整元信息；`comments --max 2` 返回真实评论含楼中楼数；
`trending --max 2` 返回热门榜；`subtitle --srt` 导出 187 行 SRT；
`search comfyui` 返回 B 站站内结果；`doctor` 读到登录账号 `初学comfyui`。

**边界**：投币/三连/关注/评论/弹幕/动态/投稿这些写操作代码已就绪但**故意未实测**
（有真实公开后果或消耗硬币），首次使用请在明确场景下确认后执行。

---

## 2. 抖音（douyin）—— 读需要 Cookie，写只能靠开放平台

**实现方式**：yt-dlp 的 `Douyin` extractor（`--cookies` 自动带上 `~/.video-hub/cookies/douyin.txt`），
短链 `v.douyin.com/xxx` 先用移动 UA 走一次重定向还原成 `douyin.com/video/<id>`。

**实测结论（重要）**：
- yt-dlp 2026.12.12 抓抖音会报 `Fresh cookies (not necessarily logged in) are needed`。
  **即"匿名也能取"的时代结束了**，没有 Cookie 就取不到任何东西。
- `--cookies-from-browser edge`：`Could not copy Chrome cookie database`（浏览器占用数据库）
- `--cookies-from-browser chrome`：`Failed to decrypt with DPAPI`（Chrome v127+ 的 App-Bound Encryption）
- 所以本机唯一可行路径是**扩展导出 Netscape 格式 cookie 文件**，放到
  `~/.video-hub/cookies/douyin.txt`。video-hub 检测到文件就自动加 `--cookies`。

**能力边界**：

| 能力 | 状态 | 原因 |
|---|---|---|
| info / download | ⚠️ 有 Cookie 即可 | yt-dlp extractor |
| subtitle（取文案/自动字幕） | ⚠️ 有 Cookie 即可 | 抖音无独立字幕轨，取作者文案 |
| comments | ❌ | Web 接口要 `a_bogus` 签名 + Cookie，签名随前端版本变 |
| search / user / trending | ❌ | 同上，无公开接口 |
| write（点赞/评论/发布） | ❌ | 只能走抖音开放平台：需企业资质 + 应用审核 + `video.create` 权限 |

**替代方案**：评论/搜索用浏览器 GUI；已授权场景用本机 `douyin-open-cli`（只能查已授权作品/收藏，无发布权限）。

---

## 3. 小红书（xiaohongshu）—— 全靠上游 CLI

**实现方式**：委托给 `xhs-cli`（`xhs` / `xiaohongshu` / `xhs-cli` 三个可执行名都探测）。
不自己实现签名：小红书网页与 App 接口都要 `x-s` / `x-t`，由 JS 运行时生成，纯 Python 复刻必然随版本失效。

因为上游子命令命名在不同版本间不统一，适配器采用"候选命令形态依次尝试"的策略
（例如 info 依次试 `note <url> --json` → `read <url> --json` → `info <url>` → `read <url>`），
拿到 JSON 就归一化，拿不到就返回 `raw_text` 并标记来源命令。

**依赖（本机当前都没装）**：
```powershell
agent-reach add xiaohongshu     # 推荐：含登录引导
# 或
uv tool install xhs-cli
```
Cookie 放 `~/.video-hub/cookies/xiaohongshu.txt`（也兼容 `~/.xhs/cookie.txt`、
`~/.agent-reach/cookies/xiaohongshu.txt`）。未满足时所有动词报 `NEED_SETUP` / `NEED_LOGIN`。

**能力边界**：读写都依赖 Cookie；`post` 只支持**图文**，视频发布 xhs-cli 与官方开放接口都不提供（需 App/创作者平台）。

---

## 4. YouTube —— 能用，但要代理

**实现方式**：yt-dlp（`-J` 取 JSON、`--write-auto-subs` 取字幕、`bv*+ba` 下载、`ytsearch` 搜索）。

**实测结论**：本机 `www.youtube.com:443` 直连 SSL 握手失败 / `WinError 10054`，
所以 `vh info <youtube链接>` 返回 `code: NETWORK`（**这是正确行为，不是 bug**）。
接通代理后同一命令即可用。

**能力边界**：

| 能力 | 状态 | 原因 |
|---|---|---|
| info / subtitle / download / search / user | ⚠️ 需代理 | yt-dlp 已支持，含自动字幕转 SRT |
| trending | ⚠️ 需代理 | 走 `youtube.com/feed/trending`，可能需 Cookie |
| comments | ❌ | 需 YouTube Data API v3 的 Key + 配额 |
| write（上传/点赞/评论） | ❌ | 需 Google OAuth + `youtube.upload` 权限 + 配额审核 |

**字幕处理**：优先 `zh-Hans/zh-CN/zh/en.*`；VTT 会去掉时间轴、标签、重复行转纯文本，
`--srt` 时按 VTT 的 cue 重新生成合法 SRT。

---

## 5. 跨平台注意事项

1. **Cookie 统一收口**：`~/.video-hub/cookies/<platform>.txt`，Netscape 格式，一行一域。
2. **只用小号**：抖音/小红书风控严格，自动化行为容易触发限流或封号，务必用小号。
3. **越高层越脆**：适配器都保持"薄"，平台改版只改 `adapters/<platform>.py` 一个文件。
4. **下载默认目录**：`~/Downloads/video-hub/<platform>/`，可用环境变量 `VIDEO_HUB_DIR` 改根目录。
5. **代理**：yt-dlp 相关平台可通过 `HTTPS_PROXY` 环境变量走代理，本 skill 不改系统代理设置。

---

## 6. 复验命令（改版后请重跑）

```powershell
python scripts/vh.py doctor
python scripts/vh.py info   BV1GJ411x7h7
python scripts/vh.py subtitle BV1GJ411x7h7 --srt D:\tmp\t.srt
python scripts/vh.py comments BV1GJ411x7h7 --max 2
python scripts/vh.py trending --platform bilibili --max 2
python scripts/vh.py search "comfyui" --max 2          # 四平台并发
python scripts/vh.py info "https://www.douyin.com/video/7577614489533680959"   # 预期 NEED_LOGIN
python scripts/vh.py info "https://www.youtube.com/watch?v=dQw4w9WgXcQ"       # 预期 NETWORK
python scripts/vh.py info "https://www.xiaohongshu.com/explore/xxxx"          # 预期 NEED_SETUP
```
