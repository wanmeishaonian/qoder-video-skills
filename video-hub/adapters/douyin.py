#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/douyin.py —— 抖音适配器。

能做：短链还原、元信息、文案（作 subtitle 用）、无水印下载。
不能做：评论、搜索、热榜、用户主页、发布。原因是抖音 Web 端几乎所有读写接口都要
`a_bogus`/`X-Bogus` 签名 + 登录 Cookie，签名算法随前端版本频繁变，写死在 skill 里
必然两周后失效。发布更严：只能走抖音开放平台（需企业资质与应用审核）。

所以这里的策略是：**拿 yt-dlp 的现成 extractor 解决"看和存"，写操作明确交回人工**。
"""

from __future__ import annotations

import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .base import Adapter, NeedSetup, Network, Unsupported, default_download_dir, need_bin, run
from .youtube import YtDlp

UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

COOKIE_PATHS = (
    Path.home() / ".video-hub" / "cookies" / "douyin.txt",
    Path.home() / ".video-hub" / "cookies" / "douyin.cookie",
)


def resolve(url: str, timeout: int = 15) -> str:
    """把 v.douyin.com/xxx 这类短链还原成 /video/<id> 长链。"""
    if "v.douyin.com" not in url and "/share/" not in url:
        return url
    req = urllib.request.Request(url, headers={"User-Agent": UA_MOBILE})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            final = r.geturl() or url
            body = r.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        final = e.geturl() or url
        body = ""
    except (urllib.error.URLError, socket.timeout, OSError) as e:
        raise Network(f"短链还原失败：{e}", "检查网络或换用完整分享链接")
    m = re.search(r'"(?:aweme_id|itemId|item_ids)"\s*:\s*"?(\d{15,25})', body or "")
    if m:
        return f"https://www.douyin.com/video/{m.group(1)}"
    return final


class Douyin(YtDlp):
    name = "douyin"
    label = "抖音"
    domains = ("douyin.com", "iesdouyin.com")
    search_prefix = "ytsearch"      # 抖音站内搜索无公开接口，退回通用搜索

    def cookie_file(self) -> Path | None:
        for p in COOKIE_PATHS:
            if p.exists():
                return p
        return None

    def normalize(self, target: str) -> str:
        if target.lower().startswith("http"):
            return resolve(target) if ("v.douyin.com" in target or "/share/" in target) else target
        if re.fullmatch(r"\d{15,25}", target):
            return f"https://www.douyin.com/video/{target}"
        return target

    # -- 抖音的"字幕"其实是作者文案 + 平台自动字幕 ------------------------
    def subtitle(self, target: str, srt: str | None = None, **kw):
        info = self.info(target)
        desc = info.get("description") or ""
        try:
            caps = super().subtitle(target, srt=srt)
            caps["caption"] = desc
            return caps
        except (Unsupported, NeedSetup):
            if not desc:
                raise Unsupported("该抖音视频既无自动字幕也无文案")
            if srt:
                Path = __import__("pathlib").Path
                Path(srt).parent.mkdir(parents=True, exist_ok=True)
                Path(srt).write_text(desc, encoding="utf-8")
                return {"saved": srt, "text": desc, "kind": "caption"}
            return {"kind": "caption", "text": desc, "chars": len(desc)}

    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported(
            "抖音评论接口需要 a_bogus 签名 + 登录 Cookie，签名随版本变化，不适合固化",
            "需要评论：用浏览器 GUI 打开该视频页（登录态），或走开放平台评论接口（需应用权限）")

    def search(self, query: str, max: int = 10, **kw):
        raise Unsupported(
            "抖音站内搜索无公开 API（需签名与 Cookie）",
            "替代：用 douyin-open-cli 的授权接口查已授权作品/收藏，或用浏览器 GUI 搜索")

    def user(self, target: str, **kw):
        raise Unsupported("抖音用户主页需要签名 Cookie 才可读", "用浏览器 GUI 兜底")

    def trending(self, max: int = 20, **kw):
        raise Unsupported("抖音热榜无公开 API", "用浏览器 GUI 打开创作服务平台查看")

    def write(self, action: str, target: str, **kw):
        raise Unsupported(
            f"抖音写操作（{action}）无法通过公开接口完成",
            "发布/点赞/评论只能在抖音开放平台（需企业资质+应用审核）或 App/浏览器 GUI 内完成。"
            "本机已装 douyin-open-cli 时，可用 `vh raw douyin ...` 走它的已授权查询接口")

    def doctor(self) -> dict:
        checks = []
        try:
            b = need_bin("yt-dlp", "uv tool install yt-dlp")
            rc, out, _ = run([b, "--version"], timeout=30)
            checks.append({"check": "yt-dlp", "ok": rc == 0, "detail": out.strip()})
            rc, out, _ = run([b, "--list-extractors"], timeout=60)
            checks.append({"check": "douyin-extractor", "ok": "douyin" in out.lower(),
                           "detail": "yt-dlp 内置 douyin extractor"})
        except NeedSetup as e:
            checks.append({"check": "yt-dlp", "ok": False, "detail": e.message, "hint": e.hint})
        try:
            socket.create_connection(("www.douyin.com", 443), timeout=6).close()
            checks.append({"check": "network", "ok": True, "detail": "www.douyin.com:443 可达"})
        except OSError as e:
            checks.append({"check": "network", "ok": False,
                           "detail": f"连不上 www.douyin.com（{e.__class__.__name__}）"})
        ck = self.cookie_file()
        checks.append({"check": "cookie", "ok": bool(ck),
                       "detail": str(ck) if ck else "未提供（yt-dlp 会报 Fresh cookies are needed）",
                       "hint": None if ck else f"导出 Netscape 格式 Cookie 到 {COOKIE_PATHS[0]}"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks), "checks": checks}

