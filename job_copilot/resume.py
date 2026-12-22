# -*- coding: utf-8 -*-
"""Accept an HR's "request attached resume" card, then pick a resume and send it.

Flow (all in-page clicks, no API writes):
  1. open the conversation (chat.open_conv)
  2. find a message box containing an attached-resume request
  3. click the "同意" control on the request card
  4. a picker dialog "请选择要发送的简历" opens -> click the matching row
  5. click "发送" and verify the conversation now shows a sent-resume marker
"""
from __future__ import annotations

import json
import re
import time

from . import chat
from .cdp import Tab


def _js_str_list(items: list[str]) -> str:
    return json.dumps(items, ensure_ascii=False)


def _box_find_js(keywords: list[str]) -> str:
    return f"""
      const kws = {_js_str_list(keywords)};
      const sels = ['.chat-conversation', '.message-list', '.job-box', '.dialog-record', '.chat-record'];
      let box = null;
      for (const s of sels) {{
        const el = document.querySelector(s);
        const txt = el ? (el.innerText || '') : '';
        if (el && kws.some(k => txt.includes(k))) {{ box = el; break; }}
      }}
    """


_FIND_CARD_JS = """
(() => {
__BOX__
  if (!box) return {agree: 0, err: 'no request card'};
  const cards = [...box.querySelectorAll('div,span,a,button')]
    .filter(e => e.offsetParent && (e.innerText || '').trim() === '同意');
  return {agree: cards.length};
})()
"""

_ACCEPT_JS = """
(async () => {
__BOX__
  if (!box) return {err: 'no box'};
  const cards = [...box.querySelectorAll('div,span,a,button')]
    .filter(e => e.offsetParent && (e.innerText || '').trim() === '同意');
  if (!cards.length) return {err: 'no agree control'};
  cards[cards.length - 1].click();
  await new Promise(r => setTimeout(r, 5000));
  const picker = [...document.querySelectorAll('div')].filter(d => {
    if (!(d.offsetParent || getComputedStyle(d).position === 'fixed')) return false;
    return /请选择要发送的简历/.test(d.innerText || '');
  });
  if (!picker.length) return {err: 'picker did not open'};
  const d = picker.sort((a, b) => b.querySelectorAll('*').length - a.querySelectorAll('*').length)[0];
  const match = __MATCH__;
  let rows = [...d.querySelectorAll('.list-item')].filter(e => e.offsetParent && /年/.test(e.innerText || ''));
  if (match) {
    const picked = rows.filter(e => (e.innerText || '').includes(match));
    if (picked.length) rows = picked;
  }
  if (!rows.length) return {err: 'no resume row'};
  for (let i = 0; i < 3; i++) {
    rows[0].click();
    await new Promise(r => setTimeout(r, 2200));
    const btns = [...d.querySelectorAll('button, a')]
      .filter(b => b.offsetParent && /发送/.test(b.innerText || '') && !b.classList.contains('disabled') && !b.disabled);
    if (btns.length) {
      btns[btns.length - 1].click();
      await new Promise(r => setTimeout(r, 3000));
      return {sent: true};
    }
  }
  return {err: 'send button disabled'};
})()
"""

_VERIFY_JS = """
(() => {
  const sels = ['.chat-conversation', '.message-list', '.job-box', '.dialog-record'];
  let box = null;
  for (const s of sels) { const el = document.querySelector(s); if (el && (el.innerText || '').length > 40) { box = el; break; } }
  const txt = box ? (box.innerText || '') : '';
  return {
    sent: /点击预览附件简历|您的附件简历|附件简历已发送|附件简历请求已发送|已发送/.test(txt),
    tail: txt.split('\\n').filter(x => x.trim()).slice(-4),
  };
})()
"""


def accept_resume_request(tab: Tab, cfg: dict, company: str) -> bool:
    if not chat.open_conv(tab, company):
        return False
    keywords = (cfg.get("resume") or {}).get("resume_confirm_keywords") or ["附件简历"]
    box_js = _box_find_js(keywords)

    r1 = tab.ev_js(_FIND_CARD_JS.replace("__BOX__", box_js))
    print(f"[{company}] resume card: {json.dumps(r1, ensure_ascii=False)}")
    if not (isinstance(r1, dict) and r1.get("agree")):
        return False

    match = (cfg.get("resume") or {}).get("picker_match") or ""
    js = _ACCEPT_JS.replace("__BOX__", box_js).replace("__MATCH__", json.dumps(match, ensure_ascii=False))
    r2 = tab.ev_js(js, await_promise=True, frames=3000)
    print(f"[{company}] accept+send: {json.dumps(r2, ensure_ascii=False)}")
    time.sleep(2.0)

    r3 = tab.ev_js(_VERIFY_JS)
    print(f"[{company}] verify: {json.dumps(r3, ensure_ascii=False)}")
    time.sleep(1.5)
    return isinstance(r2, dict) and bool(r2.get("sent"))


def has_resume_request(text: str) -> bool:
    return bool(re.search(r"我想要一份您的附件简历|是否同意|请求.*简历", text or ""))
