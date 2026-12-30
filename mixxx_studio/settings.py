"""Persistent, validated user settings stored as JSON."""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
import uuid
from pathlib import Path
from typing import Any

from .paths import ROUTES, config_dir, default_export_path
from .sync_service import COMPONENT_ORDER, default_selection

logger = logging.getLogger(__name__)

THEMES = ("dark", "light")
LANGUAGES = ("auto", "de", "en")
SETTINGS_VERSION = 3
FEATURE_KEYS = ("library", "genres")
FEATURE_DEFAULTS = {"library": False, "genres": True}

STARTUP_TASK_ORDER = ("nextcloudLoad", "m3uSync", "genreApply")


def default_startup_tasks() -> dict[str, bool]:
    return {task: True for task in STARTUP_TASK_ORDER}


def _startup_tasks(raw: Any) -> dict[str, bool]:
    data = default_startup_tasks()
    if isinstance(raw, dict):
        for task in STARTUP_TASK_ORDER:
            value = raw.get(task)
            if isinstance(value, bool):
                data[task] = value
    return data


def _m3u_playlists(raw: Any) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(raw, dict):
        return result
    for key, value in raw.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(value, dict):
            continue
        playlist_id = value.get("playlistId")
        if not isinstance(playlist_id, int) or isinstance(playlist_id, bool) or playlist_id <= 0:
            continue
        entry: dict[str, Any] = {"playlistId": playlist_id}
        name = value.get("playlistName")
        if isinstance(name, str):
            entry["playlistName"] = name[:512]
        last_sync = value.get("lastSync")
        if isinstance(last_sync, str):
            entry["lastSync"] = last_sync[:64]
        file_hash = value.get("fileHash")
        if isinstance(file_hash, str):
            entry["fileHash"] = file_hash[:128]
        for field in ("trackCount", "missingCount"):
            number = value.get(field)
            if isinstance(number, int) and not isinstance(number, bool) and number >= 0:
                entry[field] = number
        key = key.strip()
        folded = key.casefold()
        for existing in [item for item in result if item.casefold() == folded]:
            del result[existing]
        result[key] = entry
        if len(result) >= 1000:
            break
    return result


def _sync_components(raw: Any) -> dict[str, bool]:
    data = default_selection()
    if isinstance(raw, dict):
        for key in COMPONENT_ORDER:
            value = raw.get(key)
            if isinstance(value, bool):
                data[key] = value
    return data


def _features(raw: Any) -> dict[str, bool]:
    data = dict(FEATURE_DEFAULTS)
    if isinstance(raw, dict):
        for key in FEATURE_KEYS:
            value = raw.get(key)
            if isinstance(value, bool):
                data[key] = value
    return data


def _genre_settings(raw: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "initialized": False,
        "mainGenres": [],
        "parents": {},
    }
    if not isinstance(raw, dict):
        return data
    if isinstance(raw.get("initialized"), bool):
        data["initialized"] = raw["initialized"]
    main_genres: list[str] = []
    seen: set[str] = set()
    raw_main = raw.get("mainGenres")
    if isinstance(raw_main, list):
        for item in raw_main:
            if not isinstance(item, str):
                continue
            name = item.strip()
            if not name or len(name) > 512 or name.casefold() in seen:
                continue
            seen.add(name.casefold())
            main_genres.append(name)
            if len(main_genres) >= 1000:
                break
    data["mainGenres"] = main_genres
    main_by_key = {name.casefold(): name for name in main_genres}
    raw_parents = raw.get("parents")
    if isinstance(raw_parents, dict):
        parents: dict[str, str] = {}
        parents_by_key: dict[str, str] = {}
        for child, parent in raw_parents.items():
            if not isinstance(child, str) or not isinstance(parent, str):
                continue
            child_name = child.strip()
            parent_name = parent.strip()
            if (
                not child_name
                or not parent_name
                or len(child_name) > 512
                or len(parent_name) > 512
            ):
                continue
            canonical_parent = main_by_key.get(parent_name.casefold())
            if canonical_parent is None:
                continue
            canonical_child = main_by_key.get(child_name.casefold(), child_name)
            child_key = canonical_child.casefold()
            parent_key = canonical_parent.casefold()
            if child_key == parent_key:
                continue
            # A main genre can be subordinate to another main genre too.
            current = parent_key
            seen: set[str] = set()
            creates_cycle = False
            while current:
                if current == child_key or current in seen:
                    creates_cycle = True
                    break
                seen.add(current)
                next_parent = parents_by_key.get(current)
                if not next_parent:
                    break
                current = next_parent.casefold()
            if creates_cycle:
                continue
            parents[canonical_child] = canonical_parent
            parents_by_key[child_key] = canonical_parent
            if len(parents) >= 1000:
                break
        data["parents"] = parents
    return data


class SettingsError(RuntimeError):
    """Raised when settings cannot be written."""


def _defaults() -> dict[str, Any]:
    return {
        "version": SETTINGS_VERSION,
        "dbPath": "",
        "exportPath": str(default_export_path()),
        "exportOptions": {
            "beatgrid": True,
            "hotcues": True,
            "playlists": True,
        },
        "theme": "dark",
        "language": "auto",
        "features": _features(None),
        "genreSettings": _genre_settings(None),
        "openFolderAfterExport": True,
        "lastRoute": "dashboard",
        "syncFolder": "",
        "syncComponents": default_selection(),
        "rekordboxImportPath": "",
        "m3uSyncFolder": "",
        "m3uPlaylists": {},
        "startupTasks": default_startup_tasks(),
    }


def _normalize_path(value: Any, fallback: str) -> str:
    if not isinstance(value, str):
        return fallback
    value = value.strip()
    if not value or len(value) > 4096:
        return fallback
    return value


def _normalize(raw: Any) -> dict[str, Any]:
    data = _defaults()
    if not isinstance(raw, dict):
        return data

    data["dbPath"] = _normalize_path(raw.get("dbPath"), "")
    data["exportPath"] = _normalize_path(
        raw.get("exportPath"), data["exportPath"]
    )

    options = raw.get("exportOptions")
    if isinstance(options, dict):
        for key in data["exportOptions"]:
            value = options.get(key)
            if isinstance(value, bool):
                data["exportOptions"][key] = value

    if raw.get("theme") in THEMES:
        data["theme"] = raw["theme"]

    if raw.get("language") in LANGUAGES:
        data["language"] = raw["language"]

    data["features"] = _features(raw.get("features"))
    data["genreSettings"] = _genre_settings(raw.get("genreSettings"))

    if isinstance(raw.get("openFolderAfterExport"), bool):
        data["openFolderAfterExport"] = raw["openFolderAfterExport"]

    if raw.get("lastRoute") in ROUTES:
        data["lastRoute"] = raw["lastRoute"]

    data["syncFolder"] = _normalize_path(raw.get("syncFolder"), "")
    data["syncComponents"] = _sync_components(raw.get("syncComponents"))
    data["rekordboxImportPath"] = _normalize_path(
        raw.get("rekordboxImportPath"), ""
    )
    data["m3uSyncFolder"] = _normalize_path(raw.get("m3uSyncFolder"), "")
    data["m3uPlaylists"] = _m3u_playlists(raw.get("m3uPlaylists"))
    data["startupTasks"] = _startup_tasks(raw.get("startupTasks"))

    return data


def _raw_settings_version(raw: dict[str, Any]) -> int:
    version = raw.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version >= 0:
        return version
    return 0


def _migrate(raw: dict[str, Any]) -> dict[str, Any]:
    """Migrate older settings forward. Unknown future versions are handled by the store."""
    migrated = copy.deepcopy(raw)
    version = _raw_settings_version(migrated)

    if version < 1:
        # Settings written before the version field existed. The old accent
        # colour was replaced by the dark/light theme setting.
        migrated.pop("accent", None)
        version = 1

    if version < 2:
        migrated.pop("accent", None)
        features = (
            migrated.get("features")
            if isinstance(migrated.get("features"), dict)
            else {}
        )
        hidden_routes = {
            "library": "library",
            "genres": "genres",
        }
        route = migrated.get("lastRoute")
        if route in hidden_routes and not features.get(hidden_routes[route]):
            migrated["lastRoute"] = "dashboard"
        version = 2

    if version < 3:
        # Genres becomes a first-class default feature again. The two feature
        # switches remain, so users can hide it again at any time.
        features = (
            migrated.get("features")
            if isinstance(migrated.get("features"), dict)
            else {}
        )
        features["genres"] = True
        migrated["features"] = features
        migrated.setdefault("language", "auto")
        migrated.setdefault("genreSettings", _genre_settings(None))
        version = 3

    migrated["version"] = version
    return migrated


class SettingsStore:
    """Thread-safe JSON settings store with atomic writes."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = Path(directory) if directory else config_dir()
        self.path = self.directory / "settings.json"
        self._lock = threading.RLock()
        self._data, needs_save = self._load()
        if needs_save:
            try:
                self._save()
            except SettingsError as exc:
                logger.warning("Could not persist migrated settings %s: %s", self.path, exc)

    def _load(self) -> tuple[dict[str, Any], bool]:
        if not self.path.exists():
            return _defaults(), False
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Settings root must be a JSON object.")
        except (OSError, ValueError) as exc:
            logger.warning("Could not read settings %s: %s", self.path, exc)
            try:
                backup = self.path.with_suffix(".json.corrupt")
                if self.path.exists():
                    os.replace(self.path, backup)
            except OSError:
                pass
            return _defaults(), False

        raw_version = _raw_settings_version(raw)
        if raw_version > SETTINGS_VERSION:
            backup = self.path.with_name(
                f"{self.path.name}.v{raw_version}.newer"
            )
            if backup.exists():
                backup = backup.with_name(
                    f"{self.path.name}.v{raw_version}.{uuid.uuid4().hex[:8]}.newer"
                )
            try:
                os.replace(self.path, backup)
                logger.warning(
                    "Settings version %s is newer than supported version %s; "
                    "kept original as %s and using defaults.",
                    raw_version,
                    SETTINGS_VERSION,
                    backup,
                )
            except OSError as exc:
                logger.warning(
                    "Settings version %s is newer than supported version %s; "
                    "could not back up settings: %s",
                    raw_version,
                    SETTINGS_VERSION,
                    exc,
                )
            return _defaults(), False

        migrated = _migrate(raw)
        data = _normalize(migrated)
        return data, data != raw

    def get(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def reload(self) -> None:
        """Reload settings written by another component, e.g. Sync restore."""
        with self._lock:
            self._data, needs_save = self._load()
            if needs_save:
                self._save()

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise SettingsError("Invalid settings payload.")
        with self._lock:
            candidate = copy.deepcopy(self._data)
            if "dbPath" in patch:
                candidate["dbPath"] = _normalize_path(patch.get("dbPath"), "")
            if "exportPath" in patch:
                default = _defaults()["exportPath"]
                candidate["exportPath"] = _normalize_path(
                    patch.get("exportPath"), default
                )
            if isinstance(patch.get("exportOptions"), dict):
                for key in candidate["exportOptions"]:
                    value = patch["exportOptions"].get(key)
                    if isinstance(value, bool):
                        candidate["exportOptions"][key] = value
            if patch.get("theme") in THEMES:
                candidate["theme"] = patch["theme"]
            if patch.get("language") in LANGUAGES:
                candidate["language"] = patch["language"]
            if "features" in patch:
                merged_features = dict(candidate.get("features") or {})
                if isinstance(patch.get("features"), dict):
                    merged_features.update(patch["features"])
                candidate["features"] = _features(merged_features)
            if "genreSettings" in patch:
                merged_genres = copy.deepcopy(candidate.get("genreSettings") or {})
                if isinstance(patch.get("genreSettings"), dict):
                    merged_genres.update(patch["genreSettings"])
                candidate["genreSettings"] = _genre_settings(merged_genres)
            if isinstance(patch.get("openFolderAfterExport"), bool):
                candidate["openFolderAfterExport"] = patch[
                    "openFolderAfterExport"
                ]
            if patch.get("lastRoute") in ROUTES:
                candidate["lastRoute"] = patch["lastRoute"]
            if "syncFolder" in patch:
                candidate["syncFolder"] = _normalize_path(
                    patch.get("syncFolder"), ""
                )
            if "syncComponents" in patch:
                candidate["syncComponents"] = _sync_components(
                    patch.get("syncComponents")
                )
            if "rekordboxImportPath" in patch:
                candidate["rekordboxImportPath"] = _normalize_path(
                    patch.get("rekordboxImportPath"), ""
                )
            if "m3uSyncFolder" in patch:
                candidate["m3uSyncFolder"] = _normalize_path(
                    patch.get("m3uSyncFolder"), ""
                )
            if "m3uPlaylists" in patch:
                candidate["m3uPlaylists"] = _m3u_playlists(
                    patch.get("m3uPlaylists")
                )
            if "startupTasks" in patch:
                merged_tasks = dict(candidate.get("startupTasks") or {})
                if isinstance(patch.get("startupTasks"), dict):
                    merged_tasks.update(patch["startupTasks"])
                candidate["startupTasks"] = _startup_tasks(merged_tasks)

            self._data = _normalize(candidate)
            self._save()
            return self.get()

    def _save(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp_path = self.directory / f".settings-{uuid.uuid4().hex}.tmp"
        tmp_name: str | None = str(tmp_path)
        try:
            with open(tmp_path, "x", encoding="utf-8", newline="\n") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.path)
            tmp_name = None
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError as exc:
            raise SettingsError(
                f"Einstellungen konnten nicht gespeichert werden: {exc}"
            ) from exc
        finally:
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
