"""Click-through test for Live, Sync, Library care and Rekordbox return import.

Test setup (development only):
- Build the fixture first with ``python tools/e2e_fixture.py``. It creates
  ``.tmp/e2e-deep`` with a current history playlist, synthetic track files,
  ``Nextcloud-Sync`` and ``import-rekordbox.xml``.
- Toolbox4Mixxx server on port 8767 with ``MIXXX_STUDIO_MIXXX_RUNNING=0`` and
  token ``e2e-token``.
- Edge with ``--remote-debugging-port=9333`` and a Toolbox4Mixxx page target.
- For the Live test, run ``tools/cdp_live_test.py`` against a second server on
  port 8768 with ``MIXXX_STUDIO_MIXXX_RUNNING=1``.
"""

from __future__ import annotations

import json
import sqlite3
import time
import urllib.request
from pathlib import Path

from cdp_ui_test import (
    BASE_URL,
    TOKEN,
    CDP,
    api,
    check,
    click,
    js_bool,
    set_input,
    settings,
    wait_selector,
    wait_until,
)

ROOT = Path(__file__).resolve().parent.parent / ".tmp" / "e2e-deep"
SYNC_FOLDER = ROOT / "Nextcloud-Sync"
IMPORT_XML = ROOT / "import-rekordbox.xml"
DATABASE = ROOT / "Mixxx" / "mixxxdb.sqlite"


def find_app_target() -> str:
    for _ in range(50):
        try:
            with urllib.request.urlopen("http://127.0.0.1:9333/json/list", timeout=3) as response:
                targets = json.loads(response.read().decode("utf-8"))
            pages = [
                target
                for target in targets
                if target.get("type") == "page" and target.get("url", "").startswith(BASE_URL)
            ]
            if pages:
                return pages[0]["webSocketDebuggerUrl"]
        except OSError:
            pass
        time.sleep(0.2)
    raise AssertionError("No Toolbox4Mixxx page target found in Edge")


def run() -> None:
    api("PATCH", "/api/settings", {"features": {"library": True, "genres": True}})
    cdp = CDP(find_app_target())
    try:
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Log.enable")
        cdp.call("Page.navigate", {"url": f"{BASE_URL}/?token={TOKEN}#sync"})
        wait_selector(cdp, '.nav-item[data-nav="sync"]', 15)

        # Sync page: all components preselected, folder persists, save creates the package.
        click(cdp, '.nav-item[data-nav="sync"]')
        wait_selector(cdp, ".sync-form-card", 10)
        wait_selector(cdp, ".sync-info-block", 10)
        check(
            cdp.evaluate("document.querySelectorAll('[data-sync-component]').length") == 8,
            "eight sync components",
        )
        check(
            "Waveform-Analyse" in (cdp.evaluate("document.querySelector('.sync-form-card').textContent") or ""),
            "waveform analysis component listed",
        )
        check(
            cdp.evaluate(
                "Array.from(document.querySelectorAll('[data-sync-component]')).every(el => el.checked)"
            ),
            "sync components start checked",
        )
        set_input(cdp, "#sync-folder", str(SYNC_FOLDER), ("input", "change"))
        wait_until(
            lambda: settings()["syncFolder"] == str(SYNC_FOLDER),
            10,
            "sync folder persisted",
        )
        click(cdp, "#sync-component-controllers")
        wait_until(
            lambda: settings()["syncComponents"]["controllers"] is False,
            8,
            "controller selection persisted off",
        )
        click(cdp, "#sync-component-controllers")
        wait_until(
            lambda: settings()["syncComponents"]["controllers"] is True,
            8,
            "controller selection persisted on",
        )
        wait_until(
            lambda: js_bool(cdp, "!document.querySelector('[data-action=\"preview-sync-save\"]').disabled"),
            10,
            "sync save button enabled",
        )
        click(cdp, '[data-action="preview-sync-save"]')
        wait_selector(cdp, ".sync-decision", 20)
        wait_selector(cdp, '[data-action="confirm-sync"]', 10)
        check(
            "Paket sichern" in (cdp.evaluate("document.querySelector('.sync-decision').textContent") or ""),
            "save confirmation shown",
        )
        click(cdp, '[data-action="confirm-sync"]')
        wait_until(
            lambda: js_bool(cdp, "document.querySelector('.sync-result')?.textContent.includes('Paket gesichert')"),
            30,
            "sync save result",
        )
        check((SYNC_FOLDER / "MixxxSync.zip").is_file(), "sync package created from UI")
        wait_until(
            lambda: js_bool(cdp, "document.querySelector('.sync-aside h3')?.textContent.includes('Paket im Ordner')"),
            15,
            "sync status refreshed",
        )
        click(cdp, '[data-action="preview-sync-restore"]')
        wait_selector(cdp, ".sync-decision", 20)
        wait_until(
            lambda: js_bool(cdp, "document.querySelector('.sync-decision')?.textContent.includes('Paket wiederherstellen')"),
            10,
            "restore confirmation title",
        )
        click(cdp, '[data-action="cancel-sync-preview"]')
        wait_until(
            lambda: js_bool(cdp, "!document.querySelector('.sync-decision')"),
            8,
            "sync confirmation closed",
        )
        print("sync page selection, preview, save job and restore preview: OK")

        # Library care: preview renders and one safe action can be applied.
        click(cdp, '.nav-item[data-nav="library"]')
        wait_until(
            lambda: cdp.evaluate("document.querySelectorAll('.maintenance-card').length") == 3,
            12,
            "three maintenance cards",
        )
        click(cdp, '[data-action="apply-maintenance"][data-maintenance-action="recently_added"]')
        wait_until(
            lambda: js_bool(cdp, "document.body.textContent.includes('Pflege abgeschlossen')"),
            20,
            "maintenance result",
        )
        connection = sqlite3.connect(DATABASE)
        try:
            recent = connection.execute(
                "SELECT id FROM crates WHERE name = 'Recently Added'"
            ).fetchone()
            tracks = connection.execute(
                "SELECT COUNT(*) FROM crate_tracks WHERE crate_id = ?", (recent[0],)
            ).fetchone()[0] if recent else 0
        finally:
            connection.close()
        check(tracks >= 1, "Recently Added crate filled")
        print("library maintenance preview and apply: OK")

        # Rekordbox return import: diff is shown, then applied.
        click(cdp, '.nav-item[data-nav="export"]')
        wait_selector(cdp, '.tool-tab[data-tab="import"]', 10)
        click(cdp, '.tool-tab[data-tab="import"]')
        wait_selector(cdp, "#import-path", 10)
        set_input(cdp, "#import-path", str(IMPORT_XML), ("input", "change"))
        wait_selector(cdp, '[data-action="preview-import"]', 10)
        click(cdp, '[data-action="preview-import"]')
        wait_selector(cdp, ".import-preview-card", 20)
        wait_selector(cdp, ".diff-track", 10)
        diff_text = cdp.evaluate("document.querySelector('.import-diff').textContent") or ""
        check("Hotcue" in diff_text, "hotcue diff visible")
        check("PlayCount" in diff_text, "playcount diff visible")
        check("Rating" in diff_text or "Farbe" in diff_text, "rating or colour diff visible")
        click(cdp, '[data-action="apply-import"]')
        wait_selector(cdp, ".import-applied", 20)
        connection = sqlite3.connect(DATABASE)
        try:
            plays = connection.execute(
                "SELECT timesplayed FROM library WHERE id = 1"
            ).fetchone()[0]
            baseline = connection.execute(
                "SELECT last_playcount FROM mixxx_studio_rekordbox_playcounts"
            ).fetchone()[0]
        finally:
            connection.close()
        check(plays > 12, f"playcount was added, got {plays}")
        check(baseline == 15, f"playcount baseline stored, got {baseline}")
        print("Rekordbox import diff and apply: OK")

        # Live tab with Mixxx closed: the UI renders and polling has no visible error.
        click(cdp, '.nav-item[data-nav="live"]')
        wait_until(
            lambda: js_bool(cdp, "document.querySelector('.empty-panel')?.textContent.includes('Mixxx ist nicht geöffnet')"),
            12,
            "live closed state",
        )
        print("live closed state: OK")

        exceptions = []
        for event in cdp.events:
            if event.get("method") == "Runtime.exceptionThrown":
                details = event.get("params", {}).get("exceptionDetails", {})
                exceptions.append(
                    details.get("exception", {}).get("description") or details.get("text")
                )
        if exceptions:
            print("Runtime exceptions:")
            for exception in exceptions:
                print(" -", exception)
            raise AssertionError("JavaScript exceptions were raised")
        print("TOOLS_UI_E2E_OK")
    finally:
        cdp.ws.close()


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"TOOLS_UI_E2E_FAILED: {exc}")
        raise SystemExit(1)
