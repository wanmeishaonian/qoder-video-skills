#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/github.py —— GitHub 仓库 / 话题 / 搜索 / 热榜（走 api.github.com）。

为什么最稳：api.github.com 在国内直连可用（github.com 网页会超时），返回结构化 JSON。
设置 GITHUB_TOKEN 可把限流从 60/小时提到 5000/小时。

动词映射：
  info      仓库 / issue / PR / 用户
  subtitle  README 正文
  comments  仓库的 open issues（当"讨论流"用）
  download  最新 release 资产；没有就下整仓库 zip
  search    仓库搜索
  trending  高星仓库（近半年有推送的，避免"死项目"）
  user      用户/组织资料
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .base import (Adapter, Network, NeedLogin, Parse, Unsupported,
                   default_download_dir, safe_name)

API = "https://api.github.com"


def _hdr() -> dict:
    h = {"Accept": "application/vnd.github+json",
         "User-Agent": "video-hub-github-adapter",
         "X-GitHub-Api-Version": "2022-11-28"}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _get(path: str, raw: bool = False):
    url = path if path.startswith("http") else API + path
    req = urllib.request.Request(url, headers=_hdr())
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = r.read()
            if raw:
                return data
            return json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        if e.code in (401, 403) and "rate limit" in body.lower():
            raise NeedLogin("GitHub API 限流（未登录 60 次/小时）",
                            "设 $env:GITHUB_TOKEN 后重试，额度升到 5000/小时")
        if e.code == 404:
            raise Unsupported("GitHub 上找不到这个资源（私有仓库或已删除）",
                              "确认仓库/ issue 存在，私有仓库需要 token 权限")
        raise Parse(f"GitHub API {e.code}: {body}")
    except urllib.error.URLError as e:
        raise Network(f"连不上 api.github.com：{e}", "检查网络/代理")


class GitHub(Adapter):
    name = "github"
    label = "GitHub"
    domains = ("github.com", "api.github.com")

    def match(self, target: str) -> bool:
        t = (target or "").lower()
        return "github.com" in t or t.startswith("gh:") or t.count("/") == 1 and \
            re.fullmatch(r"[\w.\-]+/[\w.\-]+", (target or "").strip() or "x") is not None \
            and "github" in t

    def normalize(self, target: str) -> str:
        t = (target or "").strip()
        t = t.replace("gh:", "")
        t = re.sub(r"^https?://(www\.)?github\.com/", "", t)
        t = re.sub(r"\.git$", "", t)
        return t.strip("/")

    @staticmethod
    def _split(target: str) -> tuple[str, str, str, str]:
        """→ (owner, repo, kind, extra)；kind ∈ repo|issues|pulls|blob|user"""
        t = target if "/" in target else target
        parts = [p for p in t.split("/") if p]
        if len(parts) == 1:
            return parts[0], "", "user", ""
        owner, repo = parts[0], parts[1]
        kind, extra = "repo", ""
        if len(parts) >= 3:
            if parts[2] in ("issues", "pull", "pulls") and len(parts) >= 4:
                kind, extra = "issues", parts[3]
            elif parts[2] == "blob":
                kind, extra = "blob", "/".join(parts[4:])
            elif parts[2] in ("tree", "releases", "actions"):
                kind = "repo"
        return owner, repo, kind, extra

    # -- 动词 --------------------------------------------------------------
    def info(self, target: str, **kw):
        owner, repo, kind, extra = self._split(target)
        if kind == "user":
            u = _get(f"/users/{owner}")
            return {"name": u.get("name") or u.get("login"), "login": u.get("login"),
                    "bio": u.get("bio"), "repos": u.get("public_repos"),
                    "followers": u.get("followers"), "url": u.get("html_url"),
                    "type": u.get("type")}
        if kind == "issues" and extra:
            i = _get(f"/repos/{owner}/{repo}/issues/{extra}")
            return {"title": i.get("title"), "author": (i.get("user") or {}).get("login"),
                    "state": i.get("state"), "comments": i.get("comments"),
                    "created": i.get("created_at"), "labels":
                    [l.get("name") for l in (i.get("labels") or [])],
                    "desc": (i.get("body") or "")[:600], "url": i.get("html_url")}
        r = _get(f"/repos/{owner}/{repo}")
        return {"title": r.get("full_name"), "desc": r.get("description"),
                "stars": r.get("stargazers_count"), "forks": r.get("forks_count"),
                "issues_open": r.get("open_issues_count"), "language": r.get("language"),
                "topics": r.get("topics") or [], "license": (r.get("license") or {}).get("spdx_id"),
                "updated": (r.get("pushed_at") or "")[:10], "author": (r.get("owner") or {}).get("login"),
                "homepage": r.get("homepage"), "archived": r.get("archived"),
                "url": r.get("html_url"), "type": "repo"}

    def subtitle(self, target: str, srt: str | None = None, **kw):
        owner, repo, kind, extra = self._split(target)
        if kind == "issues" and extra:
            i = _get(f"/repos/{owner}/{repo}/issues/{extra}")
            text = i.get("body") or ""
            title = i.get("title") or f"{owner}/{repo}#{extra}"
        elif kind == "user":
            raise Unsupported("用户主页没有正文", "给仓库或 issue 链接")
        else:
            d = _get(f"/repos/{owner}/{repo}/readme")
            text = base64.b64decode(d.get("content") or "").decode("utf-8", "replace")
            title = f"{owner}/{repo} README"
        if not text.strip():
            raise Parse("正文为空")
        if srt:
            p = Path(srt)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            return {"saved": str(p), "kind": "markdown", "chars": len(text)}
        return {"kind": "markdown", "chars": len(text), "text": text,
                "title": title}

    def comments(self, target: str, max: int = 20, **kw):
        owner, repo, kind, extra = self._split(target)
        if not repo:
            raise Unsupported("用户主页没有讨论流")
        items = _get(f"/repos/{owner}/{repo}/issues?state=open&per_page={min(max, 50)}")
        return {"kind": "open issues（GitHub 没有传统评论，这里用 issue 当讨论流）",
                "count": len(items),
                "list": [{"number": i.get("number"), "title": i.get("title"),
                          "author": (i.get("user") or {}).get("login"),
                          "comments": i.get("comments"),
                          "is_pr": bool(i.get("pull_request")),
                          "url": i.get("html_url")} for i in items]}

    def download(self, target: str, out: str | None = None, **kw):
        owner, repo, kind, extra = self._split(target)
        if not repo:
            raise Unsupported("只能下仓库或 release，不能下用户")
        folder = Path(out) if out else default_download_dir(self.name)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            rel = _get(f"/repos/{owner}/{repo}/releases/latest")
        except Unsupported:
            rel = None
        url, name = None, ""
        if rel and rel.get("assets"):
            a = rel["assets"][0]
            url, name = a.get("browser_download_url"), a.get("name") or "release.bin"
        if not url:
            url = f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/main"
            name = f"{owner}-{repo}-main.zip"
        p = folder / safe_name(name)
        req = urllib.request.Request(url, headers={"User-Agent": "video-hub"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                p.write_bytes(r.read())
        except urllib.error.URLError as e:
            raise Network(f"下载失败：{e}", "codeload 可能被拦，试试 release 资产")
        return {"file": str(p), "bytes": p.stat().st_size, "source": url}

    def search(self, query: str, max: int = 10, **kw):
        q = urllib.parse.quote(f"{query} in:name,description,readme")
        d = _get(f"/search/repositories?q={q}&sort=stars&order=desc&per_page={min(max, 30)}")
        return {"query": query, "total": d.get("total_count"),
                "results": [{"name": i.get("full_name"), "stars": i.get("stargazers_count"),
                             "desc": i.get("description"), "lang": i.get("language"),
                             "url": i.get("html_url")} for i in d.get("items") or []]}

    def trending(self, max: int = 20, **kw):
        import datetime as dt
        since = (dt.date.today() - dt.timedelta(days=180)).isoformat()
        q = urllib.parse.quote(f"stars:>1000 pushed:>{since}")
        d = _get(f"/search/repositories?q={q}&sort=stars&order=desc&per_page={min(max, 30)}")
        return {"source": "github 高星活跃仓库（近半年有推送，按星排序）",
                "results": [{"name": i.get("full_name"), "stars": i.get("stargazers_count"),
                             "desc": (i.get("description") or "")[:100],
                             "url": i.get("html_url")} for i in d.get("items") or []]}

    def user(self, target: str, **kw):
        login = (target or "").strip().strip("/").split("/")[-1]
        u = _get(f"/users/{login}")
        repos = _get(f"/users/{login}/repos?sort=pushed&per_page=5")
        return {"name": u.get("name") or u.get("login"), "bio": u.get("bio"),
                "repos": u.get("public_repos"), "followers": u.get("followers"),
                "recent": [{"name": r.get("full_name"), "stars": r.get("stargazers_count"),
                            "pushed": (r.get("pushed_at") or "")[:10]} for r in repos]}

    def write(self, action: str, target: str, **kw):
        raise Unsupported("本适配器只读，不写 Issue/Star/Release",
                          "写操作需要带 repo scope 的 token，建议用 gh CLI 人工确认后执行")

    # -- 自检 --------------------------------------------------------------
    def doctor(self) -> dict:
        checks = []
        tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        checks.append({"check": "token", "ok": bool(tok),
                       "detail": "已设置 GITHUB_TOKEN（5000 次/小时）" if tok else
                                 "未设 token，限流 60 次/小时（够用但别狂刷）",
                       "hint": None if tok else "setx GITHUB_TOKEN <你的 PAT>"})
        try:
            d = _get("/repos/wanmeishaonian/qoder-video-skills")
            checks.append({"check": "api", "ok": True,
                           "detail": f"api.github.com 可达（示例仓库 {d.get('stargazers_count')} 星）"})
        except Exception as e:
            checks.append({"check": "api", "ok": False,
                           "detail": f"{e.__class__.__name__}: {str(e)[:90]}"})
        return {"platform": self.name, "ready": all(c["ok"] for c in checks),
                "checks": checks}
