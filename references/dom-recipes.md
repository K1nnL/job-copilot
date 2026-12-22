# DOM recipes & gotchas

Everything here was learned by hitting the wall first. Selectors may drift when the
site ships a redesign; treat this file as the first place to look when something breaks.

## Tab management

- Apply workflow and chat workflow **must use different tabs**.
- The apply script should pick a tab whose URL contains the job-list path and **does not**
  contain `/chat`. If none exists, open a new tab (`PUT /json/new?<url>`); never reuse the
  chat tab. Otherwise the next navigation (e.g. back to search results) removes the chat
  tab and the resume picker/agree flow breaks.
- A newly opened tab loads slowly: wait ~6 s before evaluating.

## Job cards (search results)

```js
document.querySelectorAll('a[href*="/job_detail/"]')
```

- Walk up 3–4 parents to get the whole card.
- Title: `[class*="job-name"], .job-name`
- Salary: `[class*="salary"], .salary`
- Company: `[ka*="company"], [class*="company-name"], .company-name, [class*="brand"]`
- Job id: regex `job_detail/([A-Za-z0-9_~-]+)\.html`

### Salary digits are obfuscated

Some responses encode digits as private-use characters `U+E031..U+E03A` → `0..9`.
Decode before parsing or every salary looks empty (and empty passes the salary gate).
Reject per-day / per-hour / commission-only strings (`元/天`, `元/时`, `底薪+提成`).

### Online flag (read-only helper)

`fetch('/wapi/zpgeek/search/joblist.json?query=...&city=...&page=N', {credentials:'include'})`
returns `zpData.jobList[].encryptJobId` + `bossOnline`. Use it only to sort candidates
(online first) and as a fallback when the detail page's activity text can't be read.
**Never replay write endpoints** (`friend/add`, message sending, greeting save): the
frontend validates dynamic headers and external replay gets flagged.

## Detail page

- Navigate by clicking the card's `<a>` (not by `location.href`): this keeps the SPA
  state intact and the back button working.
- Activity text: `[class*="active-time"]` or `.boss-online-tag`.
- Greet button: `a, button` whose `className` includes `op-btn-chat`.
  - Text `继续…` → already contacted; skip.
- Employer full name (for a second blacklist check): `[ka="job-detail-company"]`,
  `.company-seg a`, `[class*="company-name"]`, `[class*="job-company"]`, `.company-info`.

### Activity buckets

| Text | Meaning |
|---|---|
| `在线`, `刚刚活跃`, `X分钟前`, `X小时前`, `今日`, `昨日` | fresh |
| `3日内活跃`, `X天前` | fresh when ≤ `max_active_days` |
| `本月活跃`, `3月内活跃`, `近半年活跃`, absolute date (`2026.11.02`) | stale |
| empty / cannot read | `None` → retry once, then fall back to online flag |

### Clicking "立即沟通"

After click, wait ~2.6 s and poll for dialogs:

1. `已向BOSS发送消息` → success. Click `留在此页` (stay on page) so the list stays alive.
2. `沟通机会` / `还剩N次` → quota reminder. Confirm `确定` and click the button again.
   If the text says `用完`/`不足` or remaining is 0 → stop the whole batch for today.
3. Any other dialog → close it and count as failed.

## Chat page & virtual conversation list

The left list only renders visible rows:

```js
document.querySelector('.user-list-content')
```

- Scroll in ~400 px steps, set `scrollTop`, dispatch `new Event('scroll', {bubbles:true})`,
  wait ~220 ms, then look for `.friend-content-warp` whose `textContent` contains the
  company name.
- Retry rounds because the list lazily renders the first frame.
- Click the row; also `dispatchEvent(new MouseEvent('click'))` on `.friend-content`.
- **Verify the header** shows the company before sending anything. A virtualized list
  mis-click has sent a resume to the wrong HR — company-name verification prevents this.
- HR names are less reliable than company names (same person, different display name);
  verify on company only.

### Reading the conversation

Try in order: `.chat-conversation`, `.message-list`, `.job-box`, `.dialog-record`.
Per-message rows are `.message-item`; timestamp inside `.time`.
Some accounts render custom message bodies where `.message-item` is missing — fall back
to `innerText` lines.

### Sending text

```js
input.focus();
input.innerHTML = '';
document.execCommand('insertText', false, text);
input.dispatchEvent(new InputEvent('input', {bubbles:true, cancelable:true, inputType:'insertText', data:text}));
// click button.btn-send (visible, not disabled)
```

- **Do not use `innerHTML = text` or `appendChild`** — the message arrives with literal
  `<p>` tags.
- `insertText` triggers the editor's normal state so the send button enables.

## Resume request flow

1. Conversation contains a card with text like `我想要一份您的附件简历，您是否同意`.
2. Find visible elements (`offsetParent`) inside the conversation box whose trimmed
   `innerText` is exactly `同意` and click the **last** one.
3. Wait ~5 s. A dialog with `请选择要发送的简历` opens (pick the outer/largest element).
4. Rows are `.list-item`; pick the row matching the configured resume label (e.g. `6年`).
5. Click `发送` (visible, not `disabled`); wait ~3 s; retry the click up to 3 times
   because the button stays disabled until the row's click settles.
6. Verify the conversation text contains `您的附件简历` / `附件简历已发送` /
   `点击预览附件简历`.

## Common errors

- `WebSocketTimeoutException` on first read after opening a tab → retry.
- `ValueError: I/O operation on closed file` (Windows): double-wrapped `sys.stdout` or
  empty `sys.stdout.buffer`; don't re-wrap stdout twice.
- `WinError 32` renaming temp files: two refresh processes writing the same file; use
  a process lock and unique temp names.
