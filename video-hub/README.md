# video-hub

**四个视频平台（B站 / 抖音 / 小红书 / YouTube），一套动词，一份输出。**

```powershell
vh info      <链接>          # 元信息
vh subtitle  <链接> --srt a.srt
vh comments  <链接> --max 30
vh download  <链接> --out D:\素材
vh search    "关键词"         # 不指定平台时四平台并发
vh user      <作者>
vh trending
vh write     --action like <链接>
vh doctor                     # 逐平台自检
```

B站、抖音、小红书、YouTube 的链接格式自动识别；认不出用 `--platform` 指定。

## 为什么需要它

各平台工具各说各话：B 站有自己的 CLI、抖音要靠 yt-dlp、小红书要靠第三方 CLI、YouTube 又是另一套。
Agent 每换一个平台就要换一套参数和一套解析。

video-hub 把这些收敛成 **8 个动词 + 统一 JSON 契约 + 五档错误码**：

```json
{"ok": true,  "platform": "bilibili", "verb": "info", "data": {…}}
{"ok": false, "platform": "douyin", "verb": "info", "code": "NEED_LOGIN",
 "error": "需要登录态/Cookie", "hint": "导出 Cookie 到 ~/.video-hub/cookies/douyin.txt"}
```

错误码 `UNSUPPORTED / NEED_SETUP / NEED_LOGIN / NETWORK / PARSE` 直接对应"下一步该干什么"，
**平台做不到就明说，不返回半截数据、不假装成功**。

## 能力真相表

| 动词 | B站 | 抖音 | 小红书 | YouTube |
|---|---|---|---|---|
| info | ✅ | ⚠️ 需 Cookie | ⚠️ 需 xhs-cli | ⚠️ 需代理 |
| subtitle | ✅ | ⚠️ 需 Cookie | ⚠️ 需 Cookie | ⚠️ 需代理 |
| comments | ✅ | ❌ | ⚠️ 需 Cookie | ❌ |
| download | ✅ | ⚠️ 需 Cookie | ⚠️ 需 Cookie | ⚠️ 需代理 |
| search | ✅ | ❌ | ⚠️ 需 Cookie | ⚠️ 需代理 |
| user | ✅ | ❌ | ⚠️ 需 Cookie | ⚠️ 需代理 |
| trending | ✅ | ❌ | ❌ | ⚠️ 需代理 |
| write | ✅ 三连/评论/弹幕/动态/投稿 | ❌ 需开放平台 | ⚠️ 仅图文 | ❌ 需 OAuth |

✅ 本机实测通过　⚠️ 代码就绪、缺凭据/代理/上游　❌ 平台不提供

## 结构

```
video-hub/
├── SKILL.md                       # Agent 读的说明书
├── INSTALL.md                     # 从零安装 + 凭据准备
├── scripts/vh.py                  # 统一入口（CLI + 契约 + doctor）
├── adapters/                      # 一个平台一个文件，可单独替换
│   ├── base.py                    # 契约与五档错误
│   ├── bilibili.py                # 桥接 bilibili-full，零重复实现
│   ├── douyin.py                  # yt-dlp + Cookie
│   ├── xiaohongshu.py             # 委托 xhs-cli
│   └── youtube.py                 # yt-dlp（含 VTT→SRT）
└── references/
    ├── platforms.md               # 每平台实现方式与实测证据
    └── troubleshooting.md         # 报错文本 → 处理动作
```

## 加一个平台

写 `adapters/<name>.py`，在 `adapters/__init__.py` 的 `ADAPTERS` 加一行，其余不动。

## 依赖

- Python 3.9+（`vh.py` 纯标准库）
- `yt-dlp`：`uv tool install yt-dlp`
- `ffmpeg`：音视频合并
- B站：`bilibili-full`（`VH_BILI` 指向 `bili.py`）
- 抖音/小红书：Cookie 文件 / `xhs-cli`

详见 `INSTALL.md`。

## 与 Agent Reach 的关系

Agent Reach 是**安装器 + 配置器 + 诊断器**（装 yt-dlp/twitter-cli/xhs-cli、挂 MCP、写 SKILL.md、doctor 查连通）；
video-hub 是**运行时统一层**（统一动词、统一输出、统一错误分档）。两者互补：
Reach 把工具装上，video-hub 把它们变成同一种调用方式。
