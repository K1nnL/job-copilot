# Ethics, limits and privacy

This project automates the *mechanical* parts of a job search using your own browser
session. It is not a scraping or growth-hacking tool.

## Ground rules

- **One person, one account.** Run it on your own logged-in job-search account, for
  your own applications. Not for代运营, lead-gen, reselling leads, or running on
  someone else's account.
- **Read before you send.** Always read the conversation (or at least the last HR
  message) before replying. Never spam template messages to every conversation.
- **No fake information.** Resume, experience, contact details and links must be
  real. If a required fact is unknown, stop and ask yourself (the human) — don't
  generate it.
- **Don't auto-accept commitments.** Interview times, offers, salary and contact
  exchange need explicit human approval.

## Rate limits

Platforms limit daily outreach and detect abnormal patterns. The defaults here are
deliberately conservative:

- 25–40 s between applications, 45–70 s rest after every 5
- `max_apply` default 8 per run
- a daily cap around 40–60 is sensible; staying far below platform ceilings keeps
  you out of "environment anomaly" flags (which are temporary, not bans — stop and
  wait if you see them)

**Do not lower these to "get done faster".** The account is yours.

## What not to do (and why)

- ❌ Replaying write APIs (greet, message send, resume consent) via HTTP: the frontend
  validates dynamic tokens; replays get flagged/rate-limited.
- ❌ Headless browsers / stealth automation: the site detects them and the SPA breaks
  (empty skeleton, redirects). Attaching to your real browser avoids this.
- ❌ Captcha or risk-control bypass, fake identities, using other people's accounts.
- ❌ Scraping other users' data or building datasets from conversations.
- ❌ Bulk-messaging companies you have no intention of joining.

## Data hygiene

Keep personal data out of git:

- `config.json` (your keywords, your preferences)
- `data/` (applied records, conversation dumps, resume picker files)
- `cookies*`, exported profiles

`.gitignore` already excludes these. Before pushing, run:

```bash
git status --ignored
```

and confirm nothing personal is staged. The example config uses placeholder
keywords and empty blacklists on purpose.

## Platform terms

Automating a website may conflict with its terms of service regardless of the
technical approach. This repository provides a reference implementation and
methodology for *your own* job search; **you** are responsible for checking the
terms that apply to you and for how you use it. The MIT license covers the code,
not the consequences of misuse.

## Disclosure

The tool performs real clicks in your browser — to a platform it looks like you,
just faster and more systematically. If you share results or write about it, say so
plainly. Being honest about the approach is both safer and more useful to others.
