"""Folder-based snapshot and restore for a local Mixxx installation."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import sys
import time
import urllib.parse
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from xml.etree import ElementTree as ET

from . import __version__
from .backups import backup_dir
from .database import MixxxDatabaseError, inspect_database
from .mixxx_env import (
    is_mixxx_running,
    local_mixxx_info,
    mixxx_data_dir,
    read_db_schema,
    read_mixxx_version,
)
from .paths import config_dir

BUNDLE_NAME = "MixxxSync.zip"
MANIFEST_NAME = "manifest.json"
FORMAT_VERSION = 1
SAMPLER_FILES_PREFIX = "sampler-files/"
SAMPLER_LOCAL_DIR = "samplers"
ANALYSIS_DIR = "analysis"
STUDIO_SETTINGS_ARCHIVE = "studio-settings.json"
STUDIO_SETTINGS_KEYS = (
    "language",
    "theme",
    "features",
    "genreSettings",
    "startupTasks",
    "exportOptions",
    "openFolderAfterExport",
    "syncComponents",
)

COMPONENT_ORDER = (
    "database",
    "analysis",
    "settings",
    "studioSettings",
    "audio",
    "samplers",
    "controllers",
    "effects",
)

COMPONENT_DEFS: dict[str, dict[str, str]] = {
    "database": {
        "label": "Datenbank",
        "description": "Tracks, Cues, Beatgrids, Playlists und History.",
        "icon": "database",
    },
    "analysis": {
        "label": "Waveform-Analyse",
        "description": "analysis/ mit Waveform-Übersichten und Detail-Waveforms; kann sehr groß sein.",
        "icon": "wave",
    },
    "settings": {
        "label": "Mixxx-Einstellungen",
        "description": "mixxx.cfg mit allgemeinen Mixxx-Einstellungen.",
        "icon": "settings",
    },
    "studioSettings": {
        "label": "Toolbox4Mixxx-Einstellungen",
        "description": "Sprache, Theme, Funktionen, Hauptgenres, Startup-Auswahl und Exportoptionen. Lokale Pfade bleiben gerätespezifisch.",
        "icon": "settings",
    },
    "audio": {
        "label": "Soundkarten-Konfiguration",
        "description": "soundconfig.xml mit den Audio-Geräten.",
        "icon": "headphones",
    },
    "samplers": {
        "label": "Sampler + WAVs",
        "description": "samplers.xml und die darin referenzierten WAV-Dateien.",
        "icon": "wave",
    },
    "controllers": {
        "label": "Controller-Mappings",
        "description": "controllers/ mit eigenen Presets und Skripten.",
        "icon": "shuffle",
    },
    "effects": {
        "label": "Effekt-Presets",
        "description": "effects/ und effects.xml.",
        "icon": "sparkles",
    },
}

Progress = Callable[[str], None]


class SyncError(RuntimeError):
    """A user-facing sync problem."""


def default_selection() -> dict[str, bool]:
    return {component: True for component in COMPONENT_ORDER}


def normalize_selection(raw: Any) -> dict[str, bool]:
    if not isinstance(raw, dict):
        return default_selection()
    return {
        component: bool(raw.get(component, False))
        for component in COMPONENT_ORDER
    }


def selection_for_manifest(selection: dict[str, bool]) -> list[str]:
    return [component for component in COMPONENT_ORDER if selection.get(component)]


def normalize_folder(raw: Any) -> Path:
    text = str(raw or "").strip()
    if not text:
        raise SyncError("Bitte einen Sync-Ordner auswählen.")
    try:
        return Path(os.path.expandvars(os.path.expanduser(text))).resolve(strict=False)
    except OSError as exc:
        raise SyncError(f"Der Sync-Ordner ist ungültig: {exc}") from exc


def bundle_path(folder: Path | str) -> Path:
    return Path(folder) / BUNDLE_NAME


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _temp_directory(parent: Path, prefix: str):
    """Create a plain workspace-local temp directory.

    ``tempfile.TemporaryDirectory`` changes permissions in a way that can be
    inaccessible under restricted Windows sandboxes.  This app only needs a
    short-lived staging folder, so plain ``mkdir`` plus a best-effort cleanup is
    both simpler and more reliable.
    """
    parent.mkdir(parents=True, exist_ok=True)
    path = parent / f"{prefix}{uuid.uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _safe_part(value: str, fallback: str = "datei") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._() -]+", "_", str(value)).strip(" ._")
    return cleaned or fallback


def _unique_archive_name(used: set[str], candidate: str) -> str:
    if candidate not in used:
        used.add(candidate)
        return candidate
    stem = Path(candidate).stem
    suffix = Path(candidate).suffix
    index = 2
    while True:
        alternative = f"{stem}-{index}{suffix}"
        if alternative not in used:
            used.add(alternative)
            return alternative
        index += 1


def _resolve_location(raw_location: str) -> Path | None:
    text = str(raw_location or "").strip()
    if not text:
        return None
    try:
        if text.casefold().startswith("file:"):
            parsed = urllib.parse.urlparse(text)
            path_text = urllib.parse.unquote(parsed.path)
            if os.name == "nt" and path_text.startswith("/") and re.match(r"^/[A-Za-z]:", path_text):
                path_text = path_text[1:]
            return Path(path_text)
        return Path(urllib.parse.unquote(text)).expanduser()
    except (OSError, ValueError):
        return None


def _parse_samplers(xml_path: Path) -> list[tuple[str, str]]:
    try:
        root = ET.parse(xml_path).getroot()
    except (OSError, ET.ParseError):
        return []
    entries: list[tuple[str, str]] = []
    for node in root.findall("sampler"):
        group = str(node.get("group") or "")
        location = str(node.get("location") or "")
        if group and location:
            entries.append((group, location))
    return entries


def _snapshot_database(source: Path, target: Path) -> None:
    source_connection = sqlite3.connect(
        source.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=5.0,
    )
    try:
        destination = sqlite3.connect(target)
        try:
            source_connection.backup(destination)
        finally:
            destination.close()
    finally:
        source_connection.close()


def _ignored_content(relative: Path) -> bool:
    parts = {part.casefold() for part in relative.parts}
    if parts & {"__pycache__", ".git", ".ds_store", "thumbs.db"}:
        return True
    if relative.suffix.casefold() in {".pyc", ".pyo"}:
        return True
    return False


def _local_track_count(database_path: Path) -> int | None:
    try:
        return int(inspect_database(database_path)["trackCount"])
    except (MixxxDatabaseError, OSError, KeyError, TypeError, ValueError):
        return None


def _local_info_for_sync(db_path: str | Path | None) -> dict[str, Any]:
    data_dir = mixxx_data_dir(db_path)
    database = data_dir / "mixxxdb.sqlite"
    info = local_mixxx_info(db_path)
    info["dataDir"] = str(data_dir)
    info["databasePath"] = str(database)
    info["databaseExists"] = database.is_file()
    info["trackCount"] = _local_track_count(database) if database.is_file() else None
    info["mixxxVersion"] = read_mixxx_version(data_dir)
    info["dbSchemaVersion"] = read_db_schema(database) if database.is_file() else None
    return info


def _portable_studio_settings() -> dict[str, Any]:
    source = config_dir() / "settings.json"
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        key: raw[key]
        for key in STUDIO_SETTINGS_KEYS
        if key in raw
    }


def _merge_studio_settings(source: Path) -> None:
    try:
        incoming = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SyncError(
            f"Die Toolbox-Einstellungen im Paket konnten nicht gelesen werden: {exc}"
        ) from exc
    if not isinstance(incoming, dict):
        raise SyncError("Die Toolbox-Einstellungen im Paket sind ungültig.")
    target = config_dir() / "settings.json"
    try:
        current = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        current = {}
    if not isinstance(current, dict):
        current = {}
    merged = dict(current)
    for key in STUDIO_SETTINGS_KEYS:
        if key in incoming:
            merged[key] = incoming[key]
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        temporary.write_text(
            json.dumps(merged, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, target)
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _collect_local_files(
    data_dir: Path,
    selection: dict[str, bool],
    *,
    include_sampler_wavs: bool = False,
    snapshot_db: bool = False,
    temp_dir: Path | None = None,
    progress: Progress | None = None,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]], list[str], list[str]]:
    """Collect files that belong to the selected components.

    Returns ``(files, sampler_mapping, included_components, warnings)`` where
    each file has both its local source path and its bundle archive path.
    """
    files: list[dict[str, Any]] = []
    warnings: list[str] = []
    used_sampler_names: set[str] = set()
    sampler_mapping: dict[str, dict[str, str]] = {}
    included: set[str] = set()

    def add_file(source: Path, archive: str, component: str) -> bool:
        try:
            stat = source.stat()
            digest = _sha256_file(source)
        except OSError as exc:
            warnings.append(f"{archive}: konnte nicht gelesen werden ({exc}).")
            return False
        files.append(
            {
                "source": source,
                "archive": archive,
                "component": component,
                "size": stat.st_size,
                "sha256": digest,
            }
        )
        included.add(component)
        return True

    def add_single(relative: str, component: str, *, required_message: str) -> None:
        path = data_dir / relative
        if not path.is_file():
            warnings.append(required_message)
            return
        if add_file(path, relative, component):
            if progress:
                progress(f"{relative} wird gesammelt …")

    if selection.get("database"):
        database = data_dir / "mixxxdb.sqlite"
        if not database.is_file():
            warnings.append("Die lokale Mixxx-Datenbank wurde nicht gefunden.")
        else:
            try:
                inspect_database(database)
            except MixxxDatabaseError as exc:
                warnings.append(exc.message)
            else:
                if snapshot_db:
                    if temp_dir is None:
                        raise SyncError("Interner Fehler: Temporärer Ordner fehlt.")
                    snapshot = temp_dir / "mixxxdb.sqlite"
                    _snapshot_database(database, snapshot)
                    add_file(snapshot, "mixxxdb.sqlite", "database")
                else:
                    add_file(database, "mixxxdb.sqlite", "database")

    if selection.get("analysis"):
        root = data_dir / ANALYSIS_DIR
        if not root.is_dir():
            warnings.append("Der Ordner analysis/ wurde nicht gefunden.")
        else:
            found = False
            seen = 0
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path.is_symlink():
                    continue
                relative = path.relative_to(root)
                if _ignored_content(relative):
                    continue
                add_file(path, f"{ANALYSIS_DIR}/{relative.as_posix()}", "analysis")
                found = True
                seen += 1
                if progress and seen % 1000 == 0:
                    progress(f"Waveform-Analyse: {seen} Dateien gesammelt …")
            if not found:
                warnings.append("analysis/ enthält keine Dateien und wird nicht gesichert.")

    if selection.get("settings"):
        add_single(
            "mixxx.cfg",
            "settings",
            required_message="mixxx.cfg wurde nicht gefunden und wird nicht gesichert.",
        )

    if selection.get("studioSettings"):
        portable = _portable_studio_settings()
        if not portable:
            warnings.append(
                "Toolbox4Mixxx-Einstellungen wurden nicht gefunden und nicht gesichert."
            )
        else:
            if temp_dir is None:
                raise SyncError("Interner Fehler: Temporärer Ordner fehlt.")
            studio_file = temp_dir / STUDIO_SETTINGS_ARCHIVE
            studio_file.write_text(
                json.dumps(portable, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            add_file(studio_file, STUDIO_SETTINGS_ARCHIVE, "studioSettings")

    if selection.get("audio"):
        add_single(
            "soundconfig.xml",
            "audio",
            required_message="soundconfig.xml wurde nicht gefunden und wird nicht gesichert.",
        )

    if selection.get("samplers"):
        sampler_xml = data_dir / "samplers.xml"
        if not sampler_xml.is_file():
            warnings.append("samplers.xml wurde nicht gefunden und wird nicht gesichert.")
        else:
            add_file(sampler_xml, "samplers.xml", "samplers")
            if include_sampler_wavs:
                for group, location in _parse_samplers(sampler_xml):
                    resolved = _resolve_location(location)
                    if resolved is None or not resolved.is_file():
                        warnings.append(
                            f"Sampler-Datei für {group} wurde nicht gefunden: {location}"
                        )
                        continue
                    base = _unique_archive_name(
                        used_sampler_names,
                        f"{_safe_part(group)} - {_safe_part(resolved.name)}",
                    )
                    archive = f"{SAMPLER_FILES_PREFIX}{base}"
                    if add_file(resolved, archive, "samplers"):
                        sampler_mapping[group] = {
                            "archive": archive,
                            "name": Path(archive).name,
                        }
                        if progress:
                            progress(f"Sampler-Datei {resolved.name} wird gesammelt …")

    if selection.get("controllers"):
        root = data_dir / "controllers"
        if not root.is_dir():
            warnings.append("Der Ordner controllers/ wurde nicht gefunden.")
        else:
            found = False
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path.is_symlink():
                    continue
                relative = path.relative_to(root)
                if _ignored_content(relative):
                    continue
                add_file(path, f"controllers/{relative.as_posix()}", "controllers")
                found = True
            if not found:
                warnings.append("controllers/ enthält keine Dateien und wird nicht gesichert.")

    if selection.get("effects"):
        effects_xml = data_dir / "effects.xml"
        if effects_xml.is_file():
            add_file(effects_xml, "effects.xml", "effects")
        root = data_dir / "effects"
        if root.is_dir():
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path.is_symlink():
                    continue
                relative = path.relative_to(root)
                if _ignored_content(relative):
                    continue
                add_file(path, f"effects/{relative.as_posix()}", "effects")
        elif not effects_xml.is_file():
            warnings.append("effects/ und effects.xml wurden nicht gefunden.")

    if progress:
        progress("Lokale Dateien werden geprüft …")
    return files, sampler_mapping, sorted(included, key=COMPONENT_ORDER.index), warnings


def _manifest_files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "archive": entry["archive"],
            "component": entry["component"],
            "size": int(entry["size"]),
            "sha256": entry["sha256"],
        }
        for entry in files
    ]


def _build_manifest(
    *,
    data_dir: Path,
    files: list[dict[str, Any]],
    sampler_mapping: dict[str, dict[str, str]],
    included_components: list[str],
    kind: str = "sync",
) -> dict[str, Any]:
    database = data_dir / "mixxxdb.sqlite"
    return {
        "formatVersion": FORMAT_VERSION,
        "kind": kind,
        "appVersion": __version__,
        "createdAt": _now_iso(),
        "device": socket.gethostname(),
        "platform": sys.platform,
        "mixxxVersion": read_mixxx_version(data_dir),
        "dbSchemaVersion": read_db_schema(database) if database.is_file() else None,
        "trackCount": _local_track_count(database) if database.is_file() else None,
        "components": included_components,
        "selectedComponents": included_components,
        "files": _manifest_files(files),
        "samplerFiles": sampler_mapping,
    }


def _publish_bundle(source: Path, target: Path) -> None:
    """Move a finished package into place without exposing a partial file.

    The archive is always assembled outside the sync folder.  If another
    application (typically a cloud client) briefly holds the destination open,
    wait a little instead of failing immediately.  Moving across volumes is
    handled by a short local copy to a hidden sibling file first.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    last_error: OSError | None = None
    cross_device = False
    for attempt in range(12):
        try:
            os.replace(source, target)
            return
        except OSError as exc:
            last_error = exc
            cross_device = (
                getattr(exc, "winerror", None) == 17 or exc.errno == errno.EXDEV
            )
            if cross_device:
                break
            if not isinstance(exc, PermissionError):
                raise
            time.sleep(0.15 * (attempt + 1))
    if cross_device:
        fallback = target.parent / f".{target.name}.{uuid.uuid4().hex}.copy"
        try:
            shutil.copy2(source, fallback)
            for attempt in range(12):
                try:
                    os.replace(fallback, target)
                    return
                except PermissionError as exc:
                    last_error = exc
                    time.sleep(0.15 * (attempt + 1))
        finally:
            try:
                fallback.unlink()
            except OSError:
                pass
    raise SyncError(
        "Das Sync-Paket konnte nicht in den Sync-Ordner übernommen werden, "
        "weil die Datei gerade von einem anderen Programm verwendet wird. "
        "Bitte den Sync kurz pausieren und erneut versuchen."
    ) from last_error


def _write_bundle(
    target: Path,
    files: list[dict[str, Any]],
    manifest: dict[str, Any],
    progress: Progress | None = None,
    staging_dir: Path | None = None,
) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = staging_dir or target.parent
    staging.mkdir(parents=True, exist_ok=True)
    temporary = staging / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            for index, entry in enumerate(files, 1):
                if entry.get("component") == "analysis":
                    info = zipfile.ZipInfo.from_file(
                        entry["source"], arcname=entry["archive"]
                    )
                    info.compress_type = zipfile.ZIP_STORED
                    with open(entry["source"], "rb") as source, archive.open(
                        info, "w"
                    ) as destination:
                        shutil.copyfileobj(source, destination, length=1024 * 1024)
                else:
                    archive.write(entry["source"], arcname=entry["archive"])
                if progress and (
                    index == 1 or index % 1000 == 0 or index == len(files)
                ):
                    progress(f"Dateien werden gepackt … {index}/{len(files)}")
            archive.writestr(
                MANIFEST_NAME,
                json.dumps(manifest, ensure_ascii=False, indent=2),
            )
        with zipfile.ZipFile(temporary, "r") as archive:
            bad = archive.testzip()
            if bad is not None:
                raise SyncError(f"Das geschriebene Paket ist beschädigt ({bad}).")
        _publish_bundle(temporary, target)
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _read_manifest_from_zip(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        raw = archive.read(MANIFEST_NAME)
        manifest = json.loads(raw.decode("utf-8"))
    except (KeyError, UnicodeDecodeError, ValueError, zipfile.BadZipFile) as exc:
        raise SyncError("Das Sync-Paket enthält kein gültiges Manifest.") from exc
    if not isinstance(manifest, dict):
        raise SyncError("Das Sync-Paket enthält kein gültiges Manifest.")
    return manifest


def _safe_archive_path(name: str) -> str:
    if not isinstance(name, str) or not name:
        raise SyncError("Das Sync-Paket enthält einen ungültigen Dateinamen.")
    path = Path(name.replace("\\", "/"))
    if path.is_absolute() or any(part == ".." for part in path.parts):
        raise SyncError("Das Sync-Paket enthält einen unsicheren Dateipfad.")
    normalized = path.as_posix()
    if normalized == MANIFEST_NAME or normalized.startswith("../"):
        raise SyncError("Das Sync-Paket enthält einen unsicheren Dateipfad.")
    return normalized


def _validate_manifest(manifest: dict[str, Any]) -> None:
    try:
        version = int(manifest.get("formatVersion"))
    except (TypeError, ValueError) as exc:
        raise SyncError("Das Sync-Paket hat keine gültige Formatversion.") from exc
    if version != FORMAT_VERSION:
        raise SyncError(
            f"Das Sync-Paket hat Formatversion {version}; diese App unterstützt "
            f"Version {FORMAT_VERSION}."
        )
    files = manifest.get("files")
    if not isinstance(files, list):
        raise SyncError("Das Sync-Paket enthält keine Dateiliste.")
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise SyncError("Das Sync-Paket enthält einen ungültigen Dateieintrag.")
        archive = _safe_archive_path(str(entry.get("archive") or ""))
        if archive in seen:
            raise SyncError("Das Sync-Paket enthält doppelte Dateieinträge.")
        seen.add(archive)
        if not isinstance(entry.get("size"), int) or not str(entry.get("sha256") or ""):
            raise SyncError("Das Sync-Paket enthält unvollständige Dateiangaben.")
    sampler_files = manifest.get("samplerFiles", {})
    if sampler_files is not None and not isinstance(sampler_files, dict):
        raise SyncError("Das Sync-Paket enthält ungültige Sampler-Angaben.")


def read_bundle(
    folder: Path | str, *, full_validate: bool = False
) -> tuple[dict[str, Any], Path] | None:
    target = bundle_path(folder)
    if not target.is_file():
        return None
    try:
        with zipfile.ZipFile(target, "r") as archive:
            manifest = _read_manifest_from_zip(archive)
            _validate_manifest(manifest)
            if full_validate:
                _validate_archive_contents(archive, manifest)
    except (OSError, zipfile.BadZipFile) as exc:
        raise SyncError(f"Das Sync-Paket konnte nicht gelesen werden: {exc}") from exc
    return manifest, target


def _validate_archive_contents(
    archive: zipfile.ZipFile, manifest: dict[str, Any]
) -> None:
    name_list = archive.namelist()
    if len(name_list) != len(set(name_list)):
        raise SyncError("Das Sync-Paket enthält doppelte Dateieinträge.")
    names = set(name_list)
    for entry in manifest["files"]:
        archive_name = _safe_archive_path(entry["archive"])
        if archive_name not in names:
            raise SyncError(f"Datei fehlt im Paket: {archive_name}")
        try:
            info = archive.getinfo(archive_name)
        except KeyError as exc:
            raise SyncError(f"Datei fehlt im Paket: {archive_name}") from exc
        if info.file_size != entry["size"]:
            raise SyncError(f"Dateigröße stimmt nicht: {archive_name}")
        digest = hashlib.sha256()
        with archive.open(archive_name, "r") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        if digest.hexdigest() != entry["sha256"]:
            raise SyncError(f"Prüfsumme stimmt nicht: {archive_name}")


def _validate_bundle_file(target: Path, manifest: dict[str, Any]) -> None:
    try:
        with zipfile.ZipFile(target, "r") as archive:
            _validate_archive_contents(archive, manifest)
    except (OSError, zipfile.BadZipFile) as exc:
        raise SyncError(f"Das Sync-Paket konnte nicht geprüft werden: {exc}") from exc


def _bundle_info(manifest: dict[str, Any], target: Path) -> dict[str, Any]:
    try:
        stat = target.stat()
        size = stat.st_size
        modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    except OSError:
        size = None
        modified = None
    components = manifest.get("components") or []
    if not isinstance(components, list):
        components = []
    return {
        "fileName": target.name,
        "path": str(target),
        "sizeBytes": size,
        "modifiedAt": modified,
        "createdAt": manifest.get("createdAt"),
        "device": manifest.get("device"),
        "appVersion": manifest.get("appVersion"),
        "mixxxVersion": manifest.get("mixxxVersion"),
        "dbSchemaVersion": manifest.get("dbSchemaVersion"),
        "trackCount": manifest.get("trackCount"),
        "components": [c for c in components if c in COMPONENT_DEFS],
        "fileCount": len(manifest.get("files") or []),
        "samplerCount": len(manifest.get("samplerFiles") or {}),
    }


def _require_mixxx_closed() -> None:
    state = is_mixxx_running()
    if state is True:
        raise SyncError(
            "Mixxx läuft noch. Bitte schließe Mixxx und versuche es danach erneut."
        )
    if state is None:
        raise SyncError(
            "Der Mixxx-Prozess konnte nicht geprüft werden. Bitte schließe Mixxx "
            "und versuche es erneut."
        )


def _db_version_warnings(
    *,
    data_dir: Path,
    manifest: dict[str, Any],
    selection: dict[str, bool],
) -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    blocking: list[str] = []
    included = set(manifest.get("components") or [])
    bundle_db = "database" in included
    bundled_schema = manifest.get("dbSchemaVersion")
    local_database = data_dir / "mixxxdb.sqlite"
    local_schema = read_db_schema(local_database) if local_database.is_file() else None
    bundled_version = manifest.get("mixxxVersion")
    local_version = read_mixxx_version(data_dir)

    if bundled_version and local_version and bundled_version != local_version:
        warnings.append(
            f"Paket: Mixxx {bundled_version}; lokal: Mixxx {local_version}. "
            "Die Versionen unterscheiden sich."
        )

    if bundle_db and selection.get("database"):
        if bundled_schema is None:
            warnings.append("Das Paket enthält keine Schema-Version der Datenbank.")
        elif local_schema is not None:
            try:
                bundled_number = int(bundled_schema)
            except (TypeError, ValueError):
                bundled_number = None
            if bundled_number is not None and bundled_number > local_schema:
                blocking.append(
                    f"Das Paket nutzt Datenbank-Schema {bundled_number}, deine lokale "
                    f"Mixxx-Installation nur Schema {local_schema}. Bitte aktualisiere "
                    "zuerst Mixxx."
                )
            elif bundled_number is not None and bundled_number < local_schema:
                warnings.append(
                    f"Das Paket hat Datenbank-Schema {bundled_number}; lokal ist "
                    f"Schema {local_schema} aktiv. Mixxx wird die Datenbank eventuell "
                    "beim nächsten Start aktualisieren."
                )

    return warnings, blocking


def _local_comparison(
    data_dir: Path,
    selection: dict[str, bool],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    with _temp_directory(config_dir(), "mixxx-studio-compare-") as temp_dir:
        local_files, _, included, warnings = _collect_local_files(
            data_dir,
            selection,
            include_sampler_wavs=False,
            snapshot_db=bool(selection.get("database")),
            temp_dir=temp_dir,
        )
    local_map = {
        entry["archive"]: entry["sha256"]
        for entry in local_files
        if not entry["archive"].startswith(SAMPLER_FILES_PREFIX)
    }
    bundle_included = set(manifest.get("components") or [])
    component_states: dict[str, str] = {}
    changed_components: list[str] = []
    for component in COMPONENT_ORDER:
        if not selection.get(component):
            continue
        bundle_entries = {
            entry["archive"]: entry["sha256"]
            for entry in manifest.get("files") or []
            if entry.get("component") == component
            and not str(entry.get("archive") or "").startswith(SAMPLER_FILES_PREFIX)
        }
        if not bundle_entries:
            if component in bundle_included:
                component_states[component] = "empty"
            else:
                component_states[component] = "missing"
            continue
        local_entries = {
            archive: digest
            for archive, digest in local_map.items()
            if archive in bundle_entries
        }
        if local_entries == bundle_entries:
            component_states[component] = "identical"
        else:
            component_states[component] = "different"
            changed_components.append(component)
    return {
        "states": component_states,
        "changedComponents": changed_components,
        "warnings": warnings,
        "localIncluded": included,
    }


def _existing_bundle_warnings(comparison: dict[str, Any]) -> list[str]:
    changed = comparison.get("changedComponents") or []
    if not changed:
        return []
    labels = [COMPONENT_DEFS[c]["label"] for c in changed if c in COMPONENT_DEFS]
    return [
        "Das vorhandene Paket weicht in "
        + ", ".join(labels)
        + " vom lokalen Stand ab und wird beim Sichern ersetzt."
    ]


def _file_entries_by_component(
    manifest: dict[str, Any], component: str
) -> list[dict[str, Any]]:
    return [
        entry
        for entry in manifest.get("files") or []
        if entry.get("component") == component
    ]


def _format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.1f} GB".replace(".", ",")
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.0f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"


def _analysis_size_warning(data_dir: Path) -> str | None:
    root = data_dir / ANALYSIS_DIR
    if not root.is_dir():
        return "Der Ordner analysis/ wurde nicht gefunden."
    total = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        if _ignored_content(path.relative_to(root)):
            continue
        try:
            total += path.stat().st_size
        except OSError:
            continue
    if total == 0:
        return "analysis/ enthält keine Dateien."
    if total >= 100 * 1024 * 1024:
        return (
            f"Waveform-Analyse: {_format_size(total)}. Das Sync-Paket wird "
            "entsprechend groß; Sichern und Wiederherstellen können länger dauern."
        )
    return None


def preview_save(
    folder: Path | str,
    selection: dict[str, bool],
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    data_dir = mixxx_data_dir(db_path)
    selected = normalize_selection(selection)
    if not any(selected.values()):
        raise SyncError("Bitte mindestens einen Baustein auswählen.")
    folder_path = normalize_folder(folder)
    target = bundle_path(folder_path)
    warnings: list[str] = []
    blocking: list[str] = []
    if is_mixxx_running() is True:
        blocking.append(
            "Mixxx läuft. Bitte schließe Mixxx, bevor du sicherst."
        )
    elif is_mixxx_running() is None:
        blocking.append(
            "Der Mixxx-Prozess konnte nicht geprüft werden. Bitte schließe "
            "Mixxx und versuche es erneut."
        )
    comparison: dict[str, Any] | None = None
    bundle_manifest: dict[str, Any] | None = None
    if target.is_file():
        try:
            loaded = read_bundle(folder_path)
        except SyncError as exc:
            warnings.append(
                f"Das vorhandene Paket konnte nicht gelesen werden ({exc}) und wird ersetzt."
            )
        else:
            if loaded:
                bundle_manifest = loaded[0]
                bundle_warnings, bundle_blocking = _db_version_warnings(
                    data_dir=data_dir,
                    manifest=bundle_manifest,
                    selection=selected,
                )
                warnings.extend(bundle_warnings)
                warnings.extend(bundle_blocking)
                comparison = _local_comparison(data_dir, selected, bundle_manifest)
                warnings.extend(comparison.get("warnings") or [])
                warnings.extend(_existing_bundle_warnings(comparison))
                warnings.append(
                    "Im Sync-Ordner liegt bereits ein Paket. Beim Sichern wird es "
                    "vollständig ersetzt."
                )
    if not any(selection_for_manifest(selected)):
        blocking.append("Bitte mindestens einen Baustein auswählen.")
    if selected.get("analysis"):
        analysis_warning = _analysis_size_warning(data_dir)
        if analysis_warning:
            warnings.append(analysis_warning)
    return {
        "action": "save",
        "folder": str(folder_path),
        "canProceed": not blocking,
        "blocking": blocking,
        "warnings": warnings,
        "bundle": _bundle_info(bundle_manifest, target) if bundle_manifest else None,
        "comparison": comparison,
    }


def preview_restore(
    folder: Path | str,
    selection: dict[str, bool],
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    selected = normalize_selection(selection)
    data_dir = mixxx_data_dir(db_path)
    folder_path = normalize_folder(folder)
    target = bundle_path(folder_path)
    warnings: list[str] = []
    blocking: list[str] = []
    if is_mixxx_running() is True:
        blocking.append(
            "Mixxx läuft. Bitte schließe Mixxx, bevor du wiederherstellst."
        )
    elif is_mixxx_running() is None:
        blocking.append(
            "Der Mixxx-Prozess konnte nicht geprüft werden. Bitte schließe "
            "Mixxx und versuche es erneut."
        )
    comparison: dict[str, Any] | None = None
    bundle_manifest: dict[str, Any] | None = None

    if not any(selected.values()):
        blocking.append("Bitte mindestens einen Baustein auswählen.")
    if selected.get("analysis") and not selected.get("database"):
        warnings.append(
            "Waveform-Analyse wird ohne Datenbank wiederhergestellt. Die Dateien "
            "sind an Analyse-IDs der Mixxx-Datenbank gebunden; wähle die Datenbank "
            "am besten mit aus."
        )
    loaded = read_bundle(folder_path)
    if loaded is None:
        blocking.append(
            f"Im Sync-Ordner wurde kein Paket gefunden ({target.name})."
        )
    else:
        bundle_manifest, _ = loaded
        try:
            _validate_bundle_file(target, bundle_manifest)
        except SyncError as exc:
            blocking.append(str(exc))
        else:
            bundle_warnings, bundle_blocking = _db_version_warnings(
                data_dir=data_dir,
                manifest=bundle_manifest,
                selection=selected,
            )
            warnings.extend(bundle_warnings)
            blocking.extend(bundle_blocking)
            if "database" in selected and bundle_manifest.get("dbSchemaVersion") is not None:
                local_database = data_dir / "mixxxdb.sqlite"
                if _database_sidecars(local_database):
                    blocking.append(
                        "Mixxx hat die lokale Datenbank nicht sauber geschlossen "
                        "(WAL-Dateien vorhanden). Bitte Mixxx öffnen, sauber beenden "
                        "und erneut versuchen."
                    )
            available = set(bundle_manifest.get("components") or [])
            analysis_bytes = sum(
                int(entry.get("size") or 0)
                for entry in bundle_manifest.get("files") or []
                if entry.get("component") == "analysis"
            )
            if selected.get("analysis") and analysis_bytes >= 100 * 1024 * 1024:
                warnings.append(
                    f"Waveform-Analyse im Paket: {_format_size(analysis_bytes)}. "
                    "Das Wiederherstellen kann länger dauern."
                )
            selected_available = [c for c in COMPONENT_ORDER if selected.get(c) and c in available]
            for component in COMPONENT_ORDER:
                if selected.get(component) and component not in available:
                    warnings.append(
                        f"{COMPONENT_DEFS[component]['label']} ist im Paket nicht "
                        "enthalten und wird nicht wiederhergestellt."
                    )
            if not selected_available:
                blocking.append("Kein ausgewählter Baustein ist im Paket enthalten.")
            comparison = _local_comparison(data_dir, selected, bundle_manifest)
            warnings.extend(comparison.get("warnings") or [])
            changed = comparison.get("changedComponents") or []
            identical_selected = [
                c
                for c in COMPONENT_ORDER
                if selected.get(c)
                and comparison["states"].get(c) == "identical"
            ]
            if changed:
                labels = [COMPONENT_DEFS[c]["label"] for c in changed]
                warnings.append(
                    "Lokale Daten weichen in folgender Auswahl vom Paket ab und werden "
                    "ersetzt: " + ", ".join(labels) + "."
                )
            if not changed and identical_selected:
                warnings.append(
                    "Der lokale Stand ist für die ausgewählten Bausteine bereits "
                    "identisch mit dem Paket."
                )

    return {
        "action": "restore",
        "folder": str(folder_path),
        "canProceed": not blocking,
        "blocking": blocking,
        "warnings": warnings,
        "bundle": _bundle_info(bundle_manifest, target) if bundle_manifest else None,
        "comparison": comparison,
    }


def save_to_folder(
    folder: Path | str,
    selection: dict[str, bool],
    db_path: str | Path | None = None,
    progress: Progress | None = None,
) -> dict[str, Any]:
    _require_mixxx_closed()
    selected = normalize_selection(selection)
    if not any(selected.values()):
        raise SyncError("Bitte mindestens einen Baustein auswählen.")
    folder_path = normalize_folder(folder)
    folder_path.mkdir(parents=True, exist_ok=True)
    if not folder_path.is_dir():
        raise SyncError("Der Sync-Ordner konnte nicht angelegt werden.")
    data_dir = mixxx_data_dir(db_path)

    if progress:
        progress("Lokale Mixxx-Dateien werden geprüft …")
    warnings_preexisting: list[str] = []
    target = bundle_path(folder_path)
    if target.is_file():
        try:
            loaded = read_bundle(folder_path)
        except SyncError as exc:
            warnings_preexisting.append(str(exc))
        else:
            if loaded:
                manifest = loaded[0]
                warnings_preexisting.append(
                    "Das vorhandene Sync-Paket wurde durch den neuen Stand ersetzt."
                )
                version_warnings, _ = _db_version_warnings(
                    data_dir=data_dir, manifest=manifest, selection=selected
                )
                warnings_preexisting.extend(version_warnings)

    with _temp_directory(config_dir(), "mixxx-studio-sync-") as temp_dir:
        files, sampler_mapping, included, collection_warnings = _collect_local_files(
            data_dir,
            selected,
            include_sampler_wavs=True,
            snapshot_db=True,
            temp_dir=temp_dir,
            progress=progress,
        )
        if not files:
            detail = " ".join(collection_warnings).strip()
            raise SyncError(
                "Es wurden keine passenden Dateien gefunden."
                + (f" {detail}" if detail else "")
            )
        if progress:
            progress("Sync-Paket wird geschrieben …")
        manifest = _build_manifest(
            data_dir=data_dir,
            files=files,
            sampler_mapping=sampler_mapping,
            included_components=included,
        )
        _write_bundle(
            target,
            files,
            manifest,
            progress=progress,
            staging_dir=temp_dir,
        )
    if progress:
        progress("Paket wird geprüft …")
    loaded = read_bundle(folder_path)
    if loaded is None:
        raise SyncError("Das Sync-Paket wurde nicht geschrieben.")
    info = _bundle_info(loaded[0], loaded[1])
    warnings = warnings_preexisting + collection_warnings
    if progress:
        progress("Fertig.")
    return {
        "path": str(target),
        "bundle": info,
        "warnings": warnings,
        "components": included,
    }


def _database_sidecars(database: Path) -> bool:
    return any(
        Path(str(database) + suffix).exists()
        for suffix in ("-wal", "-shm", "-journal")
    )


def _rollback_archive(
    data_dir: Path,
    selection: dict[str, bool],
    progress: Progress | None = None,
) -> Path | None:
    if progress:
        progress("Lokaler Sicherungsstand wird erstellt …")
    with _temp_directory(config_dir(), "mixxx-studio-backup-") as temp_dir:
        files, sampler_mapping, included, _ = _collect_local_files(
            data_dir,
            selection,
            include_sampler_wavs=True,
            snapshot_db=True,
            temp_dir=temp_dir,
            progress=None,
        )
        if not files:
            return None
        manifest = _build_manifest(
            data_dir=data_dir,
            files=files,
            sampler_mapping=sampler_mapping,
            included_components=included,
            kind="rollback",
        )
        directory = backup_dir()
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / (
            "Toolbox4Mixxx-vor-Restore-"
            + datetime.now().strftime("%Y%m%d-%H%M%S")
            + ".zip"
        )
        if target.exists():
            target = directory / (
                "Toolbox4Mixxx-vor-Restore-"
                + datetime.now().strftime("%Y%m%d-%H%M%S")
                + "-"
                + uuid.uuid4().hex[:6]
                + ".zip"
            )
        _write_bundle(
            target,
            files,
            manifest,
            progress=progress,
            staging_dir=temp_dir,
        )
        return target


def _extract_member(archive: zipfile.ZipFile, name: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        with archive.open(name, "r") as source, open(temporary, "wb") as destination:
            shutil.copyfileobj(source, destination, length=1024 * 1024)
            destination.flush()
            os.fsync(destination.fileno())
        os.replace(temporary, target)
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _replace_directory(source_dir: Path, target_dir: Path) -> None:
    if not source_dir.is_dir():
        return
    old_dir: Path | None = None
    if target_dir.exists():
        old_dir = target_dir.parent / f".mixxx-studio-old-{uuid.uuid4().hex}"
        target_dir.rename(old_dir)
    try:
        shutil.move(str(source_dir), str(target_dir))
    except Exception:
        if old_dir is not None and old_dir.exists() and not target_dir.exists():
            old_dir.rename(target_dir)
        raise
    else:
        if old_dir is not None:
            shutil.rmtree(old_dir, ignore_errors=True)


def _rewrite_sampler_locations(
    sampler_xml: Path,
    sampler_mapping: dict[str, dict[str, str]],
    local_sampler_dir: Path,
) -> list[str]:
    warnings: list[str] = []
    try:
        tree = ET.parse(sampler_xml)
        root = tree.getroot()
    except (OSError, ET.ParseError) as exc:
        warnings.append(f"samplers.xml konnte nicht angepasst werden: {exc}")
        return warnings
    changed = False
    for node in root.findall("sampler"):
        group = str(node.get("group") or "")
        mapping = sampler_mapping.get(group)
        if not mapping:
            continue
        local_name = Path(str(mapping.get("name") or "")).name
        if not local_name:
            continue
        local_path = local_sampler_dir / local_name
        node.set("location", local_path.as_posix())
        changed = True
    if changed:
        temporary = sampler_xml.parent / f".{sampler_xml.name}.{uuid.uuid4().hex}.tmp"
        try:
            tree.write(temporary, encoding="utf-8", xml_declaration=True)
            os.replace(temporary, sampler_xml)
        finally:
            try:
                temporary.unlink()
            except OSError:
                pass
    return warnings


def restore_from_folder(
    folder: Path | str,
    selection: dict[str, bool],
    db_path: str | Path | None = None,
    progress: Progress | None = None,
) -> dict[str, Any]:
    _require_mixxx_closed()
    selected = normalize_selection(selection)
    if not any(selected.values()):
        raise SyncError("Bitte mindestens einen Baustein auswählen.")
    folder_path = normalize_folder(folder)
    target = bundle_path(folder_path)
    loaded = read_bundle(folder_path, full_validate=True)
    if loaded is None:
        raise SyncError(f"Im Sync-Ordner wurde kein Paket gefunden ({target.name}).")
    manifest, bundle_file = loaded
    if progress:
        progress("Paket und Versionen werden geprüft …")
    warnings: list[str] = []
    blocking: list[str] = []
    version_warnings, version_blocking = _db_version_warnings(
        data_dir=mixxx_data_dir(db_path), manifest=manifest, selection=selected
    )
    warnings.extend(version_warnings)
    blocking.extend(version_blocking)
    if blocking:
        raise SyncError(" ".join(blocking))

    data_dir = mixxx_data_dir(db_path)
    available = set(manifest.get("components") or [])
    restore_components = [
        component
        for component in COMPONENT_ORDER
        if selected.get(component) and component in available
    ]
    for component in COMPONENT_ORDER:
        if selected.get(component) and component not in available:
            warnings.append(
                f"{COMPONENT_DEFS[component]['label']} ist im Paket nicht enthalten "
                "und wird nicht wiederhergestellt."
            )
    if not restore_components:
        raise SyncError("Kein ausgewählter Baustein ist im Paket enthalten.")
    database_target = data_dir / "mixxxdb.sqlite"
    if "database" in restore_components and _database_sidecars(database_target):
        raise SyncError(
            "Mixxx hat die lokale Datenbank nicht sauber geschlossen (WAL-Dateien "
            "vorhanden). Bitte Mixxx öffnen, sauber beenden und erneut versuchen."
        )
    rollback: Path | None = None
    try:
        if progress:
            progress("Lokaler Stand wird vor dem Ersetzen gesichert …")
        rollback = _rollback_archive(data_dir, selected, progress)

        if progress:
            progress("Paket wird entpackt …")
        with _temp_directory(data_dir, ".mixxx-studio-restore-") as temp_dir:
            with zipfile.ZipFile(bundle_file, "r") as archive:
                for entry in manifest["files"]:
                    archive_name = _safe_archive_path(entry["archive"])
                    component = entry["component"]
                    if component not in restore_components:
                        continue
                    if archive_name.startswith(SAMPLER_FILES_PREFIX):
                        continue
                    destination = temp_dir / archive_name
                    _extract_member(archive, archive_name, destination)

                if "database" in restore_components:
                    extracted_db = temp_dir / "mixxxdb.sqlite"
                    if not extracted_db.is_file():
                        raise SyncError("Die Datenbank fehlt im Paket.")
                    _quick_check_database(extracted_db)
                    try:
                        inspect_database(extracted_db)
                    except MixxxDatabaseError as exc:
                        raise SyncError(
                            f"Die Datenbank im Paket ist ungültig: {exc.message}"
                        ) from exc

                if "controllers" in restore_components:
                    source = temp_dir / "controllers"
                    if source.is_dir() and any(source.iterdir()):
                        if progress:
                            progress("Controller-Mappings werden ersetzt …")
                        _replace_directory(source, data_dir / "controllers")
                if "effects" in restore_components:
                    source = temp_dir / "effects"
                    if source.is_dir() and any(source.iterdir()):
                        if progress:
                            progress("Effekt-Presets werden ersetzt …")
                        _replace_directory(source, data_dir / "effects")
                if "analysis" in restore_components:
                    source = temp_dir / ANALYSIS_DIR
                    if source.is_dir() and any(source.iterdir()):
                        if progress:
                            progress("Waveform-Analyse wird ersetzt …")
                        _replace_directory(source, data_dir / ANALYSIS_DIR)

                if "database" in restore_components and progress:
                    progress("Datenbank wird eingespielt …")
                for fixed_name in (
                    "mixxxdb.sqlite",
                    "mixxx.cfg",
                    "soundconfig.xml",
                    "effects.xml",
                    "samplers.xml",
                ):
                    extracted = temp_dir / fixed_name
                    if extracted.is_file():
                        destination = data_dir / fixed_name
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(extracted, destination)

                if "studioSettings" in restore_components:
                    extracted = temp_dir / STUDIO_SETTINGS_ARCHIVE
                    if extracted.is_file():
                        _merge_studio_settings(extracted)

                if "samplers" in restore_components:
                    if progress:
                        progress("Sampler-Bank und WAV-Dateien werden wiederhergestellt …")
                    sampler_xml = data_dir / "samplers.xml"
                    sampler_mapping = manifest.get("samplerFiles") or {}
                    if sampler_mapping and sampler_xml.is_file():
                        local_sampler_dir = data_dir / SAMPLER_LOCAL_DIR
                        local_sampler_dir.mkdir(parents=True, exist_ok=True)
                        with zipfile.ZipFile(bundle_file, "r") as archive:
                            for group, mapping in sampler_mapping.items():
                                if not isinstance(mapping, dict):
                                    continue
                                archive_name = _safe_archive_path(
                                    str(mapping.get("archive") or "")
                                )
                                local_name = Path(str(mapping.get("name") or "")).name
                                if not local_name:
                                    continue
                                _extract_member(
                                    archive, archive_name, local_sampler_dir / local_name
                                )
                        warnings.extend(
                            _rewrite_sampler_locations(
                                sampler_xml, sampler_mapping, local_sampler_dir
                            )
                        )
    except Exception as exc:
        message = str(exc)
        if rollback is not None:
            message += f" Lokale Sicherung: {rollback}"
        raise SyncError(message) from exc

    if progress:
        progress("Wiederherstellung wird geprüft …")
    if "database" in restore_components:
        if not database_target.is_file():
            raise SyncError("Die wiederhergestellte Datenbank fehlt.")
        try:
            inspect_database(database_target)
        except MixxxDatabaseError as exc:
            raise SyncError(
                f"Die wiederhergestellte Datenbank ist ungültig: {exc.message}"
            ) from exc
    if progress:
        progress("Fertig.")
    return {
        "restoredComponents": restore_components,
        "backupPath": str(rollback) if rollback else None,
        "warnings": warnings,
        "bundle": _bundle_info(manifest, bundle_file),
    }


def _quick_check_database(path: Path) -> None:
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0
        )
        result = connection.execute("PRAGMA quick_check").fetchone()
    except sqlite3.Error as exc:
        raise SyncError(f"Die wiederhergestellte Datenbank ist beschädigt: {exc}") from exc
    finally:
        if connection is not None:
            connection.close()
    if not result or str(result[0]).casefold() != "ok":
        raise SyncError("Die wiederhergestellte Datenbank hat die Integritätsprüfung nicht bestanden.")


def get_status(
    selection: dict[str, bool],
    folder: Path | str,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    data_dir = mixxx_data_dir(db_path)
    selected = normalize_selection(selection)
    folder_text = str(folder or "").strip()
    folder_path: Path | None = None
    warnings: list[str] = []
    blocking: list[str] = []
    bundle_info: dict[str, Any] | None = None
    if folder_text:
        try:
            folder_path = normalize_folder(folder_text)
        except SyncError as exc:
            warnings.append(str(exc))
    if folder_path is not None:
        target = bundle_path(folder_path)
        if target.is_file():
            try:
                loaded = read_bundle(folder_path)
            except SyncError as exc:
                warnings.append(str(exc))
            else:
                if loaded:
                    manifest, _ = loaded
                    bundle_info = _bundle_info(manifest, target)
                    version_warnings, version_blocking = _db_version_warnings(
                        data_dir=data_dir,
                        manifest=manifest,
                        selection=selected,
                    )
                    warnings.extend(version_warnings)
                    blocking.extend(version_blocking)
    state = is_mixxx_running()
    local = _local_info_for_sync(db_path)
    if state is True:
        warnings.insert(0, "Mixxx läuft. Sync-Vorgänge benötigen ein geschlossenes Mixxx.")
    elif state is None:
        warnings.insert(0, "Der Mixxx-Prozess konnte nicht geprüft werden.")
    return {
        "folder": str(folder_path) if folder_path else "",
        "bundlePath": str(folder_path / BUNDLE_NAME) if folder_path else "",
        "bundle": bundle_info,
        "bundleExists": bundle_info is not None,
        "local": local,
        "mixxxRunning": state,
        "mixxxClosed": state is False,
        "canWrite": state is False and not blocking,
        "warnings": warnings,
        "blocking": blocking,
        "selection": selected,
        "components": [
            {"id": component, **COMPONENT_DEFS[component]}
            for component in COMPONENT_ORDER
        ],
    }
