#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/wechat.py —— 微信公众号文章（mp.weixin.qq.com）。

能做的：正文、标题、作者、发布时间、正文图片下载。
为什么能：公众号文章页是**服务端渲染**的，正文就在 HTML 的 `#js_content` 里，
不需要签名、不需要登录。唯一门槛是 UA——非微信 UA 有时会看到"环境异常"。

做不到：搜索（要搜狗/后台）、评论（要微信环境）、发布（要公众号后台）。
"""

from __future__ import annotations

import html as _html
import re
import urllib.error
import urllib.request
from pathlib import Path

from .base import (Adapter, Network, Parse, Unsupported,
                   default_download_dir, safe_name)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"[ \t\u3000]{2,}")


def _txt(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = re.sub(r"</p>|</section>|</div>", "\n", s)
    s = TAG.sub("", s)
    s = _html.unescape(s)
    s = "\n".join(WS.sub(" ", ln).strip() for ln in s.splitlines())
    return re.sub(r"\n{3,}", "\n\n", s).strip()


class Wechat(Adapter):
    name = "wechat"
    label = "微信公众号"
    domains = ("mp.weixin.qq.com",)

    def match(self, target: str) -> bool:
        return "mp.weixin.qq.com" in (target or "").lower()

    def _fetch(self, url: str) -> str:
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Referer": "https://mp.weixin.qq.com/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                raw = r.read()
        except urllib.error.URLError as e:
            raise Network(f"公众号文章打不开：{e}", "检查网络；文章可能已被删除")
        for enc in ("utf-8", "gbk"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "replace")

    def _parse(self, url: str) -> dict:
        h = self._fetch(url)
        if "环境异常" in h or "该内容已被发布者删除" in h or "此内容因违规无法查看" in h:
            raise Unsupported("这篇文章当前不可访问（被删除/违规/需要验证）",
                              "在浏览器里确认能打开后再试")
        m = re.search(r'<h1[^>]*id="activity-name"[^>]*>(.*?)</h1>', h, re.S)
        title = _txt(m.group(1)) if m else ""
        if not title:
            m = re.search(r'<meta property="og:title" content="([^"]*)"', h)
            title = _html.unescape(m.group(1)) if m else ""

        m = re.search(r'var nickname\s*=\s*"([^"]*)"', h) or \
            re.search(r'id="js_name"[^>]*>(.*?)</a>', h, re.S)
        author = _html.unescape(m.group(1)).strip() if m else ""

        ts = ""
        m = re.search(r'var ct\s*=\s*"(\d{9,13})"', h) or \
            re.search(r'"createTime"\s*:\s*"?(\d{9,13})', h)
        if m:
            import datetime as _dt
            v = int(m.group(1))
            v = v // 1000 if v > 10 ** 11 else v
            ts = _dt.datetime.fromtimestamp(v).strftime("%Y-%m-%d")

        i = h.find('id="js_content"')
        if i < 0:
            raise Parse("没找到正文容器 #js_content（可能被风控页替换）")
        seg = h[i:i + 800000]
        cut = seg.find("<script")
        if cut > 0:
            seg = seg[:cut]
        body = _txt(seg)
        body = re.sub(r"^\s*", "", body)
        imgs = []
        for u in re.findall(r'data-src="([^"]+)"', seg):
            if u.startswith("http") and u not in imgs and "mmbiz.qpic.cn" in u:
                imgs.append(u)
        return {"title": title, "author": author, "date": ts,
                "text": body, "images": imgs}

    # -- 动词 --------------------------------------------------------------
    def info(self, target: str, **kw):
        d = self._parse(target)
        return {"title": d["title"], "author": d["author"], "date": d["date"],
                "desc": d["text"][:300], "chars": len(d["text"]),
                "images": len(d["images"]), "type": "article"}

    def subtitle(self, target: str, srt: str | None = None, **kw):
        d = self._parse(target)
        text = d["text"]
        if not text:
            raise Parse("正文为空")
        if srt:
            p = Path(srt)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return {"saved": str(p), "kind": "article_text", "chars": len(text)}
        return {"kind": "article_text", "chars": len(text), "text": text}

    def download(self, target: str, out: str | None = None, **kw):
        d = self._parse(target)
        if not d["images"]:
            raise Unsupported("这篇文章没有正文图片")
        folder = Path(out) if out else default_download_dir(self.name)
        folder.mkdir(parents=True, exist_ok=True)
        base = safe_name(d["title"][:40] or "wechat")
        files = []
        for i, u in enumerate(d["images"], 1):
            req = urllib.request.Request(u, headers={"User-Agent": UA,
                                                     "Referer": "https://mp.weixin.qq.com/"})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = r.read()
            except urllib.error.URLError as e:
                raise Network(f"图片 {i} 下载失败：{e}")
            p = folder / f"{base}_{i}.jpg"
            p.write_bytes(data)
            files.append(str(p))
        return {"kind": "images", "dir": str(folder), "files": files}

    def search(self, query: str, max: int = 10, **kw):
        raise Unsupported("公众号没有公开搜索接口（要微信公众号后台或搜狗微信）",
                          "在搜狗微信或公众号里搜到文章链接后，把链接交给 vh digest")

    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported("公众号评论需要微信客户端环境",
                          "需要评论就用微信打开原文")

    def trending(self, max: int = 20, **kw):
        raise Unsupported("公众号没有公开热榜", "用 B站/小红书 trending 代替选题参考")

    def user(self, target: str, **kw):
        raise Unsupported("公众号主页需要微信环境",
                          "按文章链接逐篇收集即可")

    def write(self, action: str, target: str, **kw):
        raise Unsupported("公众号发布要走公众号后台（需登录+审核）",
                          "素材整理好后人工在后台发布")

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        try:
            req = urllib.request.Request("https://mp.weixin.qq.com/",
                                         headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                ok = r.status == 200
            checks.append({"check": "http", "ok": ok, "detail": "mp.weixin.qq.com 可达"})
        except Exception as e:
            checks.append({"check": "http", "ok": False,
                           "detail": f"{e.__class__.__name__}: {str(e)[:80]}"})
        checks.append({"check": "login", "ok": True, "detail": "文章页免登录"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks),
                "checks": checks}
