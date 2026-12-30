"""Workspace-local temp directories that work in restricted sandboxes."""

from __future__ import annotations

import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent / ".tmp" / "tests"
_ROOT.mkdir(parents=True, exist_ok=True)


def new_temp_dir(prefix: str = "tmp") -> Path:
    path = _ROOT / f"{prefix}-{uuid.uuid4().hex[:12]}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def remove_temp_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


@contextmanager
def temp_dir(prefix: str = "tmp"):
    path = new_temp_dir(prefix)
    try:
        yield path
    finally:
        remove_temp_dir(path)
