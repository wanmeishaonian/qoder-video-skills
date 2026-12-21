#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/xiaohongshu.py —— 小红书适配器（走常驻无头 Edge 的页面状态，不自己拼签名）。

小红书所有接口都要 `x-s`/`x-t` 签名 + 登录 Cookie，签名由页面 JS 生成。
所以这里不重造签名，而是**让浏览器自己渲染页面，再从 `window.__INITIAL_STATE__`
里把结构化数据取出来**——浏览器已经登录、已经签好名，我们只负责读。

实测可用（2026-12-21，账号已登录）：
  info / subtitle / download（图片+视频）/ search / trending(发现页推荐流)
不可用：
  comments（不在 SSR 状态里，单独接口要签名）、write（发笔记要走 xhs-cli 的浏览器），
  都显式报 UNSUPPORTED 并给替代路径。
"""

from __future__ import annotations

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

UNWRAP = ("const uw=(v)=>{if(v&&typeof v==='object'&&('_rawValue'in v||'_value'in v||'value'in v))"
          "{return v._rawValue??v._value??v.value;}return v;};")


def _as_list(v):
    v = v or []
    if isinstance(v, dict):
        v = v.get("_rawValue") or v.get("_value") or v.get("value") or []
    return v if isinstance(v, list) else []


def _pick_video(vd: dict) -> str:
    """从 note.video.media.stream 里挑一个能下的地址。

    2026-12 实测：流分组键已从 h264/h265/av1 换成 EF4/EF5/EF6/EF7，
    每个分组是一组带 masterUrl 的码率档。做法是不认键名，统一收集后按
    defaultStream → avgBitrate 排序取最优，兼容新旧两种命名。
    """
    media = vd.get("media") or {}
    stream = media.get("stream") or {}
    if not isinstance(stream, dict):
        stream = {}
    cands = []
    order = ["h264", "h265", "av1"]
    groups = [(k, stream[k]) for k in order if k in stream]
    groups += [(k, v) for k, v in stream.items() if k not in order]
    for _, arr in groups:
        for it in _as_list(arr):
            if isinstance(it, dict) and it.get("masterUrl"):
                cands.append(it)
    if not cands:
        return ""
    cands.sort(key=lambda x: (1 if x.get("defaultStream") else 0,
                              x.get("avgBitrate") or 0, x.get("size") or 0))
    return cands[-1]["masterUrl"] or ""


class Xiaohongshu(Adapter):
    name = "xiaohongshu"
    label = "小红书"
    domains = ("xiaohongshu.com", "xhslink.com")

    # -- 识别 --------------------------------------------------------------
    def match(self, target: str) -> bool:
        t = target.lower()
        return "xiaohongshu.com" in t or "xhslink.com" in t

    def normalize(self, target: str) -> str:
        t = (target or "").strip()
        if "xhslink.com" in t.lower():
            try:
                req = urllib.request.Request(t, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=15) as r:
                    t = r.geturl() or t
            except Exception:
                pass
        return t

    @staticmethod
    def _ids(url: str) -> tuple[str, str]:
        m = re.search(r"/(?:explore|discovery/item|item)/([0-9a-zA-Z]{16,})", url)
        nid = m.group(1) if m else ""
        if not nid:
            m2 = re.fullmatch(r"[0-9a-zA-Z]{16,}", url)
            nid = m2.group(0) if m2 else ""
        mt = re.search(r"[?&]xsec_token=([^&]+)", url)
        xsec = urllib.parse.unquote(mt.group(1)) if mt else ""
        return nid, xsec

    def _note_url(self, target: str) -> tuple[str, str]:
        nid, xsec = self._ids(self.normalize(target))
        if not nid:
            raise Unsupported(f"认不出小红书笔记 ID：{target}",
                              "传 xiaohongshu.com/explore/<id> 或 xhslink.com 短链")
        u = f"https://www.xiaohongshu.com/explore/{nid}"
        if xsec:
            u += f"?xsec_token={xsec}&xsec_source=pc_feed"
        return nid, u

    # -- 页面状态 ----------------------------------------------------------
    def _detail(self, target: str) -> tuple[str, dict]:
        nid, url = self._note_url(target)
        b = Browser.get()
        b.open(url, wait=3.5)
        raw = b.js(
            "(()=>{try{" + UNWRAP +
            "const s=window.__INITIAL_STATE__;if(!s||!s.note)return null;"
            "const m=uw(s.note.noteDetailMap)||{};const ks=Object.keys(m);"
            "const k=(" + repr(nid) + " in m)? " + repr(nid) + " : ks.find(x=>x&&x.length>10);"
            "if(!k)return 'NOKEY';const e=m[k]||{};const n=uw(e.note)||e;"
            "if(!n||!n.noteId&&!n.title&&!n.desc)return 'EMPTY';"
            "const seen=new WeakSet();return JSON.stringify(n,(kk,v)=>{"
            "if(typeof v==='object'&&v!==null){if(seen.has(v))return undefined;seen.add(v);}"
            "if(typeof v==='function')return undefined;return v;});}catch(e){return 'ERR:'+e.message}})()")
        if not raw or raw in ("NOKEY", "EMPTY"):
            raise Unsupported("这条笔记没有渲染出详情（可能需要登录或笔记已删除）",
                              "先在浏览器里确认能打开该链接")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        import json
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            raise Parse("笔记状态序列化失败")
        if not data:
            raise NeedLogin("小红书登录态失效", "重跑一次扫码登录，把 Cookie 写回 ~/.video-hub/cookies/xiaohongshu.txt")
        return nid, data

    # -- info --------------------------------------------------------------
    def info(self, target: str, **kw):
        nid, n = self._detail(target)
        ii = n.get("interactInfo") or {}
        imgs = n.get("imageList") or []
        vd = n.get("video") or {}
        vurl = _pick_video(vd)
        desc = (n.get("desc") or "").strip()
        title = (n.get("title") or "").strip() or (desc.split("\n")[0][:40] if desc else "（无标题）")
        return {
            "id": nid, "title": title,
            "desc": desc[:2000],
            "author": (n.get("user") or {}).get("nickname"),
            "author_id": (n.get("user") or {}).get("userId"),
            "type": "video" if vurl else "image",
            "like": ii.get("likedCount"), "collect": ii.get("collectedCount"),
            "comment": ii.get("commentCount"), "share": ii.get("shareCount"),
            "images": [i.get("urlDefault") for i in imgs if i.get("urlDefault")][:12],
            "video_url": vurl,
            "tags": [t.get("name") for t in (n.get("tagList") or []) if t.get("name")],
            "time": n.get("time"),
        }

    # -- subtitle（小红书没有字幕轨，正文就是"字幕"） ----------------------
    def subtitle(self, target: str, srt: str | None = None, **kw):
        d = self.info(target)
        text = (d.get("desc") or "").strip()
        if not text:
            raise Unsupported("这篇笔记没有正文")
        if srt:
            p = Path(srt)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return {"saved": str(p), "kind": "note_text", "chars": len(text)}
        return {"kind": "note_text", "chars": len(text), "text": text}

    # -- download ----------------------------------------------------------
    def download(self, target: str, out: str | None = None, **kw):
        d = self.info(target)
        base = safe_name((d.get("title") or d.get("desc") or "xhs")[:40]) + "_" + d["id"]
        folder = Path(out) if out else default_download_dir(self.name)
        folder.mkdir(parents=True, exist_ok=True)

        def fetch(u: str) -> bytes:
            req = urllib.request.Request(u, headers={"User-Agent": UA,
                                                     "Referer": "https://www.xiaohongshu.com/"})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    return r.read()
            except (urllib.error.URLError, OSError) as e:
                raise Network(f"素材下载失败：{e}")

        if d.get("video_url"):
            p = folder / f"{base}.mp4"
            p.write_bytes(fetch(d["video_url"]))
            return {"kind": "video", "file": str(p), "bytes": p.stat().st_size}
        files = []
        for i, u in enumerate(d.get("images") or [], 1):
            p = folder / f"{base}_{i}.jpg"
            p.write_bytes(fetch(u))
            files.append(str(p))
        if not files:
            raise Unsupported("这篇笔记没有可下载的图片")
        return {"kind": "images", "dir": str(folder), "files": files}

    # -- search ------------------------------------------------------------
    def search(self, query: str, max: int = 10, **kw):
        import json
        import urllib.parse as up
        b = Browser.get()
        url = "https://www.xiaohongshu.com/search_result?" + up.urlencode(
            {"keyword": query, "source": "web_explore_feed"})
        b.open(url, wait=4)
        raw = b.js(
            "(()=>{try{" + UNWRAP +
            "const s=window.__INITIAL_STATE__;if(!s||!s.search)return null;"
            "const f=uw(s.search.feeds)||[];"
            "return JSON.stringify(f.slice(0," + str(max) + ").map(x=>({"
            "id:x.id,title:((x.noteCard||{}).displayTitle)||'',"
            "user:(((x.noteCard||{}).user)||{}).nickname,"
            "type:(x.noteCard||{}).type,like:((x.noteCard||{}).interactInfo||{}).likedCount,"
            "xsec:x.xsecToken})));}catch(e){return 'ERR:'+e.message}})()")
        if not raw:
            raise Parse("搜索页没拿到 feeds（可能触发风控或未登录）")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        items = json.loads(raw) if isinstance(raw, str) else raw
        return {"query": query, "results": items}

    # -- trending：发现页推荐流 -------------------------------------------
    def trending(self, max: int = 20, **kw):
        import json
        b = Browser.get()
        b.open("https://www.xiaohongshu.com/explore", wait=3.5)
        raw = b.js(
            "(()=>{try{" + UNWRAP +
            "const s=window.__INITIAL_STATE__;const f=uw(s.feed.feeds)||[];"
            "return JSON.stringify(f.slice(0," + str(max) + ").map(x=>({"
            "id:x.id,title:((x.noteCard||{}).displayTitle)||'',"
            "user:(((x.noteCard||{}).user)||{}).nickname,type:(x.noteCard||{}).type,"
            "xsec:x.xsecToken})));}catch(e){return 'ERR:'+e.message}})()")
        if not raw:
            raise Parse("发现页没拿到推荐流")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        items = json.loads(raw) if isinstance(raw, str) else raw
        return {"source": "xiaohongshu 发现页", "results": items}

    # -- user --------------------------------------------------------------
    def user(self, target: str, **kw):
        import json
        uid = target
        m = re.search(r"/user/profile/([0-9a-f]{16,})", target)
        if m:
            uid = m.group(1)
        b = Browser.get()
        b.open(f"https://www.xiaohongshu.com/user/profile/{uid}", wait=3.5)
        raw = b.js(
            "(()=>{try{" + UNWRAP +
            "const s=window.__INITIAL_STATE__;const u=s.user||{};"
            "const basic=uw(u.userPageData)||uw(u.userInfo)||{};"
            "const info=basic.basicInfo||basic.userInfo||basic;"
            "const notes=uw(u.notes)||[];"
            "return JSON.stringify({user:info,notes:(Array.isArray(notes)?notes.slice(0,10):[])});}"
            "catch(e){return 'ERR:'+e.message}})()")
        if not raw:
            raise Parse("用户页没拿到数据")
        if isinstance(raw, str) and raw.startswith("ERR:"):
            raise Parse(raw[:300])
        return json.loads(raw) if isinstance(raw, str) else raw

    # -- 不做的 ------------------------------------------------------------
    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported("小红书评论是独立接口，需要 x-s 签名，SSR 状态里不带评论",
                          "需要评论：用 `xhs read <id> --comments`（它自带浏览器签名），或直接看网页")

    def write(self, action: str, target: str, **kw):
        raise Unsupported(f"小红书写操作（{action}）本适配器不实现：要签名，得走 xhs-cli 自己的浏览器",
                          "发图文用 `xhs post \"标题\" --image a.jpg --content \"正文\"`；"
                          "评论/点赞用 `xhs comment` / `xhs like`")

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        try:
            b = Browser.get()
            b.open("https://www.xiaohongshu.com/explore", wait=3.5)
            logged = b.js(
                "(window.__INITIAL_STATE__&&window.__INITIAL_STATE__.user&&"
                "(window.__INITIAL_STATE__.user.userInfo||window.__INITIAL_STATE__.user.loggedIn))"
                "?true:false")
            name = b.js("(()=>{try{const u=window.__INITIAL_STATE__.user;"
                        "const i=u.userInfo||u.userPageData||{};return (i.nickname||i.basicInfo&&i.basicInfo.nickname)||''}"
                        "catch(e){return ''}})()")
            checks.append({"check": "browser", "ok": True, "detail": "无头 Edge 可用"})
            checks.append({"check": "login", "ok": bool(logged),
                           "detail": (name or ("已登录" if logged else "未登录")),
                           "hint": None if logged else "扫码登录一次，Cookie 存进 profile"})
        except Exception as e:
            checks.append({"check": "browser", "ok": False,
                           "detail": f"{e.__class__.__name__}: {str(e)[:100]}"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks), "checks": checks}
