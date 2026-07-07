#!/usr/bin/env python3
"""AI视频生成工具 - 支持多平台"""

import os
import sys
import json
import argparse
from pathlib import Path

def check_env():
    """检查环境变量"""
    keys = {
        'REPLICATE_API_TOKEN': 'Replicate',
        'FAL_KEY': 'fal.ai'
    }
    available = []
    for key, name in keys.items():
        if os.getenv(key):
            available.append(name)
    return available

def generate_with_replicate(prompt, model=None, output=None, **kwargs):
    """使用Replicate生成视频"""
    try:
        import replicate
    except ImportError:
        print("错误: 请安装 replicate: pip install replicate")
        sys.exit(1)
    
    if not os.getenv('REPLICATE_API_TOKEN'):
        print("错误: 请设置 REPLICATE_API_TOKEN 环境变量")
        sys.exit(1)
    
    # 默认模型
    if not model:
        model = "lucataco/cogvideox-5b"
    
    print(f"使用模型: {model}")
    print(f"Prompt: {prompt}")
    
    try:
        output_data = replicate.run(model, input={"prompt": prompt, **kwargs})
        
        # 保存输出
        if output:
            import requests
            with open(output, 'wb') as f:
                f.write(requests.get(output_data).content)
            print(f"✓ 视频已保存到: {output}")
        else:
            print(f"✓ 视频URL: {output_data}")
        
        return output_data
    except Exception as e:
        print(f"✗ 生成失败: {e}")
        sys.exit(1)

def generate_with_fal(prompt, model=None, output=None, **kwargs):
    """使用fal.ai生成视频"""
    try:
        import fal_client
    except ImportError:
        print("错误: 请安装 fal-client: pip install fal-client")
        sys.exit(1)
    
    if not os.getenv('FAL_KEY'):
        print("错误: 请设置 FAL_KEY 环境变量")
        sys.exit(1)
    
    # 默认模型
    if not model:
        model = "fal-ai/kling-video/v1/standard/text-to-video"
    
    print(f"使用模型: {model}")
    print(f"Prompt: {prompt}")
    
    try:
        arguments = {"prompt": prompt, **kwargs}
        result = fal_client.subscribe(model, arguments=arguments, with_logs=True)
        
        video_url = result.get('video', {}).get('url')
        
        if output and video_url:
            import requests
            with open(output, 'wb') as f:
                f.write(requests.get(video_url).content)
            print(f"✓ 视频已保存到: {output}")
        else:
            print(f"✓ 视频URL: {video_url}")
        
        return result
    except Exception as e:
        print(f"✗ 生成失败: {e}")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description='AI视频生成工具')
    parser.add_argument('prompt', help='视频描述')
    parser.add_argument('-p', '--platform', choices=['replicate', 'fal'], 
                       default='replicate', help='平台选择')
    parser.add_argument('-m', '--model', help='模型名称')
    parser.add_argument('-o', '--output', help='输出文件路径')
    parser.add_argument('--duration', type=str, help='视频时长')
    parser.add_argument('--resolution', type=str, help='分辨率')
    parser.add_argument('--list-platforms', action='store_true', 
                       help='列出可用平台')
    
    args = parser.parse_args()
    
    if args.list_platforms:
        available = check_env()
        if available:
            print("可用平台:")
            for p in available:
                print(f"  ✓ {p}")
        else:
            print("未配置任何平台API密钥")
        return
    
    kwargs = {}
    if args.duration:
        kwargs['duration'] = args.duration
    if args.resolution:
        kwargs['resolution'] = args.resolution
    
    if args.platform == 'replicate':
        generate_with_replicate(args.prompt, args.model, args.output, **kwargs)
    elif args.platform == 'fal':
        generate_with_fal(args.prompt, args.model, args.output, **kwargs)

if __name__ == '__main__':
    main()
