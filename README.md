# qoder-video-skills

给 AI Agent 用的视频技能包：**收（video-hub）→ 改（video-craft）**，B站底座单独一层。

## 三个 skill

| Skill | 一句话 | 文件 |
|---|---|---|
| **video-hub** | 一个入口收素材：B站 / 抖音 / 小红书 / 微信公众号 / 视频号 / 知乎 / GitHub，8 个动词 + 整理（digest） | 14+ |
| **bilibili-full** | B站完整 CLI（wbi 签名、投稿、三连、弹幕），video-hub 的 B 站底座 | 8 |
| **video-craft** | 本地 FFmpeg 加工：剪辑、转码、字幕烧录、关键帧、批量处理 | 4 |

```
拿素材        →  video-hub
B站深度操作   →  video-hub（内部转 bilibili-full）
加工/剪辑     →  video-craft
生成视频      →  用 H3 / Seedance / 即梦（不在本仓库）
```

## 快速开始

```powershell
# 1) 自检，看哪个平台现在能用
python video-hub\scripts\vh.py doctor

# 2) 收
python video-hub\scripts\vh.py info "https://www.bilibili.com/video/BV1xx411c7mD"
python video-hub\scripts\vh.py download "https://www.douyin.com/video/7577614489533680959" --out D:\素材

# 3) 整理：清洗正文 + 抽要点 + 打标签 + 归档成 Markdown
python video-hub\scripts\vh.py digest "https://mp.weixin.qq.com/s/xxxx" --to "C:\Users\你\Documents\知识库\原始资料"

# 4) 改
python video-craft\scripts\extract_keyframes.py in.mp4 -m scene -o frames\
python video-craft\scripts\batch_process.py in\ out\ "-c:v libx264 -crf 23"
```

## 能力真相表

| 平台 | info | 字幕/正文 | 评论 | 下载 | 搜索 | 作者 | 热榜 | 写 |
|---|---|---|---|---|---|---|---|---|
| B站 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 抖音 | ✅ | ✅ | ❌ 签名 | ✅ | ❌ | ❌ | ❌ | ❌ |
| 小红书 | ✅ | ✅ | ⚠️ xhs | ✅ | ✅ | ✅ | ✅ | ⚠️ xhs |
| 微信公众号 | ✅ | ✅ | ❌ | ✅ 图片 | ⚠️ | ✅ | ❌ | ❌ |
| 视频号 | ⚠️ | ⚠️ | ❌ | ⚠️ | ❌ | ❌ | ❌ | ❌ |
| 知乎 | ✅ | ✅ | ❌ | ⚠️ | ⚠️ | ✅ | ⚠️ | ❌ |
| GitHub | ✅ | ✅ README | ⚠️ issue | ✅ release | ✅ | ✅ | ✅ | ❌ |

✅ 实测通过　⚠️ 有限/走替代路径　❌ 平台不给，会明确报 `UNSUPPORTED`

`digest`（整理）对所有能取到正文的平台都可用。

## 设计原则

1. **一个动词表**：Agent 只记 `info/subtitle/comments/download/search/user/trending/write/digest`。
2. **五档错误码**：`UNSUPPORTED / NEED_SETUP / NEED_LOGIN / NETWORK / PARSE`，直接告诉 Agent 下一步干什么。
3. **不返回假数据**：做不到就报错并给替代路径。
4. **薄适配器**：平台改版只改 `adapters/<platform>.py` 一个文件。
