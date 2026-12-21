#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/digest.py —— 「整理」动词的实现：跨平台复用的同一套流程。

    info + subtitle  ──►  清洗  ──►  要点/金句/结构/标签  ──►  去重  ──►  落盘 Markdown

为什么整理要做成"适配器之外"的一层：整理的是**文本**，跟平台无关。
只要平台能吐 info 和正文，整理就能用；新平台接进来不需要重写整理逻辑。
"""

from __future__ import annotations

from datetime import datetime

from . import organize, store
from .base import AdapterError, Unsupported


def _stats(info: dict) -> str:
    bits = []
    for k, label in (("play", "播放"), ("like", "赞"), ("collect", "藏"),
                     ("comment", "评"), ("share", "分享"), ("stars", "星"),
                     ("voteup", "赞"), ("duration", "时长")):
        v = info.get(k)
        if v not in (None, "", 0, "0"):
            bits.append(f"{label} {v}")
    return "·".join(bits[:4])


def _body(adapter, target: str, info: dict) -> tuple[str, str]:
    """返回 (正文, 来源说明)。"""
    try:
        sub = adapter.subtitle(target)
    except Unsupported:
        sub = None
    except AdapterError:
        sub = None
    if isinstance(sub, dict):
        text = (sub.get("text") or "").strip()
        if text:
            kind = sub.get("kind") or "正文"
            return text, kind
    desc = (info.get("desc") or "").strip()
    if desc:
        return desc, "简介"
    return "", ""


def digest(adapter, target: str, to: str | None = None, force: bool = False,
           write: bool = True) -> dict:
    info = adapter.info(target)
    raw, kind = _body(adapter, target, info)
    if not raw:
        raise Unsupported(
            f"{adapter.label} 这条内容取不到正文，无法整理",
            "能取正文的平台：B站(有字幕时)/抖音文案/小红书正文/公众号/知乎/GitHub README")

    text, topic_tags = organize.clean_text(raw)
    if len(text) < 20:
        text = raw.strip()          # 清洗过头就退回原文

    kp = organize.keypoints(text, 5)
    qs = organize.quotes(text, 3)
    st = organize.structure(text)
    tags = organize.tag(text, topic_tags, limit=6)

    ident = str(info.get("id") or info.get("bvid") or info.get("vid") or target)[:60]
    fp = organize.fingerprint(adapter.name, ident, text)
    title = (info.get("title") or info.get("name") or "").strip() or "无标题"
    meta = {
        "platform": adapter.label,
        "id": ident,
        "title": title,
        "author": info.get("author") or info.get("uploader") or info.get("nickname")
                  or info.get("owner") or "",
        "url": target,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "stats": _stats(info),
        "tags": tags,
        "fingerprint": fp,
    }
    data = {
        "text": text, "raw_chars": len(raw), "clean_chars": len(text),
        "text_kind": kind, "keypoints": kp, "quotes": qs,
        "structure": st, "tags": tags,
        "one_line": organize.one_line(text, kp),
        "llm_brief": (
            "把上面的原文当素材，按短剧从业者视角输出：\n"
            "1) 选题价值：这类内容现在还能不能拍，受众是谁；\n"
            "2) 结构拆解：钩子/冲突/反转/落点各在第几句，为什么有效；\n"
            "3) 可复用套路：能直接搬到别的题材的句式或桥段；\n"
            "4) 改写建议：如果要改成 60 秒竖屏短剧，前三秒怎么改。"),
    }
    md = organize.render(meta, data)
    out = {"keypoints": kp, "quotes": qs, "tags": tags, "structure": st,
           "one_line": data["one_line"], "chars": len(text), "fingerprint": fp}
    if write:
        out.update(store.write(meta, md, to_dir=to, force=force))
        out["markdown"] = md if not out.get("duplicate") else "(已存在，未重复写入)"
    else:
        out["markdown"] = md
    return out
