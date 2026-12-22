# -*- coding: utf-8 -*-
"""Pure rules: salary gate, freshness, dedupe, keyword/industry blacklists.

No I/O except reading/writing the applied store dict (kept in archive.py).
"""
from __future__ import annotations

import re


def _has(text: str, words: list[str]) -> bool:
    if not text or not words:
        return False
    low = text.lower()
    return any(w.lower() in low for w in words if w)


def _has_any(text: str, words: list[str]) -> bool:
    return any(w in text for w in words if w)


# --- salary ---------------------------------------------------------------

def decode_glyph_digits(text: str) -> str:
    """Some list pages return digits as private-use glyphs (U+E031..U+E03A -> 0..9).

    Without this, "12-18K" reads as empty and the salary gate silently passes.
    """
    if not text:
        return ""
    return "".join(str(ord(ch) - 0xE031) if 0xE031 <= ord(ch) <= 0xE03A else ch for ch in text)


def is_good_salary(salary: str, min_k: float) -> bool:
    """Accept if the lower bound is >= min_k; reject per-day/hour/commission-only pay."""
    raw = decode_glyph_digits((salary or "").strip())
    if not raw:
        return True  # unknown on the card; detail page / other gates still apply
    if "元/天" in raw or "元/时" in raw or "元/月" in raw or "底薪+提成" in raw or "底薪＋提成" in raw:
        # e.g. "500-1000元/月" or "150-200元/天" is never a 12K+ full-time role
        if "元/天" in raw or "元/时" in raw:
            return False
        m = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*元", raw)
        if m and float(m.group(2)) < 30000:
            return False
    m = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*K", raw) or re.search(
        r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*k", raw
    )
    if m:
        return float(m.group(1)) >= float(min_k)
    m = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*万", raw)
    if m:
        return float(m.group(1)) * 10 >= float(min_k)
    m = re.search(r"(\d+)\s*-\s*(\d+)\s*元", raw)
    if m:
        return float(m.group(1)) >= float(min_k) * 1000
    return True


# --- freshness ------------------------------------------------------------

def is_fresh(active_text: str, max_days: int = 3, allow_online: bool = True) -> bool | None:
    """True=fresh, False=stale, None=could not read (caller may retry/fallback)."""
    t = (active_text or "").strip()
    if not t:
        return None
    if allow_online and ("在线" in t or "online" in t.lower()):
        return True
    if re.search(r"刚刚|分钟|小时|今日|今天|昨日|昨天|刚刚活跃", t):
        return True
    m = re.search(r"(\d+)\s*(?:天|日内|日)", t)
    if m:
        return int(m.group(1)) <= max_days
    # weekly/monthly buckets
    if re.search(r"本周|周内|本周活跃", t):
        return max_days >= 7
    if re.search(r"本月|月内|本月活跃", t):
        return False
    # absolute dates are stale for a "latest only" policy
    if re.search(r"\d{4}[./-]\d{1,2}", t):
        return False
    # vague markers that are not recent
    if re.search(r"月内|半年|年内|长期", t):
        return False
    return None


# --- keyword gates --------------------------------------------------------

def in_scope(title: str, include: list[str], exclude: list[str]) -> tuple[bool, str]:
    if not title:
        return False, "empty title"
    if _has_any(title, exclude):
        return False, "title excluded"
    if not _has_any(title, include):
        return False, "title out of scope"
    return True, ""


def industry_reason(company: str, title: str, blacklist: dict) -> str:
    """Check industry blacklists against the COMPANY NAME only (never the title).

    Titles often mention the industry of a product you'd operate (e.g. "抖音运营"),
    which is not a reason to exclude. The company name is what identifies an employer.
    """
    comp = (company or "").strip()
    if not comp:
        return ""
    for bucket in ("ecommerce", "finance", "big_firms"):
        words = blacklist.get(bucket) or []
        if _has(comp, words):
            return bucket
    return ""


def outsource_reason(company: str, extra_text: str, keywords: list[str], firms: list[str]) -> str:
    if _has_any((company or "") + " " + (extra_text or ""), keywords or []):
        return "outsource-keyword"
    if _has(company or "", firms or []):
        return "outsource-firm"
    return ""


# --- dedupe store ---------------------------------------------------------

class Dedupe:
    """Remember (company, title) pairs, (title, salary) pairs and per-company counts."""

    def __init__(self, records: dict, max_per_company: int = 2):
        self.pairs: set[tuple[str, str]] = set()
        self.title_salary: set[tuple[str, str]] = set()
        self.company_count: dict[str, int] = {}
        self.applied_ids: set[str] = set()
        self.max_per_company = max_per_company
        for jid, v in (records or {}).items():
            co = (v.get("company") or "").strip()[:30]
            ti = (v.get("title") or "").strip()[:30]
            sa = (v.get("salary") or "").strip()[:15]
            if co:
                self.pairs.add((co, ti))
                self.company_count[co] = self.company_count.get(co, 0) + 1
            if ti:
                self.title_salary.add((ti, sa))
            if v.get("status") == "applied":
                self.applied_ids.add(str(jid))

    def is_dup(self, company: str, title: str, salary: str) -> bool:
        co = (company or "").strip()[:30]
        ti = (title or "").strip()[:30]
        sa = (salary or "").strip()[:15]
        if co and (co, ti) in self.pairs:
            return True
        if (ti, sa) in self.title_salary:
            return True
        if co and self.company_count.get(co, 0) >= self.max_per_company:
            return True
        return False

    def mark(self, job_id: str, company: str, title: str, salary: str) -> None:
        co = (company or "").strip()[:30]
        ti = (title or "").strip()[:30]
        sa = (salary or "").strip()[:15]
        if co:
            self.pairs.add((co, ti))
            self.company_count[co] = self.company_count.get(co, 0) + 1
        self.title_salary.add((ti, sa))
        self.applied_ids.add(str(job_id))
