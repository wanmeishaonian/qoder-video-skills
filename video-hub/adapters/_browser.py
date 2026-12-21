#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/_browser.py —— 常驻无头 Edge + CDP 桥。

为什么需要它：抖音/小红书的"页面数据"最靠谱的来源是页面自己渲染出来的 JS 状态
（`window.__INITIAL_STATE__`、`_ROUTER_DATA`），而不是自己去拼签名接口或正则解析 HTML。
浏览器已经登录、已经带签名，我们只要问它"这个对象长什么样"即可。

- 单例：整个进程内只起一个浏览器，多个动词复用，冷启动约 3~5 秒。
- 无头：`--headless=new`，不弹窗。
- 独立 profile：`~/.video-hub/edge-profile`，登录态保存在里面（换 profile 用 VH_EDGE_PROFILE）。
- CDP 拿到的 cookie 是明文，可导出 Netscape 文件（绕开 Chrome 的 DPAPI/ABE 加密）。

注意：同一 profile 不能被两个 Edge 实例同时占用，所以本桥是进程内单例，
外部（我手工调试）用完要关。
"""

from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from .base import Network, NeedSetup, Parse

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]

DEFAULT_PORT = int(os.environ.get("VH_EDGE_PORT", "9411"))
PROFILE = Path(os.environ.get("VH_EDGE_PROFILE") or (Path.home() / ".video-hub" / "edge-profile"))


def _edge() -> str:
    for p in EDGE_CANDIDATES:
        if Path(p).exists():
            return p
    raise NeedSetup("找不到 Microsoft Edge", "装 Edge，或设 VH_EDGE_PATH 指向浏览器可执行文件")


class Browser:
    _inst: "Browser | None" = None

    def __init__(self, port: int = DEFAULT_PORT, headless: bool = True):
        self.port = port
        self.proc = None
        self.ws = None
        self.n = 0
        self._launch(headless)

    # -- 生命周期 ----------------------------------------------------------
    @classmethod
    def get(cls) -> "Browser":
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    @classmethod
    def shutdown(cls):
        b = cls._inst
        cls._inst = None
        if not b:
            return
        try:
            b._cdp("Browser.close")
        except Exception:
            pass
        try:
            if b.ws:
                b.ws.close()
        except Exception:
            pass
        if b.proc:
            try:
                b.proc.terminate()
            except Exception:
                pass

    def _launch(self, headless: bool):
        PROFILE.mkdir(parents=True, exist_ok=True)
        args = [_edge(), f"--remote-debugging-port={self.port}",
                f"--user-data-dir={str(PROFILE)}", "--no-first-run",
                "--no-default-browser-check", "--disable-sync", "--disable-gpu",
                "--disable-features=msEdgeSidebarV2,msImplicitSignin",
                "--window-size=1280,900"]
        if headless:
            args.append("--headless=new")
        args.append("about:blank")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ws_url = self._wait_target()
        from websocket import create_connection
        self.ws = create_connection(ws_url, timeout=40, suppress_origin=True)
        self._cdp("Page.enable")
        self._cdp("Network.enable")
        self._cdp("Runtime.enable")

    def _wait_target(self, timeout: int = 25) -> str:
        end = time.time() + timeout
        last = ""
        while time.time() < end:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=3) as r:
                    for t in json.load(r):
                        if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                            return t["webSocketDebuggerUrl"]
            except Exception as e:
                last = str(e)
            time.sleep(0.5)
        raise Network(f"Edge 调试端口没起来（{last}）", "可能是 profile 被别的 Edge 占用，关掉其它 Edge 再试")

    # -- 原语 --------------------------------------------------------------
    def _cdp(self, method: str, params: dict | None = None, timeout: int = 40):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            raw = self.ws.recv()
            if not raw:
                continue
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise Parse(f"CDP {method} 失败：{msg['error']}")
                return msg.get("result", {})
        raise Network(f"CDP {method} 超时")

    def js(self, expr: str, timeout: int = 40):
        r = self._cdp("Runtime.evaluate",
                      {"expression": expr, "returnByValue": True, "awaitPromise": True},
                      timeout=timeout)
        res = r.get("result", {})
        if r.get("exceptionDetails"):
            raise Parse(f"页面 JS 报错：{str(r['exceptionDetails'])[:200]}")
        return res.get("value")

    def open(self, url: str, wait: float = 2.5, until: str | None = None, timeout: float = 25):
        self._cdp("Page.navigate", {"url": url})
        time.sleep(wait)
        if until:
            end = time.time() + timeout
            while time.time() < end:
                try:
                    if self.js(f"!!({until})"):
                        return True
                except Exception:
                    pass
                time.sleep(0.8)
            raise Parse(f"页面数据没就绪：{until[:60]}")
        return True

    def state(self, url: str, expr: str = "window.__INITIAL_STATE__", wait: float = 2.5,
              timeout: float = 25) -> dict:
        self.open(url, wait=wait, until=f"{expr} ? true : false", timeout=timeout)
        # 页面对象常有循环引用，直接 JSON.stringify 会抛错：用 WeakSet 去掉环
        raw = self.js(
            "(()=>{const seen=new WeakSet();"
            "const r=(k,v)=>{if(typeof v==='object'&&v!==null){if(seen.has(v))return undefined;seen.add(v);}"
            "if(typeof v==='function')return undefined;return v;};"
            f"try{{return JSON.stringify({expr}, r);}}catch(e){{return null;}}}})()")
        if not raw:
            raise Parse(f"{expr} 取不到（可能未登录或页面结构变了）")
        try:
            return json.loads(raw)
        except ValueError:
            raise Parse(f"{expr} 序列化异常")

    def cookies(self) -> list[dict]:
        return self._cdp("Network.getAllCookies", {}).get("cookies", [])

    def screenshot(self, path: str) -> str:
        r = self._cdp("Page.captureScreenshot", {"format": "png"})
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(base64.b64decode(r["data"]))
        return str(p)

    def netscape(self, domain: str) -> tuple[str, int]:
        from .base import netscape_text  # 延迟导入，避免循环
        return netscape_text(self.cookies(), domain)
