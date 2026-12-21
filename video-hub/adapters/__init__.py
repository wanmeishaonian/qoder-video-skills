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
from .github import GitHub
from .shipinhao import Shipinhao
from .wechat import Wechat
from .xiaohongshu import Xiaohongshu
from .youtube import YouTube
from .zhihu import Zhihu

# 顺序即匹配优先级：先长域名后短域名，避免被更宽泛的规则抢走
ADAPTERS = [Wechat(), Shipinhao(), Zhihu(), GitHub(),
            Bilibili(), Douyin(), Xiaohongshu(), YouTube()]

BY_NAME = {a.name: a for a in ADAPTERS}

ALIASES = {
    "bili": "bilibili", "b站": "bilibili", "哔哩哔哩": "bilibili",
    "yt": "youtube", "油管": "youtube",
    "dy": "douyin", "抖音": "douyin",
    "xhs": "xiaohongshu", "red": "xiaohongshu", "小红书": "xiaohongshu",
    "wx": "wechat", "weixin": "wechat", "公众号": "wechat", "微信": "wechat",
    "sph": "shipinhao", "视频号": "shipinhao",
    "zh": "zhihu", "知乎": "zhihu",
    "gh": "github", "码": "github",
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


# 每个平台"真的实现了"的动词（其余会明确返回 UNSUPPORTED）。
# 不靠方法覆盖来判断——因为有些适配器会显式实现一个只抛 Unsupported 的同名方法。
IMPLEMENTED = {
    "bilibili": ("info", "subtitle", "comments", "download", "search", "user", "trending", "write"),
    "douyin": ("info", "subtitle", "download"),
    "xiaohongshu": ("info", "subtitle", "download", "search", "user", "trending"),
    "youtube": ("info", "subtitle", "download", "search", "user", "trending"),
    "wechat": ("info", "subtitle", "download"),
    "zhihu": ("info", "subtitle", "download", "user", "trending", "search"),
    "github": ("info", "subtitle", "comments", "download", "search", "user", "trending"),
    "shipinhao": ("info", "subtitle"),
}
