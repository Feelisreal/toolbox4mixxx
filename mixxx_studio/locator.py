"""Locate the Mixxx library database on the current platform."""

from __future__ import annotations

import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

DB_FILENAME = "mixxxdb.sqlite"


@dataclass
class DatabaseCandidate:
    path: str
    size: int
    modified: str
    source: str

    def to_dict(self) -> dict:
        return asdict(self)


def known_database_paths(
    platform: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
) -> list[tuple[Path, str]]:
    """Return likely database paths in priority order (independent of existence)."""
    platform = platform or sys.platform
    env = os.environ if env is None else env
    home = Path(home) if home else Path.home()

    candidates: list[tuple[Path, str]] = []

    override = env.get("MIXXX_STUDIO_DB_PATH")
    if override:
        candidates.append((Path(override).expanduser(), "MIXXX_STUDIO_DB_PATH"))

    if platform == "win32":
        local_app_data = env.get("LOCALAPPDATA") or str(
            home / "AppData" / "Local"
        )
        app_data = env.get("APPDATA") or str(home / "AppData" / "Roaming")
        candidates.extend(
            [
                (Path(local_app_data) / "Mixxx" / DB_FILENAME, "Windows (lokal)"),
                (Path(app_data) / "Mixxx" / DB_FILENAME, "Windows (Roaming)"),
                (home / ".mixxx" / DB_FILENAME, "Ältere Mixxx-Installation"),
            ]
        )
    elif platform == "darwin":
        candidates.extend(
            [
                (
                    home
                    / "Library"
                    / "Application Support"
                    / "Mixxx"
                    / DB_FILENAME,
                    "macOS",
                ),
                (home / ".mixxx" / DB_FILENAME, "Ältere Mixxx-Installation"),
            ]
        )
    else:
        xdg_data = Path(env.get("XDG_DATA_HOME") or (home / ".local" / "share"))
        candidates.extend(
            [
                (xdg_data / "mixxx" / DB_FILENAME, "Linux (XDG)"),
                (xdg_data / "Mixxx" / DB_FILENAME, "Linux (XDG)"),
                (home / ".mixxx" / DB_FILENAME, "Linux (klassisch)"),
            ]
        )

    return candidates


def find_databases(
    platform: str | None = None,
    env: dict[str, str] | None = None,
    home: Path | None = None,
) -> list[DatabaseCandidate]:
    """Return all standard Mixxx databases that exist on disk."""
    seen: set[str] = set()
    found: list[DatabaseCandidate] = []

    for path, source in known_database_paths(platform, env, home):
        try:
            if not path.is_file():
                continue
            key = os.path.normcase(str(path.resolve()))
            if key in seen:
                continue
            seen.add(key)
            stat = path.stat()
        except OSError:
            continue
        found.append(
            DatabaseCandidate(
                path=str(path),
                size=stat.st_size,
                modified=datetime.fromtimestamp(
                    stat.st_mtime, tz=timezone.utc
                ).isoformat(),
                source=source,
            )
        )
    return found


def expand_database_path(raw_path: str) -> Path:
    """Expand user/environment variables and accept a directory as input."""
    expanded = os.path.expandvars(os.path.expanduser(raw_path.strip()))
    path = Path(expanded)
    if path.is_dir():
        path = path / DB_FILENAME
    try:
        return path.resolve(strict=False)
    except OSError:
        return path
