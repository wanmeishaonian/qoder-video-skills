# 安装与凭据准备

## 0. 环境要求

- Python 3.9+（本机 3.13.16），只用标准库；`vh.py` 自身零第三方依赖
- `ffmpeg`：B 站 DASH 音视频合并、YouTube 封装需要
- `yt-dlp`：抖音 / YouTube 的读写底座

## 1. 一条命令自检

```powershell
python scripts/vh.py doctor
```

它逐平台输出 `checks`，每项带 `ok` / `detail` / `hint`。**先看这个，再决定装什么**。

## 2. 装依赖

```powershell
# yt-dlp（抖音 / YouTube 必需）
uv tool install yt-dlp
# 没有 uv 就用：pip install -U yt-dlp

# ffmpeg（Windows）
winget install Gyan.FFmpeg
```

## 3. 让 B 站动起来（推荐先做，它是唯一开箱即用的平台）

```powershell
# a) 装 bilibili-full
git clone https://github.com/wanmeishaonian/qoder-video-skills
# 把 bilibili-full/ 放到 ~/.workbuddy/skills/ 下，或设环境变量：
$env:VH_BILI = "D:\path\to\bilibili-full\scripts\bili.py"

# b) 登录一次（扫码）
python C:\Users\<你>\.workbuddy\skills\bilibili-full\scripts\bili.py login
python C:\Users\<你>\.workbuddy\skills\bilibili-full\scripts\bili.py status   # 应显示 logged_in: true
```

凭据保存在 `~/.bilibili-cli/credential.json`，**与 bilibili-full 共用**，不需要二次登录。

## 4. Cookie（抖音 / 小红书 / YouTube 需要）

统一目录：

```
~/.video-hub/cookies/
├── douyin.txt         # 抖音
├── xiaohongshu.txt    # 小红书
└── youtube.txt        # YouTube（仅在遇到 bot 校验时需要）
```

格式：**Netscape cookies.txt**（一行一域的制表符分隔格式）。

获取步骤：

1. 浏览器装扩展（如 "Get cookies.txt LOCALLY"）
2. 登录目标平台，打开任意视频/笔记页
3. 扩展里点 Export → 保存成上面的文件名
4. `vh doctor` 应显示该平台 `cookie: ok`

> 不要用 `yt-dlp --cookies-from-browser`：本机 Edge 报数据库被占用、Chrome 报 DPAPI 解密失败
> （App-Bound Encryption），实测走不通。

## 5. 小红书额外的上游 CLI

```powershell
agent-reach add xiaohongshu     # 推荐
# 或
uv tool install xhs-cli
xhs login                        # 扫码，按提示把 Cookie 落到 ~/.video-hub/cookies/xiaohongshu.txt
```

## 6. 目录与环境变量

| 变量 | 作用 | 默认 |
|---|---|---|
| `VIDEO_HUB_DIR` | 下载根目录 | `~/Downloads/video-hub` |
| `VH_BILI` | bili.py 绝对路径 | 自动在常见 skills 目录里找 |
| `VH_DEBUG` | `1` 打印异常堆栈 | 关 |
| `HTTPS_PROXY` | 给 yt-dlp 走代理（YouTube 必需） | 继承系统 |

## 7. 装成 Agent Skill（可选）

把整个 `video-hub/` 目录复制到 Agent 的 skills 目录，例如：

```
~/.workbuddy/skills/video-hub/
~/.agents/skills/video-hub/
```

Agent 读到 `SKILL.md` 就知道 8 个动词怎么用，不需要额外配置。

## 8. 验收

```powershell
python scripts/vh.py doctor
python scripts/vh.py info BV1GJ411x7h7
```

两条都 `ok: true` 就算装好了。其余平台按 `references/platforms.md` 的矩阵逐项补凭据。
