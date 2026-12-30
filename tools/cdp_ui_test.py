"""Click-through test of the local web UI using the Chrome DevTools Protocol.

Run against a server started with a known token:
    ./runtime/python.exe -m mixxx_studio --no-browser --port 8767 --config-dir .tmp/e2e-config --db ...
    MIXXX_STUDIO_TOKEN=e2e-token python tools/cdp_ui_test.py

The browser must be started separately with --remote-debugging-port=9333.
This is development/test tooling; it uses only the Python standard library.
"""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DEVTOOLS_HOST = "127.0.0.1"
DEVTOOLS_PORT = 9333
BASE_URL = "http://127.0.0.1:8767"
TOKEN = "e2e-token"
EXPORT_PATH = Path(__file__).resolve().parent.parent / ".tmp" / "e2e" / "export.xml"


class CDPError(RuntimeError):
    pass


class WebSocket:
    def __init__(self, url: str, timeout: float = 30.0) -> None:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "ws":
            raise CDPError(f"Unsupported WebSocket URL: {url}")
        self.sock = socket.create_connection(
            (parsed.hostname or "127.0.0.1", parsed.port or 80), timeout=10
        )
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {parsed.hostname}:{parsed.port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self.sock.sendall(request.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise CDPError("WebSocket handshake failed")
            response += chunk
        status_line = response.split(b"\r\n", 1)[0]
        if b" 101 " not in status_line:
            raise CDPError(f"WebSocket handshake rejected: {status_line!r}")
        self._fragments = bytearray()
        self._fragment_opcode: int | None = None

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _read_exact(self, length: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < length:
            chunk = self.sock.recv(length - len(chunks))
            if not chunk:
                raise CDPError("WebSocket connection closed")
            chunks.extend(chunk)
        return bytes(chunks)

    def _read_frame(self) -> tuple[bool, int, bytes]:
        first, second = self._read_exact(2)
        fin = bool(first & 0x80)
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]
        mask = self._read_exact(4) if masked else None
        payload = self._read_exact(length) if length else b""
        if mask:
            payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        return fin, opcode, payload

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack(">H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack(">Q", length))
        mask = os.urandom(4)
        header.extend(mask)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv(self) -> str:
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x8:
                raise CDPError("WebSocket closed by browser")
            if opcode in (0x1, 0x2):
                self._fragments = bytearray(payload)
                self._fragment_opcode = opcode
            elif opcode == 0x0:
                self._fragments.extend(payload)
            else:
                continue
            if fin:
                data = bytes(self._fragments)
                message_opcode = self._fragment_opcode
                self._fragments = bytearray()
                self._fragment_opcode = None
                if message_opcode == 0x1:
                    return data.decode("utf-8")
                return data.decode("utf-8", "replace")


class CDP:
    def __init__(self, ws_url: str) -> None:
        self.ws = WebSocket(ws_url)
        self.next_id = 0
        self.events: list[dict] = []

    def call(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        message_id = self.next_id
        self.ws.send(
            json.dumps({"id": message_id, "method": method, "params": params or {}})
        )
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == message_id:
                if "error" in message:
                    raise CDPError(f"{method}: {message['error']}")
                return message.get("result", {})
            self.events.append(message)

    def evaluate(self, expression: str, await_promise: bool = True):
        result = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
                "userGesture": True,
            },
        )
        if result.get("exceptionDetails"):
            details = result["exceptionDetails"]
            text = details.get("text") or "JavaScript exception"
            exception = details.get("exception") or {}
            description = exception.get("description")
            raise CDPError(f"{text}: {description or ''}".strip())
        return (result.get("result") or {}).get("value")


def find_page_target() -> str:
    for _ in range(50):
        try:
            with urllib.request.urlopen(
                f"http://{DEVTOOLS_HOST}:{DEVTOOLS_PORT}/json/list", timeout=3
            ) as response:
                targets = json.loads(response.read().decode("utf-8"))
            pages = [
                target
                for target in targets
                if target.get("type") == "page" and target.get("url") == "about:blank"
            ]
            if pages:
                return pages[0]["webSocketDebuggerUrl"]
        except OSError:
            pass
        time.sleep(0.2)
    raise CDPError("No about:blank page target found in Edge")


def api(method: str, path: str, body: dict | None = None) -> dict:
    data = None
    headers = {"X-Mixxx-Studio-Token": TOKEN}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        f"{BASE_URL}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise CDPError(f"API {method} {path} failed: {exc.code} {exc.read()!r}") from exc


def wait_until(predicate, timeout: float, label: str):
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except Exception as exc:
            last_error = exc
        time.sleep(0.2)
    raise AssertionError(f"Timeout while waiting for {label}. Last error: {last_error}")


def js_bool(cdp: CDP, expression: str) -> bool:
    return bool(cdp.evaluate(f"Boolean({expression})"))


def wait_selector(cdp: CDP, selector: str, timeout: float = 12) -> None:
    encoded = json.dumps(selector)
    wait_until(
        lambda: js_bool(cdp, f"document.querySelector({encoded})"),
        timeout,
        f"selector {selector}",
    )


def click(cdp: CDP, selector: str) -> None:
    encoded = json.dumps(selector)
    clicked = cdp.evaluate(
        "(selector => { const el = document.querySelector(selector);"
        " if (!el) return false; el.click(); return true; })"
        f"({encoded})"
    )
    if not clicked:
        raise AssertionError(f"Could not click {selector}")


def set_input(cdp: CDP, selector: str, value: str, events: tuple[str, ...]) -> None:
    encoded_selector = json.dumps(selector)
    encoded_value = json.dumps(value)
    event_list = json.dumps(list(events))
    result = cdp.evaluate(
        "(args => { const el = document.querySelector(args.selector);"
        " if (!el) return false; el.value = args.value;"
        " for (const name of args.events) {"
        "   el.dispatchEvent(new Event(name, { bubbles: true }));"
        " } return true; })"
        f"({json.dumps({'selector': selector, 'value': value, 'events': list(events)})})"
    )
    if not result:
        raise AssertionError(f"Could not set input {selector}")


def settings() -> dict:
    return api("GET", "/api/bootstrap")["settings"]


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run() -> None:
    EXPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    target = find_page_target()
    cdp = CDP(target)
    try:
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Log.enable")
        cdp.call(
            "Page.navigate",
            {"url": f"{BASE_URL}/?token={TOKEN}#dashboard"},
        )
        wait_selector(cdp, ".dash-tile", 15)
        wait_until(
            lambda: cdp.evaluate(
                "document.querySelectorAll('.dash-tile').length >= 7"
            ),
            10,
            "dashboard function tiles",
        )
        check(cdp.evaluate("document.documentElement.dataset.theme") == "dark", "default theme")
        check(
            cdp.evaluate("document.querySelector('.nav-item[data-nav=library]').hidden")
            is True,
            "library route hidden by default",
        )
        check(
            cdp.evaluate("document.querySelector('.nav-item[data-nav=genres]').hidden")
            is False,
            "genres route visible by default",
        )
        check(
            cdp.evaluate("document.querySelector('#sidebar-db-title').textContent.trim()")
            == "mixxxdb.sqlite",
            "sidebar database title",
        )
        check(
            cdp.evaluate("document.querySelector('#connection-overlay').hidden") is True,
            "connection overlay hidden",
        )
        print("dashboard render and database detection: OK")

        # A reload must keep working with the session token from sessionStorage.
        cdp.call("Page.reload")
        wait_selector(cdp, ".dash-tile", 15)
        wait_until(
            lambda: js_bool(cdp, "document.querySelectorAll('.dash-tile').length >= 7"),
            10,
            "dashboard after reload",
        )
        print("reload with session token: OK")

        # Insights navigation and the new monthly activity timeline.
        click(cdp, '.nav-item[data-nav="insights"]')
        wait_selector(cdp, ".activity-chart", 12)
        wait_until(
            lambda: js_bool(cdp, "document.querySelectorAll('.activity-column').length === 5"),
            10,
            "five activity months",
        )
        check(
            cdp.evaluate(
                "document.querySelectorAll('.insight-rank-card, .insight-weekday-card').length"
            )
            == 4,
            "four insight detail cards",
        )
        check(
            cdp.evaluate("document.querySelectorAll('.insight-stats .mini-stat').length") == 10,
            "library and playcount summary cards",
        )
        check(
            cdp.evaluate("document.querySelectorAll('.insight-section').length") == 2,
            "two collapsible insight sections",
        )
        check(
            cdp.evaluate("document.querySelectorAll('.transition-card').length") == 0,
            "next-track list removed from insights",
        )
        print("insights timeline and ranking cards: OK")

        # Settings: persistence of the export-folder switch and theme.
        click(cdp, '.nav-item[data-nav="settings"]')
        wait_selector(cdp, "#open-folder-toggle", 10)
        wait_selector(cdp, "#save-indicator", 10)
        check(
            cdp.evaluate("document.querySelector('#open-folder-toggle').checked") is True,
            "open-folder switch starts checked",
        )
        click(cdp, "#open-folder-toggle")
        wait_until(
            lambda: cdp.evaluate("document.querySelector('#open-folder-toggle').checked") is False,
            8,
            "open-folder switch off",
        )
        wait_until(
            lambda: settings()["openFolderAfterExport"] is False,
            8,
            "openFolderAfterExport persisted",
        )
        click(cdp, '.theme-option[data-theme-choice="light"]')
        wait_until(
            lambda: cdp.evaluate("document.documentElement.dataset.theme") == "light",
            8,
            "light theme applied",
        )
        wait_until(
            lambda: settings()["theme"] == "light",
            8,
            "light theme persisted",
        )
        check(
            cdp.evaluate("document.querySelector('#feature-library-toggle').checked")
            is False,
            "library feature starts disabled",
        )
        click(cdp, "#feature-library-toggle")
        wait_until(
            lambda: cdp.evaluate("document.querySelector('.nav-item[data-nav=library]').hidden")
            is False,
            8,
            "library route visible after enable",
        )
        wait_until(
            lambda: settings()["features"]["library"] is True,
            8,
            "library feature persisted",
        )
        click(cdp, "#feature-library-toggle")
        wait_until(
            lambda: cdp.evaluate("document.querySelector('.nav-item[data-nav=library]').hidden")
            is True,
            8,
            "library route hidden after disable",
        )
        wait_until(
            lambda: settings()["features"]["library"] is False,
            8,
            "library feature disabled persisted",
        )
        print("settings autosave (switch, theme and private features): OK")

        # Export page: counts, path editing, option persistence, real export.
        click(cdp, '.nav-item[data-nav="export"]')
        wait_selector(cdp, "#export-path", 10)
        wait_until(
            lambda: cdp.evaluate(
                "Array.from(document.querySelectorAll('.count-tile dd'))"
                ".map(e => e.textContent.trim()).join(',') === '5,3,6,2'"
            ),
            10,
            "export count tiles",
        )
        expected_path = str(EXPORT_PATH.resolve())
        set_input(cdp, "#export-path", expected_path, ("input", "change"))
        wait_until(
            lambda: settings()["exportPath"] == expected_path,
            10,
            "export path persisted",
        )
        click(cdp, "#export-opt-beatgrid")
        wait_until(
            lambda: cdp.evaluate("document.querySelector('#export-opt-beatgrid').checked") is False,
            8,
            "beatgrid option off",
        )
        wait_until(
            lambda: settings()["exportOptions"]["beatgrid"] is False,
            8,
            "beatgrid option persisted",
        )
        click(cdp, "#export-opt-beatgrid")
        wait_until(
            lambda: cdp.evaluate("document.querySelector('#export-opt-beatgrid').checked") is True,
            8,
            "beatgrid option on",
        )
        wait_until(
            lambda: settings()["exportOptions"]["beatgrid"] is True,
            8,
            "beatgrid option restored",
        )
        print("export page path and option persistence: OK")

        click(cdp, 'button[data-action="export"]')
        wait_selector(cdp, ".export-result", 20)
        wait_until(
            lambda: "5 Tracks" in (cdp.evaluate(
                "document.querySelector('.export-result .result-head span')?.textContent || ''"
            ) or ""),
            15,
            "export success summary",
        )
        result_path = cdp.evaluate(
            "document.querySelector('.export-result .result-path')?.textContent || ''"
        )
        check(result_path == expected_path, f"export result path: {result_path!r}")
        check(EXPORT_PATH.is_file(), "exported XML exists")
        root = ET.parse(EXPORT_PATH).getroot()
        check(root.tag == "DJ_PLAYLISTS", "XML root")
        collection = root.find("COLLECTION")
        check(collection is not None and collection.attrib.get("Entries") == "5", "XML collection size")
        check(len(collection.findall("TRACK")) == 5, "XML track count")
        check(
            len(collection.findall(".//TEMPO")) == 2,
            "XML beatgrid count",
        )
        check(
            len(collection.findall(".//POSITION_MARK")) == 3,
            "XML hotcue count",
        )
        print("export click-through and XML contents: OK")

        # Persistence after reload on the settings route.
        click(cdp, '.nav-item[data-nav="settings"]')
        wait_selector(cdp, "#save-indicator", 10)
        check(cdp.evaluate("location.hash") == "#settings", "settings route hash")
        cdp.call("Page.reload")
        wait_selector(cdp, "#save-indicator", 15)
        check(cdp.evaluate("document.documentElement.dataset.theme") == "light", "theme after reload")
        check(
            cdp.evaluate("document.querySelector('#open-folder-toggle').checked") is False,
            "open-folder switch after reload",
        )
        wait_until(
            lambda: cdp.evaluate(
                "document.querySelector('#settings-export-path')?.value"
            )
            == expected_path,
            10,
            "export path after reload",
        )
        print("settings survive reload: OK")

        exceptions = []
        for event in cdp.events:
            if event.get("method") == "Runtime.exceptionThrown":
                details = event.get("params", {}).get("exceptionDetails", {})
                text = details.get("exception", {}).get("description") or details.get("text")
                exceptions.append(text)
        if exceptions:
            print("Runtime exceptions:")
            for exception in exceptions:
                print(" -", exception)
            raise AssertionError("JavaScript exceptions were raised")
        print("UI_E2E_OK")
    finally:
        cdp.ws.close()


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"UI_E2E_FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
