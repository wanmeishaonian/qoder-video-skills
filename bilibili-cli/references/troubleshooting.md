# 故障排查

## 扫码后仍显示未登录

**症状**:`scripts/login.py` 输出 `done`,但 `bili status` 报 `not_authenticated`。

**排查**:
1. 确认凭证文件位置与内容(只看字段名,不要泄露值):
   ```bash
   # 所有平台统一: ~/.bilibili-cli/credential.json
   python -c "import json;d=json.load(open(r'<path>'));print(list(d.keys()),len(d.get('sessdata','')))"
   ```
   `sessdata` 长度应 > 0。若为 0,说明脚本没拿到 cookie → 重跑脚本。
2. 确认用的是本包脚本而非 `bili login`。
3. 确认 `bili` 命令与脚本写入的是同一用户目录(同一系统用户)。

## 412 / 风控 / 请求被拒

**症状**:命令返回 412、空数据或 `-352` 风控码。

**原因**:B 站对非中国 IP、数据中心 IP、缺少设备指纹的请求做反爬。

**处理**:
- 确保凭证里有 `buvid3`(登录脚本已自动补)。
- 换用家庭网络出口 IP。
- 不要高频请求,加 `--max` 限制。
- 稍后重试。

## 命令报 not_authenticated

需要登录的命令:字幕、收藏、关注、稍后再看、历史、动态、互动。用 `scripts/login.py` 重新登录。

## 二维码过期

脚本输出 `expired` 或 `timeout`:二维码有效期约 180 秒,重新运行脚本生成新码。

## 字幕不可用

不是所有视频都有字幕。取决于 UP 主上传或 B 站 AI 生成。缺失时按 SKILL.md 的降级顺序:字幕 → AI 总结 → 音频转写。

## 音频命令报错

`bili audio` 需要:
- `uv tool install "bilibili-cli[audio]"`(PyAV)
- 系统装有 ffmpeg

## 凭证过期

B 站凭证有 TTL(上游设 7 天)。过期后重新用 `scripts/login.py` 扫码。脚本会写入 `refresh_token`,但自动续期需调用 B 站刷新接口,当前版本未实现;过期直接重登最简单。

## 多账号

同一时间只保存一份凭证。切换账号需重新登录(会覆盖旧凭证)。

## 输出乱码(Windows 终端)

PowerShell 显示中文乱码时,设置:
```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```
或用 `--json` / `--yaml` 输出到文件再读。
