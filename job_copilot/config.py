# -*- coding: utf-8 -*-
"""Config loading with defaults."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS = {
    "browser": {"debug_port": 9222},
    "site": {
        "base_url": "https://www.zhipin.com",
        "city_code": "101280600",
        "job_list_path": "/web/geek/job",
        "job_detail_path": "/job_detail/",
        "chat_path": "/web/geek/chat",
        "list_api": "/wapi/zpgeek/search/joblist.json",
        "friend_api": "/wapi/zprelation/friend/getGeekFriendList.json",
        "userinfo_api": "/wapi/zpuser/wap/getUserInfo.json",
    },
    "search": {
        "queries": ["用户增长", "产品运营"],
        "pages": [1, 2],
        "max_apply": 8,
        "interval_seconds": [25, 40],
        "interval_every": 5,
        "interval_rest_seconds": [45, 70],
        "page_settle_seconds": 7,
        "detail_settle_seconds": 2.8,
    },
    "salary": {"min_k": 12},
    "freshness": {"max_active_days": 3, "allow_online": True},
    "dedupe": {"max_per_company": 2},
    "title_include": ["运营", "增长", "会员"],
    "title_exclude": ["销售", "客服", "实习", "兼职", "主播", "直播"],
    "outsource": {"keywords": [], "firms": []},
    "industry_blacklist": {"ecommerce": [], "finance": [], "big_firms": []},
    "resume": {"picker_match": "", "resume_confirm_keywords": ["附件简历"]},
    "reply": {"my_self_id": 0, "reject_keywords": [], "junk_keywords": []},
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def repo_root() -> Path:
    """Directory that holds config.json / data / references (the current working dir)."""
    return Path.cwd()


def load_config(path: str | Path | None = None) -> dict:
    """Load config.json (search cwd, then repo package parent), merged over defaults."""
    candidates = []
    if path:
        candidates.append(Path(path))
    else:
        candidates.append(repo_root() / "config.json")
        candidates.append(Path(__file__).resolve().parent.parent / "config.json")
    for p in candidates:
        if p and p.exists():
            raw = json.loads(p.read_text(encoding="utf-8"))
            return _deep_merge(DEFAULTS, raw)
    return copy.deepcopy(DEFAULTS)
