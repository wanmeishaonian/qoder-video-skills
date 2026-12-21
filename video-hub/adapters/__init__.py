#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/__init__.py —— 适配器注册表 + 链接平台识别。

新增一个平台只要：写一个 adapters/<platform>.py，在这里加一行。
vh.py 与文档都不用改，这就是"统一外壳"的意义。
"""

from __future__ import annotations

from .bilibili import Bilibili
from .douyin import Douyin
from .xiaohongshu import Xiaohongshu
from .youtube import YouTube

# 顺序即匹配优先级（抖音短链里也可能出现 bilibili 字样，放前面更稳）
ADAPTERS = [Bilibili(), Douyin(), Xiaohongshu(), YouTube()]

BY_NAME = {a.name: a for a in ADAPTERS}

ALIASES = {
    "bili": "bilibili", "b站": "bilibili", "哔哩哔哩": "bilibili",
    "yt": "youtube", "油管": "youtube",
    "dy": "douyin", "抖音": "douyin",
    "xhs": "xiaohongshu", "red": "xiaohongshu", "小红书": "xiaohongshu",
}


def get(name: str):
    n = (name or "").strip().lower()
    n = ALIASES.get(n, n)
    if n not in BY_NAME:
        raise KeyError(n)
    return BY_NAME[n]


def detect(target: str):
    for a in ADAPTERS:
        try:
            if a.match(target):
                return a
        except Exception:
            continue
    return None


def names() -> list[str]:
    return [a.name for a in ADAPTERS]
