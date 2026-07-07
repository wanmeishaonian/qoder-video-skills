---
name: video-production
description: 视频制作与编辑工具，使用FFmpeg和Python/Node.js进行视频剪辑、合成、转码、特效处理。当需要视频编辑、添加字幕、转码、合并片段、添加转场效果时触发。
---

# 视频制作

使用FFmpeg和编程库进行视频编辑与处理。

## FFmpeg核心操作

### 基础剪辑
```bash
# 裁剪视频（从10秒开始，截取30秒）
ffmpeg -i input.mp4 -ss 00:00:10 -t 30 -c copy output.mp4

# 合并多个视频
ffmpeg -f concat -safe 0 -i filelist.txt -c copy output.mp4

# 调整分辨率
ffmpeg -i input.mp4 -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2" output.mp4

# 调整帧率
ffmpeg -i input.mp4 -r 30 output.mp4

# 提取音频
ffmpeg -i input.mp4 -vn -acodec libmp3lame output.mp3
```

### 转码与压缩
```bash
# H.264编码（高质量）
ffmpeg -i input.mp4 -c:v libx264 -crf 23 -preset medium output.mp4

# H.265/HEVC（更小体积）
ffmpeg -i input.mp4 -c:v libx265 -crf 28 output.mp4

# WebM格式
ffmpeg -i input.mp4 -c:v libvpx-vp9 -crf 30 -b:v 0 output.webm

# 调整码率
ffmpeg -i input.mp4 -b:v 2M -maxrate 2.5M -bufsize 5M output.mp4
```

### 特效与滤镜
```bash
# 添加文字水印
ffmpeg -i input.mp4 -vf "drawtext=text='Watermark':fontsize=24:fontcolor=white@0.5:x=10:y=10" output.mp4

# 淡入淡出
ffmpeg -i input.mp4 -vf "fade=t=in:st=0:d=1,fade=t=out:st=4:d=1" -af "afade=t=in:st=0:d=1,afade=t=out:st=4:d=1" output.mp4

# 速度调整（2倍速）
ffmpeg -i input.mp4 -filter:v "setpts=0.5*PTS" -filter:a "atempo=2.0" output.mp4

# 画面稳定
ffmpeg -i input.mp4 -vf "vidstabdetect" -f null - && \
ffmpeg -i input.mp4 -vf "vidstabtransform=smoothing=10:input=transforms.trf" output.mp4

# 色彩校正
ffmpeg -i input.mp4 -vf "eq=brightness=0.06:contrast=1.2:saturation=1.3" output.mp4
```

## Python视频处理（MoviePy）

```python
from moviepy.editor import *

# 基础剪辑
clip = VideoFileClip("input.mp4")
subclip = clip.subclip(10, 40)  # 10-40秒
subclip.write_videofile("output.mp4")

# 合并视频
clip1 = VideoFileClip("part1.mp4")
clip2 = VideoFileClip("part2.mp4")
final = concatenate_videoclips([clip1, clip2])
final.write_videofile("merged.mp4")

# 添加音频
video = VideoFileClip("video.mp4")
audio = AudioFileClip("music.mp3").subclip(0, video.duration)
final = video.set_audio(audio)
final.write_videofile("output.mp4")

# 添加文字
txt_clip = TextClip("标题", fontsize=70, color='white', font='Arial-Bold')
txt_clip = txt_clip.set_pos('center').set_duration(5)
final = CompositeVideoClip([video, txt_clip])

# 画中画
pip_clip = clip2.resize(height=300)
pip_clip = pip_clip.set_pos(('right', 'bottom'))
final = CompositeVideoClip([clip1, pip_clip])
```

## Node.js视频处理（FFmpeg wrapper）

```javascript
const ffmpeg = require('fluent-ffmpeg');

// 转码
ffmpeg('input.mp4')
  .outputOptions(['-c:v libx264', '-crf 23', '-preset medium'])
  .output('output.mp4')
  .on('end', () => console.log('完成'))
  .run();

// 提取帧
ffmpeg('input.mp4')
  .outputOptions(['-vf fps=1'])
  .output('frames/frame_%04d.png')
  .run();

// 生成缩略图
ffmpeg('input.mp4')
  .screenshots({
    count: 10,
    filename: 'thumb_%s.png',
    size: '320x240'
  });
```

## 字幕处理

### 添加SRT字幕
```bash
ffmpeg -i input.mp4 -vf "subtitles=subs.srt:force_style='FontSize=24,PrimaryColour=&HFFFFFF&'" output.mp4
```

### 烧录ASS字幕
```bash
ffmpeg -i input.mp4 -vf "ass=subs.ass" output.mp4
```

### 提取字幕
```bash
ffmpeg -i input.mp4 -map 0:s:0 output.srt
```

## 批量处理

```python
import os
import subprocess
from pathlib import Path

def batch_process(input_dir, output_dir, ffmpeg_cmd):
    """批量处理视频"""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    for file in Path(input_dir).glob('*.mp4'):
        output = Path(output_dir) / f"processed_{file.name}"
        cmd = f"ffmpeg -i {file} {ffmpeg_cmd} {output}"
        subprocess.run(cmd, shell=True, check=True)

# 示例：批量调整分辨率
batch_process("input/", "output/", "-vf scale=1280:720")
```

## 脚本工具

使用 `scripts/batch_process.py` 批量处理视频：

```bash
# 批量调整分辨率
python scripts/batch_process.py input/ output/ "-vf scale=1280:720"

# 批量转码（预览模式）
python scripts/batch_process.py input/ output/ "-c:v libx264 -crf 23" --dry-run

# 并行处理（8线程）
python scripts/batch_process.py input/ output/ "-c:v libx265 -crf 28" -w 8
```

## 依赖安装

```bash
# Python
pip install moviepy

# Node.js
npm install fluent-ffmpeg

# 系统
# FFmpeg: https://ffmpeg.org/download.html
```
