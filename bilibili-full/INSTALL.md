# 安装

## 1. Python

需要 Python 3.10 以上（用到了 `X | None` 语法）。检查：

```powershell
python --version
```

## 2. 可选依赖

| 依赖 | 用途 | 不装的后果 |
| --- | --- | --- |
| `qrcode` | 扫码登录时生成二维码 PNG | 已登录则完全不影响；`login` 会报错提示安装 |
| `ffmpeg` | DASH 音视频合并成 mp4 | `download` 只能拿到分离的 `.m4s`，需自己合并 |

```powershell
python -m pip install qrcode
winget install Gyan.FFmpeg          # 或 scoop install ffmpeg
```

其余全部使用 Python 标准库，**不需要** requests / bilibili-api。

## 3. 装到哪里

不需要 pip install，脚本可以直接跑：

```powershell
python <本目录>\scripts\bili.py --help
```

Windows 下可以用包装器（等价，路径自动处理）：

```powershell
<本目录>\scripts\bili.cmd status
```

如果想全局可用，把 `scripts` 目录加进 PATH，再把 `bili.cmd` 复制一份改名为 `bili.cmd` 即可。

作为 Agent Skill 使用时，放到（WorkBuddy）：

```
C:\Users\Micrw\.workbuddy\skills\bilibili-full\
```

目录结构保持 `SKILL.md` + `scripts/` + `references/`，Agent 会自动识别 frontmatter。

## 4. 登录

```powershell
python scripts/bili.py login --png "$env:TEMP\bili-qr.png"
```

终端会打印一行 `{"stage": "qr_ready", "png": "..."}`，把这张 PNG 打开给用户，用 **B 站 App → 扫一扫 → 手机确认**。
脚本会持续轮询，成功后凭证写入：

```
C:\Users\<你>\.bilibili-cli\credential.json
```

字段：`sessdata` / `bili_jct` / `ac_time_value`(refresh_token) / `buvid3` / `buvid4` / `dedeuserid` / `saved_at`。
这个格式与第三方 `bilibili-cli` 完全一致，两边可以共用同一份凭证。

验证：

```powershell
python scripts/bili.py status
python scripts/bili.py selftest
```

## 5. 关于 login 实现（为什么不用官方 `bili login`）

2026-08 B 站登录接口改版：扫码成功后 token 不再拼在 `data.url` 里，而是通过响应头 `Set-Cookie` 下发，`data.url` 只是跨域 ticket 链接。第三方 CLI 仍按旧逻辑解析 `data.url`，于是扫码成功但 `credential.json` 各字段为空。

本脚本直接调 `qrcode/generate` + `qrcode/poll`，用 `http.cookiejar.CookieJar` 收集 `Set-Cookie`，再访问跨域 ticket URL 补齐设备 Cookie（`buvid3`/`buvid4`），最后从 `data.refresh_token` 取续期令牌一并写入。

## 6. 卸载

```powershell
Remove-Item -Recurse -Force C:\Users\<你>\.workbuddy\skills\bilibili-full
Remove-Item -Recurse -Force C:\Users\<你>\.bilibili-cli      # 连同凭证一起删（等于登出）
```

## 7. 常见安装问题

- **`'python' 不是内部或外部命令`**：装 Python 时没勾 Add to PATH，或改用 `py -3 scripts\bili.py`。
- **`UnicodeEncodeError` / 中文乱码**：脚本已强制 stdout 为 UTF-8；仍报错时在命令前加 `$env:PYTHONUTF8=1`。
- **`ffmpeg` 找不到**：`download` 会给出未合并提示，装好 ffmpeg 后重跑即可，不影响其它命令。
- **杀软拦 `bili.cmd`**：直接用 `python scripts\bili.py` 绕过。
