#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/store.py —— 归档与去重。

索引文件 `~/.video-hub/index.json`：
    {"<fingerprint>": {"platform":..,"id":..,"title":..,"path":..,"date":..,"tags":[..]}}

去重口径：fingerprint = sha1(平台 + 作品ID + 正文前300字)。
- 同一作品重复整理 → duplicate=true，返回原路径，不写新文件；
- 同一 ID 但正文变了（作者改稿）→ 也算新版本，需要 --force 才覆盖。

文件命名：`<平台>-<标题前24字>-<YYYY-MM-DD>.md`，同目录同名自动加 `-2`。
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from .base import safe_name

INDEX = Path(os.environ.get("VH_INDEX") or (Path.home() / ".video-hub" / "index.json"))


def load() -> dict:
    try:
        return json.loads(INDEX.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save(idx: dict) -> None:
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    tmp = INDEX.with_suffix(".tmp")
    tmp.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(INDEX)


def find(fp: str) -> dict | None:
    return load().get(fp)


def write(meta: dict, markdown: str, to_dir: str | None = None,
          force: bool = False) -> dict:
    """写一份整理稿并登记索引。返回 {path, duplicate, overwritten}。"""
    fp = meta["fingerprint"]
    idx = load()
    old = idx.get(fp)
    if old and not force:
        return {"path": old.get("path"), "duplicate": True,
                "first_collected": old.get("date")}

    root = Path(to_dir) if to_dir else (Path.home() / "Downloads" / "video-hub" / "digest")
    root.mkdir(parents=True, exist_ok=True)
    stem = safe_name(
        f"{meta.get('platform')}-{(meta.get('title') or 'untitled')[:24]}-"
        f"{(meta.get('date') or datetime.now().strftime('%Y-%m-%d'))}", 90)
    path = root / f"{stem}.md"
    n = 2
    while path.exists() and not (force and old and str(path) == str(old.get("path"))):
        path = root / f"{stem}-{n}.md"
        n += 1
    path.write_text(markdown, encoding="utf-8")

    idx[fp] = {"platform": meta.get("platform"), "id": meta.get("id"),
               "title": meta.get("title"), "path": str(path),
               "date": datetime.now().strftime("%Y-%m-%d"),
               "tags": meta.get("tags") or []}
    save(idx)
    return {"path": str(path), "duplicate": False, "overwritten": bool(old)}
