"""Local safety copies before Toolbox4Mixxx writes to the Mixxx state."""

from __future__ import annotations

import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from .paths import config_dir


def backup_dir() -> Path:
    return config_dir() / "backups"


def _safe_label(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-")
    return cleaned or "backup"


def create_database_backup(db_path: Path | str, label: str) -> Path:
    """Create a consistent SQLite backup and return its path.

    Uses SQLite's online backup API so a WAL or pending write cannot leave a
    half-copied database behind.
    """
    source_path = Path(db_path).expanduser()
    if not source_path.is_file():
        raise FileNotFoundError(f"Mixxx database not found: {source_path}")

    directory = backup_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = f"mixxxdb-before-{_safe_label(label)}-{stamp}"
    target = directory / f"{base}.sqlite"
    if target.exists():
        target = directory / f"{base}-{uuid.uuid4().hex[:6]}.sqlite"

    source = sqlite3.connect(
        source_path.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=5.0,
    )
    try:
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
    finally:
        source.close()

    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target
