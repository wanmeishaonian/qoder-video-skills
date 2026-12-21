#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bili-full —— B 站全功能命令行（Bilibili full-control CLI）

设计目标
--------
1. **零第三方依赖**：只用 Python 标准库（urllib），`qrcode` 与 `ffmpeg` 都是可选的。
2. **覆盖 Web 端的全部主要操作**：读取、搜索、个人内容、互动写入、音视频下载、投稿上传。
3. **机器友好输出**：默认输出精简 JSON，方便 Agent 直接消费；`--raw` 可看原始响应。
4. **自带风控层**：wbi 签名、buvid 设备指纹、csrftoken、可配置请求间隔。

凭证与旧 bilibili-cli 完全兼容：`~/.bilibili-cli/credential.json`
（键：sessdata / bili_jct / ac_time_value / buvid3 / buvid4 / dedeuserid）

用法速查见 `references/commands.md`，接口与风控说明见 `references/api-map.md`。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REFERER = "https://www.bilibili.com/"
API = "https://api.bilibili.com"
APP = "https://app.bilibili.com"
LIVE = "https://api.live.bilibili.com"
MEMBER = "https://member.bilibili.com"
PASSPORT = "https://passport.bilibili.com"

CRED_PATH = Path.home() / ".bilibili-cli" / "credential.json"
WBI_CACHE = Path.home() / ".bilibili-cli" / "wbi_cache.json"

# B 站 wbi 混淆表（官方前端混入 key 的置换表，32 位取前 32）
MIXIN_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

ERROR_HINTS = {
    -101: "账号未登录：先运行 `bili.py login`",
    -111: "csrf 校验失败：credential.json 里的 bili_jct 已失效，重新登录",
    -352: "触发风控：降低频率（--sleep 加间隔）或换网络，稍后再试",
    -400: "请求参数错误",
    -403: "无权限（可能需要实名/粉丝数/等级门槛，或该内容非公开）",
    -404: "接口或资源不存在",
    -412: "请求被拦截（412）：检查 UA/Referer，或该接口已变更",
    -509: "请求过于频繁，被限流",
    -799: "请求过于频繁，请稍后再试",
    62002: "稿件不可见（审核中/仅自己可见/已删除）",
    62004: "稿件审核中",
    67002: "需要更高权限",
}


class BiliError(Exception):
    def __init__(self, code: int, message: str = "", payload=None):
        self.code = code
        self.message = message or ERROR_HINTS.get(code, "")
        self.payload = payload
        super().__init__(f"[{code}] {self.message}")


def out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def die(code: int, msg: str, extra=None) -> None:
    o = {"ok": False, "code": code, "error": msg}
    if extra:
        o.update(extra)
    out(o)
    sys.exit(1)


def _decompress(data: bytes, headers: dict) -> bytes:
    """B 站部分接口（如弹幕 xml）无视客户端声明，直接返回 deflate/gzip 压缩体。"""
    enc = (headers.get("Content-Encoding") or headers.get("content-encoding") or "").lower()
    if not enc or enc == "identity":
        return data
    try:
        if "gzip" in enc:
            import gzip
            return gzip.decompress(data)
        if "deflate" in enc:
            import zlib
            try:
                return zlib.decompress(data)
            except zlib.error:
                return zlib.decompress(data, -15)   # raw deflate，无 zlib 头
    except Exception:
        return data
    return data


# --------------------------------------------------------------------------- #
# 凭证
# --------------------------------------------------------------------------- #
def load_cred() -> dict:
    if not CRED_PATH.exists():
        return {}
    try:
        return json.loads(CRED_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_cred(data: dict) -> Path:
    CRED_PATH.parent.mkdir(parents=True, exist_ok=True)
    CRED_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        CRED_PATH.chmod(0o600)
    except OSError:
        pass
    return CRED_PATH


# --------------------------------------------------------------------------- #
# 客户端
# --------------------------------------------------------------------------- #
class Client:
    def __init__(self, sleep: float = 0.0, timeout: int = 20, verbose: bool = False):
        self.cred = load_cred()
        self.timeout = timeout
        self.sleep = sleep
        self.verbose = verbose
        self._last = 0.0
        self._wbi: dict | None = None
        self._buvid3 = self.cred.get("buvid3") or ""

    # -- 基础 ---------------------------------------------------------------
    @property
    def csrf(self) -> str:
        return self.cred.get("bili_jct", "")

    @property
    def mid(self) -> str:
        return str(self.cred.get("dedeuserid", "") or "")

    def cookie_header(self) -> str:
        if not self._buvid3:
            # 没有 buvid3 时先领一个，能显著降低 412 概率
            try:
                self._buvid3 = self._fetch_buvid3()
                self.cred["buvid3"] = self._buvid3
                save_cred(self.cred)
            except Exception:
                pass
        pairs = {
            "SESSDATA": self.cred.get("sessdata", ""),
            "bili_jct": self.cred.get("bili_jct", ""),
            "DedeUserID": self.cred.get("dedeuserid", ""),
            "buvid3": self._buvid3,
            "buvid4": self.cred.get("buvid4", ""),
            "CURRENT_FNVAL": "4048",
        }
        return "; ".join(f"{k}={v}" for k, v in pairs.items() if v)

    def _fetch_buvid3(self) -> str:
        url = "https://api.bilibili.com/x/frontend/finger/spi"
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": REFERER})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
        return (d.get("data") or {}).get("b_3", "")

    def _throttle(self) -> None:
        if self.sleep > 0:
            wait = self.sleep - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
        self._last = time.time()

    # -- 请求 ---------------------------------------------------------------
    def _open(self, req: urllib.request.Request, retries: int = 2):
        last = None
        for attempt in range(retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return r.read(), dict(r.headers)
            except urllib.error.HTTPError as e:
                body = e.read()
                if e.code == 412:
                    raise BiliError(-412, str(body[:200]))
                last = BiliError(e.code, f"HTTP {e.code}")
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = BiliError(0, f"网络错误：{e}")
            if attempt < retries:
                time.sleep(1.2 * (attempt + 1))
        raise last  # type: ignore[misc]

    def request(self, method: str, url: str, data: dict | None = None,
                json_body=None, wbi: bool = False, referer: str = REFERER,
                raw: bool = False, extra_headers: dict | None = None):
        self._throttle()
        headers = {
            "User-Agent": UA,
            "Referer": referer,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Cookie": self.cookie_header(),
        }
        if extra_headers:
            headers.update(extra_headers)
        body = None
        if data is not None and method == "POST":
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        if self.verbose:
            sys.stderr.write(f"{method} {url}\n")
        raw_bytes, resp_headers = self._open(req)
        raw_bytes = _decompress(raw_bytes, resp_headers)
        text = raw_bytes.decode("utf-8", "replace")
        try:
            payload = json.loads(text)
        except ValueError:
            if raw:
                return text
            raise BiliError(-412, f"非 JSON 响应：{text[:200]}")
        if raw:
            return payload
        if isinstance(payload, dict) and payload.get("code") not in (0, None):
            raise BiliError(int(payload.get("code") or 0), payload.get("message") or payload.get("msg") or "", payload)
        return payload.get("data") if isinstance(payload, dict) else payload

    def fetch_text(self, url: str, referer: str = REFERER) -> str:
        """取纯文本/XML（弹幕等），自动处理压缩。"""
        self._throttle()
        headers = {"User-Agent": UA, "Referer": referer, "Accept": "*/*",
                   "Cookie": self.cookie_header()}
        req = urllib.request.Request(url, headers=headers)
        b, h = self._open(req)
        return _decompress(b, h).decode("utf-8", "replace")

    # -- wbi 签名 -----------------------------------------------------------
    def _mixin(self) -> str:
        if self._wbi:
            return self._wbi["mixin"]
        cached = None
        if WBI_CACHE.exists():
            try:
                cached = json.loads(WBI_CACHE.read_text(encoding="utf-8"))
            except Exception:
                cached = None
        if cached and time.time() - cached.get("ts", 0) < 3 * 3600 and cached.get("mixin"):
            self._wbi = cached
            return cached["mixin"]
        nav = self.request("GET", f"{API}/x/web-interface/nav", raw=True)
        wi = (nav.get("data") or {}).get("wbi_img") or {}
        img_key = Path(urllib.parse.urlparse(wi.get("img_url", "")).path).stem
        sub_key = Path(urllib.parse.urlparse(wi.get("sub_url", "")).path).stem
        if not img_key or not sub_key:
            raise BiliError(-412, "拿不到 wbi 密钥（nav 接口异常）")
        raw = img_key + sub_key
        mixin = "".join(raw[i] for i in MIXIN_TAB if i < len(raw))[:32]
        self._wbi = {"mixin": mixin, "ts": time.time()}
        try:
            WBI_CACHE.write_text(json.dumps(self._wbi), encoding="utf-8")
        except OSError:
            pass
        return mixin

    def sign(self, params: dict | None) -> dict:
        p = {k: v for k, v in (params or {}).items() if v is not None}
        p["wts"] = int(time.time())
        mixin = self._mixin()
        items = sorted(p.items())
        q = urllib.parse.urlencode(items, quote_via=urllib.parse.quote)
        q = re.sub(r"[!'()*]", "", q)
        p["w_rid"] = hashlib.md5((q + mixin).encode()).hexdigest()
        return p

    def api(self, path: str, wbi: bool = False, method: str = "GET",
            params: dict | None = None, data: dict | None = None,
            json_body=None, base: str = API, raw: bool = False,
            referer: str = REFERER):
        params = {k: v for k, v in (params or {}).items() if v is not None}
        if wbi:
            params = self.sign(params)
        url = path if path.startswith("http") else base + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        if data is not None and "csrf" not in data:
            data = {**data, "csrf": self.csrf}
        return self.request(method, url, data=data, json_body=json_body, referer=referer, raw=raw)

    def need_login(self) -> None:
        if not self.cred.get("sessdata") or not self.cred.get("bili_jct"):
            raise BiliError(-101, "未登录或缺少 csrf：先运行 `bili.py login`")


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def parse_vid(s: str) -> dict:
    """从 BV 号 / av 号 / 完整 URL 里解析出 bvid 或 aid。"""
    s = (s or "").strip()
    m = re.search(r"(BV[0-9A-Za-z]{10})", s)
    if m:
        return {"bvid": m.group(1)}
    m = re.search(r"av(\d+)", s, re.I)
    if m:
        return {"aid": int(m.group(1))}
    if s.isdigit():
        return {"aid": int(s)}
    raise BiliError(-400, f"无法识别的视频标识：{s}")


def aid_of(c: Client, vid: dict) -> int:
    if vid.get("aid"):
        return int(vid["aid"])
    d = c.api("/x/web-interface/view", params={"bvid": vid["bvid"]})
    return int(d["aid"])


def secs(n) -> str:
    n = int(n or 0)
    if n >= 3600:
        return f"{n // 3600}:{n % 3600 // 60:02d}:{n % 60:02d}"
    return f"{n // 60}:{n % 60:02d}"


def ts(v, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """把时间戳（可能是 str/None/0）安全格式化成可读时间。"""
    try:
        n = int(float(v or 0))
    except (TypeError, ValueError):
        n = 0
    if n <= 0:
        return ""
    return time.strftime(fmt, time.localtime(n))


def stat_num(x) -> str:
    x = int(x or 0)
    if x >= 100_000_000:
        return f"{x / 100_000_000:.1f}亿"
    if x >= 10_000:
        return f"{x / 10_000:.1f}万"
    return str(x)


def slim_video(v: dict) -> dict:
    o = v.get("owner") or {}
    s = v.get("stat") or {}
    return {
        "bvid": v.get("bvid"),
        "aid": v.get("aid"),
        "title": v.get("title"),
        "up": o.get("name"),
        "up_mid": o.get("mid"),
        "duration": secs(v.get("duration")),
        "pubdate": ts(v.get("pubdate"), "%Y-%m-%d"),
        "view": s.get("view"),
        "like": s.get("like"),
        "coin": s.get("coin"),
        "favorite": s.get("favorite"),
        "reply": s.get("reply"),
        "danmaku": s.get("danmaku"),
        "pic": v.get("pic"),
        "desc": (v.get("desc") or "")[:300],
    }


# --------------------------------------------------------------------------- #
# 登录
# --------------------------------------------------------------------------- #
def cmd_login(c: Client, a) -> None:
    try:
        import qrcode
    except ImportError:
        die(2, "缺少 qrcode 模块：请先 `pip install qrcode`（仅登录需要，其它命令不依赖）")

    gen = PASSPORT + "/x/passport-login/web/qrcode/generate?source=main-fe-header"
    poll_t = PASSPORT + "/x/passport-login/web/qrcode/poll?qrcode_key={key}&source=main-fe-header"
    headers = {"User-Agent": UA, "Referer": REFERER, "Origin": "https://www.bilibili.com"}

    import http.cookiejar
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    def fetch(url):
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=c.timeout) as r:
            return r.read()

    try:
        body = json.loads(fetch(gen).decode("utf-8"))
    except Exception as e:
        die(2, f"生成二维码失败：{e}")
    if body.get("code") != 0:
        die(2, f"生成二维码失败：code={body.get('code')}")

    d = body["data"]
    qr_url, key = d["url"], d["qrcode_key"]
    png = Path(a.png) if a.png else (Path(os.environ.get("TEMP", "/tmp")) / "bili-login-qr.png")
    png.parent.mkdir(parents=True, exist_ok=True)
    qrcode.make(qr_url).save(str(png))
    out({"ok": True, "stage": "qr_ready", "png": str(png), "qr_url": qr_url,
         "hint": "把这张 PNG 显示给用户，用 B 站 App 扫码并在手机确认"})
    if not a.no_open:
        try:
            if sys.platform == "win32":
                os.startfile(str(png))  # noqa: S606
            elif sys.platform == "darwin":
                os.system(f'open "{png}"')
            else:
                os.system(f'xdg-open "{png}"')
        except Exception:
            pass

    deadline = time.time() + a.timeout
    while time.time() < deadline:
        try:
            body = json.loads(fetch(poll_t.format(key=key)).decode("utf-8"))
        except Exception:
            time.sleep(2)
            continue
        st = (body.get("data") or {}).get("code")
        if st == 86101:
            time.sleep(2)
            continue
        if st == 86090:
            out({"ok": True, "stage": "scanned", "hint": "已扫码，等手机确认"})
            time.sleep(2)
            continue
        if st == 86038:
            out({"ok": False, "stage": "expired", "hint": "二维码失效，重新运行"})
            sys.exit(3)
        if st == 0:
            dd = body.get("data") or {}
            cross = dd.get("url", "")
            if cross:
                try:
                    fetch(cross)
                except Exception:
                    pass
            cookies = {ck.name: ck.value for ck in cj}
            if not cookies.get("SESSDATA"):
                die(4, "扫码成功但没拿到 SESSDATA（Set-Cookie 解析失败）",
                    {"cookie_names": list(cookies.keys())})
            cred = {
                "sessdata": cookies.get("SESSDATA", ""),
                "bili_jct": cookies.get("bili_jct", ""),
                "ac_time_value": dd.get("refresh_token", ""),
                "buvid3": cookies.get("buvid3", ""),
                "buvid4": cookies.get("buvid4", ""),
                "dedeuserid": cookies.get("DedeUserID", ""),
                "saved_at": time.time(),
            }
            path = save_cred(cred)
            out({"ok": True, "stage": "done", "credential": str(path),
                 "mid": cred["dedeuserid"], "sessdata_len": len(cred["sessdata"])})
            return
        die(4, f"未知轮询状态：{st}")
    out({"ok": False, "stage": "timeout", "hint": "等待超时，重新运行"})
    sys.exit(3)


def cmd_logout(c: Client, a) -> None:
    if CRED_PATH.exists():
        CRED_PATH.unlink()
        for p in (WBI_CACHE,):
            try:
                p.unlink()
            except OSError:
                pass
        out({"ok": True, "removed": str(CRED_PATH)})
    else:
        out({"ok": True, "removed": None, "note": "本来就没有凭证"})


def cmd_status(c: Client, a) -> None:
    d = c.api("/x/web-interface/nav", raw=True).get("data") or {}
    if not d.get("isLogin"):
        out({"ok": True, "logged_in": False, "hint": "运行 `bili.py login`"})
        return
    lv = d.get("level_info") or {}
    out({"ok": True, "logged_in": True, "mid": d.get("mid"), "name": d.get("uname"),
         "level": lv.get("current_level"), "coins": d.get("money"),
         "vip": (d.get("vipStatus") == 1), "face": d.get("face"),
         "csrf_ok": bool(c.csrf)})


# --------------------------------------------------------------------------- #
# 读取：视频 / 字幕 / 弹幕 / 评论
# --------------------------------------------------------------------------- #
def _subtitle(c: Client, bvid: str, cid: int) -> dict:
    d = c.api("/x/player/wbi/v2", wbi=True, params={"bvid": bvid, "cid": cid}) or {}
    subs = ((d.get("subtitle") or {}).get("subtitles")) or []
    items = []
    for s in subs:
        url = s.get("subtitle_url") or ""
        if url.startswith("//"):
            url = "https:" + url
        try:
            lines = json.loads(c.fetch_text(url)).get("body") or []
        except Exception:
            lines = []
        items.append({
            "lan": s.get("lan"), "lan_doc": s.get("lan_doc"), "url": url,
            "count": len(lines),
            "text": "\n".join(x.get("content", "") for x in lines),
            "lines": lines,
        })
    return {"subtitles": items, "accept": d.get("subtitle", {}).get("allow_submit")}


def _srt(lines: list) -> str:
    def ts(t: float) -> str:
        h, r = divmod(t, 3600)
        m, s = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s - int(s)) * 1000):03d}"
    buf = []
    for i, ln in enumerate(lines, 1):
        buf.append(f"{i}\n{ts(float(ln.get('from', 0)))} --> {ts(float(ln.get('to', 0)))}\n{ln.get('content','')}\n")
    return "\n".join(buf)


def _danmaku(c: Client, cid: int) -> list:
    text = ""
    for url in (f"{API}/x/v1/dm/list.so?oid={cid}",
                f"https://comment.bilibili.com/{cid}.xml"):
        try:
            text = c.fetch_text(url)
            if "<d p=" in text:
                break
        except Exception:
            continue
    items = []
    for m in re.finditer(r'<d p="([^"]+)">([^<]*)</d>', text):
        p = m.group(1).split(",")
        items.append({"t": float(p[0]), "mode": p[1], "size": p[2], "color": p[3],
                      "text": m.group(2)})
    items.sort(key=lambda x: x["t"])
    return items


def _comments(c: Client, aid: int, n: int) -> list:
    d = None
    try:
        d = c.api("/x/v2/reply", params={"oid": aid, "type": 1, "pn": 1, "ps": n, "sort": 2})
    except BiliError:
        d = c.api("/x/v2/reply/wbi/main", wbi=True,
                  params={"oid": aid, "type": 1, "mode": 3, "ps": n, "pagination_str": '{"offset":""}', "plat": 1})
    replies = (d or {}).get("replies") or []
    return [{"rpid": r.get("rpid"), "user": (r.get("member") or {}).get("uname"),
             "like": r.get("like"), "time": ts(r.get("ctime")),
             "text": (r.get("content") or {}).get("message", "")[:400],
             "replies": len((r.get("replies") or []))} for r in replies[:n]]


def cmd_video(c: Client, a) -> None:
    vid = parse_vid(a.id)
    params = {k: v for k, v in vid.items()}
    v = c.api("/x/web-interface/view", params=params, raw=a.raw)
    if a.raw:
        out({"ok": True, "data": v})
        return
    data = slim_video(v)
    cid = a.cid or (v.get("pages") or [{}])[0].get("cid") or v.get("cid")

    if a.pages:
        data["pages"] = [{"page": p.get("page"), "cid": p.get("cid"), "part": p.get("part"),
                          "duration": secs(p.get("duration"))} for p in v.get("pages") or []]
    if a.subtitle or a.srt:
        sub = _subtitle(c, v["bvid"], cid)
        if a.srt:
            target = next((s for s in sub["subtitles"] if s["lines"]), None)
            if not target:
                data["subtitle_error"] = "该视频没有可用字幕"
            else:
                p = Path(a.srt)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(_srt(target["lines"]), encoding="utf-8")
                data["srt_saved"] = str(p)
                data["srt_lan"] = target["lan_doc"]
        else:
            data["subtitles"] = [{"lan": s["lan_doc"], "count": s["count"], "text": s["text"]}
                                 for s in sub["subtitles"]]
            if not sub["subtitles"]:
                data["subtitle_error"] = "该视频没有字幕（UP 未上传且 B站未生成）"
    if a.danmaku:
        dm = _danmaku(c, cid)
        data["danmaku_count"] = len(dm)
        data["danmaku"] = dm[: a.max]
    if a.comments:
        data["comments"] = _comments(c, int(v["aid"]), a.max)
    if a.ai:
        try:
            d = c.api("/x/web-interface/view/conclusion/get", wbi=True, method="GET",
                      params={"bvid": v["bvid"], "cid": cid,
                              "up_mid": (v.get("owner") or {}).get("mid")}) or {}
            res = d.get("model_result") or {}
            if not res.get("summary") and not res.get("outline"):
                data["ai_summary_error"] = "该视频暂无 AI 总结（B站未生成或未开放）"
            else:
                data["ai_summary"] = {
                    "summary": res.get("summary"),
                    "outline": [{"title": o.get("title"),
                                 "points": [p.get("content") for p in (o.get("part_outline") or [])]}
                                for o in (res.get("outline") or [])],
                    "result_type": d.get("result_type"),
                }
        except BiliError as e:
            data["ai_summary_error"] = str(e)
    if a.related:
        d = c.api("/x/web-interface/archive/related", params={"bvid": v["bvid"]}) or []
        data["related"] = [slim_video(x) for x in d[:a.max]]
    out({"ok": True, "data": data})


def cmd_user(c: Client, a) -> None:
    if str(a.id).isdigit():
        mid = int(a.id)
    else:
        d = c.api("/x/web-interface/wbi/search/type", wbi=True,
                  params={"search_type": "bili_user", "keyword": a.id, "page": 1})
        res = (d or {}).get("result") or []
        if not res:
            die(-404, f"没搜到用户：{a.id}")
        mid = res[0].get("mid")
    try:
        d = c.api("/x/space/wbi/acc/info", wbi=True, params={"mid": mid, "platform": "web"})
    except BiliError:
        d = c.api("/x/web-interface/card", params={"mid": mid})
        d = d.get("card") if d and "card" in d else d
    if a.raw:
        out({"ok": True, "data": d})
        return
    st = c.api("/x/relation/stat", params={"vmid": mid}) or {}
    out({"ok": True, "data": {
        "mid": d.get("mid"), "name": d.get("name"), "sign": (d.get("sign") or "")[:200],
        "level": (d.get("level") or None), "sex": d.get("sex"),
        "fans": st.get("follower"), "following": st.get("following"),
        "archive_count": st.get("archive_count"), "like": st.get("likes"),
        "face": d.get("face"), "official": (d.get("official") or {}).get("title"),
    }})


def cmd_uservideos(c: Client, a) -> None:
    d = c.api("/x/space/wbi/arc/search", wbi=True,
              params={"mid": a.mid, "pn": a.page, "ps": min(a.max, 50),
                      "order": a.order, "platform": "web"})
    lst = ((d or {}).get("list") or {}).get("vlist") or []
    out({"ok": True, "total": ((d or {}).get("page") or {}).get("count"),
         "data": [{"bvid": x.get("bvid"), "aid": x.get("aid"), "title": x.get("title"),
                   "play": x.get("play"), "length": x.get("length"),
                   "created": ts(x.get("created"), "%Y-%m-%d")}
                  for x in lst]})


def cmd_search(c: Client, a) -> None:
    st = {"video": "video", "user": "bili_user", "media": "media_bangumi",
          "live": "live", "article": "article"}.get(a.type, a.type)
    d = c.api("/x/web-interface/wbi/search/type", wbi=True,
              params={"search_type": st, "keyword": a.keyword, "page": a.page}) or {}
    res = d.get("result") or []
    items = []
    for x in res[: a.max]:
        if st == "video":
            items.append({"bvid": x.get("bvid"), "aid": x.get("aid"), "title": re.sub(r"<[^>]+>", "", x.get("title") or ""),
                          "up": x.get("author"), "up_mid": x.get("mid"),
                          "play": x.get("play"), "danmaku": x.get("video_review"),
                          "duration": x.get("duration"), "pubdate": x.get("pubdate"),
                          "pic": "https:" + x["pic"] if str(x.get("pic", "")).startswith("//") else x.get("pic")})
        elif st == "bili_user":
            items.append({"mid": x.get("mid"), "name": x.get("uname"),
                          "fans": x.get("fans"), "videos": x.get("videos"),
                          "sign": (x.get("usign") or "")[:120],
                          "level": x.get("level"), "face": "https:" + x["upic"] if str(x.get("upic", "")).startswith("//") else x.get("upic")})
        else:
            items.append({"title": re.sub(r"<[^>]+>", "", x.get("title") or ""),
                          "url": x.get("arcurl") or x.get("url"), "author": x.get("author")})
    out({"ok": True, "page": a.page, "total": d.get("numResults"), "data": items})


def cmd_hot(c: Client, a) -> None:
    d = c.api("/x/web-interface/popular", params={"pn": a.page, "ps": min(a.max, 50)}) or {}
    out({"ok": True, "data": [slim_video(x) for x in (d.get("list") or [])]})


def cmd_rank(c: Client, a) -> None:
    d = c.api("/x/web-interface/ranking/v2", params={"rid": a.rid, "type": "all"}) or {}
    out({"ok": True, "data": [slim_video(x) for x in (d.get("list") or [])[: a.max]]})


def cmd_favorites(c: Client, a) -> None:
    mid = a.mid or c.mid
    if not mid:
        c.need_login()
        mid = c.mid
    if not a.fid:
        d = c.api("/x/v3/fav/folder/created/list-all", params={"up_mid": mid}) or {}
        out({"ok": True, "data": [{"fid": x.get("id"), "title": x.get("title"),
                                   "count": x.get("media_count")}
                                  for x in (d.get("list") or [])]})
        return
    d = c.api("/x/v3/fav/resource/list", params={"media_id": a.fid, "pn": a.page,
                                                 "ps": min(a.max, 40), "platform": "web"}) or {}
    out({"ok": True, "total": ((d.get("info") or {}).get("media_count")),
         "data": [{"bvid": x.get("bvid"), "aid": x.get("id"), "title": x.get("title"),
                   "up": x.get("upper", {}).get("name") if isinstance(x.get("upper"), dict) else None,
                   "duration": secs(x.get("duration"))} for x in (d.get("medias") or [])]})


def cmd_history(c: Client, a) -> None:
    c.need_login()
    d = c.api("/x/web-interface/history/cursor", params={"ps": min(a.max, 30), "type": "archive"}) or {}
    out({"ok": True, "cursor": (d.get("cursor") or {}).get("max"),
         "data": [{"bvid": (x.get("history") or {}).get("bvid"),
                   "title": x.get("title"), "up": (x.get("owner") or {}).get("name"),
                   "progress": x.get("progress"), "duration": secs(x.get("duration")),
                   "view_at": ts(x.get("view_at"))}
                  for x in (d.get("list") or [])]})


def cmd_watchlater(c: Client, a) -> None:
    c.need_login()
    d = c.api("/x/v2/history/toview", params={"ps": min(a.max, 30)}) or {}
    out({"ok": True, "count": d.get("count"),
         "data": [{"bvid": x.get("bvid"), "aid": x.get("aid"), "title": x.get("title"),
                   "up": (x.get("owner") or {}).get("name") if isinstance(x.get("owner"), dict) else None,
                   "duration": secs(x.get("duration"))} for x in (d.get("list") or [])]})


def cmd_following(c: Client, a) -> None:
    mid = a.mid or c.mid
    if not mid:
        c.need_login()
        mid = c.mid
    d = c.api("/x/relation/followings", params={"vmid": mid, "pn": a.page, "ps": min(a.max, 50)}) or {}
    out({"ok": True, "total": (d.get("page") or {}).get("total"),
         "data": [{"mid": x.get("mid"), "name": x.get("uname"),
                   "sign": (x.get("sign") or "")[:80], "face": x.get("face")}
                  for x in (d.get("list") or [])]})


def cmd_followers(c: Client, a) -> None:
    c.need_login()
    d = c.api("/x/relation/followers", params={"vmid": c.mid, "pn": a.page, "ps": min(a.max, 50)}) or {}
    out({"ok": True, "total": (d.get("page") or {}).get("total"),
         "data": [{"mid": x.get("mid"), "name": x.get("uname"), "sign": (x.get("sign") or "")[:80]}
                  for x in (d.get("list") or [])]})


def dyn_text(x: dict) -> str:
    """从动态里尽量抽出可读正文（纯文字 / 视频标题 / 图文描述）。"""
    mod = ((x.get("modules") or {}).get("module_dynamic")) or {}
    t = ((mod.get("desc") or {}).get("text") or "").strip()
    if t:
        return t[:400]
    major = mod.get("major") or {}
    arch = major.get("archive") or {}
    if arch.get("title"):
        return f"[视频] {arch.get('title')}"
    draw = major.get("draw") or {}
    items = draw.get("items") or []
    if items and items[0].get("description"):
        return "[图文] " + str(items[0]["description"])[:370]
    if items:
        return f"[图片] {len(items)} 张"
    opus = major.get("opus") or {}
    s = ((opus.get("summary") or {}).get("text") or "").strip()
    if s:
        return "[图文] " + s[:370]
    if major.get("live_rcmd"):
        return "[直播] " + str((major.get("live_rcmd") or {}).get("content", ""))[:300]
    if major.get("article"):
        return "[专栏] " + str((major.get("article") or {}).get("title", ""))
    return ""


def cmd_dynamics(c: Client, a) -> None:
    """UP 主的动态列表。"""
    d = c.api("/x/polymer/web-dynamic/v1/feed/space",
              params={"host_mid": a.mid, "offset": a.offset or ""}) or {}
    items = []
    for x in (d.get("items") or [])[: a.max]:
        mod = (x.get("modules") or {}).get("module_dynamic") or {}
        desc = (mod.get("desc") or {}).get("text") or ""
        items.append({"id": x.get("id_str"), "type": x.get("type"),
                      "time": ts(((x.get("modules") or {}).get("module_author") or {}).get("pub_ts")),
                      "text": dyn_text(x),
                      "likes": ((x.get("modules") or {}).get("module_stat") or {}).get("like", {}).get("count")})
    out({"ok": True, "offset": d.get("offset"), "has_more": d.get("has_more"), "data": items})


def cmd_feed(c: Client, a) -> None:
    """关注动态时间线。"""
    c.need_login()
    d = c.api("/x/polymer/web-dynamic/v1/feed/all",
              params={"type": a.type or "all", "page": a.page, "offset": a.offset or ""}) or {}
    items = []
    for x in (d.get("items") or [])[: a.max]:
        mod = (x.get("modules") or {}).get("module_dynamic") or {}
        au = (x.get("modules") or {}).get("module_author") or {}
        items.append({"id": x.get("id_str"), "type": x.get("type"), "author": au.get("name"),
                      "mid": au.get("mid"),
                      "time": ts(au.get("pub_ts")),
                      "text": dyn_text(x)})
    out({"ok": True, "offset": d.get("offset"), "has_more": d.get("has_more"), "data": items})


def cmd_collection(c: Client, a) -> None:
    d = c.api("/x/polymer/web-space/seasons_series_list",
              params={"mid": a.mid, "page_num": 1, "page_size": 20}) or {}
    il = d.get("items_lists") or {}
    out({"ok": True,
         "seasons": [{"id": s.get("season_id"), "title": s.get("title"),
                      "count": s.get("total")} for s in (il.get("seasons_list") or [])],
         "series": [{"id": s.get("series_id"), "title": s.get("title"),
                     "count": s.get("total"), "type": s.get("meta", {}).get("series_meta", {}).get("category")}
                    for s in (il.get("series_list") or [])]})


def cmd_liveinfo(c: Client, a) -> None:
    room = a.room
    if not str(room).isdigit():
        m = c.api("/x/web-interface/wbi/search/type", wbi=True,
                  params={"search_type": "live", "keyword": room, "page": 1}) or {}
        res = m.get("result") or []
        if not res:
            die(-404, f"没搜到直播间：{room}")
        room = res[0].get("roomid")
    d = c.api("/room/v1/Room/get_info", base=LIVE, params={"room_id": room}) or {}
    out({"ok": True, "room_id": d.get("room_id"), "title": d.get("title"),
         "live": d.get("live_status") == 1, "online": d.get("online"),
         "up": d.get("uid"), "area": f"{d.get('parent_area_name')}/{d.get('area_name')}",
         "url": f"https://live.bilibili.com/{d.get('room_id')}"})


# --------------------------------------------------------------------------- #
# 写入：互动
# --------------------------------------------------------------------------- #
def _ok(msg: str, **kw) -> None:
    out({"ok": True, "action": msg, **kw})


def cmd_like(c: Client, a) -> None:
    c.need_login()
    v = parse_vid(a.id)
    bvid = v.get("bvid") or c.api("/x/web-interface/view", params={"aid": v["aid"]})["bvid"]
    c.api("/x/web-interface/archive/like", method="POST",
          data={"bvid": bvid, "like": 2 if a.undo else 1})
    _ok("取消点赞" if a.undo else "点赞", bvid=bvid)


def cmd_coin(c: Client, a) -> None:
    c.need_login()
    v = parse_vid(a.id)
    bvid = v.get("bvid") or c.api("/x/web-interface/view", params={"aid": v["aid"]})["bvid"]
    c.api("/x/web-interface/coin/add", method="POST",
          data={"bvid": bvid, "multiply": max(1, min(2, a.n)),
                "select_like": 1 if a.also_like else 0})
    _ok("投币", bvid=bvid, count=a.n)


def cmd_fav(c: Client, a) -> None:
    c.need_login()
    aid = aid_of(c, parse_vid(a.id))
    if not a.fid:
        d = c.api("/x/v3/fav/folder/created/list-all", params={"up_mid": c.mid}) or {}
        lst = d.get("list") or []
        if not lst:
            die(-404, "没有可用收藏夹")
        a.fid = lst[0].get("id")
    data = {"rid": aid, "type": 2}
    if a.undo:
        data["del_media_ids"] = str(a.fid)
    else:
        data["add_media_ids"] = str(a.fid)
    c.api("/x/v3/fav/resource/deal", method="POST", data=data)
    _ok("取消收藏" if a.undo else "收藏", aid=aid, fid=a.fid)


def cmd_triple(c: Client, a) -> None:
    c.need_login()
    v = parse_vid(a.id)
    bvid = v.get("bvid") or c.api("/x/web-interface/view", params={"aid": v["aid"]})["bvid"]
    aid = aid_of(c, {"bvid": bvid})
    res = {}
    for name, fn in (
        ("like", lambda: c.api("/x/web-interface/archive/like", method="POST",
                               data={"bvid": bvid, "like": 1})),
        ("coin", lambda: c.api("/x/web-interface/coin/add", method="POST",
                               data={"bvid": bvid, "multiply": max(1, min(2, a.n)),
                                     "select_like": 1})),
        ("fav", lambda: c.api("/x/v3/fav/resource/deal", method="POST",
                              data={"rid": aid, "type": 2,
                                    "add_media_ids": str(a.fid or _first_fav(c))})),
    ):
        try:
            fn()
            res[name] = "ok"
        except BiliError as e:
            res[name] = f"fail: {e}"
    _ok("一键三连", bvid=bvid, result=res)


def _first_fav(c: Client) -> str:
    d = c.api("/x/v3/fav/folder/created/list-all", params={"up_mid": c.mid}) or {}
    lst = d.get("list") or []
    if not lst:
        raise BiliError(-404, "没有可用收藏夹")
    return str(lst[0].get("id"))


def cmd_follow(c: Client, a) -> None:
    c.need_login()
    act = {"follow": 1, "unfollow": 2, "block": 5, "unblock": 6}[a.action]
    c.api("/x/relation/modify", method="POST",
          data={"fid": a.mid, "act": act, "re_src": 11})
    _ok({"follow": "已关注", "unfollow": "已取关", "block": "已拉黑", "unblock": "已解除拉黑"}[a.action], mid=a.mid)


def cmd_share(c: Client, a) -> None:
    c.need_login()
    aid = aid_of(c, parse_vid(a.id))
    d = c.api("/x/web-interface/share/add", method="POST", data={"aid": aid}) or {}
    _ok("分享成功", aid=aid, short_url=d.get("short_link") or d.get("short_link_v2"))


def cmd_comment(c: Client, a) -> None:
    c.need_login()
    if a.action == "list":
        aid = aid_of(c, parse_vid(a.id))
        out({"ok": True, "data": _comments(c, aid, a.max)})
        return
    if a.action == "add":
        if not a.text:
            die(-400, "发评论需要 --text")
        aid = aid_of(c, parse_vid(a.id))
        d = c.api("/x/v2/reply/add", method="POST",
                  data={"oid": aid, "type": 1, "message": a.text, "plat": 1}) or {}
        _ok("评论已发布", rpid=(d.get("rpid") or (d.get("reply") or {}).get("rpid")))
        return
    if a.action == "del":
        if not a.rpid:
            die(-400, "删评论需要 --rpid")
        aid = aid_of(c, parse_vid(a.id))
        c.api("/x/v2/reply/del", method="POST", data={"oid": aid, "type": 1, "rpid": a.rpid})
        _ok("评论已删除", rpid=a.rpid)
        return
    if a.action == "like":
        if not a.rpid:
            die(-400, "赞评论需要 --rpid")
        aid = aid_of(c, parse_vid(a.id))
        c.api("/x/v2/reply/action", method="POST",
              data={"oid": aid, "type": 1, "rpid": a.rpid, "action": 0 if a.undo else 1})
        _ok("已取消赞评论" if a.undo else "已赞评论", rpid=a.rpid)


def cmd_danmaku(c: Client, a) -> None:
    v = c.api("/x/web-interface/view", params=parse_vid(a.id))
    cid = a.cid or (v.get("pages") or [{}])[0].get("cid") or v.get("cid")
    if a.action == "list":
        dm = _danmaku(c, cid)
        out({"ok": True, "count": len(dm), "data": dm[: a.max]})
        return
    c.need_login()
    if not a.text:
        die(-400, "发弹幕需要 --text")
    c.api("/x/v2/dm/post", method="POST",
          data={"type": 1, "oid": cid, "msg": a.text, "bvid": v["bvid"],
                "progress": int(float(a.at) * 1000) if a.at else 0,
                "mode": a.mode, "fontsize": 25, "color": 16777215, "pool": 0})
    _ok("弹幕已发送", bvid=v["bvid"], cid=cid, at=a.at, text=a.text)


def cmd_dynamic(c: Client, a) -> None:
    c.need_login()
    if a.action == "post":
        if not a.text:
            die(-400, "发动态需要 --text")
        body = {"dyn_req": {"content": {"contents": [{"raw_text": a.text, "type": 1, "biz_id": 0}],
                                       "ctrl": []},
                            "scene": 1},
                "meta": {"platform": "web"}}
        d = c.api("/x/dynamic/feed/create/dyn", method="POST",
                  params={"platform": "web"}, json_body=body,
                  referer="https://t.bilibili.com/") or {}
        _ok("动态已发布", dyn_id=(d.get("dyn_id") or d.get("dynamic_id")))
        return
    if a.action == "del":
        if not a.dyn_id:
            die(-400, "删动态需要 --dyn-id")
        c.api("/x/dynamic/feed/dyn/del", method="POST",
              params={"dynamic_id": a.dyn_id}, referer="https://t.bilibili.com/")
        _ok("动态已删除", dyn_id=a.dyn_id)
        return
    if a.action == "mine":
        d = c.api("/x/polymer/web-dynamic/v1/feed/space",
                  params={"host_mid": c.mid, "offset": a.offset or ""}) or {}
        items = [{"id": x.get("id_str"), "type": x.get("type"),
                  "text": (((x.get("modules") or {}).get("module_dynamic") or {}).get("desc") or {}).get("text", "")[:300]}
                 for x in (d.get("items") or [])[: a.max]]
        out({"ok": True, "offset": d.get("offset"), "data": items})


def cmd_wl(c: Client, a) -> None:
    c.need_login()
    aid = aid_of(c, parse_vid(a.id))
    if a.action == "add":
        c.api("/x/v2/history/toview/add", method="POST", data={"aid": aid})
        _ok("已加入稍后再看", aid=aid)
    else:
        c.api("/x/v2/history/toview/del", method="POST", data={"aid": aid})
        _ok("已从稍后再看移除", aid=aid)


def cmd_histdel(c: Client, a) -> None:
    c.need_login()
    if a.clear:
        c.api("/x/v2/history/clear", method="POST", data={})
        _ok("观看历史已清空")
        return
    kid = a.kid
    if not kid:
        aid = aid_of(c, parse_vid(a.id))
        d = c.api("/x/web-interface/history/cursor", params={"ps": 30}) or {}
        for x in d.get("list") or []:
            if int((x.get("history") or {}).get("oid") or 0) == aid:
                kid = x.get("kid")
                break
        if not kid:
            die(-404, "历史里没找到这条记录")
    c.api("/x/v2/history/delete", method="POST", data={"kid": kid})
    _ok("已从历史中删除", kid=kid)


# --------------------------------------------------------------------------- #
# 下载
# --------------------------------------------------------------------------- #
def _sanitize(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\n\r\t]', "_", name).strip()[:120] or "video"


def _fetch_to(url: str, dest: Path, referer: str, c: Client) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer,
                                               "Origin": "https://www.bilibili.com"})
    total = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(req, timeout=c.timeout) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            total += len(chunk)
    return total


def cmd_download(c: Client, a) -> None:
    v = c.api("/x/web-interface/view", params=parse_vid(a.id))
    cid = a.cid or (v.get("pages") or [{}])[0].get("cid") or v.get("cid")
    outdir = Path(a.out or ".").expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    stem = _sanitize(f"{v['bvid']}_{v.get('title', '')}")
    page_url = f"https://www.bilibili.com/video/{v['bvid']}"

    if a.cover:
        pic = v.get("pic") or ""
        p = outdir / f"{stem}.jpg"
        n = _fetch_to(pic, p, page_url, c)
        out({"ok": True, "cover": str(p), "bytes": n})
        return

    d = c.api("/x/player/wbi/playurl", wbi=True,
              params={"bvid": v["bvid"], "cid": cid, "qn": a.qn,
                      "fnval": 16 if not a.mp4 else 1, "fnver": 0, "fourk": 1})
    if a.mp4 and (d.get("durl") or []):
        segs = d["durl"]
        parts = []
        for i, seg in enumerate(segs):
            suffix = ".mp4" if len(segs) == 1 else f".part{i}.mp4"
            p = outdir / f"{stem}{suffix}"
            n = _fetch_to(seg["url"], p, page_url, c)
            parts.append((p, n))
        out({"ok": True, "mode": "durl", "files": [str(p) for p, _ in parts]})
        return

    dash = (d or {}).get("dash") or {}
    vids = dash.get("video") or []
    auds = dash.get("audio") or []
    if not vids:
        die(-404, "没有拿到 DASH 流（可能需要登录或大会员）")

    def pick(streams):
        cands = [s for s in streams if int(s.get("id", 0)) <= a.qn] or streams
        return max(cands, key=lambda s: (int(s.get("id", 0)), int(s.get("bandwidth", 0))))

    res = {"ok": True, "bvid": v["bvid"], "title": v.get("title")}
    vpath = apath = None
    if not a.audio_only:
        s = pick(vids)
        vpath = outdir / f"{stem}.{s.get('id')}.m4s"
        res["video"] = {"file": str(vpath), "id": s.get("id"),
                        "codec": s.get("codecs"), "bytes": _fetch_to(s["baseUrl"], vpath, page_url, c)}
    if not a.video_only:
        s = pick(auds) if auds else None
        if s:
            apath = outdir / f"{stem}.audio.m4s"
            res["audio"] = {"file": str(apath), "id": s.get("id"),
                            "bytes": _fetch_to(s["baseUrl"], apath, page_url, c)}

    if vpath and apath:
        ffmpeg = shutil.which("ffmpeg")
        target = outdir / f"{stem}.mp4"
        if ffmpeg:
            r = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(vpath),
                                "-i", str(apath), "-c", "copy", str(target)],
                               capture_output=True, text=True)
            if r.returncode == 0:
                res["merged"] = str(target)
                if not a.keep:
                    vpath.unlink(missing_ok=True)
                    apath.unlink(missing_ok=True)
            else:
                res["merge_error"] = (r.stderr or "")[-400:]
        else:
            res["merge_hint"] = "未安装 ffmpeg，音视频为分离文件，可用 ffmpeg -i v -i a -c copy out.mp4 合并"
    out(res)


# --------------------------------------------------------------------------- #
# 投稿（实验性）
# --------------------------------------------------------------------------- #
def cmd_upload(c: Client, a) -> None:
    """
    投稿上传（UPOS 分片 + add/v3 建稿）。

    ⚠️ 实验性：本流程按 B 站 Web 端投稿接口实现，本机未做真实投稿验证。
    成功后稿件会进入审核队列；失败可能在创作者中心留下草稿。用 --check 只做预上传不建稿。
    """
    c.need_login()
    f = Path(a.file)
    if not f.exists():
        die(-400, f"文件不存在：{f}")
    if not a.title:
        die(-400, "投稿需要 --title")
    size = f.stat().st_size
    name = f.name

    pre = c.api("/preupload", base=MEMBER, raw=True,
                params={"name": name, "size": size, "r": "upos",
                        "profile": "ugcfx/bup", "ssl": 0, "version": "2.14.0",
                        "build": 2140000, "webVersion": "2.14.0"}) or {}
    if not pre.get("OK"):
        die(-500, "预上传失败（未拿到上传地址）", {"raw": str(pre)[:400]})
    endpoint = str(pre.get("endpoint") or "").replace("//", "")
    upos_uri = str(pre.get("upos_uri") or "").replace("upos://", "")
    auth = pre.get("auth") or ""
    put_query = pre.get("put_query") or ""
    biz_id = pre.get("biz_id")
    chunk_size = int(pre.get("chunk_size") or 10 * 1024 * 1024)
    if not endpoint or not upos_uri:
        die(-500, "预上传失败（endpoint/upos_uri 为空）", {"raw": str(pre)[:400]})

    url_base = f"https://{endpoint}/{upos_uri}"
    total_chunks = max(1, -(-size // chunk_size))
    uploaded = 0
    with open(f, "rb") as fh:
        for i in range(total_chunks):
            start = i * chunk_size
            blob = fh.read(chunk_size)
            up_url = (f"{url_base}?{put_query}&partNumber={i + 1}&chunk={i}"
                      f"&chunks={total_chunks}&size={len(blob)}&start={start}"
                      f"&end={start + len(blob)}&total={size}")
            req = urllib.request.Request(up_url, data=blob, method="PUT", headers={
                "User-Agent": UA, "Referer": REFERER,
                "Content-Type": "application/octet-stream",
                "X-Upos-Auth": auth, "Authorization": auth,
            })
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    body = r.read()
                if b"PUT_OK" not in body:
                    die(-500, f"第 {i + 1}/{total_chunks} 片返回异常", {"body": body[:200].decode('utf-8', 'replace')})
                uploaded += len(blob)
            except urllib.error.HTTPError as e:
                die(-500, f"第 {i + 1}/{total_chunks} 片上传失败：HTTP {e.code}",
                    {"head": e.read()[:300].decode('utf-8', 'replace')})

    info = {"ok": True, "uploaded_bytes": uploaded, "biz_id": biz_id,
            "chunks": total_chunks, "endpoint": endpoint}
    if a.check:
        out({**info, "stage": "preupload_done", "note": "--check：已上传分片，未创建稿件"})
        return

    body = {
        "copyright": 1,
        "videos": [{"filename": name, "title": a.title, "desc": "", "cid": biz_id}],
        "source": "",
        "tid": a.tid,
        "cover": a.cover or "",
        "title": a.title,
        "no_reprint": 1,
        "open_elec": 1,
        "desc_format_id": 9999,
        "desc": a.desc or "",
        "dynamic": a.dynamic or "",
        "tag": a.tag or "",
        "act_reserve_create": 0,
        "interactive": 0,
        "dolby": 0,
        "lossless_music": 0,
        "up_selection_reply": 0,
        "up_close_reply": 0,
        "up_close_danmu": 0,
        "web_os": 1,
    }
    d = c.api("/x/vu/web/add/v3", base=MEMBER, method="POST", params={"csrf": c.csrf},
              json_body=body, referer="https://member.bilibili.com/") or {}
    out({**info, "stage": "submitted", "aid": d.get("aid"), "bvid": d.get("bvid"),
         "note": "已提交审核，去创作者中心看进度：https://member.bilibili.com/platform/upload-manager/article"})


# --------------------------------------------------------------------------- #
# 自检
# --------------------------------------------------------------------------- #
def cmd_selftest(c: Client, a) -> None:
    if not a.cid:
        v = c.api("/x/web-interface/view", params={"bvid": a.bvid}) or {}
        a.cid = (v.get("pages") or [{}])[0].get("cid") or v.get("cid") or 0
    cases = [
        ("nav", lambda: c.api("/x/web-interface/nav", raw=True)),
        ("wbi", lambda: c._mixin()),
        ("view", lambda: c.api("/x/web-interface/view", params={"bvid": a.bvid})),
        ("related", lambda: c.api("/x/web-interface/archive/related", params={"bvid": a.bvid})),
        ("popular", lambda: c.api("/x/web-interface/popular", params={"pn": 1, "ps": 3})),
        ("rank", lambda: c.api("/x/web-interface/ranking/v2", params={"rid": 0, "type": "all"})),
        ("search_video", lambda: c.api("/x/web-interface/wbi/search/type", wbi=True,
                                       params={"search_type": "video", "keyword": "短剧", "page": 1})),
        ("space_info", lambda: c.api("/x/space/wbi/acc/info", wbi=True, params={"mid": a.mid, "platform": "web"})),
        ("space_arc", lambda: c.api("/x/space/wbi/arc/search", wbi=True,
                                    params={"mid": a.mid, "pn": 1, "ps": 3, "platform": "web"})),
        ("relation_stat", lambda: c.api("/x/relation/stat", params={"vmid": a.mid})),
        ("playurl", lambda: c.api("/x/player/wbi/playurl", wbi=True,
                                  params={"bvid": a.bvid, "cid": a.cid, "qn": 80, "fnval": 16, "fourk": 1})),
        ("subtitle", lambda: c.api("/x/player/wbi/v2", wbi=True, params={"bvid": a.bvid, "cid": a.cid})),
        ("dynamic_space", lambda: c.api("/x/polymer/web-dynamic/v1/feed/space",
                                        params={"host_mid": a.mid})),
        ("live_room", lambda: c.api("/room/v1/Room/get_info", base=LIVE, params={"room_id": 1})),
    ]
    if c.cred.get("sessdata"):
        cases += [
            ("toview", lambda: c.api("/x/v2/history/toview", params={"ps": 5})),
            ("history", lambda: c.api("/x/web-interface/history/cursor", params={"ps": 5})),
            ("fav_folders", lambda: c.api("/x/v3/fav/folder/created/list-all", params={"up_mid": c.mid})),
            ("followings", lambda: c.api("/x/relation/followings", params={"vmid": c.mid, "pn": 1, "ps": 5})),
            ("feed_all", lambda: c.api("/x/polymer/web-dynamic/v1/feed/all", params={"type": "all", "page": 1})),
        ]
    res, bad = [], 0
    for name, fn in cases:
        try:
            fn()
            res.append({"case": name, "ok": True})
        except Exception as e:
            bad += 1
            res.append({"case": name, "ok": False, "error": str(e)[:220]})
    out({"ok": bad == 0, "passed": len(res) - bad, "failed": bad, "results": res})
    sys.exit(0 if bad == 0 else 1)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bili.py", description="B 站全功能命令行（bili-full）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="更多示例见 references/commands.md")
    p.add_argument("--sleep", type=float, default=0.6, help="请求最小间隔秒数（防风控，默认 0.6）")
    p.add_argument("--timeout", type=int, default=25)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, help_, fn):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        return s

    # 账号
    s = add("login", "扫码登录（生成二维码 PNG 并轮询）", cmd_login)
    s.add_argument("--png"); s.add_argument("--timeout", dest="timeout", type=int, default=180)
    s.add_argument("--no-open", action="store_true")
    add("logout", "清除本地凭证", cmd_logout)
    add("status", "登录状态 / 账号概览", cmd_status)
    add("selftest", "跑一遍接口自检", cmd_selftest).add_argument("--bvid", default="BV1GJ411x7h7")
    sub.choices["selftest"].add_argument("--cid", type=int, default=0)
    sub.choices["selftest"].add_argument("--mid", type=int, default=2)

    # 读取
    s = add("video", "视频详情 + 字幕/弹幕/评论/AI总结/相关", cmd_video)
    _v = s.add_argument("id", help="BV号 / av号 / 完整URL")
    s.add_argument("--cid", type=int)
    s.add_argument("--subtitle", action="store_true", help="取字幕纯文本")
    s.add_argument("--srt", metavar="FILE", help="导出 SRT 字幕")
    s.add_argument("--danmaku", action="store_true", help="取弹幕列表")
    s.add_argument("--comments", action="store_true", help="取热门评论")
    s.add_argument("--ai", action="store_true", help="B站官方 AI 总结")
    s.add_argument("--related", action="store_true")
    s.add_argument("--pages", action="store_true", help="列出分P")
    s.add_argument("--max", type=int, default=20)
    s.add_argument("--raw", action="store_true")

    s = add("user", "UP主资料（UID 或昵称）", cmd_user)
    s.add_argument("id"); s.add_argument("--raw", action="store_true")

    s = add("uservideos", "UP主投稿列表", cmd_uservideos)
    s.add_argument("mid", type=int); s.add_argument("--page", type=int, default=1)
    s.add_argument("--max", type=int, default=20)
    s.add_argument("--order", default="pubdate", choices=["pubdate", "click", "stow"])

    s = add("search", "搜索视频/用户/番剧/直播", cmd_search)
    s.add_argument("keyword")
    s.add_argument("--type", default="video", choices=["video", "user", "media", "live", "article"])
    s.add_argument("--page", type=int, default=1); s.add_argument("--max", type=int, default=20)

    s = add("hot", "热门视频", cmd_hot)
    s.add_argument("--page", type=int, default=1); s.add_argument("--max", type=int, default=20)

    s = add("rank", "排行榜", cmd_rank)
    s.add_argument("--rid", type=int, default=0, help="分区 ID，0=全站")
    s.add_argument("--max", type=int, default=20)

    s = add("favorites", "收藏夹列表 / 收藏夹内容", cmd_favorites)
    s.add_argument("fid", nargs="?", type=int)
    s.add_argument("--mid", type=int); s.add_argument("--page", type=int, default=1)
    s.add_argument("--max", type=int, default=20)

    s = add("history", "观看历史", cmd_history); s.add_argument("--max", type=int, default=20)
    s = add("watchlater", "稍后再看列表", cmd_watchlater); s.add_argument("--max", type=int, default=20)

    s = add("following", "关注列表", cmd_following)
    s.add_argument("--mid", type=int); s.add_argument("--page", type=int, default=1)
    s.add_argument("--max", type=int, default=50)
    s = add("followers", "粉丝列表", cmd_followers)
    s.add_argument("--page", type=int, default=1); s.add_argument("--max", type=int, default=50)

    s = add("dynamics", "某UP的动态", cmd_dynamics)
    s.add_argument("mid", type=int); s.add_argument("--offset"); s.add_argument("--max", type=int, default=20)
    s = add("feed", "关注动态时间线", cmd_feed)
    s.add_argument("--type"); s.add_argument("--page", type=int, default=1)
    s.add_argument("--offset"); s.add_argument("--max", type=int, default=20)

    s = add("collection", "合集/系列", cmd_collection); s.add_argument("mid", type=int)
    s = add("liveinfo", "直播间信息", cmd_liveinfo); s.add_argument("room")

    # 下载
    s = add("download", "下载视频/音频/封面（DASH 自动合并）", cmd_download)
    s.add_argument("id"); s.add_argument("--cid", type=int)
    s.add_argument("--qn", type=int, default=80, help="清晰度：16/32/64/74/80/112/120")
    s.add_argument("--out", default="."); s.add_argument("--cover", action="store_true")
    s.add_argument("--audio-only", action="store_true"); s.add_argument("--video-only", action="store_true")
    s.add_argument("--mp4", action="store_true", help="用 durl 单文件流（旧接口）")
    s.add_argument("--keep", action="store_true", help="保留分离的音视频文件")

    # 写入
    s = add("like", "点赞/取消点赞", cmd_like)
    s.add_argument("id"); s.add_argument("--undo", action="store_true")
    s = add("coin", "投币", cmd_coin)
    s.add_argument("id"); s.add_argument("-n", type=int, default=1); s.add_argument("--also-like", action="store_true")
    s = add("fav", "收藏/取消收藏", cmd_fav)
    s.add_argument("id"); s.add_argument("--fid", type=int); s.add_argument("--undo", action="store_true")
    s = add("triple", "一键三连", cmd_triple)
    s.add_argument("id"); s.add_argument("-n", type=int, default=1); s.add_argument("--fid", type=int)
    s = add("rel", "关注/取关/拉黑/解除", cmd_follow)
    s.add_argument("mid", type=int)
    s.add_argument("action", nargs="?", default="follow", choices=["follow", "unfollow", "block", "unblock"])
    s = add("share", "生成分享短链", cmd_share); s.add_argument("id")

    s = add("comment", "评论：list/add/del/like", cmd_comment)
    s.add_argument("action", choices=["list", "add", "del", "like"])
    s.add_argument("id"); s.add_argument("--text"); s.add_argument("--rpid", type=int)
    s.add_argument("--undo", action="store_true"); s.add_argument("--max", type=int, default=20)

    s = add("danmaku", "弹幕：list/send", cmd_danmaku)
    s.add_argument("action", choices=["list", "send"]); s.add_argument("id")
    s.add_argument("--text"); s.add_argument("--at", type=float, default=0, help="出现秒数")
    s.add_argument("--mode", type=int, default=1); s.add_argument("--cid", type=int)
    s.add_argument("--max", type=int, default=50)

    s = add("dynamic", "动态：post/del/mine", cmd_dynamic)
    s.add_argument("action", choices=["post", "del", "mine"])
    s.add_argument("--text"); s.add_argument("--dyn-id"); s.add_argument("--offset")
    s.add_argument("--max", type=int, default=10)

    s = add("watchlater-set", "稍后再看：add/del", cmd_wl)
    s.add_argument("action", choices=["add", "del"]); s.add_argument("id")

    s = add("history-del", "删除单条历史 / 清空", cmd_histdel)
    s.add_argument("id", nargs="?"); s.add_argument("--kid"); s.add_argument("--clear", action="store_true")

    s = add("upload", "投稿上传（实验性）", cmd_upload)
    s.add_argument("file"); s.add_argument("--title"); s.add_argument("--desc")
    s.add_argument("--tag"); s.add_argument("--dynamic"); s.add_argument("--cover")
    s.add_argument("--tid", type=int, default=21, help="分区 ID，默认 21=日常")
    s.add_argument("--check", action="store_true", help="只上传分片，不建稿")

    return p


def main() -> int:
    ap = build_parser()
    a = ap.parse_args()
    c = Client(sleep=a.sleep, timeout=a.timeout, verbose=a.verbose)
    try:
        a.fn(c, a)
    except BiliError as e:
        die(e.code, str(e), {"payload": e.payload} if e.payload else None)
    except KeyboardInterrupt:
        die(130, "已中断")
    return 0


if __name__ == "__main__":
    sys.exit(main())
