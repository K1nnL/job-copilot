# -*- coding: utf-8 -*-
"""Classify an HR message into actionable categories (rule-based, no network).

Used to decide WHICH conversations deserve a reply, and to hint the reply style.
Deeper strategy (one or two sentences, colloquial, no lists, never repeat what was
already said) lives in references/reply-strategies.md.
"""
from __future__ import annotations

import re

# order matters: more specific categories first
CATEGORIES = [
    "reject",
    "resume_request",
    "contact_exchange",
    "interview",
    "info_request",
    "question",
    "greeting",
    "system",
    "other",
]

DEFAULT_PATTERNS = {
    "reject": [
        "不太合适", "不合适", "不匹配", "不完全匹配", "不符合", "暂不符合", "不相符", "不适合",
        "不满足", "很遗憾", "遗憾", "人才库", "祝您", "祝早日", "祝求职", "祝你早日", "再合作",
        "不能与您共事", "抱歉", "感谢关注", "感谢您对我们公司的认可",
    ],
    "resume_request": ["附件简历", "想要一份", "是否同意", "请求简历", "发份简历", "发一下简历"],
    "contact_exchange": ["微信", "手机号", "电话号码", "联系方式", "电话是多少", "加个", "钉钉", "飞书"],
    "interview": ["面试", "约面", "线下面", "线上面", "到岗", "入职", "报道", "报到", "面试官", "聊聊时间", "什么时间方便", "地址"],
    "info_request": ["作品集", "案例", "账号链接", "主页链接", "过往作品", "发我看看", "发一下作品"],
    "question": ["？", "?", "请问", "怎么", "如何", "多少", "哪些", "是否", "能不能", "有没有", "？”"],
    "greeting": ["你好", "您好", "在吗", "可以聊一聊", "可以聊聊", "感兴趣", "看下简历", "看看吧", "方便沟通", "嗨"],
    "system": ["自动回复", "机器人", "系统消息", "已读", "设置为", "自动发送", "亲爱的求职者"],
}

_QUESTION_START = re.compile(r"^(请问|您|你|有|能|是否|怎么|如何|为什么|哪|多少|几)")


def _hit(text: str, words: list[str]) -> bool:
    low = text.lower()
    return any(w.lower() in low for w in words if w)


def classify(msg: str, custom: dict | None = None) -> dict:
    """Return {category, reason, needs_reply}.

    needs_reply is False for reject/system/other-empty; True for anything a human
    would expect an answer to. `resume_request` needs a click-flow reply programmatically
    (see resume.accept_resume_request).
    """
    text = (msg or "").strip()
    if not text:
        return {"category": "system", "reason": "empty message (card/emote)", "needs_reply": False}
    pats = dict(DEFAULT_PATTERNS)
    for k, v in (custom or {}).items():
        if isinstance(v, list) and v:
            pats[k] = list(dict.fromkeys(pats.get(k, []) + v))

    for cat in CATEGORIES:
        words = pats.get(cat)
        if not words:
            continue
        if cat == "question":
            if _hit(text, [w for w in words if w not in ("？", "?")]) or text.endswith("?") or text.endswith("？"):
                return {"category": "question", "reason": "contains a question", "needs_reply": True}
            continue
        if cat == "greeting":
            # greeting only when it is short; a polite opener followed by a real
            # question is already classified as question above.
            if _hit(text, words) and len(text) <= 60:
                return {"category": "greeting", "reason": "short greeting", "needs_reply": True}
            continue
        if _hit(text, words):
            return {
                "category": cat,
                "reason": f"matched {cat}",
                "needs_reply": cat not in ("reject", "system"),
            }

    if "打扰" in text or text.startswith("在") and len(text) <= 20:
        return {"category": "greeting", "reason": "short ping", "needs_reply": True}
    return {"category": "other", "reason": "no rule matched", "needs_reply": True}


def summarize(message_items: list[dict]) -> dict:
    """Classify the latest non-mine message in a conversation dump."""
    last_hr = None
    for item in message_items:
        if item.get("mine"):
            continue
        if (item.get("text") or "").strip():
            last_hr = item
    if not last_hr:
        return {"category": "none", "reason": "no HR message", "needs_reply": False, "text": ""}
    info = classify(last_hr.get("text", ""))
    info["text"] = last_hr.get("text", "")
    return info
