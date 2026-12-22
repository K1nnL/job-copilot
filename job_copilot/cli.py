# -*- coding: utf-8 -*-
"""Command line entry: scan / apply / replies / read / send / resume."""
from __future__ import annotations

import argparse
import json
import random
import sys
import time

from . import apply as apply_mod
from . import chat, classify, filter as rules, resume, search
from .archive import Archive
from .cdp import CDPError, Tab, find_tab, list_tabs
from .config import load_config


def _ensure_utf8() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass


def _debug_url(cfg: dict, override: int | None) -> str:
    port = override or int(cfg["browser"]["debug_port"])
    return f"http://127.0.0.1:{port}"


def _attach(cfg: dict, debug: str, kind: str) -> Tab:
    site = cfg["site"]
    if kind == "jobs":
        include, exclude = site["job_list_path"], ("/chat",)
        create = site["base_url"] + site["job_list_path"]
    else:
        include, exclude = site["chat_path"], ()
        create = site["base_url"] + site["chat_path"]
    tab = find_tab(list_tabs(debug), include, exclude, create_url=create, debug=debug, settle=6)
    return Tab(tab["webSocketDebuggerUrl"], timeout=240)


def _summary(sent: list, skipped: dict, other: int) -> str:
    parts = [f"applied {len(sent)}"]
    for k in ("dedupe", "outsource", "salary", "title", "industry", "already", "stale"):
        if skipped.get(k):
            parts.append(f"{k} {skipped[k]}")
    if other:
        parts.append(f"other {other}")
    return " | ".join(parts)


def cmd_scan(cfg: dict, debug: str, _args) -> int:
    archive = Archive()
    dedupe = rules.Dedupe(archive.records, int(cfg["dedupe"]["max_per_company"]))
    with _attach(cfg, debug, "jobs") as tab:
        results = search.scan(tab, cfg, dedupe)
    flat = []
    for q, p, res in results:
        for c in res.todo:
            flat.append((q, p, c))
    print(f"\n== {len(flat)} candidate(s) — nothing was clicked ==")
    for q, p, c in flat:
        star = " [online]" if c.online else ""
        print(f"  {c.name[:32]:<34} @ {(c.company or '')[:20]:<22} {c.salary[:12]:<12}{star}  ({q} p{p})")
    return 0


def cmd_apply(cfg: dict, debug: str, args) -> int:
    archive = Archive()
    dedupe = rules.Dedupe(archive.records, int(cfg["dedupe"]["max_per_company"]))
    max_apply = int(args.max or cfg["search"]["max_apply"])
    lo, hi = cfg["search"]["interval_seconds"]
    every = int(cfg["search"].get("interval_every") or 5)
    rest_lo, rest_hi = cfg["search"].get("interval_rest_seconds") or [lo * 2, hi * 2]

    sent, skipped = [], {}
    other = 0
    quota_stop = False
    with _attach(cfg, debug, "jobs") as tab:
        results = search.scan(tab, cfg, dedupe) if not args.no_rescan else []
        if args.no_rescan:
            print("--no-rescan not supported with apply; omit the flag")
            return 2
        for q, p, res in results:
            for k, v in res.skipped.items():
                skipped[k] = skipped.get(k, 0) + v
            for c in res.todo:
                if len(sent) >= max_apply:
                    break
                status = apply_mod.apply_card(tab, cfg, c, dedupe, archive)
                if status == "applied":
                    sent.append(c)
                    if len(sent) % every == 0 and len(sent) < max_apply:
                        pause = random.uniform(rest_lo, rest_hi)
                        print(f"  .. rest {pause:.0f}s after {len(sent)} applications")
                        time.sleep(pause)
                    else:
                        time.sleep(random.uniform(lo, hi))
                elif status == "quota":
                    quota_stop = True
                    break
                else:
                    other += 1
            if len(sent) >= max_apply or quota_stop:
                break
        print(f"\n{'=' * 56}\n{_summary(sent, skipped, other)}")
        if quota_stop:
            print("stopped: platform quota / temporary limit reached — try again later")
    if sent:
        out = archive.export_day()
        print(f"today applied: {archive.today_count()} (snapshot: {out})")
    return 0


def cmd_replies(cfg: dict, debug: str, args) -> int:
    with _attach(cfg, debug, "chat") as tab:
        my_id = int((cfg.get("reply") or {}).get("my_self_id") or 0)
        if not my_id:
            my_id = chat.fetch_self_id(tab, cfg)
        friends = chat.list_friends(tab, cfg, max_pages=int(args.pages))
    todo = chat.pending_replies(friends, cfg, my_id=my_id)
    print(f"friends={len(friends)}  pending={len(todo)}  self_id={my_id}\n")
    out = []
    for i, t in enumerate(todo, 1):
        info = classify.classify(t["msg"])
        t["category"] = info["category"]
        out.append(t)
        print(f"{i:2d}. [{t['company'][:18]}] {t['hr']} ({t['time']}) <{info['category']}>")
        print(f"    {t['msg'][:120]}")
    outpath = Archive().dir / "reply_todo.json"
    outpath.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nsaved {outpath}")
    return 0


def cmd_read(cfg: dict, debug: str, args) -> int:
    with _attach(cfg, debug, "chat") as tab:
        if not chat.open_conv(tab, args.company):
            return 1
        data = chat.read_conv(tab)
    if "err" in data:
        print(json.dumps(data, ensure_ascii=False))
        return 1
    print(f"header: {data.get('header')}")
    for m in (data.get("messages") or [])[-int(args.last):]:
        who = "me " if m.get("mine") else "HR "
        print(f"  {who} {m.get('time', '')} | {m.get('text', '')[:200]}")
    info = classify.summarize(data.get("messages") or [])
    print(f"\ncategory={info['category']} needs_reply={info['needs_reply']} ({info['reason']})")
    return 0


def cmd_send(cfg: dict, debug: str, args) -> int:
    with _attach(cfg, debug, "chat") as tab:
        ok = chat.send_text(tab, args.company, args.text)
    print("sent" if ok else "FAILED")
    return 0 if ok else 1


def cmd_resume(cfg: dict, debug: str, args) -> int:
    with _attach(cfg, debug, "chat") as tab:
        ok_r = resume.accept_resume_request(tab, cfg, args.company)
        ok_t = True
        if args.text:
            ok_t = chat.send_text(tab, args.company, args.text)
    print(f"resume={ok_r} text={ok_t}")
    return 0 if (ok_r and ok_t) else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="job-copilot", description="Browser-attached job application copilot")
    p.add_argument("--config", default=None, help="path to config.json (default: ./config.json)")
    p.add_argument("--port", type=int, default=None, help="Chrome debug port (default from config)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="list what WOULD be applied to; clicks nothing")
    s.set_defaults(func=cmd_scan)

    s = sub.add_parser("apply", help="apply to filtered fresh jobs (real in-page clicks)")
    s.add_argument("--max", type=int, default=None, help="max applications this run")
    s.add_argument("--no-rescan", action="store_true", help=argparse.SUPPRESS)
    s.set_defaults(func=cmd_apply)

    s = sub.add_parser("replies", help="list conversations waiting for a reply, with category")
    s.add_argument("--pages", type=int, default=3)
    s.set_defaults(func=cmd_replies)

    s = sub.add_parser("read", help="print the full conversation for one company")
    s.add_argument("--company", required=True)
    s.add_argument("--last", type=int, default=20)
    s.set_defaults(func=cmd_read)

    s = sub.add_parser("send", help="send one text message to a conversation")
    s.add_argument("--company", required=True)
    s.add_argument("--text", required=True)
    s.set_defaults(func=cmd_send)

    s = sub.add_parser("resume", help="accept resume request and send the matching resume")
    s.add_argument("--company", required=True)
    s.add_argument("--text", default="", help="optional short message sent after the resume")
    s.set_defaults(func=cmd_resume)
    return p


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8()
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    debug = _debug_url(cfg, args.port)
    try:
        return int(args.func(cfg, debug, args) or 0)
    except CDPError as exc:
        print(f"CDP error: {exc}")
        print("Is Chrome running with --remote-debugging-port and the site logged in?")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
