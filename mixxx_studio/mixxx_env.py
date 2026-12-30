"""Access to the local Mixxx installation's data directory and process state."""

from __future__ import annotations

import ctypes
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

from .database import MixxxDatabaseError, connect_readonly


def mixxx_data_dir(db_path: str | Path | None = None) -> Path:
    """Return the Mixxx user data directory that holds the DB and settings.

    ``MIXXX_STUDIO_MIXXX_DIR`` is a test/development override.  If a database
    path was supplied and it lives inside a Mixxx data directory, that folder is
    preferred.  Otherwise the platform default is used.
    """
    override = os.environ.get("MIXXX_STUDIO_MIXXX_DIR")
    if override:
        return Path(override).expanduser()

    candidates: list[Path] = []
    if db_path:
        candidates.append(Path(db_path).expanduser().resolve().parent)

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        default = root / "Mixxx"
    elif sys.platform == "darwin":
        default = Path.home() / "Library" / "Application Support" / "Mixxx"
    else:
        default = Path.home() / ".mixxx"

    candidates.append(default)

    for candidate in candidates:
        if any(
            (candidate / name).exists()
            for name in ("mixxxdb.sqlite", "mixxx.cfg", "samplers.xml", "soundconfig.xml")
        ):
            return candidate

    return default


def _running_override() -> bool | None:
    raw = os.environ.get("MIXXX_STUDIO_MIXXX_RUNNING")
    if raw is None:
        return None
    lowered = raw.strip().casefold()
    if lowered in {"1", "true", "yes", "ja"}:
        return True
    if lowered in {"0", "false", "no", "nein"}:
        return False
    return None


def _windows_mixxx_running() -> bool | None:
    try:
        from ctypes import wintypes

        class PROCESSENTRY32W(ctypes.Structure):  # type: ignore[name-defined]
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.CreateToolhelp32Snapshot.argtypes = [
            wintypes.DWORD,
            wintypes.DWORD,
        ]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        kernel32.Process32FirstW.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESSENTRY32W),
        ]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESSENTRY32W),
        ]
        kernel32.Process32NextW.restype = wintypes.BOOL
        snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
        invalid = wintypes.HANDLE(-1).value
        if not snapshot or snapshot == invalid:
            return None
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while ok:
                if str(entry.szExeFile).casefold() in {"mixxx.exe", "mixxx"}:
                    return True
                ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
            return False
        finally:
            kernel32.CloseHandle(snapshot)
    except Exception:
        return None


def _proc_mixxx_running() -> bool | None:
    try:
        proc = Path("/proc")
        if not proc.is_dir():
            return None
        for child in proc.iterdir():
            if not child.name.isdigit():
                continue
            try:
                name = (child / "comm").read_text(encoding="utf-8", errors="ignore").strip()
            except OSError:
                continue
            if name.casefold() == "mixxx":
                return True
        return False
    except OSError:
        return None


def is_mixxx_running() -> bool | None:
    """Best effort process check.

    Returns ``None`` when the process list could not be inspected, e.g. under
    a restricted permission environment.  Callers that write to the database
    must treat ``None`` as unsafe, not as "closed".
    """
    override = _running_override()
    if override is not None:
        return override

    if sys.platform == "win32":
        return _windows_mixxx_running()
    if sys.platform.startswith("linux"):
        state = _proc_mixxx_running()
        if state is not None:
            return state
    try:
        import subprocess

        result = subprocess.run(
            ["pgrep", "-x", "mixxx"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0
    except OSError:
        return None


def require_mixxx_closed() -> None:
    state = is_mixxx_running()
    if state is True:
        raise RuntimeError(
            "Mixxx läuft noch. Bitte schließe Mixxx und versuche es danach erneut."
        )
    if state is None:
        raise RuntimeError(
            "Der Mixxx-Prozess konnte nicht geprüft werden. Bitte schließe Mixxx "
            "und versuche es erneut."
        )


def read_mixxx_version(mixxx_dir: Path | str) -> str | None:
    """Read the Mixxx version recorded in ``mixxx.cfg``."""
    cfg = Path(mixxx_dir) / "mixxx.cfg"
    try:
        lines = cfg.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    section = None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section != "Config" or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip().casefold() == "version":
            return value.strip() or None
    return None


def read_db_schema(db_path: Path | str) -> int | None:
    try:
        with connect_readonly(db_path) as connection:
            row = connection.execute(
                "SELECT value FROM settings WHERE name = 'mixxx.schema.version'"
            ).fetchone()
        if row is None:
            return None
        return int(str(row[0]))
    except (MixxxDatabaseError, sqlite3.Error, TypeError, ValueError):
        return None


def local_mixxx_info(db_path: Path | str | None = None) -> dict[str, Any]:
    data_dir = mixxx_data_dir(db_path)
    database = Path(db_path) if db_path else data_dir / "mixxxdb.sqlite"
    return {
        "dataDir": str(data_dir),
        "databaseExists": database.is_file(),
        "mixxxVersion": read_mixxx_version(data_dir),
        "dbSchemaVersion": read_db_schema(database) if database.is_file() else None,
    }
