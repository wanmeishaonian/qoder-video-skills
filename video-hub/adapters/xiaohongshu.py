#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/xiaohongshu.py —— 小红书适配器。

小红书没有可直连的公开接口：网页与 App 接口都要 `x-s`/`x-t` 签名 + 登录 Cookie，
签名由 JS 运行时生成，纯 Python 复刻会随版本失效。所以这里不自己签名，而是
**委托给上游 CLI**（xhs-cli / agent-reach 的 xiaohongshu 通道），并用
「按候选命令形态依次尝试」的方式兼容不同版本的子命令命名。

没有上游 CLI 或没有 Cookie 时，明确返回 NEED_SETUP / NEED_LOGIN，
而不是伪造一个看起来成功的结果。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .base import (Adapter, NeedLogin, NeedSetup, Parse, Unsupported,
                   default_download_dir, json_or_raise, need_bin, run)

CLI_CANDIDATES = ("xhs", "xiaohongshu", "xhs-cli")
COOKIE_PATHS = (
    Path.home() / ".video-hub" / "cookies" / "xiaohongshu.txt",
    Path.home() / ".xhs" / "cookie.txt",
    Path.home() / ".agent-reach" / "cookies" / "xiaohongshu.txt",
)


def find_cli() -> str | None:
    for c in CLI_CANDIDATES:
        p = shutil.which(c)
        if p:
            return p
    return None


def find_cookie() -> Path | None:
    for p in COOKIE_PATHS:
        if p.exists() and p.read_text(encoding="utf-8", errors="ignore").strip():
            return p
    return None


class Xiaohongshu(Adapter):
    name = "xiaohongshu"
    label = "小红书"

    def match(self, target: str) -> bool:
        t = target.lower()
        return "xiaohongshu.com" in t or "xhslink.com" in t

    # -- 上游准备 ----------------------------------------------------------
    def _cli(self) -> str:
        cli = find_cli()
        if not cli:
            raise NeedSetup(
                "未安装小红书上游 CLI（xhs-cli）",
                "任选其一：`agent-reach add xiaohongshu`（推荐，含登录引导）"
                " 或 `uv tool install xhs-cli`；装完执行一次登录，把 Cookie 写到 "
                f"{COOKIE_PATHS[0]}")
        return cli

    def _try(self, variants: list[list[str]], timeout: int = 120):
        cli = self._cli()
        last = ""
        for args in variants:
            rc, out, err = run([cli, *args], timeout=timeout)
            blob = (out or "") + (err or "")
            if any(k in blob.lower() for k in ("not logged", "login", "未登录", "请先登录", "401")):
                raise NeedLogin("小红书未登录", f"运行 `{cli} login` 扫码，或把浏览器 Cookie 写入 {COOKIE_PATHS[0]}")
            if rc == 0 and (out or "").strip():
                try:
                    return json_or_raise(out, "xhs-cli")
                except Parse:
                    return {"raw_text": out.strip()[:8000], "command": " ".join(args)}
            last = blob.strip()[:400]
        raise Parse(f"xhs-cli 所有候选命令都失败：{last}")

    # -- 动词 --------------------------------------------------------------
    def info(self, target: str, **kw):
        return self._try([["note", target, "--json"], ["read", target, "--json"],
                          ["info", target], ["read", target]])

    def subtitle(self, target: str, srt: str | None = None, **kw):
        d = self.info(target)
        text = (d.get("desc") or d.get("content") or d.get("raw_text") or "").strip()
        if not text:
            raise Unsupported("这篇笔记没有可提取的正文")
        if srt:
            p = Path(srt); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return {"saved": str(p), "chars": len(text)}
        return {"kind": "note_text", "chars": len(text), "text": text}

    def comments(self, target: str, max: int = 20, **kw):
        return self._try([["comments", target, "--limit", str(max), "--json"],
                          ["comment", target, "--json"],
                          ["comments", target]])

    def download(self, target: str, out: str | None = None, **kw):
        d = str(out or default_download_dir(self.name))
        Path(d).mkdir(parents=True, exist_ok=True)
        return self._try([["download", target, "--out", d], ["dl", target, "-o", d]], timeout=600)

    def search(self, query: str, max: int = 10, **kw):
        return self._try([["search", query, "--limit", str(max), "--json"],
                          ["search", query]])

    def user(self, target: str, **kw):
        return self._try([["user", target, "--json"], ["user", target]])

    def trending(self, max: int = 20, **kw):
        raise Unsupported("小红书无公开热榜接口", "用 `vh raw xiaohongshu <原生命令>` 或浏览器 GUI")

    def write(self, action: str, target: str, **kw):
        if action in ("post", "publish"):
            images = kw.get("images") or kw.get("file")
            title = kw.get("title")
            body = kw.get("text")
            if not images or not title:
                raise Unsupported("小红书发图文需要 --images（逗号分隔）与 --title")
            cli = self._cli()
            args = ["post", "--title", title, "--images", images]
            if body:
                args += ["--content", body]
            rc, out, err = run([cli, *args], timeout=300)
            if rc != 0:
                blob = (out + err).lower()
                if "login" in blob or "未登录" in blob:
                    raise NeedLogin("小红书未登录", f"运行 `{cli} login`")
                raise Parse(f"xhs-cli 发布失败：{(err or out).strip()[:300]}")
            return {"posted": True, "output": out.strip()[:1000]}
        raise Unsupported(f"小红书不支持写操作：{action}",
                          "仅支持发图文（post）；视频发布 xhs-cli 不提供，需 App 或创作者平台")

    def doctor(self) -> dict:
        checks = []
        cli = find_cli()
        checks.append({"check": "xhs-cli", "ok": bool(cli), "detail": cli or "未安装",
                       "hint": None if cli else "agent-reach add xiaohongshu"})
        ck = find_cookie()
        checks.append({"check": "cookie", "ok": bool(ck), "detail": str(ck) if ck else "未提供",
                       "hint": None if ck else f"登录后写入 {COOKIE_PATHS[0]}"})
        return {"platform": self.name, "ready": bool(cli and ck), "checks": checks}
