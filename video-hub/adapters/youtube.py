#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/youtube.py —— 基于 yt-dlp 的通用视频适配器。

这个文件里的 YtDlp 基类同时被 douyin.py 复用：yt-dlp 本身就支持上千个站点，
所以「元信息 / 字幕 / 下载 / 搜索」这套逻辑对 YouTube 和抖音是同一份代码，
各平台文件只负责声明自己的域名和特有能力差异。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .base import (Adapter, NeedLogin, NeedSetup, Network, Parse, Unsupported,
                   default_download_dir, json_or_raise, need_bin, run, safe_name)

NET_HINTS = ("SSL", "Connection", "timed out", "timeout", "getaddrinfo",
             "Failed to resolve", "ConnectionReset", "ProxyError", "ECONNREFUSED",
             "WinError 10054", "WinError 10060", "远程主机强迫关闭", "Unable to download API page",
             "Temporary failure", "Name or service not known")


def _classify(err: str, label: str = "站点", slug: str = "site") -> Exception:
    e = err or ""
    if any(h.lower() in e.lower() for h in NET_HINTS):
        return Network(f"网络不通，yt-dlp 连不上{label}",
                       "国内直连 YouTube 被墙需代理；抖音/小红书偶发风控断连，重试或换网络")
    if any(h.lower() in e.lower() for h in ("Fresh cookies", "cookies are needed",
                                           "login required", "Sign in to confirm",
                                           "not a bot", "Private video")):
        return NeedLogin(f"{label} 需要登录态/Cookie",
                         f"把浏览器 Cookie 导出为 Netscape 格式存到 ~/.video-hub/cookies/{slug}.txt，"
                         "再传 --cookies 该路径")
    if "Unsupported URL" in e or "no suitable" in e:
        return Unsupported("yt-dlp 不支持这个链接")
    return Parse(f"yt-dlp 失败：{e.strip()[:400]}")


def vtt_to_text(path: Path) -> str:
    lines, seen = [], set()
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = raw.strip()
        if (not s or s.startswith("WEBVTT") or s.startswith("NOTE")
                or s.startswith("Kind:") or s.startswith("Language:")
                or "-->" in s or s.isdigit()):
            continue
        s = re.sub(r"<[^>]+>", "", s)
        s = re.sub(r"&amp;", "&", s).replace("&lt;", "<").replace("&gt;", ">")
        if s and s not in seen:
            seen.add(s)
            lines.append(s)
    return "\n".join(lines)


class YtDlp(Adapter):
    """yt-dlp 驱动的平台基类。"""

    name = "ytdlp"
    label = "通用(yt-dlp)"
    domains: tuple[str, ...] = ()
    search_prefix = "ytsearch"
    extra_meta_keys: tuple[str, ...] = ()

    def match(self, target: str) -> bool:
        t = target.lower()
        return any(d in t for d in self.domains)

    def _bin(self) -> str:
        return need_bin("yt-dlp", "uv tool install yt-dlp")

    def cookie_file(self) -> Path | None:
        """子类可覆盖：返回 Netscape 格式 cookie 文件，存在则自动带上。"""
        return None

    def _cookie_args(self) -> list[str]:
        f = self.cookie_file()
        if f and Path(f).exists() and Path(f).read_text(encoding="utf-8", errors="ignore").strip():
            return ["--cookies", str(f)]
        return []

    def _ydl(self, args: list[str], timeout: int = 240):
        return run([self._bin(), *self._cookie_args(), *args], timeout=timeout)

    # -- info --------------------------------------------------------------
    def info(self, target: str, **kw):
        rc, out, err = self._ydl(["-J", "--no-warnings", "--no-playlist", target])
        if rc != 0:
            raise _classify(err or out, self.label, self.name)
        d = json_or_raise(out, "yt-dlp")
        return self._slim(d)

    def _slim(self, d: dict) -> dict:
        subs = list((d.get("subtitles") or {}).keys())
        autos = list((d.get("automatic_captions") or {}).keys())
        o = {
            "id": d.get("id"),
            "title": d.get("title"),
            "uploader": d.get("uploader") or d.get("channel"),
            "uploader_id": d.get("uploader_id") or d.get("channel_id"),
            "duration": d.get("duration"),
            "view_count": d.get("view_count"),
            "like_count": d.get("like_count"),
            "comment_count": d.get("comment_count"),
            "upload_date": d.get("upload_date"),
            "description": (d.get("description") or "")[:1000],
            "thumbnail": d.get("thumbnail"),
            "webpage_url": d.get("webpage_url"),
            "subtitles": subs,
            "auto_captions": autos[:12],
            "formats_count": len(d.get("formats") or []),
        }
        for k in self.extra_meta_keys:
            o[k] = d.get(k)
        return {k: v for k, v in o.items() if v not in (None, "", [])}

    # -- subtitle ----------------------------------------------------------
    def subtitle(self, target: str, srt: str | None = None, **kw):
        work = Path(default_download_dir(self.name)) / "_subs"
        work.mkdir(parents=True, exist_ok=True)
        rc, out, err = self._ydl([
            "--skip-download", "--write-subs", "--write-auto-subs",
            "--sub-langs", "zh-Hans,zh-CN,zh,en.*,all",
            "--sub-format", "vtt/srt/best", "--no-playlist",
            "-o", str(work / "%(id)s.%(ext)s"), target])
        if rc != 0:
            raise _classify(err or out, self.label, self.name)
        files = sorted(work.glob("*.vtt")) + sorted(work.glob("*.srt"))
        if not files:
            raise Unsupported("该视频没有可用字幕轨道（UP 未上传且平台未自动生成）",
                              "可先 `vh download --audio-only` 再用本地 ASR 转写")
        f = files[0]
        text = vtt_to_text(f) if f.suffix == ".vtt" else f.read_text(encoding="utf-8", errors="replace")
        if srt:
            Path(srt).parent.mkdir(parents=True, exist_ok=True)
            if f.suffix == ".srt":
                Path(srt).write_text(text, encoding="utf-8")
            else:
                Path(srt).write_text(self._vtt_as_srt(f), encoding="utf-8")
            return {"saved": str(srt), "source": f.name}
        return {"lang_file": f.name, "chars": len(text), "text": text}

    def _vtt_as_srt(self, vtt: Path) -> str:
        out, idx = [], 1
        blocks = re.split(r"\n\s*\n", vtt.read_text(encoding="utf-8", errors="replace"))
        for b in blocks:
            m = re.search(r"(\d\d:\d\d:\d\d)[.,](\d+)\s*-->\s*(\d\d:\d\d:\d\d)[.,](\d+)", b)
            if not m:
                continue
            txt = "\n".join(l for l in b.splitlines()
                            if l.strip() and "-->" not in l and not l.strip().isdigit())
            txt = re.sub(r"<[^>]+>", "", txt).strip()
            if not txt:
                continue
            out.append(f"{idx}\n{m.group(1)},{m.group(2)[:3]} --> {m.group(3)},{m.group(4)[:3]}\n{txt}\n")
            idx += 1
        return "\n".join(out)

    # -- comments ----------------------------------------------------------
    def comments(self, target: str, max: int = 20, **kw):
        raise Unsupported("YouTube 评论需要官方 Data API（含 Key 与配额），yt-dlp 不提供",
                          "需要在 Google Cloud 建项目拿 API Key；或用浏览器 GUI 兜底")

    # -- download ----------------------------------------------------------
    def download(self, target: str, out: str | None = None, audio_only: bool = False,
                 qn: int | None = None, **kw):
        d = Path(out) if out else default_download_dir(self.name)
        d.mkdir(parents=True, exist_ok=True)
        args = ["--no-playlist", "--merge-output-format", "mp4", "-o",
                str(d / "%(title).90s [%(id)s].%(ext)s")]
        if audio_only:
            args += ["-f", "bestaudio", "--extract-audio", "--audio-format", "mp3"]
        elif qn:
            args += ["-f", f"bv*[height<={qn}]+ba/b[height<={qn}]/bv*+ba/b"]
        else:
            args += ["-f", "bv*+ba/b"]
        rc, o, err = self._ydl(args + [target], timeout=1800)
        if rc != 0:
            raise _classify(err or o, self.label, self.name)
        files = [l.split("|")[-1].strip() for l in o.splitlines()
                 if "[download] Destination:" in l or "has already been downloaded" in l]
        got = sorted([str(p) for p in d.iterdir() if p.is_file() and p.stat().st_mtime > 0],
                     key=lambda p: Path(p).stat().st_mtime, reverse=True)[:3]
        return {"dir": str(d), "reported": files[:3], "recent_files": got,
                "note": "yt-dlp 已完成下载与封装"}

    # -- search ------------------------------------------------------------
    def search(self, query: str, max: int = 10, **kw):
        rc, out, err = self._ydl(["-J", "--flat-playlist", "--no-warnings",
                                  f"{self.search_prefix}{max}:{query}"])
        if rc != 0:
            raise _classify(err or out, self.label, self.name)
        d = json_or_raise(out, "yt-dlp search")
        items = []
        for e in (d.get("entries") or [])[:max]:
            items.append({
                "id": e.get("id"), "title": e.get("title"),
                "uploader": e.get("uploader") or e.get("channel"),
                "duration": e.get("duration"), "view_count": e.get("view_count"),
                "url": e.get("url") or e.get("webpage_url"),
            })
        return {"query": query, "results": items}

    # -- user --------------------------------------------------------------
    def user(self, target: str, **kw):
        url = target if target.lower().startswith("http") else None
        if not url:
            s = self.search(target, max=1)
            r = (s.get("results") or [{}])[0]
            return {"matched": r, "note": "按关键词搜到的第一个结果；要给频道请直接传频道 URL"}
        rc, out, err = self._ydl(["-J", "--flat-playlist", "--playlist-end", "10",
                                  "--no-warnings", url])
        if rc != 0:
            raise _classify(err or out, self.label, self.name)
        d = json_or_raise(out, "yt-dlp channel")
        return {"channel": d.get("channel") or d.get("title"), "id": d.get("id"),
                "count": d.get("playlist_count"),
                "recent": [{"title": e.get("title"), "id": e.get("id")}
                           for e in (d.get("entries") or [])[:10]]}

    def trending(self, max: int = 20, **kw):
        raise Unsupported(f"{self.label} 不提供免 Key 的热榜",
                          "热榜需要官方 API；改用 `vh search` 按关键词取最新")

    def write(self, action: str, target: str, **kw):
        raise Unsupported(f"{self.label} 不支持写操作（{action}）",
                          "发布需要官方 OAuth 授权与 API 配额，或改用浏览器 GUI")


class YouTube(YtDlp):
    name = "youtube"
    label = "YouTube"
    domains = ("youtube.com", "youtu.be", "m.youtube.com")

    def trending(self, max: int = 20, **kw):
        rc, out, err = self._ydl(["-J", "--flat-playlist", "--no-warnings",
                                  "https://www.youtube.com/feed/trending"])
        if rc != 0:
            raise _classify(err or out, self.label, self.name)
        d = json_or_raise(out, "yt-dlp trending")
        return {"source": "youtube trending",
                "results": [{"title": e.get("title"), "id": e.get("id"),
                             "uploader": e.get("uploader")}
                            for e in (d.get("entries") or [])[:max]]}

    def doctor(self) -> dict:
        checks = []
        try:
            b = need_bin("yt-dlp", "uv tool install yt-dlp")
            rc, out, _ = run([b, "--version"], timeout=30)
            checks.append({"check": "yt-dlp", "ok": rc == 0, "detail": out.strip()})
        except NeedSetup as e:
            checks.append({"check": "yt-dlp", "ok": False, "detail": e.message, "hint": e.hint})
            return {"platform": self.name, "ready": False, "checks": checks}
        # 网络可达性：必须做完整 TLS 握手才算通（TCP 能连上不代表能取到数据，
        # 实测 www.youtube.com 的 443 端口 TCP 可连、TLS 被重置）
        import socket
        import ssl
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection(("www.youtube.com", 443), timeout=8) as sock:
                with ctx.wrap_socket(sock, server_hostname="www.youtube.com") as ss:
                    ss.getpeercert()
            checks.append({"check": "network", "ok": True, "detail": "www.youtube.com TLS 握手成功"})
        except Exception as e:
            checks.append({"check": "network", "ok": False,
                           "detail": f"www.youtube.com 不可用（{e.__class__.__name__}: {str(e)[:80]}）",
                           "hint": "国内直连被墙，需要代理；没有代理时 YouTube 相关动词全部不可用"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks), "checks": checks}


