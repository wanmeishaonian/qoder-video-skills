#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/douyin.py —— 抖音适配器（纯标准库，不依赖 yt-dlp）。

为什么不用 yt-dlp：2026.12 的 yt-dlp Douyin extractor 调的是
`/aweme/v1/web/aweme/detail/`，该接口现在必须带 a_bogus 签名，登录了也返回空
（yt-dlp 源码里的注释就写着 "TODO: Run verification challenge code…"）。
所以本适配器改读**分享页 SSR 数据**：`iesdouyin.com/share/video/<id>/` 的 HTML 内嵌
`_ROUTER_DATA`，含 desc / 作者 / 统计 / 无水印播放地址 / 封面，既不要签名也不要登录。

能做：短链还原、元信息、文案（当 subtitle）、无水印下载、图文下载。
不能做：评论、搜索、热榜、用户主页、发布 —— 这些要 a_bogus 签名或开放平台资质。
"""

from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request
from pathlib import Path

from .base import (Adapter, Network, Parse, Unsupported, default_download_dir,
                   safe_name)

UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
UA_DESKTOP = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

HEADERS = {"User-Agent": UA_MOBILE, "Referer": "https://www.douyin.com/",
           "Accept-Language": "zh-CN,zh;q=0.9"}


def _get(url: str, headers: dict | None = None, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers=headers or HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise Parse(f"HTTP {e.code}：{url[:80]}")
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise Network(f"请求失败：{e}", "检查网络；抖音偶发风控断连，重试即可")


def resolve(url: str, timeout: int = 15) -> str:
    """把 v.douyin.com/xxx 短链还原成完整链接。"""
    if "v.douyin.com" not in url and "/share/" not in url:
        return url
    req = urllib.request.Request(url, headers={"User-Agent": UA_MOBILE})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.geturl() or url
    except urllib.error.HTTPError as e:
        return e.geturl() or url
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise Network(f"短链还原失败：{e}", "换用完整分享链接（douyin.com/video/<id>）重试")


class Douyin(Adapter):
    name = "douyin"
    label = "抖音"
    domains = ("douyin.com", "iesdouyin.com")

    # -- 识别 --------------------------------------------------------------
    def match(self, target: str) -> bool:
        t = target.lower()
        return "douyin.com" in t or "iesdouyin.com" in t

    def normalize(self, target: str) -> str:
        t = target.strip()
        if t.lower().startswith("http"):
            t = resolve(t)
        m = re.search(r"(\d{15,25})", t)
        return m.group(1) if m else t

    # -- 分享页 SSR --------------------------------------------------------
    def _item(self, target: str) -> dict:
        vid = self.normalize(target)
        if not re.fullmatch(r"\d{15,25}", vid):
            raise Unsupported(f"认不出抖音视频 ID：{target}",
                              "传 douyin.com/video/<id> 这种完整链接，或 v.douyin.com 短链")
        html = _get(f"https://www.iesdouyin.com/share/video/{vid}/").decode("utf-8", "replace")
        m = re.search(r"_ROUTER_DATA\s*=\s*(\{.*?\})\s*;?\s*</script>", html, re.S)
        if not m:
            raise Parse("分享页里没找到 _ROUTER_DATA", "视频可能已删除/私密，或抖音改了页面结构")
        try:
            data = json.loads(m.group(1))
        except ValueError:
            raise Parse("_ROUTER_DATA 解析失败（页面结构变了）")
        page = (data.get("loaderData") or {}).get("video_(id)/page") or {}
        items = ((page.get("videoInfoRes") or {}).get("item_list")) or []
        if not items:
            raise Unsupported("分享页没有返回视频数据", "视频可能被删除、设为私密，或需要登录才能看")
        return items[0]

    @staticmethod
    def _no_watermark(u: str) -> str:
        return (u or "").replace("/playwm/", "/play/").replace("playwm", "play")

    # -- info --------------------------------------------------------------
    def info(self, target: str, **kw):
        it = self._item(target)
        st = it.get("statistics") or {}
        vd = it.get("video") or {}
        au = it.get("author") or {}
        tags = [t.get("hashtag_name") for t in (it.get("text_extra") or []) if t.get("hashtag_name")]
        return {
            "id": it.get("aweme_id"), "title": (it.get("desc") or "")[:120],
            "desc": it.get("desc"),
            "author": au.get("nickname"), "author_id": au.get("sec_uid") or au.get("uid"),
            "duration": round((vd.get("duration") or 0) / 1000, 1),
            "like": st.get("digg_count"), "comment": st.get("comment_count"),
            "share": st.get("share_count"), "collect": st.get("collect_count"),
            "create_time": it.get("create_time"), "tags": tags,
            "cover": ((vd.get("cover") or {}).get("url_list") or [None])[0],
            "play_url": self._no_watermark(((vd.get("play_addr") or {}).get("url_list") or [""])[0]),
            "is_images": bool(it.get("images")),
            "images": [((i.get("url_list") or [""])[0]) for i in (it.get("images") or [])][:9],
        }

    # -- subtitle：抖音没有字幕轨，作者文案就是"字幕" ----------------------
    def subtitle(self, target: str, srt: str | None = None, **kw):
        it = self._item(target)
        text = (it.get("desc") or "").strip()
        if not text:
            raise Unsupported("这条视频没有文案")
        if srt:
            p = Path(srt)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return {"saved": str(p), "kind": "caption", "chars": len(text)}
        return {"kind": "caption", "chars": len(text), "text": text}

    # -- download ----------------------------------------------------------
    @staticmethod
    def _video_id(play_url: str) -> str:
        m = re.search(r"video_id=([0-9a-zA-Z]+)", play_url or "")
        return m.group(1) if m else ""

    def _pick_play_url(self, play_url: str) -> str:
        """分享页给的 playwm 地址直接改 /play/ 会 403；实测只有
        `aweme/v1/play/?video_id=..&ratio=1080p&line=0` 能给到无水印 206/200。"""
        vid = self._video_id(play_url)
        if not vid:
            return self._no_watermark(play_url)
        for ratio in ("1080p", "720p", "540p"):
            cand = f"https://aweme.snssdk.com/aweme/v1/play/?video_id={vid}&ratio={ratio}&line=0"
            req = urllib.request.Request(cand, headers={**HEADERS, "Range": "bytes=0-1023"})
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    if r.status in (200, 206):
                        return cand
            except Exception:
                continue
        return self._no_watermark(play_url)

    def download(self, target: str, out: str | None = None, audio_only: bool = False, **kw):
        it = self._item(target)
        d = Path(out) if out else default_download_dir(self.name)
        d.mkdir(parents=True, exist_ok=True)
        base = safe_name((it.get("desc") or "douyin")[:40]) + "_" + str(it.get("aweme_id"))

        if it.get("images"):                      # 图文
            saved = []
            for i, u in enumerate(it.get("images") or [], 1):
                if not u:
                    continue
                p = d / f"{base}_{i}.jpg"
                p.write_bytes(_get(u))
                saved.append(str(p))
            if not saved:
                raise Unsupported("这条图文没有可取到的图片")
            return {"kind": "images", "dir": str(d), "files": saved}

        urls = ((it.get("video") or {}).get("play_addr") or {}).get("url_list") or []
        if not urls:
            raise Unsupported("没有取到播放地址")
        url = self._pick_play_url(urls[0])
        p = d / f"{base}.mp4"
        req = urllib.request.Request(url, headers={**HEADERS, "User-Agent": UA_DESKTOP})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(p, "wb") as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
        except (urllib.error.URLError, socket.timeout, OSError) as e:
            raise Network(f"下载中断：{e}", "重试；持续失败说明播放地址过期，重跑一次即可")
        return {"kind": "video", "file": str(p), "bytes": p.stat().st_size,
                "watermark": False, "note": "走 aweme/v1/play（无水印），非 playwm"}

    # -- 其余动词 ----------------------------------------------------------
    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported("抖音评论接口需要 a_bogus 签名，分享页只带视频数据、不带评论",
                          "需要评论：用浏览器打开该视频页查看（本机已登录抖音）")

    def search(self, query: str, max: int = 10, **kw):
        raise Unsupported("抖音站内搜索无公开接口（需 a_bogus 签名 + Cookie）",
                          "替代：浏览器里搜，拿到具体视频链接后再 `vh info`")

    def user(self, target: str, **kw):
        raise Unsupported("抖音用户主页接口同样需要签名", "用浏览器 GUI 兜底")

    def trending(self, max: int = 20, **kw):
        raise Unsupported("抖音热榜无公开接口", "用浏览器 GUI 查看")

    def write(self, action: str, target: str, **kw):
        raise Unsupported(
            f"抖音写操作（{action}）无法通过公开接口完成",
            "点赞/评论/发布只能在抖音开放平台（需企业资质+应用审核）或 App/浏览器里完成")

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        try:
            socket.create_connection(("www.iesdouyin.com", 443), timeout=6).close()
            checks.append({"check": "network", "ok": True, "detail": "iesdouyin.com 可达（分享页通道）"})
        except OSError as e:
            checks.append({"check": "network", "ok": False,
                           "detail": f"连不上 iesdouyin.com（{e.__class__.__name__}）"})
        try:
            it = self._item("7577614489533680959")
            checks.append({"check": "share-parse", "ok": True,
                           "detail": f"_ROUTER_DATA 可解析：{(it.get('desc') or '')[:24]}"})
        except Exception as e:
            checks.append({"check": "share-parse", "ok": False,
                           "detail": f"{e.__class__.__name__}: {str(e)[:80]}",
                           "hint": "采样视频可能被删；换一条公开视频验证"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks), "checks": checks}
