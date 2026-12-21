#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/shipinhao.py —— 微信视频号（以诚实的探测结果为基础）。

现实情况（2026-12 实测）：视频号分享链接（`channels.weixin.qq.com/...`、`finder.video.qq.com/...`）
依赖微信客户端环境里的 wxuin/token，公开浏览器打开通常只得到"请在微信客户端打开"的提示页，
既没有正文也没有可直取的视频地址。

所以本适配器的策略是：
1. 先按 HTTP + 微信 UA 取一次，能读到 `og:title` / `og:video` 就算成功（少数公开页可读）；
2. 不行就用无头 Edge 渲染一次，再读一次 meta（有些页是 JS 注入 og）；
3. 都拿不到 → 明确 `UNSUPPORTED`，并给出可行替代（手机端分享→文件传输助手→本地）。

**不猜、不伪造**：拿不到就报错，绝不返回空壳数据。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .base import Adapter, Network, Parse, Unsupported

WX_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 "
         "MicroMessenger/8.0.50 NetType/WIFI Language/zh_CN")

HINT = ("视频号没有公开网页接口，只能：① 手机微信里分享到「文件传输助手」→ 电脑端下载到本地；"
        "② 或用手机录屏后交给 video-craft 处理。视频 hub 不伪装成能抓。")


def _meta(h: str) -> dict:
    def g(p):
        m = re.search(p, h, re.S | re.I)
        return m.group(1).strip() if m else ""
    return {
        "title": g(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"'),
        "desc": g(r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"'),
        "video": g(r'<meta[^>]+property="og:video(?::url)?"[^>]+content="([^"]*)"'),
        "image": g(r'<meta[^>]+property="og:image"[^>]+content="([^"]*)"'),
        "author": g(r'<meta[^>]+property="og:site_name"[^>]+content="([^"]*)"'),
    }


class Shipinhao(Adapter):
    name = "shipinhao"
    label = "视频号"
    domains = ("channels.weixin.qq.com", "finder.video.qq.com")

    def match(self, target: str) -> bool:
        t = (target or "").lower()
        return ("channels.weixin.qq.com" in t or "finder.video.qq.com" in t
                or "weixin.qq.com/sph" in t)

    def _http(self, url: str) -> str:
        req = urllib.request.Request(url, headers={
            "User-Agent": WX_UA, "Referer": "https://channels.weixin.qq.com/"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.URLError as e:
            raise Network(f"视频号页面打不开：{e}", HINT)

    def _dom(self, url: str) -> dict:
        from ._browser import Browser
        b = Browser.get()
        b.open(url, wait=5)
        raw = b.js("""(()=>{try{
          const m=(p)=>{const e=document.querySelector('meta[property="'+p+'"]');
            return e?e.getAttribute('content'):''};
          const v=Array.from(document.querySelectorAll('video')).map(x=>x.src||x.currentSrc);
          return JSON.stringify({title:document.title,ot:m('og:title'),od:m('og:description'),
            ov:m('og:video')||m('og:video:url'),oi:m('og:image'),
            videos:v.filter(Boolean),text:(document.body.innerText||'').slice(0,600)});
        }catch(e){return 'ERR:'+e.message}})()""")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:200])
        return json.loads(raw) if isinstance(raw, str) else (raw or {})

    def _probe(self, url: str) -> dict:
        d = _meta(self._http(url))
        if d.get("video") or (d.get("title") and "微信" not in d["title"]):
            return d
        try:
            j = self._dom(url)
        except Exception:
            j = {}
        if j.get("ov") or j.get("videos"):
            return {"title": j.get("ot") or j.get("title") or "",
                    "desc": j.get("od") or j.get("text") or "",
                    "video": j.get("ov") or (j.get("videos") or [""])[0],
                    "image": j.get("oi") or "", "author": "视频号"}
        raise Unsupported("视频号页面只返回「请在微信客户端打开」，公开环境取不到内容", HINT)

    # -- 动词 --------------------------------------------------------------
    def info(self, target: str, **kw):
        d = self._probe(target)
        return {"title": d.get("title") or "", "desc": (d.get("desc") or "")[:500],
                "author": d.get("author") or "视频号",
                "video_url": d.get("video") or "", "cover": d.get("image") or "",
                "type": "video"}

    def subtitle(self, target: str, srt: str | None = None, **kw):
        d = self._probe(target)
        text = (d.get("desc") or "").strip()
        if not text:
            raise Unsupported("视频号这条只有画面，没有可读文案", HINT)
        return {"kind": "caption", "chars": len(text), "text": text}

    def download(self, target: str, out: str | None = None, **kw):
        d = self._probe(target)
        u = d.get("video")
        if not u:
            raise Unsupported("视频号拿不到可直取的视频地址（需要微信内解密）", HINT)
        raise Unsupported(
            "即使拿到 og:video，视频号地址带时效签名，离开微信环境即 403；本适配器不做无谓尝试",
            HINT)

    def search(self, query: str, max: int = 10, **kw):
        raise Unsupported("视频号没有公开搜索入口（要微信搜一搜）", HINT)

    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported("视频号评论不在公开页面里", HINT)

    def trending(self, max: int = 20, **kw):
        raise Unsupported("视频号没有公开热榜", HINT)

    def user(self, target: str, **kw):
        raise Unsupported("视频号主页需要微信环境", HINT)

    def write(self, action: str, target: str, **kw):
        raise Unsupported("视频号发布只能人工在微信里操作", HINT)

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        try:
            self._http("https://channels.weixin.qq.com/")
            checks.append({"check": "http", "ok": True, "detail": "channels.weixin.qq.com 可达"})
        except Exception as e:
            checks.append({"check": "http", "ok": False,
                           "detail": f"{e.__class__.__name__}: {str(e)[:70]}"})
        checks.append({"check": "capability", "ok": False,
                       "detail": "公开环境只能拿到分享页标题/封面；正文与视频需微信内导出",
                       "hint": HINT})
        return {"platform": self.name, "ready": False, "checks": checks}
