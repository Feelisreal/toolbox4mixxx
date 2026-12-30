"""Platform-specific directories used by Toolbox4Mixxx."""

from __future__ import annotations

import ctypes
import os
import shutil
import sys
import uuid
from pathlib import Path

APP_NAME = "Toolbox4Mixxx"
APP_SLUG = "Toolbox4Mixxx"
LEGACY_APP_SLUG = "MixxxStudio"
VERSION = "0.10.0"
ROUTES = ("dashboard", "insights", "live", "export", "library", "genres", "sync", "settings")

APP_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = Path(__file__).resolve().parent / "web"


def config_dir() -> Path:
    """Return the per-user directory for settings and logs.

    ``MIXXX_STUDIO_CONFIG_DIR`` is primarily useful for development and tests.
    """
    override = os.environ.get("MIXXX_STUDIO_CONFIG_DIR")
    if override:
        return Path(override).expanduser()

    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
        return _migrate_legacy_config(root / APP_SLUG, root / LEGACY_APP_SLUG)
    if sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
        return _migrate_legacy_config(root / APP_SLUG, root / LEGACY_APP_SLUG)

    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    root = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return _migrate_legacy_config(root / APP_SLUG, root / LEGACY_APP_SLUG)


def _migrate_legacy_config(current: Path, legacy: Path) -> Path:
    """Carry settings and logs over from the pre-0.10 product folder once."""
    try:
        if not current.exists() and legacy.is_dir():
            shutil.copytree(legacy, current)
    except OSError:
        pass
    return current


def logs_dir() -> Path:
    return config_dir() / "logs"


def default_export_path() -> Path:
    return documents_dir() / "Toolbox4Mixxx" / "rekordbox.xml"


def documents_dir() -> Path:
    """Return the user's Documents folder.

    OneDrive often redirects Documents on Windows. Ask Windows for the real
    location instead of assuming ``~/Documents``.
    """
    if sys.platform == "win32":
        folder = _windows_known_folder("FDD39AD0-238F-46AF-ADB4-6C85480369C7")
        if folder:
            return folder
    elif sys.platform.startswith("linux"):
        xdg = _linux_xdg_documents_dir()
        if xdg:
            return xdg

    return Path.home() / "Documents"


def _windows_known_folder(guid_text: str) -> Path | None:
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        guid = GUID.from_buffer_copy(uuid.UUID(guid_text).bytes_le)
        out = ctypes.c_wchar_p()
        shell32 = ctypes.windll.shell32
        result = shell32.SHGetKnownFolderPath(
            ctypes.byref(guid), 0, None, ctypes.byref(out)
        )
        if result != 0 or not out.value:
            return None
        try:
            return Path(out.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(out)
    except Exception:
        return None


def _linux_xdg_documents_dir() -> Path | None:
    candidates = []
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config:
        candidates.append(Path(xdg_config) / "user-dirs.dirs")
    candidates.append(Path.home() / ".config" / "user-dirs.dirs")

    for dirs_file in candidates:
        try:
            for line in dirs_file.read_text(encoding="utf-8").splitlines():
                if not line.startswith("XDG_DOCUMENTS_DIR="):
                    continue
                value = line.split("=", 1)[1].strip().strip('"')
                value = value.replace("$HOME", str(Path.home()))
                return Path(value).expanduser()
        except OSError:
            continue
    return None
