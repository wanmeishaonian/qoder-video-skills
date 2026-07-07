---
name: video-keyframes
description: 视频关键帧提取与时间线控制工具，使用FFmpeg进行场景检测、关键帧提取、时间轴编辑。当需要提取关键帧、分析视频场景变化、生成时间线、创建视频缩略图时触发。
---

# 视频关键帧与时间线

FFmpeg关键帧提取和时间线控制。

## 关键帧提取

### 按时间间隔提取
```bash
# 每秒提取1帧
ffmpeg -i input.mp4 -vf "fps=1" frames/frame_%04d.png

# 每5秒提取1帧
ffmpeg -i input.mp4 -vf "fps=1/5" frames/frame_%04d.png

# 每10秒提取1帧
ffmpeg -i input.mp4 -vf "fps=1/10" frames/frame_%04d.png
```

### 场景检测提取（推荐）
```bash
# 自动检测场景变化（阈值0.3-0.5）
ffmpeg -i input.mp4 -vf "select='gt(scene,0.3)',scale=640:360" -vsync vfr frames/keyframe_%04d.png

# 更严格的场景检测（阈值0.5）
ffmpeg -i input.mp4 -vf "select='gt(scene,0.5)'" -vsync vfr keyframes/keyframe_%04d.png

# 输出场景变化时间戳
ffmpeg -i input.mp4 -vf "select='gt(scene,0.3)',showinfo" -f null - 2>&1 | grep pts_time
```

### 提取I帧（编码关键帧）
```bash
# 提取所有I帧
ffmpeg -i input.mp4 -vf "select='eq(pict_type,I)'" -vsync vfr keyframes/iframe_%04d.png

# 提取前10个I帧
ffmpeg -i input.mp4 -vf "select='eq(pict_type,I)',head -n 10" -vsync vfr keyframes/iframe_%04d.png
```

## Python场景分析

```python
import cv2
import numpy as np
from pathlib import Path

def extract_keyframes(video_path, output_dir, threshold=30.0, max_frames=20):
    """使用OpenCV提取关键帧"""
    cap = cv2.VideoCapture(video_path)
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    prev_frame = None
    frame_count = 0
    keyframe_count = 0
    
    while True:
        ret, frame = cap.read()
        if not ret or keyframe_count >= max_frames:
            break
        
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        if prev_frame is not None:
            # 计算帧间差异
            diff = cv2.absdiff(prev_frame, gray)
            score = np.mean(diff)
            
            if score > threshold:
                output_path = Path(output_dir) / f"keyframe_{keyframe_count:04d}.png"
                cv2.imwrite(str(output_path), frame)
                keyframe_count += 1
        
        prev_frame = gray
        frame_count += 1
    
    cap.release()
    return keyframe_count

# 使用示例
count = extract_keyframes("video.mp4", "keyframes/", threshold=30.0)
print(f"提取了 {count} 个关键帧")
```

## 时间线控制

### 精确裁剪
```bash
# 精确到毫秒
ffmpeg -i input.mp4 -ss 00:01:23.456 -to 00:02:34.789 -c copy output.mp4

# 使用秒数
ffmpeg -i input.mp4 -ss 83.456 -to 154.789 -c copy output.mp4

# 重新编码（更精确但更慢）
ffmpeg -ss 83.456 -i input.mp4 -t 71.333 -c:v libx264 -c:a aac output.mp4
```

### 多段合并
```bash
# 创建文件列表
cat > segments.txt << EOF
file 'part1.mp4'
file 'part2.mp4'
file 'part3.mp4'
EOF

# 合并（无转码）
ffmpeg -f concat -safe 0 -i segments.txt -c copy merged.mp4

# 合并并重新编码（解决编码不一致）
ffmpeg -f concat -safe 0 -i segments.txt -c:v libx264 -c:a aac merged.mp4
```

### 时间轴编辑
```python
from moviepy.editor import VideoFileClip, concatenate_videoclips

# 加载视频
video = VideoFileClip("input.mp4")

# 提取多个片段
segments = [
    video.subclip(0, 10),      # 0-10秒
    video.subclip(20, 35),     # 20-35秒
    video.subclip(50, 65),     # 50-65秒
]

# 合并片段
final = concatenate_videoclips(segments)
final.write_videofile("edited.mp4")

# 调整播放顺序
reordered = concatenate_videoclips([segments[2], segments[0], segments[1]])
reordered.write_videofile("reordered.mp4")
```

## 视频信息获取

```bash
# 获取视频元数据
ffprobe -v error -show_entries format=duration,size,bit_rate \
  -show_entries stream=width,height,r_frame_rate,codec_name \
  -of json input.mp4

# 获取时长
ffprobe -v error -show_entries format=duration -of csv=p=0 input.mp4

# 获取帧数
ffprobe -v error -count_frames -select_streams v:0 \
  -show_entries stream=nb_read_frames -of csv=p=0 input.mp4

# 获取关键帧位置
ffprobe -v error -select_streams v -show_entries frame=pict_type,pts_time \
  -of csv input.mp4 | grep "^I"
```

## 生成视频缩略图

```bash
# 生成网格缩略图（3x3）
ffmpeg -i input.mp4 -vf "select='not(mod(n,900))',scale=320:180,tile=3x3" \
  -frames:v 1 thumbnail_grid.jpg

# 生成10个均匀分布的缩略图
duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 input.mp4)
interval=$(echo "$duration / 10" | bc)
ffmpeg -i input.mp4 -vf "fps=1/$interval,scale=320:-1" \
  -frames:v 10 thumbnails/thumb_%02d.jpg
```

## 场景切换检测

```python
import subprocess
import json

def detect_scenes(video_path, threshold=0.3):
    """检测视频场景切换点"""
    cmd = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'frame=pict_type,pts_time',
        '-of', 'json',
        '-select_streams', 'v',
        video_path
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(result.stdout)
    
    scenes = []
    for frame in data['frames']:
        if frame.get('pict_type') == 'I':
            scenes.append(float(frame['pts_time']))
    
    return scenes

# 使用示例
scene_times = detect_scenes("video.mp4")
print(f"检测到 {len(scene_times)} 个场景切换点")
for i, time in enumerate(scene_times[:5]):
    print(f"场景 {i+1}: {time:.2f}秒")
```

## 关键帧时间戳提取

```bash
# 提取所有关键帧时间戳
ffprobe -v error -select_streams v:0 \
  -show_entries frame=pts_time,pict_type \
  -of csv input.mp4 | grep "^I," | cut -d',' -f2 > keyframes.txt

# 批量提取关键帧到图片
while read timestamp; do
  ffmpeg -ss "$timestamp" -i input.mp4 -frames:v 1 \
    -q:v 2 "keyframes/keyframe_${timestamp}.jpg"
done < keyframes.txt
```

## 脚本工具

使用 `scripts/extract_keyframes.py` 提取关键帧：

```bash
# 场景检测提取（推荐）
python scripts/extract_keyframes.py video.mp4 -m scene -t 0.3 -o keyframes/

# 按时间间隔提取（每2秒）
python scripts/extract_keyframes.py video.mp4 -m interval -i 2.0 -o frames/

# 提取I帧
python scripts/extract_keyframes.py video.mp4 -m iframe -n 20 -o iframes/

# 生成缩略图网格
python scripts/extract_keyframes.py video.mp4 -m grid --cols 4 --rows 3 -o grid.jpg

# 查看场景时间戳
python scripts/extract_keyframes.py video.mp4 --timestamps
```

## 依赖安装

```bash
# 系统依赖
# FFmpeg: https://ffmpeg.org/download.html
# ffprobe（随FFmpeg一起安装）

# Python（可选，用于高级处理）
pip install opencv-python numpy
```
