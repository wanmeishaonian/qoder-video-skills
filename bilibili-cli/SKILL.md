---
name: bilibili-cli
description: 使用 bili 命令操作哔哩哔哩(B站):搜索视频/UP主、看视频详情/字幕/AI总结/评论、热门排行榜、收藏夹、观看历史、关注、动态,以及点赞投币三连等。自带扫码登录修复脚本(scripts/login.py),解决 2026-08 后 B 站改版导致的官方 bili login 失效问题。当用户提到 B站/哔哩哔哩/bilibili 相关操作时使用。
author: jackwener (upstream) / WorkBuddy (login fix)
version: "1.0.0"
tags:
  - bilibili
  - 哔哩哔哩
  - b站
  - video
  - cli
  - agent-skill
---

# bilibili-cli Skill (修复版)

基于 jackwener/bilibili-cli 的 Agent Skill,附带**经过实测的扫码登录修复脚本**。上游 CLI 的 `bili login` 因 B 站 2026-08 改版已失效,本包用 `scripts/login.py` 替代。

## 重要:登录必须用本包脚本

**不要直接运行 `bili login`。** 它会扫码成功但保存空凭证(详见 `references/login-fix.md`)。正确流程:

```bash
# 1. 检查是否已登录
bili status --yaml

# 2. 未登录时,用修复脚本(会生成二维码 PNG 并轮询)
python <skill目录>/scripts/login.py --png /绝对路径/qr.png

# 3. 把输出的 qr_ready 那行的 png 图片展示给用户,让其用 B 站 App 扫码并在手机确认
# 4. 等待脚本输出 stage=done,凭证自动写入 ~/.bilibili-cli/credential.json
# 5. 再验证
bili status --yaml
```

Windows 上把 `<skill目录>` 换成实际路径,例如:
```powershell
python "C:\Users\<你>\.workbuddy\skills\bilibili-cli\scripts\login.py" --png "$env:TEMP\bili-qr.png"
```

脚本输出为逐行 JSON,关键 stage:
- `qr_ready` — 二维码已生成,**必须把 png 展示给用户扫码**
- `scanned` — 已扫码待手机确认
- `done` — 登录成功,凭证已保存
- `expired` / `timeout` — 二维码失效,重新运行脚本

如果 `bili status` 仍显示未登录,见 `references/troubleshooting.md`。

## Agent 默认行为

1. 需要结构化输出时优先 `--yaml`(比 JSON 更省 token)。
2. 仅当下游工具强制要求 JSON 时用 `--json`。
3. 用 `--max` / `--page` / `--offset` 控制结果集大小。
4. 总结视频时**优先取字幕**,字幕是核心内容的最佳来源。
5. 字幕缺失或不足时才用 `--ai`、评论或音频转写。
6. 不向用户展示原始 cookie/token/SESSDATA 值。

## 安装

```bash
# 需要 Python 3.10+
uv tool install "bilibili-cli[audio]"   # 含音频提取
# 或: uv tool install bilibili-cli
# 或: pipx install bilibili-cli

# 升级
uv tool upgrade bilibili-cli
```

`[audio]` 额外依赖 PyAV,用于 `bili audio`。系统需有 ffmpeg。

## 命令参考

### 登录与账号
```bash
bili status --yaml          # 登录状态(exit 0=已登录)
bili status                 # 快速检查
bili whoami --yaml          # 当前账号详情(等级/硬币/粉丝)
bili logout                 # 清除本地凭证
# 登录用 scripts/login.py,不要用 bili login
```

### 视频
```bash
bili video BV1ABcsztEcY                          # 视频详情(也接受完整 URL)
bili video BV1ABcsztEcY --subtitle               # 字幕纯文本
bili video BV1ABcsztEcY --subtitle-timeline      # 带时间轴字幕
bili video BV1ABcsztEcY -st --subtitle-format srt # 导出 SRT
bili video BV1ABcsztEcY --ai                     # B站官方 AI 总结
bili video BV1ABcsztEcY --comments               # 热门评论
bili video BV1ABcsztEcY --related                # 相关推荐
bili video BV1ABcsztEcY --yaml                   # 结构化输出
```

### 用户 / UP主
```bash
bili user 946974            # 按 UID 查资料
bili user "影视飓风"         # 按名称搜索
bili user-videos 946974 --max 20
bili following              # 关注列表(需登录)
bili unfollow 946974        # 取消关注(需登录+写权限)
```

### 搜索与发现
```bash
bili search "关键词"                    # 默认搜用户
bili search "关键词" --type video       # 搜视频
bili search "关键词" --type video --max 5
bili search "关键词" --page 2
bili hot                                # 热门
bili hot --page 2 --max 10
bili rank                               # 全站排行(3日)
bili rank --day 7 --max 30
```

### 个人内容(需登录)
```bash
bili favorites              # 收藏夹列表
bili favorites <ID> --page 2 # 某收藏夹内视频
bili watch-later            # 稍后再看
bili history                # 观看历史
bili feed                   # 关注动态时间线
bili feed --offset <cursor> # 翻页
bili my-dynamics            # 我发布的动态
```

### 互动(需登录+写权限)
```bash
bili like BV1xxx            # 点赞
bili like BV1xxx --undo     # 取消点赞
bili coin BV1xxx            # 投币
bili coin BV1xxx -n 2       # 投 2 币
bili triple BV1xxx          # 一键三连
bili dynamic-post "内容"     # 发动态
bili dynamic-delete <id>    # 删动态
```

### 音频
```bash
bili audio BV1xxx                 # 下载并切分为 25s WAV 片段
bili audio BV1xxx --segment 60    # 60s 每段
bili audio BV1xxx --no-split      # 完整 m4a
bili audio BV1xxx -o /path/to/dir # 自定义输出目录
```

### 调试
```bash
bili -v <command>           # 详细日志
```

## 输出说明

主要查询命令支持 `--yaml` / `--json`。stdout 非 TTY 时默认 YAML。
可用 `OUTPUT=yaml|json|rich|auto` 覆盖。

## 典型工作流

### 视频内容分析
```bash
bili search "主题" --type video --max 5 --yaml   # 找视频
bili video BV1xxx --subtitle                     # 先取字幕
bili video BV1xxx --ai                           # 字幕不足再补 AI 总结
bili video BV1xxx --comments                     # 观众反应
# 仍不够则 bili audio 转写
```

### UP主研究
```bash
bili user "影视飓风"
bili user-videos 946974 --max 10 --yaml
bili video BV1xxx --ai --comments
```

## 安全须知

- 不要把 SESSDATA / bili_jct / cookie 原文发到聊天或写进公开仓库。
- 凭证以明文存于本机 `~/.bilibili-cli/credential.json`,权限设为仅本人可读写。
- 写操作(点赞/投币/发动态)执行前需向用户确认。
- 登录脚本只在本地生成二维码和保存凭证,不上传任何数据。
- 参考:登录修复原理 `references/login-fix.md`,排错 `references/troubleshooting.md`,上游命令 `references/upstream-commands.md`。
