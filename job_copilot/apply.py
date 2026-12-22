# -*- coding: utf-8 -*-
"""Job detail page: read activity + employer name, then click 'start chat' in-page."""
from __future__ import annotations

import json
import time

from . import filter as rules
from .cdp import Tab
from .search import Card

_INSPECT_JS = r"""
(async () => {
  const id = __ID__;
  const a = [...document.querySelectorAll('a[href*="/job_detail/"]')]
    .find(x => (x.getAttribute('href') || '').includes(id));
  if (!a) return {err: 'card gone'};
  a.click();
  await new Promise(r => setTimeout(r, 2800));
  const at = document.querySelector('[class*="active-time"]');
  const og = document.querySelector('.boss-online-tag');
  const activeText = at ? (at.innerText || '').trim() : (og ? (og.innerText || '').trim() : '');
  let firm = '';
  for (const s of ['[ka="job-detail-company"]', '.company-seg a', '[class*="company-name"]', '[class*="job-company"]', '.company-info']) {
    const el = document.querySelector(s);
    if (el && (el.innerText || '').trim()) { firm = (el.innerText || '').trim().slice(0, 40); break; }
  }
  const btn = [...document.querySelectorAll('a, button')]
    .find(el => String(el.className).includes('op-btn-chat'));
  if (!btn) return {err: 'no greet btn', active: activeText, firm};
  const label = (btn.innerText || '').trim();
  if (label.includes('继续')) return {skip: 'already contacted', active: activeText, firm};
  return {ready: true, active: activeText, firm};
})()
"""

_GREET_JS = r"""
(async () => {
  const btn = [...document.querySelectorAll('a, button')]
    .find(el => String(el.className).includes('op-btn-chat'));
  if (!btn) return {err: 'no btn'};
  btn.click();
  await new Promise(r => setTimeout(r, 2600));

  const done = () => {
    const d = [...document.querySelectorAll('[class*="dialog"], [class*="modal"]')]
      .filter(x => x.innerText && x.innerText.includes('已向BOSS发送消息'));
    if (d.length) {
      const stay = [...d[d.length - 1].querySelectorAll('a')]
        .find(x => (x.innerText || '').trim() === '留在此页');
      if (stay) stay.click();
      return true;
    }
    return false;
  };
  if (done()) return {ok: true};

  // quota reminder dialog: "还剩N次沟通机会" -> confirm to continue
  const notice = [...document.querySelectorAll('[class*="dialog"], [class*="modal"]')]
    .filter(x => /沟通机会/.test(x.innerText || ''));
  if (notice.length) {
    const t = notice[notice.length - 1].innerText.replace(/\s+/g, ' ');
    const m = t.match(/还剩\s*(\d+)\s*次/);
    const left = m ? parseInt(m[1]) : null;
    if (left === null || left === 0 || /用完|不足/.test(t)) return {err: 'quota: ' + t.slice(0, 60)};
    const ok2 = [...notice[notice.length - 1].querySelectorAll('a, button')]
      .find(b => /确定|知道了|继续/.test((b.innerText || '').trim()));
    if (ok2) ok2.click();
    await new Promise(r => setTimeout(r, 1800));
    if (done()) return {ok: true, left};
    const btn2 = [...document.querySelectorAll('a, button')]
      .find(el => String(el.className).includes('op-btn-chat'));
    if (btn2) { btn2.click(); await new Promise(r => setTimeout(r, 2600)); }
    if (done()) return {ok: true, left};
    return {err: 'after-confirm no send: ' + t.slice(0, 60), left};
  }

  // any other blocking dialog -> close it
  const anyDialog = [...document.querySelectorAll('[class*="dialog"], [class*="modal"]')]
    .filter(d => d.innerText && d.innerText.trim());
  if (anyDialog.length) {
    const last = anyDialog[anyDialog.length - 1];
    const close = [...last.querySelectorAll('a, button')]
      .find(x => /关闭|取消|留在此页|知道了/.test(x.innerText || ''));
    if (close) close.click();
    return {err: 'dialog: ' + last.innerText.slice(0, 60)};
  }
  return {ok: false};
})()
"""

_CLOSE_DETAIL_JS = r"""
(() => {
  const b = [...document.querySelectorAll('a, button')]
    .find(x => /返回|关闭/.test((x.innerText || '').trim()) && x.offsetParent);
  if (b) b.click();
  return 1;
})()
"""

_REREAD_ACTIVE_JS = r"""
(() => {
  const at = document.querySelector('[class*="active-time"]');
  if (at && at.innerText.trim()) return at.innerText.trim();
  const og = document.querySelector('.boss-online-tag');
  return og ? og.innerText.trim() : '';
})()
"""


def close_detail(tab: Tab) -> None:
    tab.ev_js(_CLOSE_DETAIL_JS)
    time.sleep(1.2)


def inspect_detail(tab: Tab, card: Card) -> dict:
    raw = tab.ev_js(_INSPECT_JS.replace("__ID__", json.dumps(card.id)), await_promise=True)
    return raw if isinstance(raw, dict) else {"err": "bad response"}


def click_greet(tab: Tab) -> dict:
    raw = tab.ev_js(_GREET_JS, await_promise=True)
    return raw if isinstance(raw, dict) else {"err": "bad response"}


def apply_card(tab: Tab, cfg: dict, card: Card, dedupe: rules.Dedupe, archive, log=print) -> str:
    """Try to apply to one card.

    Returns: 'applied' | 'skipped' | 'quota' (quota exhausted, stop the batch).
    """
    fresh_cfg = cfg["freshness"]
    bl = cfg.get("industry_blacklist") or {}
    out = cfg.get("outsource") or {}

    info = inspect_detail(tab, card)
    if info.get("skip"):
        log(f"  - {card.name[:20]}: already contacted")
        time.sleep(2)
        return "skipped"
    firm = info.get("firm") or ""

    # Second blacklist check against the employer's full name read on the detail page.
    # Some cards disguise outsourced/骑手/outsource posts with operations-style titles.
    if (rules.outsource_reason(firm, "", out.get("keywords", []), out.get("firms", []))
            or rules.industry_reason(firm, card.name, bl)):
        log(f"  ! {card.name[:22]} employer blocked: {firm[:24]}")
        close_detail(tab)
        return "skipped"
    if not info.get("ready"):
        log(f"  - {card.name[:20]}: {info.get('err')}")
        time.sleep(2)
        return "skipped"

    active = info.get("active") or ""
    if not active:
        time.sleep(1.8)
        active = tab.ev_js(_REREAD_ACTIVE_JS) or ""
    fresh = rules.is_fresh(active, fresh_cfg["max_active_days"], fresh_cfg.get("allow_online", True))
    if fresh is not True and not active and fresh_cfg.get("allow_online", True) and card.online:
        fresh = True
        active = "online (api fallback)"
    if fresh is not True:
        log(f"  ~ {card.name[:22]} active={active!r} -> skip")
        close_detail(tab)
        return "skipped"

    r2 = click_greet(tab)
    if r2.get("ok"):
        dedupe.mark(card.id, card.company, card.name, card.salary)
        archive.record(card, active)
        log(f"  OK {card.name[:24]} @ {card.company[:14]} {card.salary[:10]} [{active}]")
        return "applied"

    err = str(r2.get("err", ""))
    if err.startswith("quota") or ("after-confirm no send" in err and "沟通机会" in err):
        log("  ! platform quota reached, stopping batch")
        return "quota"
    log(f"  - {card.name[:20]}: {json.dumps(r2, ensure_ascii=False)[:90]}")
    time.sleep(2)
    return "skipped"
