#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/bilibili.py —— 桥接 bilibili-full，不重复实现任何 B 站逻辑。

B 站的所有能力（详情/字幕/弹幕/评论/AI总结/下载/点赞投币收藏/评论弹幕动态/投稿）
都在 bilibili-full 里，且已实测。这里只做「统一动词 → bili.py 子命令」的翻译。
好处：B 站深度不打折，某个平台改版只影响它自己的适配器。
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from .base import (Adapter, NeedLogin, NeedSetup, Parse, Unsupported,
                   default_download_dir, json_or_raise, run)

CANDIDATES = [
    os.environ.get("VH_BILI", ""),
    str(Path.home() / ".workbuddy" / "skills" / "bilibili-full" / "scripts" / "bili.py"),
    str(Path.home() / ".agents" / "skills" / "bilibili-full" / "scripts" / "bili.py"),
    str(Path(__file__).resolve().parents[2] / "bilibili-full" / "scripts" / "bili.py"),
]


def find_bili() -> str:
    for c in CANDIDATES:
        if c and Path(c).exists():
            return c
    raise NeedSetup(
        "找不到 bilibili-full 的 bili.py",
        "装一个 bilibili-full（github.com/wanmeishaonian/qoder-video-skills/tree/main/bilibili-full），"
        "或用环境变量 VH_BILI 指向 bili.py 的绝对路径",
    )


class Bilibili(Adapter):
    name = "bilibili"
    label = "B站"

    def match(self, target: str) -> bool:
        t = target.lower()
        return ("bilibili.com" in t or "b23.tv" in t
                or bool(re.fullmatch(r"bv[0-9a-z]{10}", t))
                or bool(re.fullmatch(r"av\d+", t)))

    def normalize(self, target: str) -> str:
        m = re.search(r"(BV[0-9A-Za-z]{10})", target)
        if m:
            return m.group(1)
        m = re.search(r"av(\d+)", target, re.I)
        if m:
            return "av" + m.group(1)
        return target.strip()

    # -- 调 bili.py --------------------------------------------------------
    def _call(self, args: list[str], timeout: int = 180):
        rc, out, err = run([sys.executable, find_bili(), *args], timeout=timeout)
        try:
            payload = json_or_raise(out, "bili.py")
        except Parse:
            if "SESSDATA" in err or "-101" in out:
                raise NeedLogin("B站未登录", "运行 bilibili-full 的 `bili.py login`")
            raise Parse(f"bili.py 输出异常：{(err or out)[:300]}")
        if not payload.get("ok"):
            code = payload.get("code")
            msg = payload.get("error") or payload.get("message") or "未知错误"
            if code == -101:
                raise NeedLogin("B站未登录", "运行 bilibili-full 的 `bili.py login`")
            if code in (-403, -404):
                raise Unsupported(f"B站拒绝：{msg}")
            raise Parse(f"B站错误 {code}：{msg}")
        return payload

    # -- 动词 --------------------------------------------------------------
    def info(self, target: str, **kw):
        d = self._call(["video", target, "--pages"])
        return d.get("data", d)

    def subtitle(self, target: str, srt: str | None = None, **kw):
        if srt:
            d = self._call(["video", target, "--srt", srt]).get("data", {})
            return {"bvid": d.get("bvid"), "title": d.get("title"),
                    "saved": d.get("srt_saved") or srt, "lan": d.get("srt_lan")}
        d = self._call(["video", target, "--subtitle"]).get("data", {})
        subs = d.get("subtitles") or []
        if not subs:
            raise Unsupported(d.get("subtitle_error") or "该视频没有字幕",
                              "改用 `vh subtitle <链接> --asr` 的思路：先 `vh download --audio-only` 再本地转写")
        return {"bvid": d.get("bvid"), "title": d.get("title"),
                "lan": subs[0].get("lan"), "count": subs[0].get("count"),
                "text": subs[0].get("text"),
                "all_langs": [s.get("lan") for s in subs]}

    def comments(self, target: str, max: int = 20, **kw):
        d = self._call(["video", target, "--comments", "--max", str(max)]).get("data", {})
        return {"bvid": d.get("bvid"), "title": d.get("title"),
                "comments": d.get("comments") or []}

    def download(self, target: str, out: str | None = None, qn: int = 80,
                 audio_only: bool = False, cover: bool = False, **kw):
        d = str(default_download_dir(self.name) if not out else out)
        args = ["download", target, "--out", d, "--qn", str(qn)]
        if audio_only:
            args.append("--audio-only")
        if cover:
            args.append("--cover")
        return self._call(args, timeout=900).get("data", {})

    def search(self, query: str, max: int = 10, page: int = 1, **kw):
        d = self._call(["search", query, "--type", "video",
                        "--max", str(max), "--page", str(page)])
        return {"query": query, "results": d.get("data") or []}

    def user(self, target: str, **kw):
        return self._call(["user", target]).get("data", {})

    def trending(self, max: int = 20, **kw):
        d = self._call(["hot", "--max", str(max)])
        return {"source": "bilibili 热门", "results": d.get("data") or []}

    def write(self, action: str, target: str, **kw):
        table = {
            "like": ["like", target] + (["--undo"] if kw.get("undo") else []),
            "coin": ["coin", target, "-n", str(kw.get("n", 1))],
            "fav": ["fav", target] + (["--undo"] if kw.get("undo") else []),
            "triple": ["triple", target, "-n", str(kw.get("n", 1))],
            "share": ["share", target],
            "watchlater": ["watchlater-set", "del" if kw.get("undo") else "add", target],
            "follow": ["rel", str(kw.get("mid") or target), "follow"],
            "unfollow": ["rel", str(kw.get("mid") or target), "unfollow"],
            "block": ["rel", str(kw.get("mid") or target), "block"],
        }
        if action in table:
            return self._call(table[action])
        if action == "comment":
            text = kw.get("text")
            if not text:
                raise Unsupported("发评论需要 --text")
            return self._call(["comment", "add", target, "--text", text])
        if action == "danmaku":
            text = kw.get("text")
            if not text:
                raise Unsupported("发弹幕需要 --text")
            return self._call(["danmaku", "send", target, "--text", text,
                               "--at", str(kw.get("at") or 0)])
        if action == "dynamic":
            text = kw.get("text")
            if not text:
                raise Unsupported("发动态需要 --text")
            return self._call(["dynamic", "post", "--text", text])
        if action == "upload":
            f = kw.get("file")
            title = kw.get("title")
            if not f or not title:
                raise Unsupported("投稿需要 --file 与 --title")
            args = ["upload", f, "--title", title, "--tid", str(kw.get("tid") or 21)]
            for k, flag in (("desc", "--desc"), ("tag", "--tag"), ("cover", "--cover")):
                if kw.get(k):
                    args += [flag, kw[k]]
            if kw.get("check"):
                args.append("--check")
            return self._call(args, timeout=1800)
        raise Unsupported(f"B站不支持写操作：{action}",
                          "支持：like/coin/fav/follow/unfollow/comment/danmaku/dynamic/upload")

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        try:
            bili = find_bili()
            checks.append({"check": "bili.py", "ok": True, "detail": bili})
        except NeedSetup as e:
            checks.append({"check": "bili.py", "ok": False, "detail": e.message, "hint": e.hint})
            return {"platform": self.name, "ready": False, "checks": checks}
        rc, out, err = run([sys.executable, bili, "status"], timeout=60)
        try:
            st = json_or_raise(out, "status")
            checks.append({"check": "login", "ok": bool(st.get("logged_in")),
                           "detail": st.get("name") or "未登录"})
        except Parse:
            checks.append({"check": "login", "ok": False, "detail": (err or out)[:200]})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks), "checks": checks}
