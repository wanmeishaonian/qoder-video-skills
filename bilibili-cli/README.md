# bilibili-cli Skill(修复版)

给 AI Agent 用的 B 站命令行 Skill,基于 [jackwener/bilibili-cli](https://github.com/jackwener/bilibili-cli),附带**经过实测的扫码登录修复脚本**。

## 为什么有这个仓库

B 站 2026 年 8 月改版了 Web 扫码登录:登录成功后,凭证不再拼在返回链接里,而是改由 `Set-Cookie` 响应头下发。上游 `bilibili-cli` 依赖的库仍按旧逻辑解析,导致 **`bili login` 会扫码成功但保存空凭证**,`bili status` 一直显示未登录。

本仓库的 `scripts/login.py` 绕开上游库的 bug,直接从接口响应头提取凭证并保存,已实测可用。

## 目录结构

```
bilibili-cli-skill/
├── SKILL.md                        # Skill 主文件(Agent 读取)
├── README.md                       # 本说明
├── INSTALL.md                      # 安装指南
├── scripts/
│   └── login.py                    # 扫码登录修复脚本
└── references/
    ├── login-fix.md                # 登录修复原理
    ├── troubleshooting.md          # 故障排查
    └── upstream-commands.md        # 上游命令参考
```

## 快速开始

### 1. 安装 CLI

```bash
uv tool install "bilibili-cli[audio]"
# 或 pipx install "bilibili-cli[audio]"
```

### 2. 安装 Skill

把本仓库放到 Agent 的技能目录(以 WorkBuddy 为例):

```bash
git clone https://github.com/wanmeishaonian/bilibili-cli-skill.git ~/.workbuddy/skills/bilibili-cli
```

或手动复制 `SKILL.md`、`scripts/`、`references/` 到 `~/.workbuddy/skills/bilibili-cli/`。

### 3. 登录

```bash
bili status --yaml
python scripts/login.py --png /绝对路径/qr.png
```

脚本会输出一行 `qr_ready`(含 png 路径),把图片展示给用户扫码并在手机确认。等待输出 `stage=done`,再执行 `bili status --yaml` 验证。

## 实测环境

- Python 3.13 / uv 0.12
- bilibili-cli v0.6.2
- Windows 11(脚本同样支持 macOS/Linux)
- 2026-12-21 验证通过

## 免责声明

- 本项目为第三方开源工具的 Skill 封装,与哔哩哔哩官方无关。
- 凭证以明文存于本机,注意保护。
- 请遵守 B 站服务条款,合理使用。

## License

上游 bilibili-cli 为 Apache-2.0。本仓库的修复脚本与文档遵循同样许可。
