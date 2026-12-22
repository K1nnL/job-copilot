# -*- coding: utf-8 -*-
"""Search-results page: navigate, parse job cards, prefetch online flags, pre-filter."""
from __future__ import annotations

import json
import time
import urllib.parse
from dataclasses import dataclass, field

from . import filter as rules
from .cdp import Tab


@dataclass
class Card:
    id: str
    name: str
    salary: str
    company: str
    card_text: str
    online: bool = False


@dataclass
class ScanResult:
    todo: list[Card] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)
    reasons: list[tuple[str, str, str]] = field(default_factory=list)

    def skip(self, key: str) -> None:
        self.skipped[key] = self.skipped.get(key, 0) + 1


def search_url(cfg: dict, query: str, page: int) -> str:
    site = cfg["site"]
    q = urllib.parse.quote(query)
    base = f"{site['base_url']}{site['job_list_path']}?query={q}&city={site['city_code']}"
    return base + (f"&page={page}" if page > 1 else "")


def dismiss_stay_dialog(tab: Tab) -> None:
    """Some dialogs show '留在此页' (stay on page); click it if present."""
    tab.ev_js(
        """(() => {
          const b = [...document.querySelectorAll('a,button')]
            .find(x => (x.innerText || '').trim() === '留在此页');
          if (b) b.click();
          return 1;
        })()"""
    )


def read_cards(tab: Tab) -> list[Card]:
    """Extract job cards from the current search results page."""
    rows = tab.ev_js(
        """(() => {
          const out = [];
          document.querySelectorAll('a[href*="/job_detail/"]').forEach(a => {
            const href = a.getAttribute('href') || '';
            const m = href.match(/job_detail\\/([a-zA-Z0-9_~-]+)\\.html/);
            if (!m || out.find(x => x.id === m[1])) return;
            let card = a;
            for (let i = 0; i < 4 && card.parentElement; i++) card = card.parentElement;
            const nameEl = card.querySelector('[class*="job-name"], .job-name');
            const salEl = card.querySelector('[class*="salary"], .salary');
            const compEl = card.querySelector('[ka*="company"], [class*="company-name"], .company-name, [class*="brand"]');
            out.push({
              id: m[1],
              name: nameEl ? nameEl.textContent.trim() : '',
              salary: salEl ? salEl.textContent.trim() : '',
              company: compEl ? compEl.textContent.trim() : '',
              cardText: card.innerText.replace(/\\s+/g, ' ').slice(0, 200),
            });
          });
          return out;
        })()"""
    )
    if not isinstance(rows, list):
        return []
    return [Card(id=r["id"], name=r["name"], salary=r["salary"], company=r["company"],
                 card_text=r.get("cardText", "")) for r in rows]


def prefetch_online(tab: Tab, cfg: dict, query: str, page: int) -> dict[str, bool]:
    """Read-only in-page fetch of the list API to learn which HRs are online right now."""
    site = cfg["site"]
    params = f"query={urllib.parse.quote(query)}&city={site['city_code']}&page={page}"
    data = tab.ev_js(
        f"""(async () => {{
          try {{
            const r = await fetch({json.dumps(site['list_api'])} + '?{params}', {{credentials: 'include'}});
            const j = await r.json();
            if (!j || j.code !== 0) return {{err: 'code ' + (j ? j.code : 'null')}};
            const m = {{}};
            (((j.zpData || {{}}).jobList) || []).forEach(x => {{ if (x.encryptJobId) m[x.encryptJobId] = !!x.bossOnline; }});
            return {{map: m}};
          }} catch (e) {{ return {{err: String(e).slice(0, 80)}}; }}
        }})()""",
        await_promise=True,
    )
    if isinstance(data, dict) and data.get("map"):
        return data["map"]
    return {}


def scan_page(tab: Tab, cfg: dict, query: str, page: int, dedupe: rules.Dedupe) -> ScanResult:
    """Navigate to one search page and return the cards that pass the local rules."""
    res = ScanResult()
    tab.navigate(search_url(cfg, query, page), settle=float(cfg["search"]["page_settle_seconds"]))
    dismiss_stay_dialog(tab)
    cards = read_cards(tab)

    bl = cfg.get("industry_blacklist") or {}
    for c in cards:
        if c.id in dedupe.applied_ids:
            res.skip("already")
            continue
        ok, why = rules.in_scope(c.name, cfg["title_include"], cfg["title_exclude"])
        if not ok:
            res.skip("title")
            continue
        reason = rules.industry_reason(c.company, c.name, bl)
        if reason:
            res.skip("industry")
            res.reasons.append((c.name, c.company, f"industry:{reason}"))
            continue
        if not rules.is_good_salary(c.salary, cfg["salary"]["min_k"]):
            res.skip("salary")
            continue
        out = cfg.get("outsource") or {}
        if rules.outsource_reason(c.company, c.card_text, out.get("keywords", []), out.get("firms", [])):
            res.skip("outsource")
            continue
        if dedupe.is_dup(c.company, c.name, c.salary):
            res.skip("dedupe")
            continue
        res.todo.append(c)

    online = prefetch_online(tab, cfg, query, page)
    if online:
        for c in res.todo:
            c.online = bool(online.get(c.id))
        res.todo.sort(key=lambda c: 0 if c.online else 1)
    return res


def scan(tab: Tab, cfg: dict, dedupe: rules.Dedupe, log=print) -> list[tuple[str, int, ScanResult]]:
    """Scan all configured queries × pages and return per-page results."""
    out = []
    for q in cfg["search"]["queries"]:
        for p in cfg["search"]["pages"]:
            r = scan_page(tab, cfg, q, p, dedupe)
            out.append((q, p, r))
            log(f"[{q}·p{p}] cards={len(r.todo)} skipped={r.skipped}")
            for name, comp, why in r.reasons:
                log(f"   - skip {name[:24]} @ {comp[:16]} ({why})")
    return out
