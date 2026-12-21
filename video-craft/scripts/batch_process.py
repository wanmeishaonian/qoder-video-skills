#!/usr/bin/env python3
"""视频批量处理工具"""

import os
import sys
import subprocess
import argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

def process_video(input_path, output_path, ffmpeg_args):
    """处理单个视频"""
    cmd = f"ffmpeg -i '{input_path}' {ffmpeg_args} '{output_path}' -y"
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            return True, input_path
        else:
            return False, f"{input_path}: {result.stderr[:200]}"
    except Exception as e:
        return False, f"{input_path}: {str(e)}"

def batch_process(input_dir, output_dir, ffmpeg_args, workers=4, dry_run=False):
    """批量处理视频"""
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # 查找所有视频文件
    video_extensions = {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv'}
    videos = [f for f in input_path.iterdir() 
              if f.suffix.lower() in video_extensions]
    
    if not videos:
        print(f"未找到视频文件: {input_dir}")
        return
    
    print(f"找到 {len(videos)} 个视频文件")
    
    if dry_run:
        print("\n预览命令:")
        for video in videos[:3]:
            output = output_path / f"processed_{video.name}"
            cmd = f"ffmpeg -i '{video}' {ffmpeg_args} '{output}' -y"
            print(f"  {cmd}")
        if len(videos) > 3:
            print(f"  ... 还有 {len(videos) - 3} 个文件")
        return
    
    # 并行处理
    results = {'success': 0, 'failed': 0, 'errors': []}
    
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {}
        for video in videos:
            output = output_path / f"processed_{video.name}"
            future = executor.submit(process_video, str(video), str(output), ffmpeg_args)
            futures[future] = video
        
        for i, future in enumerate(as_completed(futures), 1):
            success, result = future.result()
            if success:
                results['success'] += 1
                print(f"[{i}/{len(videos)}] ✓ {Path(result).name}")
            else:
                results['failed'] += 1
                results['errors'].append(result)
                print(f"[{i}/{len(videos)}] ✗ {result}")
    
    print(f"\n处理完成: 成功 {results['success']}, 失败 {results['failed']}")
    if results['errors']:
        print("\n错误详情:")
        for err in results['errors'][:5]:
            print(f"  {err}")

def main():
    parser = argparse.ArgumentParser(description='视频批量处理工具')
    parser.add_argument('input_dir', help='输入目录')
    parser.add_argument('output_dir', help='输出目录')
    parser.add_argument('ffmpeg_args', help='FFmpeg参数（引号包裹）')
    parser.add_argument('-w', '--workers', type=int, default=4, 
                       help='并行工作线程数')
    parser.add_argument('--dry-run', action='store_true', 
                       help='仅预览命令，不执行')
    
    args = parser.parse_args()
    
    batch_process(args.input_dir, args.output_dir, args.ffmpeg_args, 
                 args.workers, args.dry_run)

if __name__ == '__main__':
    main()
