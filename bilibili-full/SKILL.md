---
name: bilibili-full
description: 用一条 bili.py 命令操作 B 站 Web 端几乎全部能力：视频详情/字幕/弹幕/评论/AI总结/相关推荐、UP主资料与投稿、搜索/热门/排行/合集、收藏夹/历史/稍后再看/关注/动态、点赞投币收藏三连关注拉黑、发删评论与弹幕、发删动态、音视频与封面下载（DASH 自动合并）、以及 UPOS 投稿上传。纯标准库实现，自带 wbi 签名与扫码登录。当用户提到 B站/哔哩哔哩/bilibili、要查视频/取字幕/扒素材/下载视频/做三连/发动态/投稿时使用。
author: WorkBuddy (built on public Bilibili Web API)
version: "2.0.0"
tags:
  - bilibili
  - 哔哩哔哩
  - b站
  - video
  - cli
  - agent-skill
  - download
  - upload
---

# bilibili-full —— B 站全功能操作 Skill

一个文件搞定 B 站 Web 端的绝大多数操作。**零第三方依赖**（`qrcode` 仅登录用，`ffmpeg` 仅合并音视频用），自带 wbi 签名、csrf、buvid 设备指纹与限速层。

脚本入口：`scripts/bili.py`（Windows 可直接用 `scripts/bili.cmd`）
完整命令参考：`references/commands.md`　接口与风控：`references/api-map.md`　能力边界：`references/limitations.md`

## 一、先确认登录

```powershell
python scripts/bili.py status
```

- `logged_in: true` → 直接用。
- `logged_in: false` → 运行登录，把生成的二维码 PNG **展示给用户**，让其用 B 站 App 扫码确认：

```powershell
python scripts/bili.py login --png "$env:TEMP\bili-qr.png"
```

脚本逐行输出 JSON：`qr_ready`（二维码已生成）→ `scanned`（已扫码待确认）→ `done`（凭证已写入 `~/.bilibili-cli/credential.json`）。
`expired`/`timeout` 就重新跑一次。**不要**用其它工具的 `bili login`，那套在 2026-08 改版后存不进凭证。

## 二、输出约定（给 Agent）

1. 所有命令默认输出 **JSON**：成功 `{"ok": true, ...}`，失败 `{"ok": false, "code": N, "error": "..."}`，进程退出码非 0。
2. 已做字段精简：只保留决策需要的字段（标题/UP/BV号/时长/播放/封面等），不用再自己刨 API。
3. 要原始响应加 `--raw`（仅 `video`/`user` 支持）。
4. 默认 `--sleep 0.6` 限速。批量跑（>20 次请求）建议 `--sleep 1.2`，否则易触发 `-352` 风控。
5. **绝不**把 `SESSDATA`/`bili_jct`/cookie 原文贴进聊天或写进任何文件。

## 三、四条主链路

### 1) 视频内容分析（最常用）

```powershell
python scripts/bili.py video BV1o19aBJEAo --subtitle        # 先取字幕（内容最佳来源）
python scripts/bili.py video BV1o19aBJEAo --subtitle --srt out.srt   # 导出 SRT
python scripts/bili.py video BV1o19aBJEAo --ai --comments --max 20   # 字幕不够时补 AI总结+热评
python scripts/bili.py danmaku list BV1o19aBJEAo --max 100  # 弹幕（观众真实反应，带时间点）
```

字幕缺失 → 退到 `--ai` → 再退到 `download --audio-only` 后本地 ASR。

### 2) 素材下载

```powershell
python scripts/bili.py download BV1xxx --out D:\素材 --qn 80         # 视频+音频自动合并成 mp4
python scripts/bili.py download BV1xxx --out D:\素材 --audio-only     # 只要音轨（喂 ASR）
python scripts/bili.py download BV1xxx --out D:\素材 --cover          # 只要封面图
```

`--qn`：16/32/64/74/80(1080P)/112(1080P+)/120(4K，需大会员)。DASH 分离流 + `ffmpeg -c copy` 无损合并，默认删掉中间 `.m4s`，要保留加 `--keep`。

### 3) 选题 / UP主调研

```powershell
python scripts/bili.py search "AI短剧" --type video --max 10
python scripts/bili.py hot --max 20
python scripts/bili.py rank --rid 0 --max 30
python scripts/bili.py user 946974
python scripts/bili.py uservideos 946974 --max 20 --order click
python scripts/bili.py collection 946974          # 合集/系列，适合扒成套教程
python scripts/bili.py dynamics 946974 --max 10
python scripts/bili.py video BV1xxx --related --max 10
```

### 4) 互动与发布（写操作）

```powershell
python scripts/bili.py like BV1xxx            # 点赞；--undo 取消
python scripts/bili.py coin BV1xxx -n 2       # 投币（消耗硬币，谨慎）
python scripts/bili.py fav  BV1xxx            # 收藏到默认夹；--fid N 指定；--undo 取消
python scripts/bili.py triple BV1xxx          # 一键三连（会花 1 币）
python scripts/bili.py rel 946974 follow      # follow/unfollow/block/unblock
python scripts/bili.py comment add BV1xxx --text "内容"
python scripts/bili.py comment del BV1xxx --rpid 123
python scripts/bili.py danmaku send BV1xxx --text "打卡" --at 12.5
python scripts/bili.py dynamic post --text "纯文字动态"
python scripts/bili.py watchlater-set add BV1xxx
python scripts/bili.py share BV1xxx
```

**写操作纪律**：`coin`/`triple` 花硬币、`comment`/`danmaku`/`dynamic` 会公开发布且可能被举报，执行前必须让用户点头并确认目标 BV 号；用户没明确要求就不要批量刷。

### 5) 投稿上传

```powershell
python scripts/bili.py upload D:\成片.mp4 --title "标题" --desc "简介" --tag "标签,标签2" --tid 21
python scripts/bili.py upload D:\成片.mp4 --title "标题" --check   # 只上传分片不建稿（推荐先跑这个）
```

`--tid` 是分区 ID（21=日常，171=电子竞技，138=搞笑，4=游戏…）。上传分片走 UPOS，建稿走 `add/v3`，成功后稿件进审核队列，去创作者中心看进度。
**这一步会在账号上真实产生稿件**，务必先 `--check` 验证文件能被接受，再交用户确认后正式提交。

## 四、故障速查

| 现象 | 原因 / 处理 |
| --- | --- |
| `[-101] 账号未登录` | 凭证缺失或过期，重新 `login` |
| `[-111] csrf 校验失败` | `bili_jct` 失效，重新 `login` |
| `[-352] 触发风控` | 加大 `--sleep`，换网络/等 10 分钟；不要连续重试 |
| `[-412] 请求被拦截` | UA/Referer 或接口已变更；先跑 `selftest` 定位 |
| `[-400] 请求错误` | 参数不对，常见是 `--cid` 用了别的分P |
| `[-509]/[-799]` | 请求过频，等一会 |
| 字幕空 | 该视频本身无字幕，改用 `--ai` 或音频转写 |
| `playurl` 拿不到 4K | 需要大会员登录态，`--qn 120` 才有意义 |

改完接口或换机器后先跑自检：

```powershell
python scripts/bili.py selftest            # 19 个只读接口全打一遍
```

## 五、能力边界（别承诺做不到的事）

能做：B 站 Web 端几乎所有**内容操作**——读、下载、点赞/投币/收藏/关注、评论、弹幕、动态、投稿上传。

做不到（或需要额外条件）：私信、直播开播与直播间发弹幕、充电/大会员/支付类、账号安全设置、创作中心数据报表、批量刷量、需要实名+权限的接口。详见 `references/limitations.md`。
