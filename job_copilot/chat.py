# -*- coding: utf-8 -*-
"""Chat page: locate a conversation in a virtual list, read full text, send text."""
from __future__ import annotations

import json
import re
import time

from .cdp import Tab

# The left conversation list is virtualized: only visible rows exist in the DOM.
# Scroll it in steps, dispatch 'scroll', and look for the company name each step.
_OPEN_CONV_JS = r"""
(async () => {
  const sc = document.querySelector('.user-list-content');
  if (!sc) return {err: 'no conversation list'};
  const name = __NAME__;
  let hit = null;
  const maxPos = Math.min(sc.scrollHeight + 800, 20000);
  for (let round = 0; round < 3 && !hit; round++) {
    sc.scrollTop = 0;
    await new Promise(r => setTimeout(r, 300));
    for (let pos = 0; pos <= maxPos; pos += 400) {
      sc.scrollTop = pos;
      sc.dispatchEvent(new Event('scroll', {bubbles: true}));
      await new Promise(r => setTimeout(r, 220));
      hit = [...document.querySelectorAll('.friend-content-warp')]
        .find(el => (el.textContent || '').includes(name));
      if (hit) break;
    }
  }
  if (!hit) return {err: 'conversation not found'};
  hit.click();
  const inner = hit.querySelector('.friend-content');
  if (inner) inner.dispatchEvent(new MouseEvent('click', {bubbles: true}));
  await new Promise(r => setTimeout(r, 2800));
  return {ok: true};
})()
"""

_READ_CONV_JS = r"""
(() => {
  const sels = ['.chat-conversation', '.message-list', '.job-box', '.dialog-record', '.chat-record'];
  let box = null;
  for (const s of sels) {
    const el = document.querySelector(s);
    if (el && (el.innerText || '').length > 20) { box = el; break; }
  }
  if (!box) return {err: 'no message box'};
  const items = [...box.querySelectorAll('.message-item')].map(li => {
    const timeEl = li.querySelector('.time');
    const mine = /message-me|item-myself|right/.test(String(li.className));
    return {
      time: timeEl ? timeEl.innerText.trim() : '',
      mine,
      text: (li.innerText || '').replace(/\s+/g, ' ').trim(),
    };
  });
  const lines = (box.innerText || '').split('\n').map(x => x.trim()).filter(Boolean);
  return {
    header: lines.slice(0, 4).join(' | '),
    n: items.length,
    messages: items.length ? items : lines.map(x => ({time: '', mine: false, text: x})),
    text: box.innerText || '',
  };
})()
"""

_SEND_TEXT_JS = r"""
(async () => {
  const input = document.querySelector('.chat-input');
  if (!input) return {err: 'no input'};
  input.focus();
  input.innerHTML = '';
  const text = __TEXT__;
  // innerHTML / appendChild would send literal <p> tags; execCommand inserts plain text.
  document.execCommand('insertText', false, text);
  input.dispatchEvent(new InputEvent('input', {bubbles: true, cancelable: true, inputType: 'insertText', data: text}));
  await new Promise(r => setTimeout(r, 800));
  const btn = [...document.querySelectorAll('button.btn-send')]
    .find(b => b.offsetParent && !b.disabled);
  if (!btn) return {err: 'send button disabled or missing'};
  btn.click();
  await new Promise(r => setTimeout(r, 2500));
  return {ok: true};
})()
"""


def open_conv(tab: Tab, company: str, verify: bool = True) -> bool:
    """Scroll the conversation list, open the one whose row contains `company`."""
    r = tab.ev_js(_OPEN_CONV_JS.replace("__NAME__", json.dumps(company, ensure_ascii=False)),
                  await_promise=True, frames=3000)
    if not (isinstance(r, dict) and r.get("ok")):
        print(f"[{company}] open failed: {r}")
        return False
    if not verify:
        return True
    # Virtual list: verify the header actually shows this company before sending
    # anything (a mis-click once sent a resume to the wrong HR).
    header = tab.ev_js(
        """(() => {
          const sels = ['.chat-conversation', '.message-list', '.job-box', '.dialog-record'];
          for (const s of sels) {
            const el = document.querySelector(s);
            if (el && (el.innerText || '').length > 40) return (el.innerText || '').slice(0, 300);
          }
          return '';
        })()"""
    ) or ""
    ok = company in header
    print(f"[{company}] header check {'PASS' if ok else 'FAIL'}: {header[:60]!r}")
    return ok


def read_conv(tab: Tab) -> dict:
    r = tab.ev_js(_READ_CONV_JS)
    return r if isinstance(r, dict) else {"err": "bad response"}


def send_text(tab: Tab, company: str, text: str) -> bool:
    if not open_conv(tab, company):
        return False
    r = tab.ev_js(_SEND_TEXT_JS.replace("__TEXT__", json.dumps(text, ensure_ascii=False)),
                  await_promise=True)
    print(f"[{company}] send: {r}")
    time.sleep(1.5)
    return isinstance(r, dict) and bool(r.get("ok"))


def list_friends(tab: Tab, cfg: dict, max_pages: int = 3) -> list[dict]:
    """Read the friend/conversation list through an in-page GET (read-only)."""
    site = cfg["site"]
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        params = f"page={page}&pageSize=50"
        data = tab.ev_js(
            f"""(async () => {{
              try {{
                const r = await fetch({json.dumps(site['friend_api'])} + '?{params}', {{credentials: 'include'}});
                const j = await r.json();
                return j;
              }} catch (e) {{ return {{code: -1, msg: String(e).slice(0, 100)}}; }}
            }})()""",
            await_promise=True,
        )
        result = ((data or {}).get("zpData") or {}).get("result") if isinstance(data, dict) else None
        if not result:
            break
        out.extend(result)
    return out


def fetch_self_id(tab: Tab, cfg: dict) -> int:
    """Return your own user id (used to tell 'last message is mine' apart).

    Only the numeric id is read; nothing else from the profile is stored.
    """
    path = (cfg.get("site") or {}).get("userinfo_api") or "/wapi/zpuser/wap/getUserInfo.json"
    data = tab.ev_js(
        f"""(async () => {{
          try {{
            const r = await fetch({json.dumps(path)}, {{credentials: 'include'}});
            const j = await r.json();
            return {{id: (((j || {{}}).zpData || {{}}).userId) || 0}};
          }} catch (e) {{ return {{id: 0, err: String(e).slice(0, 80)}}; }}
        }})()""",
        await_promise=True,
    )
    try:
        return int((data or {}).get("id") or 0)
    except Exception:  # noqa: BLE001
        return 0


def pending_replies(friends: list[dict], cfg: dict, my_id: int | None = None) -> list[dict]:
    """Keep conversations whose last message is from HR and is not a rejection/junk."""
    reply = cfg.get("reply") or {}
    my = my_id or int(reply.get("my_self_id") or 0)
    reject = reply.get("reject_keywords") or []
    junk = reply.get("junk_keywords") or []

    def any_kw(msg: str, kws: list[str]) -> bool:
        return any(k in msg for k in kws if k)

    todo = []
    for f in friends:
        info = f.get("lastMessageInfo") or {}
        sender = int(info.get("fromId") or 0)
        if not sender:
            continue
        if my and sender == my:
            continue  # last message is mine -> already handled
        msg = (f.get("lastMsg") or "").replace("&rarr;", "→").replace("&nbsp;", " ").strip()
        brand = (f.get("brandName") or "").strip()
        if any_kw(msg, reject) or any_kw(msg + brand, junk):
            continue
        if ".pdf" in msg or "附件简历" in msg:
            continue
        todo.append({"hr": f.get("name"), "company": brand, "msg": msg[:200], "time": f.get("lastTime", "")})
    return todo
