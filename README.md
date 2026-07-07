# Qoder CLI 视频处理 Skills

三个强大的视频处理技能包，用于 Qoder CLI。

## 📦 包含的 Skills

### 1. video-generation（AI视频生成）
使用 AI API 生成视频，支持多个平台：
- Replicate（CogVideo、Stable Video Diffusion）
- fal.ai（Kling、Runway Gen-3）
- 文本生成视频、图片生成视频
- 批量生成支持

### 2. video-production（视频制作）
使用 FFmpeg 和编程库进行视频编辑：
- 视频剪辑、合并、转码
- 添加字幕、水印、特效
- 批量处理工具
- Python（MoviePy）和 Node.js 支持

### 3. video-keyframes（关键帧与时间线）
FFmpeg 关键帧提取和时间线控制：
- 场景检测提取关键帧
- 按时间间隔提取帧
- I帧提取
- 缩略图网格生成
- 精确时间轴编辑

## 🚀 安装方法

### 方法一：用户级别安装（推荐）

```bash
# 解压到 Qoder skills 目录
unzip qoder-video-skills.zip -d ~/.qoder-cn/skills/

# 验证安装
ls ~/.qoder-cn/skills/
# 应该看到: video-generation  video-production  video-keyframes
```

### 方法二：项目级别安装

```bash
# 解压到项目目录
unzip qoder-video-skills.zip -d .qoder/skills/
```

## 📋 依赖安装

### 系统依赖

```bash
# FFmpeg（必需）
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt-get install ffmpeg

# Windows
# 下载: https://ffmpeg.org/download.html
```

### Python 依赖

```bash
# 视频生成
pip install replicate fal-client requests

# 视频制作
pip install moviepy

# 关键帧处理（可选）
pip install opencv-python numpy
```

### Node.js 依赖（可选）

```bash
npm install fluent-ffmpeg
```

## 🔧 使用方法

### 1. AI视频生成

```bash
# 使用 Replicate
python ~/.qoder-cn/skills/video-generation/scripts/generate_video.py \
  "一只猫在月球上跳舞" \
  -p replicate -o cat_moon.mp4

# 使用 fal.ai (Kling)
python ~/.qoder-cn/skills/video-generation/scripts/generate_video.py \
  "海浪拍打礁石" \
  -p fal --duration 5 -o ocean.mp4
```

### 2. 视频批量处理

```bash
# 批量调整分辨率
python ~/.qoder-cn/skills/video-production/scripts/batch_process.py \
  input/ output/ "-vf scale=1280:720"

# 批量转码
python ~/.qoder-cn/skills/video-production/scripts/batch_process.py \
  input/ output/ "-c:v libx264 -crf 23" -w 8
```

### 3. 关键帧提取

```bash
# 场景检测提取
python ~/.qoder-cn/skills/video-keyframes/scripts/extract_keyframes.py \
  video.mp4 -m scene -t 0.3 -o keyframes/

# 生成缩略图网格
python ~/.qoder-cn/skills/video-keyframes/scripts/extract_keyframes.py \
  video.mp4 -m grid --cols 4 --rows 3 -o grid.jpg
```

## 📤 上传到 GitHub

### 步骤 1：创建 GitHub 仓库

1. 访问 https://github.com/new
2. 仓库名：`qoder-video-skills`（或其他名称）
3. 设为公开或私有
4. **不要**初始化 README、.gitignore 或 license

### 步骤 2：上传代码

```bash
# 克隆仓库
git clone https://github.com/YOUR_USERNAME/qoder-video-skills.git
cd qoder-video-skills

# 复制 skills 文件
cp -r ~/.qoder-cn/skills/video-* .

# 添加 README
cp README.md .

# 提交并推送
git add .
git commit -m "Initial commit: Add video processing skills"
git push origin main
```

### 步骤 3：使用 GitHub CLI（推荐）

```bash
# 安装 GitHub CLI
# macOS
brew install gh

# 登录
gh auth login

# 创建仓库并推送
cd ~/.qoder-cn/skills
git init
git add video-*
git commit -m "Initial commit: Add video processing skills"
gh repo create qoder-video-skills --public --source=. --push
```

## 🔐 安全提示

⚠️ **重要**：
- 不要在代码中硬编码 API 密钥
- 使用环境变量存储敏感信息
- 将 `.env` 添加到 `.gitignore`
- 定期轮换 API 密钥

```bash
# 设置环境变量
export REPLICATE_API_TOKEN=your_token_here
export FAL_KEY=your_fal_key_here

# 添加到 ~/.bashrc 或 ~/.zshrc
echo 'export REPLICATE_API_TOKEN=xxx' >> ~/.bashrc
echo 'export FAL_KEY=xxx' >> ~/.bashrc
```

## 📚 技能详情

每个 skill 包含：
- `SKILL.md` - 详细使用说明和示例
- `scripts/` - 可执行的 Python 脚本
- 完整的代码示例和最佳实践

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📄 许可证

MIT License
