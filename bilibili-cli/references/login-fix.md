# 登录修复原理

## 背景

`bilibili-cli` 依赖 `bilibili-api-python` 的 `QrCodeLogin` 做扫码登录。2026 年 8 月起 B 站改版了 Web 扫码登录,导致上游库解析失败。

## 新流程 vs 旧流程

| 环节 | 旧流程(库假设) | 新流程(2026-08 起) |
|---|---|---|
| 生成二维码 | `qrcode/generate` | 不变 |
| 轮询 | `qrcode/poll`,code=0 成功 | 不变 |
| 凭证位置 | 拼在 `data.url` 查询参数里 | **在 poll 响应的 Set-Cookie 头里** |
| `data.url` 内容 | `SESSDATA=xxx&bili_jct=xxx&...` | 跨域票据链接,只有 `ticket`/`gourl`/`first_domain` |
| refresh_token | 无 | `data.refresh_token`(32 位,用于续期) |

## 故障表现

扫码、手机确认都成功,但:
- `bili status` 报 `not_authenticated`
- `~/.bilibili-cli/credential.json` 里所有字段为空
- 根因:库从 `data.url` 解析 cookie,而新接口 url 里已不含凭据

## 修复方法(scripts/login.py)

1. 用标准库 `urllib` 直接调 `qrcode/generate` 和 `qrcode/poll`。
2. 请求带浏览器 UA 和 Referer(否则可能触发 412 反爬)。
3. 用 `http.cookiejar.CookieJar` 收集 poll 响应的 `Set-Cookie`,其中含 `SESSDATA`、`bili_jct`、`DedeUserID`。
4. 跟随 `data.url`(跨域票据链接),补充 `buvid3`、`b_nut` 等设备指纹 cookie,降低 412 概率。
5. 从 `data.refresh_token` 取续期令牌。
6. 按 `bili_cli.auth` 的 schema 写入 `credential.json`:
   ```json
   {
     "sessdata": "...",
     "bili_jct": "...",
     "ac_time_value": "...",
     "buvid3": "...",
     "buvid4": "...",
     "dedeuserid": "...",
     "saved_at": 1234567890.0
   }
   ```
7. 设置文件权限 0600(Windows 上尽力而为)。

## 为什么不用浏览器 Cookie 提取

上游支持从 Chrome/Firefox/Edge/Brave 自动提取 cookie,但这依赖浏览器已登录 B 站,且各浏览器 cookie 加密方案不同(Windows 上 DPAPI 解密常失败)。扫码脚本是最可靠的方式。

## 上游修复状态

截至 2026-12-21,上游 `bilibili-cli` v0.6.2 及依赖库仍未适配新接口。若未来上游升级修复,可改回 `bili login`,但本脚本仍可安全使用。

## 参考来源

- bilibili-API-collect(login/QR.md)
- B 站扫码登录 2026-08 变更社区调研(dilidili-tauri、duoduo 等项目)
