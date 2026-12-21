# video-hub

**B站 / 抖音 / 小红书（YouTube 备用）统一命令行入口：8 个动词，一份 JSON。**

```powershell
vh info      <链接>                    # 元信息
vh subtitle  <链接> --srt a.srt        # 字幕 / 文案 / 正文
vh comments  <链接> --max 30
vh download  <链接> --out D:\素材
vh search    "关键词"                   # 不指定平台时三平台并发
vh user      <作者>
vh trending
vh write     --action like <链接>
vh login     xiaohongshu               # 扫码一次，登录态长期有效
vh doctor                              # 逐平台自检
```

## 能力真相表（2026-12-21 实测）

| 动词 | B站 | 抖音 | 小红书 | YouTube |
|---|---|---|---|---|
| info | ✅ | ✅ 免登录 | ✅ | ⚠️ 需代理 |
| subtitle | ✅ 字幕+SRT | ✅ 文案 | ✅ 正文 | ⚠️ 需代理 |
| comments | ✅ | ❌ 需签名 | ⚠️ 用 `xhs` CLI | ❌ 需 API Key |
| download | ✅ JSON+DASH | ✅ 无水印 | ✅ 图片/视频 | ⚠️ 需代理 |
| search | ✅ | ❌ | ✅ | ⚠️ 需代理 |
| user | ✅ | ❌ | ✅ | ⚠️ 需代理 |
| trending | ✅ | ❌ | ✅ 发现页 | ⚠️ 需代理 |
| write | ✅ 三连/评论/弹幕/动态/投稿 | ❌ 需开放平台 | ⚠️ `xhs post` | ❌ 需 OAuth |

## 三个平台各自的实现路线

| 平台 | 路线 | 为什么 |
|---|---|---|
| B站 | 桥接 `bilibili-full/scripts/bili.py`（subprocess + JSON 直通） | wbi 签名、设备指纹、风控退避都已验证，零重复实现 |
| 抖音 | 纯 HTTP 读分享页 `iesdouyin.com/share/video/<id>/` 的 `_ROUTER_DATA` | yt-dlp extractor 因缺 a_bogus 签名已失效；分享页免签名免登录 |
| 小红书 | 常驻无头 Edge（CDP）读页面 `__INITIAL_STATE__` | 所有接口要 x-s 签名；让浏览器自己签名最稳 |
| YouTube | yt-dlp | 标准做法，本机需代理 |

## 结构

```
video-hub/
├── SKILL.md
├── INSTALL.md
├── scripts/vh.py            # CLI + 契约 + doctor + login
├── adapters/
│   ├── base.py              # 契约、五档错误、Netscape 导出
│   ├── _browser.py          # 常驻无头 Edge + CDP 桥（小红书用）
│   ├── bilibili.py          # 桥接 bilibili-full
│   ├── douyin.py            # 分享页 SSR（纯标准库）
│   ├── xiaohongshu.py       # 浏览器状态读取
│   └── youtube.py           # yt-dlp（含 VTT→SRT）
└── references/
    ├── platforms.md
    └── troubleshooting.md
```

## 依赖

- Python 3.9+（`vh.py` 纯标准库；无头桥需要 `websocket-client`）
- B站：`bilibili-full`（`VH_BILI` 或默认路径）
- 小红书：本机 Edge（登录一次）
- YouTube：`yt-dlp` + 代理

详见 `INSTALL.md`。

## 与 Agent Reach 的关系

Agent Reach 是**安装器 + 配置器 + 诊断器**；video-hub 是**运行时统一层**。
它把工具装上，video-hub 把它们变成同一种调用方式。两者互补，不冲突。
