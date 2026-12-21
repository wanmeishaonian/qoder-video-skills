# 上游 bilibili-cli 命令参考

来源:jackwener/bilibili-cli v0.6.2。所有命令均可通过 `bili <command> --help` 查看实时帮助。

## 完整命令列表

| 命令 | 用途 | 需登录 |
|---|---|---|
| `video` | 视频详情/字幕/AI总结/评论/相关推荐 | 否(部分扩展需登录) |
| `search` | 搜索用户或视频 | 否 |
| `user` | UP主资料 | 否 |
| `user-videos` | UP主视频列表 | 否 |
| `hot` | 热门视频 | 否 |
| `rank` | 全站排行榜 | 否 |
| `favorites` | 收藏夹列表/内容 | 是 |
| `following` | 关注列表 | 是 |
| `watch-later` | 稍后再看 | 是 |
| `history` | 观看历史 | 是 |
| `feed` | 关注动态时间线 | 是 |
| `my-dynamics` | 我发布的动态 | 是 |
| `dynamic-post` | 发布纯文本动态 | 是(写权限) |
| `dynamic-delete` | 删除动态 | 是(写权限) |
| `like` | 点赞/取消 | 是(写权限) |
| `coin` | 投币 | 是(写权限) |
| `triple` | 一键三连 | 是(写权限) |
| `unfollow` | 取消关注 | 是(写权限) |
| `audio` | 下载音频并切分 WAV | 部分 |
| `status` | 登录状态 | 否 |
| `whoami` | 当前账号详情 | 是 |
| `login` | 扫码登录(已失效,用本包脚本) | — |
| `logout` | 清除凭证 | 否 |

## 结构化输出

- `--yaml`:token 高效,推荐给 Agent
- `--json`:下游工具需要 JSON 时用
- `OUTPUT=yaml|json|rich|auto`:覆盖默认输出模式
- stdout 非 TTY 时默认 YAML

## 退出码

- `0`:成功
- 非 0:失败(错误信息前缀 ❌)

## 参数约定

- `BV_OR_URL`:接受 BV 号或完整 bilibili.com URL
- `UID_OR_NAME`:接受数字 UID 或用户名(自动搜第一个匹配)
- 分页:`-p/--page`、`-n/--max`、`--offset`(feed 用游标)
- `-v/--verbose`:调试日志
