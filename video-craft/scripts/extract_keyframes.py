#!/usr/bin/env python3
"""视频关键帧提取工具"""

import os
import sys
import subprocess
import argparse
import json
from pathlib import Path

def get_video_duration(video_path):
    """获取视频时长"""
    cmd = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'format=duration',
        '-of', 'csv=p=0',
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())

def extract_by_interval(video_path, output_dir, interval=1.0, prefix='frame'):
    """按时间间隔提取帧"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    fps = 1.0 / interval
    pattern = str(output_path / f"{prefix}_%04d.png")
    
    cmd = [
        'ffmpeg', '-i', video_path,
        '-vf', f'fps={fps}',
        '-q:v', '2',
        pattern
    ]
    
    print(f"提取帧（间隔 {interval}秒）...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0:
        frames = list(output_path.glob(f"{prefix}_*.png"))
        print(f"✓ 提取了 {len(frames)} 帧到 {output_dir}")
        return len(frames)
    else:
        print(f"✗ 提取失败: {result.stderr[:200]}")
        return 0

def extract_by_scene(video_path, output_dir, threshold=0.3, prefix='keyframe'):
    """场景检测提取关键帧"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    pattern = str(output_path / f"{prefix}_%04d.png")
    
    cmd = [
        'ffmpeg', '-i', video_path,
        '-vf', f"select='gt(scene,{threshold})',scale=640:360",
        '-vsync', 'vfr',
        '-q:v', '2',
        pattern
    ]
    
    print(f"场景检测（阈值 {threshold}）...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0:
        frames = list(output_path.glob(f"{prefix}_*.png"))
        print(f"✓ 检测到 {len(frames)} 个场景切换到 {output_dir}")
        return len(frames)
    else:
        print(f"✗ 检测失败: {result.stderr[:200]}")
        return 0

def extract_iframes(video_path, output_dir, max_frames=20, prefix='iframe'):
    """提取I帧（编码关键帧）"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    pattern = str(output_path / f"{prefix}_%04d.png")
    
    cmd = [
        'ffmpeg', '-i', video_path,
        '-vf', f"select='eq(pict_type,I)',head -n {max_frames}",
        '-vsync', 'vfr',
        '-q:v', '2',
        pattern
    ]
    
    print(f"提取I帧（最多 {max_frames} 个）...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0:
        frames = list(output_path.glob(f"{prefix}_*.png"))
        print(f"✓ 提取了 {len(frames)} 个I帧到 {output_dir}")
        return len(frames)
    else:
        print(f"✗ 提取失败: {result.stderr[:200]}")
        return 0

def generate_thumbnail_grid(video_path, output_path, cols=3, rows=3):
    """生成缩略图网格"""
    total = cols * rows
    duration = get_video_duration(video_path)
    interval = duration / total
    
    cmd = [
        'ffmpeg', '-i', video_path,
        '-vf', f"select='not(mod(n\\,{int(30*interval)}))',scale=320:180,tile={cols}x{rows}",
        '-frames:v', '1',
        '-q:v', '2',
        output_path
    ]
    
    print(f"生成 {cols}x{rows} 缩略图网格...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0:
        print(f"✓ 缩略图已保存到 {output_path}")
        return True
    else:
        print(f"✗ 生成失败: {result.stderr[:200]}")
        return False

def get_scene_timestamps(video_path, threshold=0.3):
    """获取场景切换时间戳"""
    cmd = [
        'ffprobe', '-v', 'error',
        '-select_streams', 'v',
        '-show_entries', 'frame=pict_type,pts_time',
        '-of', 'json',
        video_path
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return []
    
    data = json.loads(result.stdout)
    scenes = []
    
    for frame in data.get('frames', []):
        if frame.get('pict_type') == 'I':
            pts_time = frame.get('pts_time')
            if pts_time:
                scenes.append(float(pts_time))
    
    return scenes

def main():
    parser = argparse.ArgumentParser(description='视频关键帧提取工具')
    parser.add_argument('video', help='视频文件路径')
    parser.add_argument('-o', '--output', default='frames', 
                       help='输出目录')
    parser.add_argument('-m', '--method', 
                       choices=['interval', 'scene', 'iframe', 'grid'],
                       default='scene',
                       help='提取方法')
    parser.add_argument('-i', '--interval', type=float, default=1.0,
                       help='时间间隔（秒）')
    parser.add_argument('-t', '--threshold', type=float, default=0.3,
                       help='场景检测阈值')
    parser.add_argument('-n', '--max-frames', type=int, default=20,
                       help='最大帧数')
    parser.add_argument('--cols', type=int, default=3,
                       help='网格列数')
    parser.add_argument('--rows', type=int, default=3,
                       help='网格行数')
    parser.add_argument('--prefix', default='frame',
                       help='文件名前缀')
    parser.add_argument('--timestamps', action='store_true',
                       help='输出场景时间戳')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.video):
        print(f"错误: 视频文件不存在: {args.video}")
        sys.exit(1)
    
    if args.timestamps:
        scenes = get_scene_timestamps(args.video, args.threshold)
        print(f"场景切换时间戳（{len(scenes)} 个）:")
        for i, t in enumerate(scenes[:20], 1):
            mins, secs = divmod(t, 60)
            print(f"  {i:2d}. {int(mins):02d}:{secs:06.3f}")
        return
    
    if args.method == 'interval':
        extract_by_interval(args.video, args.output, args.interval, args.prefix)
    elif args.method == 'scene':
        extract_by_scene(args.video, args.output, args.threshold, args.prefix)
    elif args.method == 'iframe':
        extract_iframes(args.video, args.output, args.max_frames, args.prefix)
    elif args.method == 'grid':
        output_file = args.output if args.output.endswith(('.png', '.jpg')) \
                     else f"{args.output}/thumbnail_grid.jpg"
        generate_thumbnail_grid(args.video, output_file, args.cols, args.rows)

if __name__ == '__main__':
    main()
