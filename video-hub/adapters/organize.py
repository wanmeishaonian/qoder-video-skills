#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapters/organize.py —— 整理引擎（纯规则、零依赖、零成本、可复现）。

"收集"是把东西拿回来；"整理"是把东西变成以后能用的形状。这里做五件事：

1. clean      : 去 emoji / 去 URL / 抽 #话题 / 去营销话术 / 压空行 / 去重句
2. keypoints  : 句子打分抽 3~6 条要点（数字、因果、转折、结论优先）
3. quotes     : 抽金句（短、有情绪或对比）
4. structure  : 按短剧视角识别 钩子 / 冲突 / 反转 / 落点
5. tag        : 关键词词典打类目标签

不做的事：不调用大模型、不臆造内容。原文照抄进 Markdown 的"原文"段，
上面几层只是"可读的索引"，你要用 AI 再加工时把 llm_brief 一起给它。
"""

from __future__ import annotations

import hashlib
import re

# ---------------------------------------------------------------- 清洗

EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF"
    "\U0000FE0F\U0000200D\U00002190-\U000021FF\U00002B00-\U00002BFF]+")
URL = re.compile(r"https?://[^\s\u4e00-\u9fff]+")
TOPIC = re.compile(r"#([^\s#\[\]【】]{1,30})(?:\[话题\])?#?")
AT = re.compile(r"@[^\s@]{1,20}")
MARKETING = re.compile(
    r"(点赞|点个赞|关注我|点关注|加关注|收藏起来|转发给|评论区|评论区见|私信|"
    r"扫码|长按识别|点击左下角|更多精彩|下期见|记得三连|求关注|双击屏幕|"
    r"公众号|微信搜索|商务合作|侵删|图源网络)")
SPACE_BLOCK = re.compile(r"[ \t\u3000]{2,}")

MD_FENCE = re.compile(r"```.*?```", re.S)
MD_IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
MD_HTML = re.compile(r"<[^>]+>")
MD_HEAD = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
MD_LIST = re.compile(r"^\s{0,3}[-*+>]\s+", re.M)
MD_NUM = re.compile(r"^\s{0,3}\d+[.)]\s+", re.M)
MD_TABLE = re.compile(r"^\s*\|.*\|\s*$", re.M)
MD_RULE = re.compile(r"^\s*([-*_]\s*){3,}$", re.M)
MD_BADGE = re.compile(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)")


def strip_markdown(s: str) -> str:
    """把 Markdown/HTML 文档压成"人话"，否则要点会抽到标题和代码行。"""
    if not s:
        return ""
    s = MD_FENCE.sub(" ", s)
    s = MD_BADGE.sub(" ", s)
    s = MD_IMG.sub(" ", s)
    s = MD_LINK.sub(r"\1", s)
    s = MD_HTML.sub(" ", s)
    s = MD_TABLE.sub(" ", s)
    s = MD_RULE.sub(" ", s)
    s = MD_HEAD.sub("", s)
    s = MD_LIST.sub("", s)
    s = MD_NUM.sub("", s)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"[*_]{2,}", "", s)
    return s



def clean_text(raw: str) -> tuple[str, list[str]]:
    """返回 (清洗后正文, 抽出来的话题标签)。"""
    if not raw:
        return "", []
    tags: list[str] = []
    raw = strip_markdown(raw)

    def _tag(m):
        t = m.group(1).strip("，。,.、 ")
        if 1 <= len(t) <= 20:
            tags.append(t)
        return " "

    s = URL.sub(" ", raw)
    s = TOPIC.sub(_tag, s)
    s = AT.sub(" ", s)
    s = EMOJI.sub("", s)
    for full, half in (("，", "，"), ("！", "！"), ("？", "？")):
        s = s.replace(full, half)
    lines = []
    for ln in s.splitlines():
        ln = SPACE_BLOCK.sub(" ", ln).strip()
        if not ln:
            lines.append("")
            continue
        if MARKETING.search(ln) and len(ln) < 40:
            continue          # 整行都是话术，丢掉
        lines.append(ln)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    # 去重复行（同一句被平台重复贴两次很常见）
    seen, uniq = set(), []
    for ln in text.splitlines():
        key = ln.strip()
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        uniq.append(ln)
    text = "\n".join(uniq)

    # 话题去重且保序
    out_tags, s2 = [], set()
    for t in tags:
        if t not in s2:
            s2.add(t)
            out_tags.append(t)
    return text, out_tags


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;])|\n+", text or "")
    return [p.strip() for p in parts if len(p.strip()) >= 6]


# ---------------------------------------------------------------- 要点

CAUSE = ("因为", "所以", "于是", "结果", "导致", "之所以", "原因是", "意味着")
TURN = ("但是", "但", "然而", "却", "没想到", "居然", "反而", "其实", "原来")
CONC = ("总之", "结论", "建议", "记住", "一定要", "千万别", "核心是", "关键是", "第一步")
NUM = re.compile(r"\d")


def _bigrams(s: str) -> set[str]:
    s = re.sub(r"[\s，。！？、,.!?；;：:\"'“”‘’()（）]", "", s)
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 2 else {s}


def _sim(a: str, b: str) -> float:
    A, B = _bigrams(a), _bigrams(b)
    if not A or not B:
        return 0.0
    return len(A & B) / len(A | B)


def keypoints(text: str, n: int = 5) -> list[str]:
    cands = []
    for i, s in enumerate(sentences(text)):
        ln = len(s)
        if ln < 10 or ln > 120:
            continue
        score = 0.0
        if any(w in s for w in CONC):
            score += 3.0
        if any(w in s for w in CAUSE):
            score += 2.0
        if any(w in s for w in TURN):
            score += 2.0
        if NUM.search(s):
            score += 1.2
        if 15 <= ln <= 70:
            score += 1.0
        if i < 6:
            score += 0.8
        if s.endswith(("？", "?")):
            score += 0.4
        cands.append((score, i, s))
    cands.sort(key=lambda x: (-x[0], x[1]))
    picked: list[tuple[int, str]] = []
    for score, idx, s in cands:
        if len(picked) >= n:
            break
        if any(_sim(s, p[1]) > 0.55 for p in picked):
            continue
        picked.append((idx, s))
    picked.sort()
    return [p[1] for p in picked]


def quotes(text: str, n: int = 3) -> list[str]:
    out = []
    for s in sentences(text):
        s = s.strip("，。；、 ")
        if not (6 <= len(s) <= 30):
            continue
        strong = any(w in s for w in ("！", "？", "却", "原来", "其实", "一定要", "别", "最"))
        if strong or NUM.search(s):
            if all(_sim(s, o) <= 0.5 for o in out):
                out.append(s)
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------- 结构

HOOK_SIG = ("你", "为什么", "怎么", "居然", "竟然", "千万别", "一定", "？", "?", "有一天", "上次")
CONFLICT_SIG = ("但是", "可是", "却", "反而", "吵", "冲突", "拒绝", "生气", "翻脸", "对不上")
TWIST_SIG = ("原来", "其实", "真相", "没想到", "结果", "最后发现", "反转", "才知道")
END_SIG = ("所以", "总之", "记住", "建议", "从此", "后来", "终于", "这辈子")


def structure(text: str) -> dict:
    ss = sentences(text)
    if not ss:
        return {}
    head, tail = " ".join(ss[:3]), " ".join(ss[-3:])
    body = text

    def hit(sig, where):
        return [w for w in sig if w in where]

    h = hit(HOOK_SIG, head)
    c = hit(CONFLICT_SIG, body)
    t = hit(TWIST_SIG, body)
    e = hit(END_SIG, tail)
    return {
        "钩子": {"有": bool(h), "信号": h[:4], "首句": ss[0][:80]},
        "冲突": {"有": bool(c), "信号": c[:4]},
        "反转": {"有": bool(t), "信号": t[:4]},
        "落点": {"有": bool(e), "信号": e[:4], "末句": ss[-1][:80]},
        "句数": len(ss),
        "字数": len(text),
    }


# ---------------------------------------------------------------- 标签

CATS: dict[str, tuple[str, ...]] = {
    "情感": ("分手", "恋爱", "结婚", "离婚", "老公", "老婆", "婆媳", "彩礼", "相亲", "暗恋", "前任"),
    "家庭": ("孩子", "妈妈", "爸爸", "婆婆", "父母", "带娃", "育儿", "月子", "原生家庭"),
    "职场": ("老板", "同事", "面试", "辞职", "加班", "裁员", "副业", "创业", "客户", "甲方"),
    "悬疑": ("凶手", "真相", "失踪", "警察", "线索", "密室", "监控", "尸体", "报案"),
    "爽文": ("逆袭", "打脸", "复仇", "翻身", "扮猪", "马甲", "总裁", "豪门", "重生"),
    "美食": ("好吃", "味道", "餐厅", "小吃", "火锅", "烧烤", "探店", "菜谱", "做法", "食材"),
    "旅行": ("打卡", "景区", "民宿", "自驾", "攻略", "机票", "酒店", "citywalk"),
    "知识": ("原理", "教程", "步骤", "方法", "技巧", "拆解", "科普", "为什么", "如何"),
    "AI": ("ai", "comfyui", "大模型", "提示词", "生成", "工作流", "agent", "智能体", "sora", "seedance"),
    "带货": ("链接", "价格", "优惠", "下单", "开箱", "测评", "同款", "福利", "库存"),
    "宠物": ("猫", "狗", "铲屎", "布偶", "柯基", "田园犬"),
    "健康": ("减肥", "健身", "作息", "睡眠", "养生", "体检", "医院", "医生"),
}


def tag(text: str, extra: list[str] | None = None, limit: int = 6) -> list[str]:
    low = (text or "").lower()
    hits = []
    need = 2 if len(low) > 400 else 1     # 长文要求命中 2 个词，避免一个"猫"就贴上"宠物"
    for cat, words in CATS.items():
        n = sum(1 for w in words if w in low)
        if n >= need:
            hits.append((n, cat))
    hits.sort(reverse=True)
    out = [c for n, c in hits][:limit]
    for e in (extra or []):
        if e and e not in out:
            out.append(e)
    return out[:limit]


# ---------------------------------------------------------------- 指纹

def fingerprint(platform: str, ident: str, text: str) -> str:
    key = f"{platform}|{ident}|{(text or '')[:300]}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- 渲染

def render(meta: dict, data: dict) -> str:
    """把整理结果渲染成一份可直接阅读的 Markdown。"""
    st = data.get("structure") or {}
    lines = [
        "---",
        f"title: \"{(meta.get('title') or '无标题').replace(chr(34), '')}\"",
        f"platform: {meta.get('platform')}",
        f"source: {meta.get('url')}",
        f"author: \"{(meta.get('author') or '')}\"",
        f"collected: {meta.get('date')}",
        f"fingerprint: {meta.get('fingerprint')}",
        f"tags: [{', '.join(data.get('tags') or [])}]",
        "---",
        "",
        f"# {meta.get('title') or '无标题'}",
        "",
        f"> 来源：{meta.get('platform')}｜{meta.get('author') or '未知作者'}"
        f"｜{meta.get('date')}｜{meta.get('stats') or ''}",
        "",
        "## 一句话",
        "",
        (data.get("one_line") or "").strip() or "（原文信息不足，见下方要点）",
        "",
        "## 要点",
        "",
    ]
    for i, k in enumerate(data.get("keypoints") or [], 1):
        lines.append(f"{i}. {k}")
    if not data.get("keypoints"):
        lines.append("- （未抽出要点，多为纯画面内容）")

    if data.get("quotes"):
        lines += ["", "## 金句", ""]
        for q in data["quotes"]:
            lines.append(f"- 「{q}」")

    if st:
        lines += ["", "## 结构（短剧视角）", "",
                  "| 环节 | 有 | 信号 |", "|---|---|---|"]
        for k in ("钩子", "冲突", "反转", "落点"):
            v = st.get(k) or {}
            lines.append(f"| {k} | {'✅' if v.get('有') else '—'} | "
                         f"{'、'.join(v.get('信号') or [])} |")
        if st.get("钩子", {}).get("首句"):
            lines += ["", f"- 开头：{st['钩子']['首句']}"]
        if st.get("落点", {}).get("末句"):
            lines.append(f"- 结尾：{st['落点']['末句']}")

    lines += ["", "## 原文", "", data.get("text") or "（无正文）", ""]
    if data.get("llm_brief"):
        lines += ["## 给 AI 的加工提示", "", data["llm_brief"], ""]
    return "\n".join(lines)


def one_line(text: str, kp: list[str]) -> str:
    if kp:
        return kp[0]
    ss = sentences(text)
    return ss[0][:120] if ss else ""
