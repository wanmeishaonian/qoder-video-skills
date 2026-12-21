#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/base.py —— 所有平台适配器的公共契约。

设计原则
--------
1. **统一动词**：每个平台只实现 8 个动词里它能做的，做不了的显式抛 Unsupported，
   绝不返回假数据。调用方（Agent）因此永远只需要记一套动词。
2. **统一错误分档**：UNSUPPORTED（平台不提供）/ NEED_SETUP（缺上游工具）/
   NEED_LOGIN（缺登录态）/ NETWORK（网络不通）/ PARSE（页面改版）。
   这五档直接决定 Agent 下一步该干什么，比 HTTP 状态码有用。
3. **不隐藏上游**：能复用就复用（B站走 bilibili-full，YouTube/抖音走 yt-dlp），
   适配器只做参数翻译和字段归一，平台改版时只换一个文件。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


class AdapterError(Exception):
    code = "ERROR"

    def __init__(self, message: str, hint: str | None = None):
        self.message = message
        self.hint = hint
        super().__init__(message)


class Unsupported(AdapterError):
    """该平台本身不提供这个能力（不是没登录、也不是没装工具）。"""
    code = "UNSUPPORTED"


class NeedSetup(AdapterError):
    """缺上游工具，需要安装。"""
    code = "NEED_SETUP"


class NeedLogin(AdapterError):
    """缺登录态/Cookie。"""
    code = "NEED_LOGIN"


class Network(AdapterError):
    """网络不通（墙、代理、DNS）。"""
    code = "NETWORK"


class Parse(AdapterError):
    """上游返回了预期之外的结构，多半是平台改版。"""
    code = "PARSE"


def run(cmd: list[str], timeout: int = 180, cwd: str | None = None) -> tuple[int, str, str]:
    env = dict(os.environ)
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, cwd=cwd, env=env)
    except FileNotFoundError:
        raise NeedSetup(f"找不到可执行文件：{cmd[0]}", f"请先安装 {cmd[0]}")
    except subprocess.TimeoutExpired:
        raise Network(f"{cmd[0]} 执行超时（{timeout}s）", "网络慢或被拦截，可用 --timeout 放宽")
    return p.returncode, p.stdout or "", p.stderr or ""


def which(name: str) -> str | None:
    return shutil.which(name)


def need_bin(name: str, install_hint: str) -> str:
    p = which(name)
    if not p:
        raise NeedSetup(f"缺少命令行工具 {name}", install_hint)
    return p


def json_or_raise(text: str, what: str):
    text = (text or "").strip()
    if not text:
        raise Parse(f"{what} 没有返回内容")
    try:
        return json.loads(text)
    except ValueError:
        # 有些工具会在 JSON 前打印日志行，取最后一个能解析的行
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("{") or line.startswith("["):
                try:
                    return json.loads(line)
                except ValueError:
                    continue
    raise Parse(f"{what} 返回的不是 JSON", "多半是上游改版，检查对应工具版本")


class Adapter:
    """所有平台适配器的基类。子类按需覆盖动词，未覆盖的自动 UNSUPPORTED。"""

    name = "base"
    label = "基类"
    verbs = ("info", "subtitle", "comments", "download", "search",
             "user", "trending", "write")

    # -- 平台识别 ---------------------------------------------------------
    def match(self, target: str) -> bool:
        return False

    def normalize(self, target: str) -> str:
        return target.strip()

    # -- 默认：不支持 ------------------------------------------------------
    def _unsupported(self, verb: str):
        raise Unsupported(f"{self.label} 不支持 {verb}", self.unsupported_hint(verb))

    def unsupported_hint(self, verb: str) -> str:
        return ""

    def info(self, target: str, **kw): self._unsupported("info")
    def subtitle(self, target: str, **kw): self._unsupported("subtitle")
    def comments(self, target: str, **kw): self._unsupported("comments")
    def download(self, target: str, **kw): self._unsupported("download")
    def search(self, query: str, **kw): self._unsupported("search")
    def user(self, target: str, **kw): self._unsupported("user")
    def trending(self, **kw): self._unsupported("trending")
    def write(self, action: str, target: str, **kw): self._unsupported("write")

    # -- 自检 -------------------------------------------------------------
    def doctor(self) -> dict:
        return {"platform": self.name, "ready": True, "checks": []}


def default_download_dir(platform: str) -> Path:
    base = Path(os.environ.get("VIDEO_HUB_DIR") or (Path.home() / "Downloads" / "video-hub"))
    d = base / platform
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_name(s: str, limit: int = 100) -> str:
    bad = '\\/:*?"<>|\n\r\t'
    out = "".join("_" if c in bad else c for c in (s or "")).strip()
    return (out[:limit] or "untitled")
