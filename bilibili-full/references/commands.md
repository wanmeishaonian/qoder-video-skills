# 命令全表

全局参数（写在子命令前后均可）：

| 参数 | 说明 |
| --- | --- |
| `--sleep 0.6` | 请求最小间隔秒数，防风控。批量任务建议 1.2 |
| `--timeout 25` | 单次请求超时秒 |
| `-v` | 打印请求 URL 到 stderr，排错用 |

约定：`BV` 可写成 `BV1xxx`、`av123`、`123`(aid)，或整条 `https://www.bilibili.com/video/BV1xxx`。
所有命令 stdout 输出 JSON；失败时 `{"ok": false, "code": N, "error": "..."}`。

---

## 账号

```powershell
bili.py status                          # 登录状态 + 等级/硬币/VIP
bili.py login --png qr.png [--timeout 180] [--no-open]
bili.py logout                          # 删除本地凭证
bili.py selftest [--bvid BV1xxx]        # 19 个只读接口自检
```

---

## 视频

```powershell
bili.py video BV1xxx                     # 详情（BV/aid/标题/UP/时长/播放/点赞/封面/简介）
bili.py video BV1xxx --pages             # 分P列表（page/cid/part/时长）
bili.py video BV1xxx --subtitle          # 全部字幕语言 + 纯文本
bili.py video BV1xxx --srt out.srt       # 导出 SRT（取第一条有内容的字幕）
bili.py video BV1xxx --danmaku --max 100 # 弹幕列表（t/mode/color/text）
bili.py video BV1xxx --comments --max 20 # 热门评论
bili.py video BV1xxx --ai                # B站官方 AI 总结（摘要 + 分段要点）
bili.py video BV1xxx --related --max 10  # 相关推荐
bili.py video BV1xxx --cid 123456        # 指定分P（字幕/弹幕/AI 都按该 cid）
bili.py video BV1xxx --raw               # 原始 API 响应
```

可组合：`video BV1xxx --subtitle --comments --ai` 一次拿全，适合"把这个视频讲清楚"。

---

## 弹幕

```powershell
bili.py danmaku list BV1xxx --max 100    # 等价于 video --danmaku
bili.py danmaku send BV1xxx --text "打卡" --at 12.5 [--mode 1]
```

`--at` 是出现秒数（会换算成毫秒）；`--mode`：1 滚动 / 4 底部 / 5 顶部。**发弹幕需登录且为公开动作。**

---

## 用户 / 内容源

```powershell
bili.py user 946974                      # UID
bili.py user 影视飓风                    # 昵称（自动搜索取第一个）
bili.py uservideos 946974 --max 20 [--page 2] [--order pubdate|click|stow]
bili.py collection 946974                # 合集 seasons + 系列 series 及条目数
bili.py dynamics 946974 --max 20 [--offset <cursor>]
bili.py feed --max 20 [--type all|video|article] [--page 2] [--offset <cursor>]
bili.py liveinfo 1                       # 房间号或主播名
```

---

## 搜索与发现

```powershell
bili.py search "AI短剧" --type video  --page 1 --max 20
bili.py search "影视飓风" --type user
bili.py search "凡人修仙传" --type media
bili.py search "某主播"   --type live
bili.py hot  --page 1 --max 20
bili.py rank --rid 0 --max 30            # rid: 0全站 1动画 4游戏 5娱乐 36知识 188科技…
```

---

## 个人内容（需登录）

```powershell
bili.py favorites                        # 我的收藏夹列表（fid/title/count）
bili.py favorites 3973784174 --page 1 --max 20
bili.py favorites --mid 946974           # 看别人的公开收藏夹
bili.py history --max 30
bili.py watchlater --max 30
bili.py following --max 50 [--page 2] [--mid 946974]
bili.py followers --max 50
bili.py dynamic mine --max 10            # 我发的动态
```

---

## 互动写入（需登录 + csrf）

```powershell
bili.py like BV1xxx [--undo]
bili.py coin BV1xxx [-n 1|2] [--also-like]
bili.py fav  BV1xxx [--fid 3973784174] [--undo]
bili.py triple BV1xxx [-n 1] [--fid ...]        # 点赞+投币+收藏，逐项返回结果
bili.py rel 946974 follow                        # follow / unfollow / block / unblock
bili.py share BV1xxx                             # 返回官方短链
bili.py comment list BV1xxx --max 20
bili.py comment add BV1xxx --text "内容"
bili.py comment del BV1xxx --rpid 123456
bili.py comment like BV1xxx --rpid 123456 [--undo]
bili.py dynamic post --text "纯文字动态"
bili.py dynamic del --dyn-id 1284148466516230161
bili.py watchlater-set add BV1xxx
bili.py watchlater-set del BV1xxx
bili.py history-del BV1xxx              # 删单条（自动按 aid 反查 kid）
bili.py history-del --kid 123456
bili.py history-del --clear             # 清空全部历史（不可逆）
```

---

## 下载

```powershell
bili.py download BV1xxx --out D:\素材 [--qn 80] [--keep]
bili.py download BV1xxx --out . --audio-only
bili.py download BV1xxx --out . --video-only
bili.py download BV1xxx --out . --cover
bili.py download BV1xxx --out . --mp4           # 旧 durl 单文件流
bili.py download BV1xxx --cid 123456            # 指定分P
```

| `--qn` | 清晰度 | 备注 |
| --- | --- | --- |
| 16 | 360P | |
| 32 | 480P | |
| 64 | 720P | |
| 74 | 720P60 | |
| 80 | 1080P | 默认 |
| 112 | 1080P+ | 需登录/大会员 |
| 120 | 4K | 需大会员 |

命名规则：`BV号_标题.mp4`（标题中的 `/ : * ? " < > |` 会被替换成 `_`）。合并成功会自动删除 `.m4s` 中间文件，`--keep` 保留。

---

## 投稿上传

```powershell
bili.py upload D:\成片.mp4 --title "标题" --check        # 只上传分片，不建稿（先跑这个）
bili.py upload D:\成片.mp4 --title "标题" --desc "简介" --tag "标签A,标签B" --tid 21
bili.py upload D:\成片.mp4 --title "标题" --cover D:\cover.jpg --dynamic "粉丝动态文案"
```

- `--tid` 分区：21 日常 / 4 游戏 / 5 娱乐 / 36 知识 / 119 鬼畜 / 138 搞笑 / 171 电子竞技 / 188 科技数码。
- 分片大小由服务端给（默认 10 MB），自动按 `chunk_size` 切片 PUT，返回 `PUT_OK` 才继续。
- 正式建稿走 `add/v3`，成功后返回 `aid`/`bvid`，稿件进入审核队列。
- 失败排查：先 `--check` 看分片是否被接受（排除编码/体积问题），再查分区 ID 与标题长度（≤80 字）。
