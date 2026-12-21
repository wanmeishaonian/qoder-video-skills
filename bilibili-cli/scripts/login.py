#!/usr/bin/env python3
"""
Bilibili QR-code login for bilibili-cli.

WHY THIS EXISTS
---------------
Since 2026-08, Bilibili's web QR login changed: on success the poll response no
longer puts SESSDATA in `data.url`; the real cookies arrive via Set-Cookie on the
poll response itself, and `data.url` is only a cross-domain ticket link. The
`bilibili-api-python` library bundled with bilibili-cli still parses the old
format, so `bili login` completes but saves an empty credential.

This script talks to the two public endpoints directly, extracts cookies from
the response headers, and writes them into bilibili-cli's credential file.

USAGE
-----
    python scripts/login.py [--timeout 180] [--png /path/to/qr.png] [--no-open]

It prints JSON lines to stdout (one per stage). The `qr_ready` line contains the
path to the QR PNG; display that image to the user and ask them to scan with the
Bilibili app and confirm on their phone. The process polls until done/timeout.

Requires only the Python standard library plus `qrcode`
(already installed with bilibili-cli).
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
GENERATE_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate?source=main-fe-header"
POLL_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll?qrcode_key={key}&source=main-fe-header"
REFERER = "https://www.bilibili.com/"

# Cookie names that constitute a usable credential.
COOKIE_SESSDATA = "SESSDATA"
COOKIE_BILI_JCT = "bili_jct"
COOKIE_DEDEUSERID = "DedeUserID"


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def credential_path() -> Path:
    """Mirror bili_cli.auth.CREDENTIAL_FILE = Path.home()/'.bilibili-cli'/credential.json.

    Upstream uses this same path on every platform (Windows/macOS/Linux), so do
    not switch to APPDATA or XDG_CONFIG_HOME here -- that would write to a
    location bilibili-cli never reads.
    """
    return Path.home() / ".bilibili-cli" / "credential.json"


def build_opener(cj: http.cookiejar.CookieJar):
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def fetch(url: str, cj: http.cookiejar.CookieJar, headers: dict | None = None):
    opener = build_opener(cj)
    req_headers = {"User-Agent": UA, "Referer": REFERER, "Origin": "https://www.bilibili.com"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    resp = opener.open(req, timeout=20)
    return resp.read(), resp


def cookie_dict(cj: http.cookiejar.CookieJar) -> dict[str, str]:
    return {c.name: c.value for c in cj}


def save_credential(cookies: dict[str, str], refresh_token: str) -> Path:
    """Write credential.json in the exact schema bilibili-cli expects."""
    path = credential_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "sessdata": cookies.get(COOKIE_SESSDATA, ""),
        "bili_jct": cookies.get(COOKIE_BILI_JCT, ""),
        "ac_time_value": refresh_token or "",
        "buvid3": cookies.get("buvid3", ""),
        "buvid4": cookies.get("buvid4", ""),
        "dedeuserid": cookies.get(COOKIE_DEDEUSERID, ""),
        "saved_at": time.time(),
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description="Bilibili QR login for bilibili-cli")
    ap.add_argument("--timeout", type=int, default=180, help="QR lifetime in seconds (default 180)")
    ap.add_argument("--png", default=None, help="QR image output path (default: temp dir)")
    ap.add_argument("--no-open", action="store_true", help="Do not auto-open the QR image")
    args = ap.parse_args()

    try:
        import qrcode
    except ImportError:
        emit({"ok": False, "stage": "error", "message": "qrcode module missing; reinstall bilibili-cli"})
        return 2

    cj = http.cookiejar.CookieJar()
    try:
        raw, _ = fetch(GENERATE_URL, cj)
        body = json.loads(raw.decode("utf-8"))
    except (urllib.error.URLError, ValueError) as e:
        emit({"ok": False, "stage": "error", "message": f"generate failed: {e}"})
        return 2

    if body.get("code") != 0:
        emit({"ok": False, "stage": "error", "message": f"generate code={body.get('code')}"})
        return 2

    data = body["data"]
    qr_url, key = data["url"], data["qrcode_key"]

    png_path = Path(args.png) if args.png else Path(tempfile.gettempdir()) / "bilibili-cli-login-qr.png"
    try:
        qrcode.make(qr_url).save(str(png_path))
    except OSError as e:
        emit({"ok": False, "stage": "error", "message": f"save QR failed: {e}"})
        return 2

    emit({"ok": True, "stage": "qr_ready", "png": str(png_path), "key": key,
          "message": "Display this PNG to the user; ask them to scan with the Bilibili app and confirm."})

    if not args.no_open:
        try:
            if sys.platform == "win32":
                os.startfile(str(png_path))  # noqa: S606
            elif sys.platform == "darwin":
                os.system(f'open "{png_path}"')
            else:
                os.system(f'xdg-open "{png_path}"')
        except OSError:
            pass

    deadline = time.time() + args.timeout
    while time.time() < deadline:
        try:
            raw, _ = fetch(POLL_URL.format(key=key), cj)
            body = json.loads(raw.decode("utf-8"))
        except (urllib.error.URLError, ValueError) as e:
            emit({"ok": True, "stage": "retry", "message": f"network retry: {e}"})
            time.sleep(2)
            continue

        status = (body.get("data") or {}).get("code")
        if status == 86101:      # not scanned
            time.sleep(2)
            continue
        if status == 86090:      # scanned, awaiting confirmation
            emit({"ok": True, "stage": "scanned", "message": "Scanned; waiting for phone confirmation."})
            time.sleep(2)
            continue
        if status == 86038:      # expired
            emit({"ok": False, "stage": "expired", "message": "QR expired; run again."})
            return 3
        if status == 0:          # success
            d = body.get("data") or {}
            refresh = d.get("refresh_token", "")
            cross_url = d.get("url", "")

            # The cookies are already in our CookieJar from the poll response.
            # Following the cross-domain ticket URL also seeds device cookies
            # (buvid3 etc.), which helps avoid Bilibili's 412 anti-bot checks.
            if cross_url:
                try:
                    fetch(cross_url, cj)
                except Exception:
                    pass

            cookies = cookie_dict(cj)
            sessdata = cookies.get(COOKIE_SESSDATA, "")
            if not sessdata:
                emit({"ok": False, "stage": "error", "message": "no SESSDATA in Set-Cookie",
                      "cookie_names": list(cookies.keys())})
                return 4

            path = save_credential(cookies, refresh)
            emit({"ok": True, "stage": "done", "credential": str(path),
                  "message": "Login successful; credential saved."})
            return 0

        emit({"ok": False, "stage": "error", "message": f"unknown poll code={status}"})
        return 4

    emit({"ok": False, "stage": "timeout", "message": "Timed out waiting for scan."})
    return 3


if __name__ == "__main__":
    sys.exit(main())
