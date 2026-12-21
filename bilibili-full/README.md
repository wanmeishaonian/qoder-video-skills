# bilibili-full

B 站（哔哩哔哩）全功能命令行工具 / Agent Skill。一个 `bili.py`，覆盖 Web 端的内容浏览、互动写入、素材下载与投稿上传。

- **纯标准库**：不依赖 requests，`urllib` 直连官方 Web API。
- **自带签名**：wbi 签名、csrf、buvid3 设备指纹、自动限速。
- **机器友好**：默认输出精简 JSON，字段已裁剪，Agent 直接消费。
- **可自检**：`selftest` 一条命令打 19 个接口，接口变更立刻暴露。

## 快速开始

```powershell
python scripts/bili.py status                     # 看是否已登录
python scripts/bili.py login                      # 未登录：扫码（会输出二维码 PNG 路径）
python scripts/bili.py video BV1xxx --subtitle    # 取字幕
python scripts/bili.py download BV1xxx --out D:\素材 --qn 80
```

依赖：Python 3.10+。可选 `qrcode`（仅扫码登录）、`ffmpeg`（仅音视频合并）。

## 能力矩阵

### 读取

| 能力 | 命令 | 状态 |
| --- | --- | --- |
| 登录状态 / 账号概览 | `status` | ✅ 实测 |
| 视频详情、分P | `video` `--pages` | ✅ 实测 |
| 字幕纯文本 / 导出 SRT | `video --subtitle` / `--srt` | ✅ 实测（475 行字幕导出成功） |
| 弹幕列表（带时间点） | `video --danmaku` / `danmaku list` | ✅ 实测（1200 条） |
| 热门评论 | `video --comments` / `comment list` | ✅ 实测 |
| B站官方 AI 总结 | `video --ai` | ✅ 实测（无总结时给明确提示） |
| 相关推荐 | `video --related` | ✅ 实测 |
| UP主资料 | `user` | ✅ 实测 |
| UP主投稿列表 | `uservideos` | ✅ 实测 |
| 合集 / 系列 | `collection` | ✅ 实测 |
| 搜索（视频/用户/番剧/直播/专栏） | `search --type` | ✅ 实测 |
| 热门 / 排行榜 | `hot` `rank` | ✅ 实测 |
| 收藏夹列表与内容 | `favorites` | ✅ 实测 |
| 观看历史 | `history` | ✅ 实测 |
| 稍后再看 | `watchlater` | ✅ 实测 |
| 关注 / 粉丝 | `following` `followers` | ✅ 实测 |
| 关注动态时间线 / UP动态 | `feed` `dynamics` | ✅ 实测 |
| 直播间信息 | `liveinfo` | ✅ 实测 |
| 播放流解析 | `download` 内部 | ✅ 实测 |

### 下载

| 能力 | 命令 | 状态 |
| --- | --- | --- |
| 视频+音频下载并合并 mp4 | `download --qn 80` | ✅ 实测（51.9 MB 成片） |
| 仅音轨（喂 ASR） | `download --audio-only` | ✅ 实测 |
| 仅封面图 | `download --cover` | ✅ 实测 |
| 旧单文件流 | `download --mp4` | ⚠️ 已实现，未单独验证 |

### 写入

| 能力 | 命令 | 状态 |
| --- | --- | --- |
| 点赞 / 取消 | `like` `--undo` | ✅ 实测（`has/like` 校验 0→1→0） |
| 收藏 / 取消 | `fav` `--undo` | ✅ 实测（收藏夹列表校验进→出） |
| 稍后再看 增 / 删 | `watchlater-set add/del` | ✅ 实测（列表校验） |
| 投币 | `coin` | ⚠️ 已实现未实测（花硬币，需用户确认） |
| 一键三连 | `triple` | ⚠️ 已实现未实测（含投币） |
| 关注 / 取关 / 拉黑 | `rel` | ⚠️ 已实现未实测 |
| 发评论 / 删评论 / 赞评论 | `comment add/del/like` | ⚠️ 已实现未实测（公开发布） |
| 发弹幕 | `danmaku send` | ⚠️ 已实现未实测（公开发布） |
| 发动态 / 删动态 | `dynamic post/del` | ⚠️ 已实现未实测（公开发布） |
| 分享短链 | `share` | ⚠️ 已实现未实测 |
| 删除历史 / 清空 | `history-del` | ⚠️ 已实现未实测（不可逆） |

> "未实测"= 请求链路与已实测命令完全相同（同一 csrf + POST 通道），只是在本机验证时会真实产生**公开动作或消耗硬币/不可逆**，因此留待用户点头后再跑。不是"不能用"。

### 投稿

| 能力 | 命令 | 状态 |
| --- | --- | --- |
| 预上传 + 分片 PUT | `upload --check` | ✅ 实测（`PUT_OK`，未建稿） |
| 创建稿件 `add/v3` | `upload` | ⚠️ 已实现未实测（会真实进审核队列） |

## 与旧 bilibili-cli 的关系

- 凭证格式**完全兼容**：共用 `~/.bilibili-cli/credential.json`，装过旧版不用重新登录。
- 旧版是第三方 CLI 的封装（22 条命令、只读为主）；本版是自研单文件实现（30 条命令、含下载与投稿），并修掉了旧版两个坑：**弹幕接口返 deflate 压缩体没解压**、**字幕 JSON 被当成 API 信封解析导致永远取不到字幕**。

## 文件结构

```
bilibili-full/
├── SKILL.md                       Agent 使用说明（入口）
├── README.md                      本文件
├── INSTALL.md                     安装与凭证
├── scripts/
│   ├── bili.py                    全部功能，单文件
│   └── bili.cmd                   Windows 包装器
└── references/
    ├── commands.md                全部命令与参数
    ├── api-map.md                 接口、wbi 签名、错误码、风控
    └── limitations.md             能力边界（做不到什么、为什么）
```

## 安全与合规

- 凭证明文存本机 `~/.bilibili-cli/credential.json`（权限 600）。不要提交到 git、不要贴聊天。
- 只操作**自己的账号**。批量点赞/投币/发评论属于刷量，轻则限流重则封号，本工具默认限速也不代表鼓励这么用。
- 下载内容仅供个人学习研究，二次分发请遵守 B 站协议与原作者授权。
