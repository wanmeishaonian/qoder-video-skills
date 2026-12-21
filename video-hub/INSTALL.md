# 安装与登录

## 0. 环境

- Python 3.9+（本机 3.13）。`vh.py` 与 B站/抖音适配器只用标准库
- 小红书适配器需要 `websocket-client`（无头 Edge 走 CDP）
- `Microsoft Edge`（系统自带即可）
- 可选：`ffmpeg`（B站 DASH 合并）、`yt-dlp` + 代理（仅 YouTube）

## 1. 一条命令看现状

```powershell
python scripts/vh.py doctor
```

逐平台输出 `checks`，每项带 `ok` / `detail` / `hint`。**先看这个再决定装什么。**

依赖安装：

```powershell
python -m pip install websocket-client     # 小红书无头桥
uv tool install yt-dlp                     # 仅 YouTube 需要
winget install Gyan.FFmpeg                 # B站音视频合并
```

## 2. B站（唯一开箱即用的平台）

```powershell
# 装 bilibili-full，或用环境变量指过去
$env:VH_BILI = "D:\path\to\bilibili-full\scripts\bili.py"

# 只需登录一次（扫码）
python C:\Users\<你>\.workbuddy\skills\bilibili-full\scripts\bili.py login
python C:\Users\<你>\.workbuddy\skills\bilibili-full\scripts\bili.py status   # logged_in: true
```

凭据在 `~/.bilibili-cli/credential.json`，与 bilibili-full 共用，不需要二次登录。

## 3. 抖音（不需要登录）

`info / subtitle / download` 读分享页 SSR，**匿名即可**。自检：

```powershell
python scripts/vh.py info "https://www.douyin.com/video/7577614489533680959"
```

## 4. 小红书（扫码一次）

```powershell
python scripts/vh.py login xiaohongshu
```

- 会弹出一个独立 Edge 窗口（不是你的日常配置），二维码截图同步存到 `~/.video-hub/login-xiaohongshu.png`
- 扫码后自动检测到 `web_session`，把 Cookie 导出到 `~/.video-hub/cookies/xiaohongshu.txt`，然后关闭窗口
- 登录态长期留在 `~/.video-hub/edge-profile`；之后再跑任何小红书动词都直接复用

## 5. 抖音想登录（可选，评论/发布仍然不行）

```powershell
python scripts/vh.py login douyin
```

登录只影响"能否看到需要登录的内容"，**不会解锁评论/搜索/发布**——那些要 a_bogus 签名或开放平台资质。

## 6. 目录与环境变量

| 变量 / 路径 | 作用 | 默认 |
|---|---|---|
| `VIDEO_HUB_DIR` | 下载根目录 | `~/Downloads/video-hub` |
| `VH_BILI` | `bili.py` 绝对路径 | 自动在 skills 目录找 |
| `VH_EDGE_PROFILE` | 无头 Edge 的配置目录（登录态在这） | `~/.video-hub/edge-profile` |
| `VH_EDGE_PORT` | CDP 调试端口 | `9411` |
| `VH_DEBUG` | `1` 打印异常堆栈 | 关 |
| `HTTPS_PROXY` | 给 yt-dlp 走代理（YouTube 必需） | 继承系统 |

## 7. 装成 Agent Skill

把整个 `video-hub/` 复制到 skills 目录即可：

```
~/.workbuddy/skills/video-hub/
~/.agents/skills/video-hub/
```

## 8. 验收

```powershell
python scripts/vh.py doctor
python scripts/vh.py info BV1GJ411x7h7
python scripts/vh.py info "https://www.douyin.com/video/7577614489533680959"
python scripts/vh.py trending --platform xiaohongshu --max 3
```

四条都 `ok: true` 即装好。

> 注意：同一时间只能有一个进程占用 `~/.video-hub/edge-profile`。
> `vh` 会自己管生命周期；手工调试时先关掉残留的 Edge 再跑。

---

## 9. v2.0 新增：更渠道与整理

### 新增渠道
| 渠道 | 需要什么 | 说明 |
|---|---|---|
| 微信公众号 | 什么都不用 | 直接贴 `mp.weixin.qq.com/s/...` 链接即可 |
| 知乎（单篇） | 什么都不用 | 匿名可读正文；热榜/搜索要登录 |
| 知乎（热榜/搜索） | `vh login zhihu` 扫码一次 | Cookie 存进 `~/.video-hub/edge-profile` |
| GitHub | 可选 `GITHUB_TOKEN` | 不设 60 次/小时，设了 5000 次/小时 |
| 视频号 | — | 公开环境只能读标题/封面，其余会明确报错 |

```powershell
vh login zhihu          # 弹窗出二维码，扫完自动收 z_c0
setx GITHUB_TOKEN "ghp_xxx"   # 可选，提高 GitHub 限流额度
```

### 整理（digest）
```powershell
vh digest <链接> --to "C:\Users\<你>\Documents\知识库\原始资料"
vh digest <链接> --dry        # 只打印 Markdown，不落盘
vh digest <链接> --force      # 已整理过也重写
```

- 索引：`~/.video-hub/index.json`（指纹 → 文件路径），删了这个文件等于重置去重
- 产物：`<平台>-<标题>-<日期>.md`，带 front matter 与「给 AI 的加工提示」
- 默认输出目录：`~/Downloads/video-hub/digest`
