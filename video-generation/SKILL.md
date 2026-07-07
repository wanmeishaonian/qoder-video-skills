---
name: video-generation
description: AI视频生成工具，支持文本生成视频、图片生成视频。使用Replicate、fal.ai、Runway、Kling、CogVideo等API。当需要从文本/图片生成视频、调用AI视频API、批量生成视频内容时触发。
---

# AI视频生成

支持多种AI视频生成平台和模型。

## 主要平台

### Replicate
```python
import replicate

# CogVideo
output = replicate.run(
    "lucataco/cogvideox-5b",
    input={"prompt": "一只猫在月球上跳舞", "num_frames": 48}
)

# Stable Video Diffusion
output = replicate.run(
    "stability-ai/stable-video-diffusion",
    input={"input_image": open("image.png", "rb")}
)
```

### fal.ai
```python
import fal_client

# Kling
result = fal_client.subscribe(
    "fal-ai/kling-video/v1/standard/text-to-video",
    arguments={"prompt": "海浪拍打礁石", "duration": "5"},
    with_logs=True
)

# Runway Gen-3
result = fal_client.subscribe(
    "fal-ai/runway-gen3/turbo/image-to-video",
    arguments={"image_url": "https://...", "prompt": "..."}
)
```

### 环境变量配置
```bash
export REPLICATE_API_TOKEN=xxx
export FAL_KEY=xxx
```

## 常用工作流

### 文本生成视频
1. 准备详细的英文prompt（包含场景、动作、风格）
2. 选择合适的模型（CogVideo适合中文，Kling适合真实场景）
3. 设置参数：时长、分辨率、帧率
4. 轮询任务状态并下载结果

### 图片生成视频
1. 准备高质量输入图片（建议1024x576或16:9）
2. 添加运动描述prompt
3. 设置motion_bucket_id控制运动幅度（127-255）
4. 生成并下载

### 批量生成
```python
import asyncio
import aiohttp

async def batch_generate(prompts):
    tasks = [generate_video(prompt) for prompt in prompts]
    return await asyncio.gather(*tasks)
```

## 参数建议

- **时长**: 2-10秒（大多数模型限制）
- **分辨率**: 512x320 ~ 1280x720
- **帧率**: 24fps（电影感）或30fps（流畅）
- **CFG Scale**: 7-15（越高越贴合prompt）
- **Motion**: 1-10（Kling）或 motion_bucket_id 127-255（SVD）

## 错误处理

```python
try:
    output = replicate.run(model, input=params)
except replicate.exceptions.ModelError as e:
    print(f"模型错误: {e}")
    # 降低分辨率或简化prompt重试
except Exception as e:
    print(f"生成失败: {e}")
```

## 脚本工具

使用 `scripts/generate_video.py` 快速生成视频：

```bash
# 使用Replicate生成
python scripts/generate_video.py "一只猫在月球上跳舞" -p replicate -o output.mp4

# 使用fal.ai生成
python scripts/generate_video.py "海浪拍打礁石" -p fal --duration 5 -o output.mp4

# 列出可用平台
python scripts/generate_video.py --list-platforms
```

## 依赖安装

```bash
pip install replicate fal-client requests
```
