# 接口地图 · 签名 · 风控

本工具直接调 B 站 Web 端公开接口，不经过任何第三方 SDK。本文记录用到的接口、签名方式与踩过的坑，便于接口变更时快速定位。

## 1. 通用请求头

```
User-Agent: Chrome/131 (Windows)
Referer:    https://www.bilibili.com/      （投稿用 https://member.bilibili.com/）
Cookie:     SESSDATA=…; bili_jct=…; DedeUserID=…; buvid3=…; buvid4=…; CURRENT_FNVAL=4048
```

没有 `buvid3` 时先领一个：`GET /x/frontend/finger/spi` → `data.b_3` / `data.b_4`，并写回凭证文件。缺 buvid 是 412 的主要来源之一。

## 2. wbi 签名

需要 wbi 的接口（本工具内部自动处理，`wbi=True`）：

1. `GET /x/web-interface/nav` → `data.wbi_img.img_url` / `sub_url`，取两个文件名的 **stem**（去掉路径和扩展名）。
2. `raw = img_key + sub_key`，按固定置换表取 32 位：`mixin = ''.join(raw[i] for i in TAB)[:32]`。
3. 请求参数加 `wts=当前秒级时间戳`，按 key 升序 `urlencode`（空格转 `%20`，用 `quote_via=quote`）。
4. 去掉 `!'()*` 五个字符，`w_rid = md5(query + mixin)`，最后把 `w_rid` 一起发出去。

置换表见 `scripts/bili.py` 的 `MIXIN_TAB`。密钥 **缓存 3 小时**在 `~/.bilibili-cli/wbi_cache.json`，避免每条命令都打 nav。

## 3. 接口清单

### 账号
| 用途 | 接口 |
| --- | --- |
| 登录态/账号信息 | `GET /x/web-interface/nav` |
| 扫码生成 | `GET passport.bilibili.com/x/passport-login/web/qrcode/generate?source=main-fe-header` |
| 扫码轮询 | `GET …/qrcode/poll?qrcode_key=…` |
| 设备指纹 | `GET /x/frontend/finger/spi` |

### 视频
| 用途 | 接口 | wbi |
| --- | --- | --- |
| 视频详情/分P | `GET /x/web-interface/view?bvid=` | |
| 字幕列表 | `GET /x/player/wbi/v2?bvid=&cid=` | ✅ |
| 字幕正文 | `GET {subtitle_url}`（aisubtitle 域名，返回 `{body:[{from,to,content}]}`） | |
| 弹幕 XML | `GET /x/v1/dm/list.so?oid={cid}` | |
| 热评 | `GET /x/v2/reply?oid={aid}&type=1&pn=1&ps=20&sort=2` | |
| 热评(备) | `GET /x/v2/reply/wbi/main?oid=&type=1&mode=3` | ✅ |
| AI 总结 | `GET /x/web-interface/view/conclusion/get?bvid=&cid=&up_mid=` | ✅ |
| 相关推荐 | `GET /x/web-interface/archive/related?bvid=` | |
| 播放流 | `GET /x/player/wbi/playurl?bvid=&cid=&qn=&fnval=16&fourk=1` | ✅ |
| 是否已赞 | `GET /x/web-interface/archive/has/like?aid=` | |

### 用户
| 用途 | 接口 | wbi |
| --- | --- | --- |
| 空间信息 | `GET /x/space/wbi/acc/info?mid=&platform=web` | ✅ |
| 空间信息(备) | `GET /x/web-interface/card?mid=` | |
| 投稿列表 | `GET /x/space/wbi/arc/search?mid=&pn=&ps=&order=&platform=web` | ✅ |
| 关系统计 | `GET /x/relation/stat?vmid=` | |
| 关注列表 | `GET /x/relation/followings?vmid=&pn=&ps=` | |
| 粉丝列表 | `GET /x/relation/followers?vmid=&pn=&ps=` | |
| 合集/系列 | `GET /x/polymer/web-space/seasons_series_list?mid=` | |

### 发现
| 用途 | 接口 | wbi |
| --- | --- | --- |
| 搜索 | `GET /x/web-interface/wbi/search/type?search_type=&keyword=&page=` | ✅ |
| 热门 | `GET /x/web-interface/popular?pn=&ps=` | |
| 排行 | `GET /x/web-interface/ranking/v2?rid=&type=all` | |
| 直播房间 | `GET api.live.bilibili.com/room/v1/Room/get_info?room_id=` | |

### 个人内容
| 用途 | 接口 |
| --- | --- |
| 收藏夹列表 | `GET /x/v3/fav/folder/created/list-all?up_mid=` |
| 收藏夹内容 | `GET /x/v3/fav/resource/list?media_id=&pn=&ps=&platform=web` |
| 观看历史 | `GET /x/web-interface/history/cursor?ps=&type=archive` |
| 稍后再看 | `GET /x/v2/history/toview?ps=` |
| 动态时间线 | `GET /x/polymer/web-dynamic/v1/feed/all?type=&page=&offset=` |
| UP 动态 | `GET /x/polymer/web-dynamic/v1/feed/space?host_mid=&offset=` |

### 写入（全部 POST + `csrf=bili_jct`）
| 操作 | 接口 | 关键参数 |
| --- | --- | --- |
| 点赞/取消 | `/x/web-interface/archive/like` | `bvid`, `like=1/2` |
| 投币 | `/x/web-interface/coin/add` | `bvid`, `multiply=1/2`, `select_like` |
| 收藏/取消 | `/x/v3/fav/resource/deal` | `rid`(aid), `type=2`, `add_media_ids`/`del_media_ids` |
| 关注/取关/拉黑 | `/x/relation/modify` | `fid`, `act=1/2/5/6`, `re_src=11` |
| 分享 | `/x/web-interface/share/add` | `aid` |
| 发评论 | `/x/v2/reply/add` | `oid`(aid), `type=1`, `message`, `plat=1` |
| 删评论 | `/x/v2/reply/del` | `oid`, `type=1`, `rpid` |
| 赞评论 | `/x/v2/reply/action` | `oid`, `type=1`, `rpid`, `action=1/0` |
| 发弹幕 | `/x/v2/dm/post` | `type=1`, `oid`(cid), `msg`, `bvid`, `progress`(ms), `mode` |
| 发动态 | `/x/dynamic/feed/create/dyn?platform=web`（JSON body `dyn_req`） | |
| 删动态 | `/x/dynamic/feed/dyn/del?dynamic_id=` | |
| 加稍后再看 | `/x/v2/history/toview/add` | `aid` |
| 删稍后再看 | `/x/v2/history/toview/del` | `aid` |
| 删历史 | `/x/v2/history/delete` | `kid` |
| 清空历史 | `/x/v2/history/clear` | |

### 投稿（member 域）
| 步骤 | 接口 |
| --- | --- |
| 预上传 | `GET member.bilibili.com/preupload?name=&size=&r=upos&profile=ugcfx/bup&ssl=0` |
| 分片 PUT | `PUT https://{endpoint}/{upos_uri 去掉 upos://}?{put_query}&partNumber=&chunk=&chunks=&size=&start=&end=&total=` |
| 建稿 | `POST member.bilibili.com/x/vu/web/add/v3?csrf=` |

预上传返回里三个字段必须都用上：`endpoint`（去掉前导 `//`）、`upos_uri`（去掉 `upos://`）、`put_query`（**拼在 PUT 的 query 最前面，少了会 403**）。
PUT 头：`X-Upos-Auth: {auth}` 和 `Authorization: {auth}`；成功响应体是纯文本 `PUT_OK`。

## 4. 错误码

| code | 含义 | 处理 |
| --- | --- | --- |
| -101 | 账号未登录 | 重新 login |
| -111 | csrf 校验失败 | `bili_jct` 失效，重新 login |
| -352 | 风控拦截 | 降频（`--sleep 1.2`）、换网络、等 10 分钟 |
| -400 | 请求错误 | 参数问题，常见是 cid 与 bvid 不匹配 |
| -403 | 无权限 | 需实名/等级/粉丝门槛，或内容非公开 |
| -412 | 请求被拦截 | UA/Referer/buvid 缺失，或接口已变更 |
| -509/-799 | 请求过频 | 停下等一会 |
| 62002/62004 | 稿件不可见/审核中 | 不是错误 |
| 405 | 方法不对 | 例：AI 总结接口只吃 GET（POST 会 405） |

## 5. 踩过的坑（改动时必看）

1. **弹幕接口返回 deflate 压缩体**：`/x/v1/dm/list.so` 和 `comment.bilibili.com/{cid}.xml` 会无视客户端声明，带 `Content-Encoding: deflate` 返回 **raw deflate（无 zlib 头）**。必须先 `zlib.decompress(data, -15)`，否则拿到的是一堆乱码字节。历史上很多工具在这里解析出 0 条弹幕。
2. **字幕 JSON 不是 API 信封**：`subtitle_url` 返回 `{font_size, body:[…]}`，没有 `code`/`data` 字段。若按统一信封逻辑取 `payload["data"]` 会得到 `None`，表现为"有字幕却永远是空文本"。
3. **AI 总结只吃 GET**：带 `fnval` 的 POST 会 405，参数放 query（仍需 wbi 签名）。视频没有总结时返回 `code:-1`，属正常，不要重试。
4. **preupload 不返回 `code` 字段**：直接是 `{"OK":1, ...}`，用统一信封会拿到空字典。
5. **`put_query` 不能丢**：UPOS PUT 少这个参数直接 403 AccessDenied；另外路径里 **不要**加 `/chunks` 段（那是另一种 API 的写法，会 403）。
6. **动态里的 `pub_ts` 可能是字符串**：`time.localtime()` 会抛 TypeError，必须先 `int(float(x))`。
7. **搜索/空间接口都要 wbi**：不带签名会返回 412 或空列表，很容易误判为"没数据"。
8. **指纹/风控**：同 IP 高频 + 无 buvid3 是最容易触发 -352 的组合。脚本默认 0.6s 间隔。

## 6. 自检

```powershell
bili.py selftest
```

覆盖 nav / wbi / view / related / popular / rank / search_video / space_info / space_arc / relation_stat / playurl / subtitle / dynamic_space / live_room / toview / history / fav_folders / followings / feed_all 共 19 项，任一项失败即返回非 0 退出码，便于接口变更后 30 秒内定位。
