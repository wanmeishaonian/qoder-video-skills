# 安装指南

## 前置要求

- Python 3.10+
- uv 或 pipx(推荐 uv)
- ffmpeg(仅 `bili audio` 需要)

## 安装 CLI

```bash
# 推荐:uv(隔离环境)
uv tool install "bilibili-cli[audio]"

# 或 pipx
pipx install "bilibili-cli[audio]"

# 不需要音频功能时可去掉 [audio]
uv tool install bilibili-cli

# 验证
bili --version
```

升级:
```bash
uv tool upgrade bilibili-cli
# 或 pipx upgrade bilibili-cli
```

## 安装 Skill

### WorkBuddy

```bash
git clone https://github.com/wanmeishaonian/bilibili-cli-skill.git "$HOME/.workbuddy/skills/bilibili-cli"
```

Windows PowerShell:
```powershell
git clone https://github.com/wanmeishaonian/bilibili-cli-skill.git "$env:USERPROFILE\.workbuddy\skills\bilibili-cli"
```

### Claude Code / Codex / 其他遵循 .agents/skills 约定的 Agent

```bash
mkdir -p .agents/skills
git clone https://github.com/wanmeishaonian/bilibili-cli-skill.git .agents/skills/bilibili-cli
```

## 验证安装

```bash
# CLI 可用
bili --version

# 登录(用修复脚本)
python scripts/login.py --png ./qr.png
# 展示二维码给用户扫码确认,等待 stage=done

# 验证登录
bili status --yaml

# 试一条读取命令
bili hot --max 3 --yaml
```

## 登录脚本参数

```
python scripts/login.py [--timeout 180] [--png PATH] [--no-open]
```

- `--timeout`:等待扫码秒数,默认 180
- `--png`:二维码图片路径,默认系统临时目录
- `--no-open`:不自动打开图片(由 Agent 自行展示时用)

脚本输出逐行 JSON,Agent 应读取 `qr_ready` 的 `png` 字段并把图片展示给用户。

## 凭证位置

凭证统一存于 `~/.bilibili-cli/credential.json`(所有平台一致,含 Windows)。

## 卸载

```bash
uv tool uninstall bilibili-cli
rm -rf ~/.workbuddy/skills/bilibili-cli
```
