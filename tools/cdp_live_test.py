"""Browser test for the Live page and its five-second polling.

Requirements:
- Fixture from ``python tools/e2e_fixture.py``.
- Toolbox4Mixxx server on port 8768 with ``MIXXX_STUDIO_MIXXX_RUNNING=1`` and
  token ``e2e-token``.
- Edge started with ``--remote-debugging-port=9333``.

The test checks that the current History track and suggestions render, that two
consecutive Live requests are at least about 4.5 seconds apart while the page is
open, and that no further Live requests are made after leaving the page.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdp_ui_test import CDP, click, js_bool, wait_selector, wait_until  # noqa: E402

BASE = "http://127.0.0.1:8768"
TOKEN = "e2e-token"


def find_target() -> str:
    for _ in range(50):
        try:
            with urllib.request.urlopen("http://127.0.0.1:9333/json/list", timeout=3) as response:
                targets = json.loads(response.read().decode("utf-8"))
            pages = [
                target
                for target in targets
                if target.get("type") == "page"
                and (
                    target.get("url", "").startswith("http://127.0.0.1:8767")
                    or target.get("url", "").startswith(BASE)
                    or target.get("url") == "about:blank"
                )
            ]
            if pages:
                return pages[0]["webSocketDebuggerUrl"]
        except OSError:
            pass
        time.sleep(0.2)
    raise AssertionError("No page target found")


def mutate(cdp: CDP) -> None:
    cdp.call("Page.enable")
    cdp.call("Runtime.enable")
    cdp.call("Log.enable")
    cdp.call("Page.navigate", {"url": f"{BASE}/?token={TOKEN}#live"})
    wait_selector(cdp, ".live-current", 20)
    wait_until(
        lambda: js_bool(cdp, "document.querySelectorAll('.suggestion-card').length >= 1"),
        10,
        "live suggestions",
    )
    tag_classes = cdp.evaluate(
        "Array.from(document.querySelectorAll('.suggestion-card .tag')).map((element) => element.className)"
    ) or []
    if not any("match-perfect" in value for value in tag_classes):
        raise AssertionError(f"No perfect-match tag rendered: {tag_classes}")
    if not (cdp.evaluate("document.querySelectorAll('.suggestion-card .bpm-arrow').length") or 0):
        raise AssertionError("No BPM direction arrow rendered")
    print("live current track:", js_bool(cdp, "Boolean(document.querySelector('.live-current'))"))
    print("suggestions:", cdp.evaluate("document.querySelectorAll('.suggestion-card').length"))
    print("history entries:", cdp.evaluate("document.querySelectorAll('.live-history-card').length"))
    print("live pill:", cdp.evaluate("document.querySelector('.live-pill')?.textContent.trim()"))

    marker = cdp.evaluate("performance.now();")
    cdp.evaluate("performance.clearResourceTimings(); 1")
    time.sleep(11.5)
    entries = cdp.evaluate(
        "performance.getEntriesByType('resource')"
        ".filter(e => e.name.includes('/api/live'))"
        ".map(e => ({name: e.name, startTime: e.startTime}))"
    ) or []
    print("live requests while page open:", entries)
    if not entries:
        raise AssertionError("No live polling requests observed")
    if len(entries) > 3:
        raise AssertionError(f"Too many live polling requests: {len(entries)}")
    if len(entries) >= 2:
        gap = float(entries[1]["startTime"]) - float(entries[0]["startTime"])
        if gap < 4.5:
            raise AssertionError(f"Live polling too frequent: gap {gap:.2f}s")

    click(cdp, '.nav-item[data-nav="dashboard"]')
    wait_selector(cdp, ".dash-tile", 15)
    time.sleep(1.5)
    cdp.evaluate("performance.clearResourceTimings(); 1")
    time.sleep(6.1)
    after = cdp.evaluate(
        "performance.getEntriesByType('resource')"
        ".filter(e => e.name.includes('/api/live')).map(e => e.name)"
    ) or []
    print("live requests after leaving page:", after)
    if after:
        raise AssertionError("Live polling continued after leaving the page")

    exceptions = []
    for event in cdp.events:
        if event.get("method") == "Runtime.exceptionThrown":
            details = event.get("params", {}).get("exceptionDetails", {})
            exceptions.append(
                details.get("exception", {}).get("description") or details.get("text")
            )
    if exceptions:
        for exception in exceptions:
            print("Runtime exception:", exception)
        raise AssertionError("JavaScript exceptions were raised")


def run() -> None:
    cdp = CDP(find_target())
    try:
        mutate(cdp)
        print("LIVE_UI_E2E_OK")
    finally:
        cdp.ws.close()


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"LIVE_UI_E2E_FAILED: {exc}")
        raise SystemExit(1)
