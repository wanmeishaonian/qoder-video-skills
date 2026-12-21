#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vh.py —— video-hub 统一入口。

    vh info      <链接或ID>      # 元信息
    vh subtitle  <链接或ID>      # 字幕 / 文案（--srt 存文件）
    vh comments  <链接或ID>      # 评论
    vh download  <链接或ID>      # 下载（--audio-only 取音频）
    vh search    <关键词>        # 站内搜索
    vh user      <用户/频道>     # 作者/频道
    vh trending                  # 热榜
    vh digest    <链接> --to <目录>  # 整理：清洗+要点+结构+归档 Markdown
    vh write --action like ...   # 写操作（点赞/投币/发布…）
    vh platforms                 # 四个平台能力矩阵
    vh doctor                    # 逐平台自检
    vh raw <platform> -- <args>  # 逃生口：直接调上游 CLI

统一输出：{"ok":true,"platform":..,"verb":..,"data":{...}}
错误：    {"ok":false,"platform":..,"verb":..,"code":"NEED_LOGIN|UNSUPPORTED|NEED_SETUP|NETWORK|PARSE","error":..,"hint":..}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import adapters as reg  # noqa: E402
from adapters.base import AdapterError, run  # noqa: E402

EXIT = {"UNSUPPORTED": 3, "NEED_SETUP": 4, "NEED_LOGIN": 5, "NETWORK": 6, "PARSE": 7, "ERROR": 1}

VERB_HELP = {
    "info": "元信息：标题/作者/时长/播放/简介",
    "subtitle": "字幕或文案正文（--srt 存 SRT/TXT）",
    "comments": "评论列表（--max N）",
    "download": "下载视频/音频/封面（--out 目录）",
    "search": "平台内搜索（--max N）",
    "user": "作者资料或频道近期作品",
    "trending": "热榜/热门列表",
    "digest": "整理：清洗正文+抽要点/金句/结构/标签，归档成 Markdown（--to 目录、--force 覆盖、--dry 只看不写）",
    "write": "写操作，需 --action",
}


def emit(obj: dict, code: int = 0) -> int:
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    return code


def fail(platform: str, verb: str, err: AdapterError) -> int:
    out = {"ok": False, "platform": platform, "verb": verb,
           "code": err.code, "error": err.message}
    if err.hint:
        out["hint"] = err.hint
    return emit(out, EXIT.get(err.code, 1))


def pick(platform: str | None, target: str, verb: str = ""):
    if platform:
        try:
            return reg.get(platform)
        except KeyError:
            raise AdapterError(
                f"未知平台 {platform}",
                f"可用：{', '.join(reg.names())}")
    a = reg.detect(target or "")
    if not a and (target or "").isdigit():
        # 纯数字目标推不出平台：作者 ID 归 B站 UID，长数字视频 ID 归抖音
        if verb == "user":
            a = reg.get("bilibili")
        elif verb in ("info", "subtitle", "comments", "download") and len(target) >= 15:
            a = reg.get("douyin")
    if not a:
        raise AdapterError(
            f"认不出这个链接属于哪个平台：{target}",
            "用 --platform bilibili|douyin|xiaohongshu|wechat|zhihu|github|shipinhao|youtube 显式指定")
    return a


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vh", description="video-hub：B站/抖音/小红书/YouTube 统一入口",
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(f"  {k:10s}{v}" for k, v in VERB_HELP.items()))
    p.add_argument("verb", nargs="?", default="platforms",
                   help="info|subtitle|comments|download|search|user|trending|write|platforms|doctor|raw")
    p.add_argument("target", nargs="?", default=None, help="链接、BV号、视频ID 或搜索关键词")
    p.add_argument("--platform", "-p", default=None, help="强制指定平台，跳过自动识别")
    p.add_argument("--max", type=int, default=20, help="条数上限（评论/搜索/热榜）")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--out", default=None, help="下载目录")
    p.add_argument("--qn", type=int, default=80, help="画质（B站 80=1080P）")
    p.add_argument("--srt", default=None, help="把字幕/文案另存到该路径")
    p.add_argument("--audio-only", action="store_true")
    p.add_argument("--cover", action="store_true")
    p.add_argument("--timeout", type=int, default=240)
    # write
    p.add_argument("--action", default=None, help="like/coin/fav/follow/comment/danmaku/dynamic/upload/post")
    p.add_argument("--text", default=None)
    p.add_argument("--title", default=None)
    p.add_argument("--file", default=None)
    p.add_argument("--images", default=None)
    p.add_argument("--tag", default=None)
    p.add_argument("--desc", default=None)
    p.add_argument("--tid", type=int, default=21)
    p.add_argument("--undo", action="store_true")
    p.add_argument("--check", action="store_true", help="投稿只校验不建稿")
    p.add_argument("--n", type=int, default=1, help="投币数")
    p.add_argument("--mid", default=None, help="用户UID（关注/取关）")
    p.add_argument("--at", type=float, default=0.0, help="弹幕出现秒数")
    # digest（整理）
    p.add_argument("--to", default=None, help="整理稿输出目录（默认 ~/Downloads/video-hub/digest）")
    p.add_argument("--force", action="store_true", help="已整理过也重新写一份")
    p.add_argument("--dry", action="store_true", help="只看整理结果，不落盘")
    p.add_argument("--quiet", "-q", action="store_true", help="成功时不打印 data 以外内容")
    return p


def main(argv: list[str]) -> int:
    # 登录：vh login douyin|xiaohongshu —— 开有头 Edge 扫码，登录态留在 profile 里
    if len(argv) > 2 and argv[1] == "login":
        from adapters.base import netscape_text
        from adapters._browser import Browser
        plat = {"xhs": "xiaohongshu", "dy": "douyin", "zh": "zhihu",
                "wx": "wechat", "gh": "github"}.get(argv[2].lower(), argv[2].lower())
        CFG = {
            "xiaohongshu": ("https://www.xiaohongshu.com/explore", "web_session", "小红书"),
            "douyin": ("https://www.douyin.com/", "sessionid", "抖音"),
            "zhihu": ("https://www.zhihu.com/signin?next=%2Fhot", "z_c0", "知乎"),
        }
        if plat not in CFG:
            return emit({"ok": False, "code": "ERROR",
                         "error": "login 支持：xiaohongshu | douyin | zhihu（公众号/GitHub 不需要登录扫码）"}, 1)
        url, cname, label = CFG[plat]
        b = Browser(headless=False)
        try:
            b.open(url, wait=5)
            shot = b.screenshot(str(Path.home() / ".video-hub" / f"login-{plat}.png"))
            print(json.dumps({"event": "open", "url": url, "screenshot": shot,
                              "hint": f"请扫码登录{label}，二维码已截图：{shot}"},
                             ensure_ascii=False), flush=True)
            end = time.time() + 300
            while time.time() < end:
                ck = b.cookies()
                if cname in {c["name"] for c in ck}:
                    text, n = netscape_text(ck, plat)
                    p = Path.home() / ".video-hub" / "cookies" / f"{plat}.txt"
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(text, encoding="utf-8")
                    return emit({"ok": True, "verb": "login", "platform": plat,
                                 "data": {"logged_in": True, "cookies": n,
                                          "cookie_file": str(p), "screenshot": shot}})
                time.sleep(3)
            return emit({"ok": False, "platform": plat, "verb": "login",
                         "code": "NEED_LOGIN", "error": "5 分钟内没检测到登录"}, 5)
        finally:
            Browser.shutdown()

    # raw 逃生口：vh raw bilibili status / vh raw xiaohongshu ...
    if len(argv) > 1 and argv[1] == "raw":
        if len(argv) < 4:
            return emit({"ok": False, "code": "ERROR",
                         "error": "用法：vh raw <platform> <上游命令及参数>"}, 1)
        plat, rest = argv[2], argv[3:]
        try:
            a = reg.get(plat)
        except KeyError:
            return emit({"ok": False, "code": "ERROR",
                         "error": f"未知平台 {plat}"}, 1)
        binname = getattr(a, "cli_name", None) or plat
        rc, out, err = run([binname, *rest], timeout=600)
        return emit({"ok": rc == 0, "platform": a.name, "verb": "raw",
                     "data": {"rc": rc, "stdout": out, "stderr": err}}, 0 if rc == 0 else 1)

    args = build_parser().parse_args(argv[1:])
    t0 = time.time()

    if args.verb == "platforms":
        rows = []
        for a in reg.ADAPTERS:
            impl = list(reg.IMPLEMENTED.get(a.name, ()))
            rows.append({"platform": a.name, "label": a.label, "verbs": impl,
                         "verbs_note": "列出的动词有真实实现，其余会返回 UNSUPPORTED；"
                                       "digest（整理）对所有能取到正文的平台通用"})
        return emit({"ok": True, "verb": "platforms",
                     "data": {"platforms": rows,
                              "note": "逐平台连通情况请跑 `vh doctor`；实现细节见 references/platforms.md"}})

    if args.verb == "doctor":
        out, allok = [], True
        for a in reg.ADAPTERS:
            if args.platform and a.name != reg.get(args.platform).name:
                continue
            try:
                r = a.doctor()
            except Exception as e:  # 自检本身不能崩
                r = {"platform": a.name, "ready": False, "checks": [], "error": str(e)}
            allok = allok and r.get("ready")
            out.append(r)
        return emit({"ok": allok, "verb": "doctor", "data": {"platforms": out,
                     "elapsed_ms": int((time.time() - t0) * 1000)}})

    verb = args.verb
    if verb not in VERB_HELP:
        return emit({"ok": False, "code": "ERROR",
                     "error": f"未知动词 {verb}", "hint": list(VERB_HELP)}, 1)

    if verb in ("write",) and not args.action:
        return emit({"ok": False, "code": "ERROR", "error": "write 需要 --action"}, 1)
    if verb != "trending" and not args.target:
        return emit({"ok": False, "code": "ERROR", "error": f"{verb} 需要一个目标（链接/ID/关键词）"}, 1)

    # search / trending 的目标是关键词而不是链接，天然无法反推平台：
    # 不指定 --platform 时默认全平台并发，这正是"一个 skill 管四个平台"的价值。
    if verb in ("search", "trending") and not args.platform:
        rows = []
        for ad in reg.ADAPTERS:
            try:
                d = (ad.search(args.target, max=args.max, page=args.page) if verb == "search"
                     else ad.trending(max=args.max))
                rows.append({"platform": ad.name, "ok": True, "data": d})
            except AdapterError as e:
                rows.append({"platform": ad.name, "ok": False, "code": e.code,
                             "error": e.message, "hint": e.hint})
            except Exception as e:
                rows.append({"platform": ad.name, "ok": False, "code": "ERROR",
                             "error": f"{e.__class__.__name__}: {e}"})
        return emit({"ok": any(r["ok"] for r in rows), "verb": verb,
                     "target": args.target, "data": {"platforms": rows},
                     "elapsed_ms": int((time.time() - t0) * 1000)},
                    0 if any(r["ok"] for r in rows) else 1)

    try:
        a = pick(args.platform, args.target or "", verb)
    except AdapterError as e:
        return fail(args.platform or "unknown", verb, e)

    target = a.normalize(args.target) if args.target else args.target

    try:
        if verb == "info":
            data = a.info(target, timeout=args.timeout)
        elif verb == "subtitle":
            data = a.subtitle(target, srt=args.srt, timeout=args.timeout)
        elif verb == "comments":
            data = a.comments(target, max=args.max)
        elif verb == "download":
            data = a.download(target, out=args.out, qn=args.qn,
                              audio_only=args.audio_only, cover=args.cover)
        elif verb == "search":
            data = a.search(target, max=args.max, page=args.page)
        elif verb == "user":
            data = a.user(target)
        elif verb == "trending":
            data = a.trending(max=args.max)
        elif verb == "digest":
            from adapters.digest import digest as run_digest
            data = run_digest(a, target, to=args.to, force=args.force,
                              write=not args.dry)
        else:
            data = a.write(args.action, target, text=args.text, title=args.title,
                           file=args.file, images=args.images, tag=args.tag, desc=args.desc,
                           tid=args.tid, undo=args.undo, check=args.check, n=args.n,
                           mid=args.mid, at=args.at)
    except AdapterError as e:
        return fail(a.name, verb, e)
    except KeyboardInterrupt:
        return emit({"ok": False, "platform": a.name, "verb": verb,
                     "code": "ERROR", "error": "用户中断"}, 130)
    except Exception as e:
        if os.environ.get("VH_DEBUG"):
            traceback.print_exc()
        return emit({"ok": False, "platform": a.name, "verb": verb, "code": "ERROR",
                     "error": f"{e.__class__.__name__}: {e}",
                     "hint": "设置 VH_DEBUG=1 可打印堆栈"}, 1)

    return emit({"ok": True, "platform": a.name, "verb": verb,
                 "target": target, "data": data,
                 "elapsed_ms": int((time.time() - t0) * 1000)})


if __name__ == "__main__":
    sys.exit(main(sys.argv))

