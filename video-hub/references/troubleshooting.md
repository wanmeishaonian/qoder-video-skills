# 报错 → 处理动作

先跑 `vh doctor`，多数问题它在 `checks` 里已经点名。下表按实际报错文本索引。

## NEED_SETUP（缺上游工具）

| 报错文本 | 原因 | 处理 |
|---|---|---|
| `缺少命令行工具 yt-dlp` | 没装 yt-dlp | `uv tool install yt-dlp` |
| `找不到 bilibili-full 的 bili.py` | B 站桥接目标缺失 | 装 `bilibili-full`，或设 `VH_BILI=<绝对路径>\bili.py` |
| `未安装小红书上游 CLI（xhs-cli）` | 小红书没有上游 | `agent-reach add xiaohongshu` 或 `uv tool install xhs-cli` |
| `找不到可执行文件：xhs` | 装了但不在 PATH | 把 uv 的 bin 目录加入 PATH，重开终端 |

## NEED_LOGIN（缺登录态）

| 报错文本 | 平台 | 处理 |
|---|---|---|
| `Fresh cookies (not necessarily logged in) are needed` | 抖音 | 导出 Cookie 到 `~/.video-hub/cookies/douyin.txt` |
| `Bilibili is not logged in` / `bili.py` 报未登录 | B站 | 跑 `bilibili-full` 的 `bili.py login` 扫码 |
| `小红书未登录` / `请先登录` / `401` | 小红书 | `xhs login` 扫码，或把 Cookie 写入 `~/.video-hub/cookies/xiaohongshu.txt` |
| `Sign in to confirm you're not a bot` | YouTube | 加 Cookie：`~/.video-hub/cookies/youtube.txt` |

**Cookie 怎么导出**：浏览器装 "Get cookies.txt LOCALLY" 类扩展 → 在该平台页面点导出 →
存成上面的路径（Netscape 格式）。**不要**用 `--cookies-from-browser`：本机实测
Edge 报 `Could not copy Chrome cookie database`、Chrome 报 `Failed to decrypt with DPAPI`
（App-Bound Encryption），这条路走不通，别浪费时间。

## NETWORK（网络不通）

| 报错文本 | 平台 | 处理 |
|---|---|---|
| `WinError 10054` / `SSL` 握手失败 / `Unable to download API page` | YouTube | 国内直连被墙，配代理后设 `HTTPS_PROXY` 再试 |
| `短链还原失败` | 抖音 | 换完整分享链接（`douyin.com/video/<id>`）重试 |
| `执行超时` | 任意 | 加 `--timeout 600`，或换网络 |

## UNSUPPORTED（平台没这能力）

| 报错文本 | 含义 | 替代 |
|---|---|---|
| `抖音评论接口需要 a_bogus 签名 + 登录 Cookie` | 抖音评论读不到 | 浏览器 GUI 打开视频页 |
| `抖音站内搜索无公开 API` | 抖音搜不了 | `douyin-open-cli` 查已授权作品，或 GUI |
| `YouTube 评论需要官方 Data API` | YT 评论读不到 | Google Cloud 建项目拿 Key |
| `小红书无公开热榜接口` | 小红书没热榜 | GUI |
| `抖音写操作…无法通过公开接口完成` | 抖音不能自动发布 | 开放平台（需企业资质）或 App |
| `小红书不支持写操作：post 之外的 action` | 小红书只能发图文 | 视频发布走创作者平台 |

## PARSE（上游改版）

| 报错文本 | 处理 |
|---|---|
| `yt-dlp 失败：ERROR: [Douyin] …` 且非 Cookie 问题 | `uv tool update yt-dlp`；仍失败说明摘要逻辑变了，改 `adapters/douyin.py` |
| `bili.py 输出异常` | 检查 bilibili-full 版本；B 站接口常改字段名 |
| `xhs-cli 所有候选命令都失败` | 上游子命令改名了，在 `adapters/xiaohongshu.py` 的 `_try` 里加一条候选 |

## 其他

- **`认不出这个链接属于哪个平台`**：用 `--platform bilibili|douyin|xiaohongshu|youtube` 显式指定。
- **`未知动词`**：`vh --help` 看 8 个动词；`vh platforms` 看平台列表。
- **想看堆栈**：`$env:VH_DEBUG=1` 后重跑。
- **透传上游命令**：`vh raw <platform> <上游参数…>`，例如 `vh raw bilibili status`。
