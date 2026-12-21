# video-hub

**七个来源收素材 + 整理成能用的东西。一个命令入口，一份 JSON。**

```powershell
vh doctor                               # 先看谁真能用
vh info      <链接>                      # 元信息
vh subtitle  <链接> --srt a.srt          # 字幕 / 正文
vh comments  <链接> --max 30
vh download  <链接> --out D:\素材
vh search    "关键词"                     # 不指定平台时多平台并发
vh user      <作者>
vh trending
vh digest    <链接> --to <目录>           # 整理：清洗→要点→金句→结构→标签→去重→归档
vh login     xiaohongshu | douyin | zhihu
vh write     --action like <链接>
```

## 能干什么（2026-12-21 实测）

| 平台 | info | 正文 | 评论 | 下载 | 搜索 | 作者 | 热榜 | 整理 |
|---|---|---|---|---|---|---|---|---|
| B站 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 抖音 | ✅ | ✅ | ❌ 签名 | ✅ | ❌ | ❌ | ❌ | ✅ |
| 小红书 | ✅ | ✅ | ⚠️ xhs | ✅ | ✅ | ✅ | ✅ | ✅ |
| 微信公众号 | ✅ | ✅ | ❌ | ✅ 图 | ❌ | ❌ | ❌ | ✅ |
| 知乎 | ✅ | ✅ | ❌ | ✅ 图 | ⚠️ 登录 | ✅ | ⚠️ 登录 | ✅ |
| GitHub | ✅ | ✅ README | ✅ issues | ✅ release | ✅ | ✅ | ✅ | ✅ |
| 视频号 | ⚠️ 标题 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ⚠️ |
| YouTube | ⚠️ 代理 | ⚠️ | ❌ | ⚠️ | ⚠️ | ⚠️ | ⚠️ | ⚠️ |

## 五条实现路线

| 平台 | 路线 | 为什么 |
|---|---|---|
| B站 | 桥接 `bilibili-full`（subprocess + JSON 直通） | wbi 签名/风控/设备指纹已验证，零重复 |
| 抖音 | 纯 HTTP 读分享页 `_ROUTER_DATA` | yt-dlp extractor 缺 a_bogus 已失效；分享页免签名免登录 |
| 小红书 / 知乎 | 常驻无头 Edge + CDP 读页面状态 / DOM | 接口要 `x-s` / 签名，让浏览器自己签最稳 |
| 微信公众号 | 纯 HTTP 抓 `#js_content` | 服务端渲染，免登录 |
| GitHub | `api.github.com` | 结构化 JSON，最稳 |

## 整理（digest）怎么整

```
info + 正文 ─► 清洗(去emoji/话题/话术/去重) ─► 要点(打分+相似去重) ─► 金句
            ─► 结构(钩子/冲突/反转/落点) ─► 标签(13类词典) ─► 指纹去重 ─► Markdown
```

- 全本地规则，不调大模型、零成本、可复现
- 去重键 `sha1(平台 + ID + 正文前300字)`，索引 `~/.video-hub/index.json`
- 产物带 YAML front matter + 「给 AI 的加工提示」，可直接喂知识库或 Agent

## 结构

```
video-hub/
├── SKILL.md
├── INSTALL.md
├── scripts/vh.py            # CLI + 契约 + doctor + login
├── adapters/
│   ├── base.py              # 契约、五档错误
│   ├── organize.py          # 整理引擎（清洗/要点/金句/结构/标签）
│   ├── store.py             # 归档 + 指纹去重 + index.json
│   ├── digest.py            # 整理编排（跨平台复用）
│   ├── _browser.py          # 常驻无头 Edge + CDP 桥
│   ├── bilibili.py  douyin.py  xiaohongshu.py  youtube.py
│   ├── wechat.py    zhihu.py   github.py       shipinhao.py
└── references/
    ├── platforms.md
    └── troubleshooting.md
```

## 依赖

Python 3.9+（标准库为主）、`websocket-client`（浏览器桥）、本机 Edge；
B站需 `bilibili-full`；YouTube 需 `yt-dlp` + 代理。

详见 `INSTALL.md`。

## 与 Agent Reach 的关系

Agent Reach 是**安装器 + 配置器 + 诊断器**（宽而浅，基本只读）；
video-hub 是**运行时统一层 + 整理层**（窄而深、可写、可归档）。互补，不冲突。
