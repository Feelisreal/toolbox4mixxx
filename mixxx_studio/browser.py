"""Open the local web app in a browser window."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class BrowserSession:
    mode: str
    process: subprocess.Popen | None
    name: str


def _windows_candidates() -> list[tuple[str, Path]]:
    env = os.environ
    program_files = [
        Path(env.get("PROGRAMFILES", r"C:\Program Files")),
        Path(env.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")),
        Path(env.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))),
    ]
    result: list[tuple[str, Path]] = []
    for name, relative in [
        ("Microsoft Edge", Path("Microsoft") / "Edge" / "Application" / "msedge.exe"),
        ("Google Chrome", Path("Google") / "Chrome" / "Application" / "chrome.exe"),
    ]:
        for base in program_files:
            result.append((name, base / relative))
    return result


def _macos_candidates() -> list[tuple[str, Path]]:
    apps = Path("/Applications")
    return [
        (
            "Google Chrome",
            apps / "Google Chrome.app" / "Contents" / "MacOS" / "Google Chrome",
        ),
        (
            "Microsoft Edge",
            apps / "Microsoft Edge.app" / "Contents" / "MacOS" / "Microsoft Edge",
        ),
        (
            "Chromium",
            apps / "Chromium.app" / "Contents" / "MacOS" / "Chromium",
        ),
    ]


def _linux_candidates() -> list[tuple[str, Path]]:
    result: list[tuple[str, Path]] = []
    for name, command in [
        ("Google Chrome", "google-chrome"),
        ("Google Chrome", "google-chrome-stable"),
        ("Chromium", "chromium"),
        ("Chromium", "chromium-browser"),
        ("Microsoft Edge", "microsoft-edge"),
        ("Microsoft Edge", "microsoft-edge-stable"),
    ]:
        found = shutil.which(command)
        if found:
            result.append((name, Path(found)))
    return result


def find_chromium_browser() -> tuple[str, Path] | None:
    if sys.platform == "win32":
        candidates = _windows_candidates()
    elif sys.platform == "darwin":
        candidates = _macos_candidates()
    else:
        candidates = _linux_candidates()
    for name, path in candidates:
        if path.is_file():
            return name, path
    return None


def launch_browser(
    url: str,
    profile_dir: Path,
    width: int = 1440,
    height: int = 940,
) -> BrowserSession:
    """Open a chromeless app window when possible, otherwise a normal tab."""
    found = find_chromium_browser()
    if found:
        name, executable = found
        args = [
            str(executable),
            f"--app={url}",
            f"--user-data-dir={profile_dir}",
            f"--window-size={width},{height}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-mode",
            "--disable-sync",
            "--disable-translate",
            "--disable-features=msEdgeStartupBoost,msEdgeBackgroundMode",
        ]
        try:
            process = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            # Chromium can exit immediately if it hands off to another
            # instance. A private profile normally prevents that; if it still
            # happens, fall back to the system browser instead of silently
            # shutting down the server.
            time.sleep(1.2)
            if process.poll() is None:
                logger.info("Started %s in app mode", name)
                return BrowserSession("app", process, name)
            logger.warning("%s app mode exited immediately; using default browser", name)
        except OSError as exc:
            logger.warning("Could not launch %s: %s", name, exc)

    try:
        opened = webbrowser.open_new(url)
    except Exception as exc:
        logger.warning("Could not open the default browser: %s", exc)
        opened = False
    if opened:
        logger.info("Opened the default browser")
        return BrowserSession("fallback", None, "default browser")
    logger.error("No browser could be opened")
    return BrowserSession("failed", None, "none")
