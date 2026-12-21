#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/zhihu.py —— 知乎回答 / 文章 / 热榜（走常驻无头 Edge 读渲染后的页面）。

为什么走浏览器：知乎对裸 HTTP 会返回 403 / 40362 风控页，签名参数（x-zse-96）随时变；
用浏览器自己加载、自己通过校验，我们只读 DOM 文本，最稳。

做得到：info / subtitle（正文）/ download（正文配图）/ user（主页）/ trending（热榜）/ search（站内）
做不到：comments（要签名接口）、write（发布要登录+审核）
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ._browser import Browser
from .base import (Adapter, NeedLogin, Network, Parse, Unsupported,
                   default_download_dir, safe_name)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

READ = """(()=>{try{
 const q=(s)=>{const e=document.querySelector(s);return e?e.innerText.trim():''};
 const body=document.querySelector('.RichText.ztext,.Post-RichText,.AnswerItem .RichText');
 const title=q('.QuestionHeader-title')||q('.Post-Title')||document.title;
 const author=q('.AuthorInfo-name')||q('.UserLink-link');
 const vote=q('.VoteButton--up')||q('.VoteButton');
 const imgs=Array.from(document.querySelectorAll('.RichText img,.Post-RichText img'))
   .map(i=>i.getAttribute('data-original')||i.src).filter(u=>u&&u.startsWith('http')).slice(0,20);
 return JSON.stringify({title:title,author:author,vote:vote,
   text:body?body.innerText:'',imgs:imgs,url:location.href,
   wall:!!document.querySelector('.Modal-wrapper,.signFlowModal,.Button--blue')&&!body});
}catch(e){return 'ERR:'+e.message}})()"""


class Zhihu(Adapter):
    name = "zhihu"
    label = "知乎"
    domains = ("zhihu.com",)

    def match(self, target: str) -> bool:
        t = (target or "").lower()
        return "zhihu.com" in t and "zhuanlan" in t or "zhihu.com/question" in t \
            or "zhihu.com/answer" in t or "zhihu.com/people" in t or "zhihu.com/hot" in t

    def normalize(self, target: str) -> str:
        t = (target or "").strip()
        return re.sub(r"[?&](utm_[^=]+|share_code|utm_psn)=[^&]*", "", t)

    def _read(self, url: str, wait: float = 3.5) -> dict:
        b = Browser.get()
        b.open(url, wait=wait)
        raw = b.js(READ)
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        try:
            d = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except ValueError:
            raise Parse("知乎页面数据解析失败")
        if d.get("wall") or (not d.get("text") and "登录" in (d.get("title") or "")):
            raise Unsupported("知乎要求登录才能看这条内容",
                              "先在 Edge 里登录知乎（vh login 暂不支持知乎），或换一条公开内容")
        return d

    # -- 动词 --------------------------------------------------------------
    def info(self, target: str, **kw):
        d = self._read(target)
        return {"title": d.get("title"), "author": d.get("author"),
                "voteup": d.get("vote"), "desc": (d.get("text") or "")[:300],
                "chars": len(d.get("text") or ""), "images": len(d.get("imgs") or []),
                "type": "answer" if "/answer/" in target else "article"}

    def subtitle(self, target: str, srt: str | None = None, **kw):
        d = self._read(target)
        text = (d.get("text") or "").strip()
        if not text:
            raise Parse("正文为空（可能折叠/需展开）")
        if srt:
            p = Path(srt)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return {"saved": str(p), "kind": "answer_text", "chars": len(text)}
        return {"kind": "answer_text", "chars": len(text), "text": text}

    def download(self, target: str, out: str | None = None, **kw):
        d = self._read(target)
        imgs = d.get("imgs") or []
        if not imgs:
            raise Unsupported("这条内容没有配图")
        folder = Path(out) if out else default_download_dir(self.name)
        folder.mkdir(parents=True, exist_ok=True)
        base = safe_name((d.get("title") or "zhihu")[:40])
        files = []
        for i, u in enumerate(imgs, 1):
            req = urllib.request.Request(u, headers={"User-Agent": UA,
                                                     "Referer": "https://www.zhihu.com/"})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = r.read()
            except urllib.error.URLError as e:
                raise Network(f"图片 {i} 下载失败：{e}")
            p = folder / f"{base}_{i}.jpg"
            p.write_bytes(data)
            files.append(str(p))
        return {"kind": "images", "dir": str(folder), "files": files}

    def user(self, target: str, **kw):
        m = re.search(r"/people/([\w\-\u4e00-\u9fff]+)", target or "")
        uid = m.group(1) if m else target
        b = Browser.get()
        b.open(f"https://www.zhihu.com/people/{urllib.parse.quote(uid)}", wait=3.5)
        raw = b.js("""(()=>{try{const q=(s)=>{const e=document.querySelector(s);return e?e.innerText.trim():''};
          return JSON.stringify({name:q('.ProfileHeader-name'),headline:q('.ProfileHeader-headline'),
          answer:q('.Profile-main .List-item'),follow:q('.NumberBoard-itemValue')});}
          catch(e){return 'ERR:'+e.message}})()""")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        return json.loads(raw)

    def trending(self, max: int = 20, **kw):
        b = Browser.get()
        b.open("https://www.zhihu.com/hot", wait=4.5)
        wall = b.js("""(()=>{const t=document.body.innerText||'';
          return (!!document.querySelector('.Modal-wrapper,.signFlowModal')||
                  /扫码登录|验证码登录/.test(t)) && document.querySelectorAll('a[href*="/question/"]').length<3})()""")
        if wall:
            raise NeedLogin("知乎热榜要登录才显示",
                            "跑一次 `vh login zhihu` 扫码（登录态存进 edge-profile，之后热榜/搜索都能用）")
        raw = b.js("""(()=>{try{
          const items=Array.from(document.querySelectorAll('a[href*="/question/"]'))
            .map(a=>({title:(a.innerText||'').trim().split('\\n')[0],
                      url:a.href||(a.getAttribute('href')||'')}))
            .filter(x=>x.title&&x.title.length>4);
          const seen=new Set();const out=[];
          for(const it of items){if(seen.has(it.url))continue;seen.add(it.url);out.push(it);}
          return JSON.stringify(out.slice(0,40));}catch(e){return 'ERR:'+e.message}})()""")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        items = json.loads(raw) if isinstance(raw, str) else raw
        if not items:
            raise NeedLogin("知乎热榜没读到条目（多为未登录）", "跑 `vh login zhihu` 后再试")
        return {"source": "zhihu 热榜", "results": items[:max]}

    def search(self, query: str, max: int = 10, **kw):
        b = Browser.get()
        url = "https://www.zhihu.com/search?" + urllib.parse.urlencode(
            {"type": "content", "q": query})
        b.open(url, wait=4.5)
        wall = b.js("""(()=>{const t=document.body.innerText||'';
          return (!!document.querySelector('.Modal-wrapper,.signFlowModal')||
                  /扫码登录|验证码登录/.test(t)) && document.querySelectorAll('.SearchResult-Card').length===0})()""")
        if wall:
            raise NeedLogin("知乎搜索要登录", "跑一次 `vh login zhihu` 扫码后再搜")
        raw = b.js("""(()=>{try{const cs=Array.from(document.querySelectorAll('.SearchResult-Card'))
          .slice(0,20).map(c=>{const a=c.querySelector('h2 a,.ContentItem-title a');
          return {title:a?a.innerText.trim():'',url:a?a.href:'',
          desc:((c.querySelector('.RichText')||{}).innerText||'').slice(0,120)};});
          return JSON.stringify(cs);}catch(e){return 'ERR:'+e.message}})()""")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        items = [x for x in (json.loads(raw) if isinstance(raw, str) else raw or [])
                 if (x.get("url") or "").startswith("http")]
        if not items:
            raise NeedLogin("知乎搜索没返回结果（多为未登录）", "跑一次 `vh login zhihu` 扫码后再搜")
        return {"query": query, "results": items[:max]}

    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported("知乎评论要签名接口（x-zse-96），页面里不带",
                          "需要评论：在浏览器里展开看")

    def write(self, action: str, target: str, **kw):
        raise Unsupported("知乎发布/点赞要登录态 + 签名",
                          "人工在网页操作")

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        try:
            b = Browser.get()
            b.open("https://www.zhihu.com/hot", wait=4)
            n = b.js("""(()=>{try{return document.querySelectorAll('.HotItem-content').length}
              catch(e){return 0}})()""")
            checks.append({"check": "browser", "ok": True,
                           "detail": f"无头 Edge 可用，热榜读到 {n} 条"})
        except Exception as e:
            checks.append({"check": "browser", "ok": False,
                           "detail": f"{e.__class__.__name__}: {str(e)[:80]}"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks),
                "checks": checks}
