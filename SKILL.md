---
name: job-copilot
description: >-
  Browser-attached job application copilot using the Chrome DevTools Protocol.
  Filter "latest only" job cards, apply via real in-page clicks, read HR
  conversations, classify messages, and answer resume requests. No Selenium or
  Playwright; works with your own logged-in Chrome session. Use for job search
  automation, applying on BOSS Zhipin style job boards, reading recruiter inbox,
  screening away low-salary/outsourced/blacklisted roles, or drafting recruiter
  replies. For personal job hunting only — not for bulk spam or lead gen.
---

# job-copilot

A browser-attached job-application copilot. It never stores your password or
cookies: it attaches to a Chrome you are already logged into and performs real
in-page clicks (the same DOM events a human would produce).

## When to use

- You want to apply only to **recently opened / active** roles, skip duplicates and
  spam posts, and keep a record of what you applied to.
- You want to **read recruiter conversations** and only answer the ones that need an
  answer (not rejections or auto-replies).
- You want to **accept "request resume" cards** and send the right attachment.

## Preconditions

1. Chrome running with remote debugging enabled and a persistent profile:

   ```bat
   "C:\Program Files\Google\Chrome\Application\chrome.exe" ^
     --remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\job-copilot\profile"
   ```

2. Log in to the job site manually inside that Chrome.
3. `pip install -r requirements.txt` (one dependency: websocket-client).
4. `copy config.example.json config.json` and edit keywords / salary gate /
   blacklists / rate limits.

## Workflow (recommended order)

1. **Scan first — nothing is clicked.**
   `python -m job_copilot scan`
   Review the candidate list and the skipped reasons. Fix your rules here — a wrong
   application cannot be recalled.
2. **Apply with a small batch.**
   `python -m job_copilot apply --max 8`
   Pacing is built in (25–40 s per card, rest after every 5). If the platform reports
   remaining quota is 0 or "用完", the run stops by itself.
3. **Check who replied.**
   `python -m job_copilot replies`
   Outputs classified pending conversations and saves `data/reply_todo.json`.
4. **Read before replying.**
   `python -m job_copilot read --company <keyword>`
   Read the whole conversation; look at the last HR message and `category`.
5. **Reply.**
   - Text only: `python -m job_copilot send --company <keyword> --text "…"`
   - Resume consent + resume: `python -m job_copilot resume --company <keyword> --text "…"`
   Follow `references/reply-strategies.md`: 1–2 colloquial sentences, no lists, never
   repeat earlier lines, never invent facts or share contact details without the user.

## Golden rules

- **Verify the company header** in the chat pane before sending anything. The
  conversation list is virtualized; mis-clicks happen.
- **Never replay write APIs** (message send, greeting, resume consent). Only connect
  and send via in-page clicks. Read-only GETs (list, friend list) are fine.
- **Keep apply tab and chat tab separate.** The CLI picks the tab by URL; if you see
  the chat tab switched to search results, open a fresh tab.
- **No future information in rules**: filters use the card data plus the detail page's
  activity text; never assume today's status from history.
- **Respect the limits.** See `references/ethics.md`.

## Update your filters

Edit `config.json`, not code:

| Key | Meaning |
|---|---|
| `search.queries`, `search.pages` | what to search |
| `search.max_apply`, `interval_seconds` | per-run cap and spacing |
| `salary.min_k` | lower bound in thousands per month |
| `freshness.max_active_days` | "recently active" window (default 3 days) |
| `dedupe.max_per_company` | max applications to one company |
| `title_include` / `title_exclude` | role keywords in and out |
| `outsource.keywords` / `outsource.firms` | agency/outsourcing terms and firms |
| `industry_blacklist.*` | company-name filters (personal preference) |
| `resume.picker_match` | how to pick your resume in the picker, e.g. `6年` |
| `reply.*` | keywords for rejections/junk when filtering messages |

## Scripts / modules

- `job_copilot.cdp` — attach, tabs, `Tab.ev`, `fetch_json`, retries
- `job_copilot.filter` — salary decode & gate, freshness, dedupe, blacklists
- `job_copilot.search` — card parsing, online prefetch, page scan
- `job_copilot.apply` — detail inspection, greet click, quota dialogs
- `job_copilot.chat` — conversation locate/read/send, friend list, pending filter
- `job_copilot.resume` — resume request consent + picker
- `job_copilot.classify` — message categories
- `job_copilot.archive` — applied records and daily snapshot

See `references/dom-recipes.md` for selectors and pitfalls, `references/reply-strategies.md`
for how to talk to recruiters, `references/ethics.md` for limits.
