---
name: video-craft
description: 本地视频加工工具箱（FFmpeg 为主，零 API、零登录）：剪辑/裁剪/合并、转码压缩、字幕烧录与提取、关键帧与场景切点提取、缩略图网格、批量处理、音视频分离。当需要剪视频、切片段、压体积、加字幕、提关键帧、做封面、批量转码时使用。素材从哪来用 video-hub；视频怎么生成用 H3/Seedance/即梦，不在本 skill。
author: WorkBuddy
version: "2.0.0"
tags: [ffmpeg, video-editing, keyframes, subtitle, transcode, batch]
---

# video-craft —— 本地视频加工（FFmpeg 三件套）

**分工一句话**：`video-hub` 负责"拿素材"，`video-craft` 负责"改素材"，生成模型负责"造素材"。

```powershell
# 提关键帧（默认场景检测）
python scripts/extract_keyframes.py in.mp4 -m scene -o frames\

# 批量转码（先 dry-run 看命令）
python scripts/batch_process.py in\ out\ "-c:v libx264 -crf 23" --dry-run

# 看片子的真实参数
ffprobe -v error -show_entries format=duration,size,bit_rate -show_entries stream=width,height,r_frame_rate,codec_name -of json in.mp4
```

## 一、四个最常用动作

### 1. 切片段（短剧拆条/二创）

```powershell
# 无损切（关键帧对齐，最快）
ffmpeg -ss 00:00:10 -i in.mp4 -to 00:00:40 -c copy out.mp4

# 精确到毫秒切（重编码，慢但准）
ffmpeg -ss 10.500 -i in.mp4 -t 12.300 -c:v libx264 -crf 18 -c:a aac out.mp4
```

> 顺序决定精度：`-ss` 放 `-i` **前**=快但吸附关键帧；放 **后**=精确但慢。

### 2. 合并片段

```powershell
# 先写列表（每行 file '路径'），再 concat
ffmpeg -f concat -safe 0 -i list.txt -c copy merged.mp4
# 编码不一致时去掉 -c copy，改 -c:v libx264 -c:a aac
```

### 3. 压体积（发平台用）

```powershell
# 1080p 通用：CRF 23 肉眼无损，体积约降 40%
ffmpeg -i in.mp4 -c:v libx264 -crf 23 -preset medium -c:a aac -b:a 128k out.mp4

# 竖屏 1080x1920 适配抖音/小红书
ffmpeg -i in.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2" -c:v libx264 -crf 23 out.mp4
```

### 4. 字幕

```powershell
# 烧录 SRT（样式可控）
ffmpeg -i in.mp4 -vf "subtitles=subs.srt:force_style='FontSize=22,PrimaryColour=&HFFFFFF&,Outline=1'" -c:a copy out.mp4

# 烧录 ASS（复杂样式）
ffmpeg -i in.mp4 -vf "ass=subs.ass" out.mp4

# 从容器里抽字幕
ffmpeg -i in.mp4 -map 0:s:0 out.srt
```

> 没有字幕源？用 `video-hub subtitle --srt` 拿平台的，或用本地 whisper 转写。

## 二、关键帧与场景切点

```powershell
python scripts/extract_keyframes.py video.mp4 -m scene -t 0.3 -o frames\   # 场景检测（推荐）
python scripts/extract_keyframes.py video.mp4 -m interval -i 2.0 -o frames\ # 每 2 秒
python scripts/extract_keyframes.py video.mp4 -m iframe -n 20 -o iframes\   # 编码 I 帧
python scripts/extract_keyframes.py video.mp4 -m grid --cols 4 --rows 3 -o grid.jpg  # 缩略图墙
python scripts/extract_keyframes.py video.mp4 --timestamps                   # 只要切点时间
```

纯 FFmpeg 版本（不装 OpenCV 也能跑）：

```powershell
# 场景切点 + 时间戳
ffmpeg -i in.mp4 -vf "select='gt(scene,0.3)',showinfo" -f null - 2>&1 | Select-String pts_time

# 每 5 秒一帧
ffmpeg -i in.mp4 -vf "fps=1/5,scale=640:-1" frames\f_%04d.png
```

## 三、批量处理

```powershell
python scripts/batch_process.py input\ output\ "-vf scale=1280:720"
python scripts/batch_process.py input\ output\ "-c:v libx265 -crf 28" -w 8      # 8 并行
python scripts/batch_process.py input\ output\ "-c:v libx264 -crf 23" --dry-run # 只看命令
```

## 四、常用杂项

| 需求 | 命令 |
|---|---|
| 提取音频 | `ffmpeg -i in.mp4 -vn -acodec libmp3lame out.mp3` |
| 换音轨 | `ffmpeg -i in.mp4 -i bgm.mp3 -map 0:v -map 1:a -c:v copy -shortest out.mp4` |
| 变速 2x | `ffmpeg -i in.mp4 -filter:v "setpts=0.5*PTS" -filter:a "atempo=2.0" out.mp4` |
| 淡入淡出 | `ffmpeg -i in.mp4 -vf "fade=t=in:st=0:d=1,fade=t=out:st=4:d=1" out.mp4` |
| 加文字水印 | `ffmpeg -i in.mp4 -vf "drawtext=text='@号':fontsize=24:fontcolor=white@0.6:x=w-tw-20:y=h-th-20" out.mp4` |
| 抽封面 | `ffmpeg -ss 3 -i in.mp4 -frames:v 1 -q:v 2 cover.jpg` |
| 看帧数 | `ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 in.mp4` |
| 全片信息 | `ffprobe -v error -show_format -show_streams -of json in.mp4` |

完整命令速查见 `references/ffmpeg-cookbook.md`。

## 五、剪辑逻辑库（MoviePy / Node）

需要"按时间轴编程"而不是一条命令时：

```python
from moviepy.editor import VideoFileClip, concatenate_videoclips, CompositeVideoClip
v = VideoFileClip("in.mp4")
segs = [v.subclip(0, 10), v.subclip(20, 35)]        # 抽两段
concatenate_videoclips([segs[1], segs[0]]).write_videofile("out.mp4")  # 换序
```

```javascript
const ffmpeg = require('fluent-ffmpeg');
ffmpeg('in.mp4').outputOptions(['-c:v libx264', '-crf 23']).output('out.mp4').run();
```

## 六、依赖

| 能力 | 需要 | 检查 |
|---|---|---|
| 剪辑/转码/字幕/关键帧 | FFmpeg（含 ffprobe） | `ffmpeg -version` |
| `extract_keyframes.py -m scene` 高级模式 | `opencv-python` + `numpy` | `python -c "import cv2"` |
| MoviePy 编程剪辑 | `moviepy` | `pip install moviepy` |
| Node 封装 | `fluent-ffmpeg` | `npm i fluent-ffmpeg` |

## 七、三条经验（踩过）

1. **`-c copy` 只有在编码参数一致时才能合并**，否则播放器只有第一段有声——编码不同就重编码。
2. **竖屏别用 `scale=1080:1920` 硬拉**，会拉变形；必须 `force_original_aspect_ratio=decrease` + `pad` 补边。
3. **烧字幕前先确认字体存在**，Windows 下 `FontName=Microsoft YaHei`，报 `fontselect` 就是字体名写错了。

## 相关

- `video-hub`：素材来源（下载/字幕/文案整理）
- `references/ffmpeg-cookbook.md`：命令级速查表
