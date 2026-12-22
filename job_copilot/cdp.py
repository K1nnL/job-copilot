# -*- coding: utf-8 -*-
"""Chrome DevTools Protocol (CDP) helpers.

Attach to an already-running Chrome and evaluate JS in a specific tab.
No Selenium, no Playwright, no headless browser — the browser is the user's own
logged-in session, so every click lands as a real user action on the page.
"""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Callable

import websocket


class CDPError(RuntimeError):
    pass


def list_tabs(debug: str, timeout: float = 6) -> list[dict]:
    try:
        raw = urllib.request.urlopen(f"{debug}/json/list", timeout=timeout).read()
        return json.loads(raw) or []
    except Exception as exc:  # noqa: BLE001
        raise CDPError(f"cannot reach {debug}: {exc}") from exc


def open_tab(debug: str, url: str, timeout: float = 8) -> dict:
    req = urllib.request.Request(f"{debug}/json/new?{url}", method="PUT")
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def find_tab(
    tabs: list[dict],
    include: str,
    exclude: tuple[str, ...] = (),
    create_url: str | None = None,
    debug: str | None = None,
    settle: float = 6.0,
) -> dict:
    """Return the first page tab whose url contains `include` and none of `exclude`.

    If none exists and `create_url` is given, open a new tab and wait for it.
    Keeping apply tabs and chat tabs separate avoids one workflow navigating the
    other away (seen in practice when the apply script grabbed the chat tab).
    """
    hit = None
    for t in tabs:
        if t.get("type") != "page":
            continue
        url = t.get("url") or ""
        if include in url and not any(x in url for x in exclude):
            hit = t
            break
    if hit is None and create_url and debug:
        hit = open_tab(debug, create_url)
        time.sleep(settle)
    if hit is None:
        raise CDPError(f"no tab matching {include!r} (exclude={exclude}); open it in Chrome first")
    return hit


class Tab:
    """A WebSocket session to one Chrome tab."""

    def __init__(self, ws_url: str, timeout: float = 120):
        self.ws = websocket.create_connection(ws_url, timeout=timeout)
        self._id = 0

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass

    def __enter__(self) -> "Tab":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def ev(self, expr: str, await_promise: bool = False, frames: int = 2000) -> Any:
        """Evaluate JS and return the value (by value). Raises on JS exceptions."""
        self._id += 1
        mid = self._id
        params: dict[str, Any] = {"expression": expr, "returnByValue": True}
        if await_promise:
            params["awaitPromise"] = True
        self.ws.send(json.dumps({"id": mid, "method": "Runtime.evaluate", "params": params}))
        for _ in range(frames):
            frame = json.loads(self.ws.recv())
            if frame.get("id") != mid:
                continue
            result = frame.get("result") or {}
            if result.get("exceptionDetails"):
                detail = result["exceptionDetails"]
                text = (detail.get("exception") or {}).get("description") or detail.get("text") or "js error"
                raise CDPError(str(text)[:240])
            return (result.get("result") or {}).get("value")
        raise CDPError("no CDP response (timeout)")

    def ev_js(self, expr: str, await_promise: bool = False, frames: int = 2000) -> Any:
        """Like ev(), but returns {"__exc": ...} instead of raising (for probing loops)."""
        try:
            return self.ev(expr, await_promise=await_promise, frames=frames)
        except CDPError as exc:
            return {"__exc": str(exc)[:160]}

    def navigate(self, url: str, settle: float = 7.0) -> None:
        self.ev(f"location.href = {json.dumps(url)}; 'nav'")
        time.sleep(settle)

    def wait_for(self, js_condition: str, timeout: float = 10.0, poll: float = 0.6) -> bool:
        """Poll a boolean JS expression until truthy or timeout."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.ev(f"Boolean({js_condition})"):
                    return True
            except CDPError:
                pass
            time.sleep(poll)
        return False

    def fetch_json(self, path: str, params_str: str = "") -> Any:
        """GET a JSON endpoint from inside the page (uses the page's session).

        Read-only use. Do not replay write operations via fetch — the site checks
        dynamic headers on those and will reject/rate-limit the session.
        """
        path_js = json.dumps(path)
        params_js = json.dumps(params_str)
        return self.ev(
            f"""
            (async () => {{
              try {{
                const u = {path_js} + ({params_js} ? ('?' + {params_js}) : '');
                const r = await fetch(u, {{credentials: 'include'}});
                const j = await r.json();
                return j;
              }} catch (e) {{ return {{code: -1, msg: String(e).slice(0, 120)}}; }}
            }})()
            """,
            await_promise=True,
        )


def retry(fn: Callable[[], Any], tries: int = 3, delay: float = 1.5) -> Any:
    """Retry a callable on exception (useful for flaky first WebSocket reads)."""
    last = None
    for i in range(tries):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if i < tries - 1:
                time.sleep(delay)
    raise last  # type: ignore[misc]
