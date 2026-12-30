"""One-way sync from M3U/M3U8 playlist files into Mixxx playlists."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .backups import create_database_backup
from .database import connect_readonly
from .mixxx_env import require_mixxx_closed

M3U_EXTENSIONS = (".m3u", ".m3u8")


class M3uSyncError(RuntimeError):
    """A user-facing M3U sync problem."""


def _file_url_to_path(value: str) -> str:
    parsed = urllib.parse.urlsplit(value)
    path = urllib.request.url2pathname(urllib.parse.unquote(parsed.path))
    if parsed.netloc and parsed.netloc.casefold() not in {"", "localhost"}:
        path = f"//{parsed.netloc}{path}"
    return path


def _norm_path(value: str | Path) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text.casefold().startswith("file:"):
        text = _file_url_to_path(text)
    text = os.path.expanduser(text)
    try:
        text = os.path.abspath(os.path.normpath(text))
    except (OSError, ValueError):
        return ""
    return os.path.normcase(text)


def _entry_path(entry: str, base_dir: Path) -> str:
    entry = entry.strip()
    if not entry:
        return ""
    if entry.casefold().startswith("file:"):
        return _norm_path(_file_url_to_path(entry))
    windows_drive = len(entry) >= 2 and entry[1] == ":" and entry[0].isalpha()
    if not windows_drive:
        parsed = urllib.parse.urlsplit(entry)
        if parsed.scheme and parsed.scheme.casefold() not in {"file"}:
            # Network URLs are deliberately not library tracks.
            return ""
    candidate = Path(entry)
    if not candidate.is_absolute():
        candidate = base_dir / candidate
    return _norm_path(candidate)


def _read_m3u(path: Path) -> tuple[list[str], str]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    entries: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        entries.append(line)
    return entries, hashlib.sha256(raw).hexdigest()


def _active_library_by_path(connection: sqlite3.Connection) -> dict[str, int]:
    result: dict[str, int] = {}
    for row in connection.execute(
        """
        SELECT l.id, tl.location
        FROM library l
        JOIN track_locations tl ON tl.id = l.location
        WHERE COALESCE(l.mixxx_deleted, 0) = 0
        ORDER BY l.id
        """
    ).fetchall():
        key = _norm_path(str(row["location"] or ""))
        if key and key not in result:
            result[key] = int(row["id"])
    return result


def _playlist_rows(connection: sqlite3.Connection) -> dict[int, dict[str, Any]]:
    return {
        int(row["id"]): {
            "id": int(row["id"]),
            "name": str(row["name"] or ""),
            "hidden": int(row["hidden"] or 0),
        }
        for row in connection.execute("SELECT id, name, hidden FROM playlists").fetchall()
    }


def _playlist_track_ids(connection: sqlite3.Connection, playlist_id: int) -> list[int]:
    return [
        int(row[0])
        for row in connection.execute(
            "SELECT track_id FROM playlisttracks WHERE playlist_id = ? "
            "ORDER BY position, id",
            (playlist_id,),
        ).fetchall()
    ]


def _playlist_columns(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[1]).casefold()
        for row in connection.execute("PRAGMA table_info(\"playlists\")").fetchall()
    }


def _playlist_track_columns(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[1]).casefold()
        for row in connection.execute("PRAGMA table_info(\"playlisttracks\")").fetchall()
    }


def _create_playlist(connection: sqlite3.Connection, name: str) -> int:
    columns = _playlist_columns(connection)
    position = int(
        connection.execute(
            "SELECT COALESCE(MAX(position), 0) FROM playlists"
        ).fetchone()[0]
        or 0
    ) + 1
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data: list[tuple[str, Any]] = [
        ("name", name),
        ("position", position),
        ("hidden", 0),
    ]
    if "date_created" in columns:
        data.append(("date_created", now))
    if "date_modified" in columns:
        data.append(("date_modified", now))
    cursor = connection.execute(
        f"INSERT INTO playlists ({', '.join(item[0] for item in data)}) "
        f"VALUES ({', '.join('?' for _ in data)})",
        tuple(item[1] for item in data),
    )
    return int(cursor.lastrowid)


def _write_playlist_tracks(
    connection: sqlite3.Connection,
    playlist_id: int,
    track_ids: list[int],
    *,
    touch_modified: bool,
) -> None:
    connection.execute(
        "DELETE FROM playlisttracks WHERE playlist_id = ?", (playlist_id,)
    )
    track_columns = _playlist_track_columns(connection)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for position, track_id in enumerate(track_ids, start=1):
        if "pl_datetime_added" in track_columns:
            connection.execute(
                "INSERT INTO playlisttracks "
                "(playlist_id, track_id, position, pl_datetime_added) "
                "VALUES (?, ?, ?, ?)",
                (playlist_id, track_id, position, now),
            )
        else:
            connection.execute(
                "INSERT INTO playlisttracks (playlist_id, track_id, position) "
                "VALUES (?, ?, ?)",
                (playlist_id, track_id, position),
            )
    if touch_modified and "date_modified" in _playlist_columns(connection):
        connection.execute(
            "UPDATE playlists SET date_modified = ? WHERE id = ?",
            (now, playlist_id),
        )


def _unique_playlist_name(
    desired: str,
    existing_names: set[str],
) -> str:
    base = desired.strip() or "M3U Playlist"
    if base.casefold() not in existing_names:
        return base
    counter = 2
    while f"{base} ({counter})".casefold() in existing_names:
        counter += 1
    return f"{base} ({counter})"


def _mapping_entry(
    playlist_id: int,
    playlist_name: str,
    track_count: int,
    missing_count: int,
    file_hash: str,
    *,
    now: str | None = None,
) -> dict[str, Any]:
    return {
        "playlistId": playlist_id,
        "playlistName": playlist_name,
        "trackCount": track_count,
        "missingCount": missing_count,
        "fileHash": file_hash,
        "lastSync": now or datetime.now().isoformat(timespec="seconds"),
    }


def _stored_mapping_for(
    mappings: dict[str, Any], file_name: str
) -> tuple[str | None, dict[str, Any] | None]:
    folded = file_name.casefold()
    for key, value in mappings.items():
        if str(key).casefold() == folded and isinstance(value, dict):
            return str(key), value
    return None, None


def _set_mapping(
    mappings: dict[str, dict[str, Any]],
    file_name: str,
    entry: dict[str, Any],
) -> None:
    folded = file_name.casefold()
    for key in [key for key in mappings if key.casefold() == folded]:
        del mappings[key]
    mappings[file_name] = entry


def _folder_entries(folder_text: str) -> tuple[Path | None, list[Path], list[str]]:
    blocking: list[str] = []
    text = str(folder_text or "").strip()
    if not text:
        blocking.append("Bitte zuerst einen M3U-Ordner auswählen.")
        return None, [], blocking
    folder = Path(text).expanduser()
    try:
        folder = folder.resolve(strict=False)
    except OSError:
        pass
    if not folder.is_dir():
        blocking.append(f"Der M3U-Ordner wurde nicht gefunden: {folder}")
        return folder, [], blocking
    files = sorted(
        (
            path
            for path in folder.iterdir()
            if path.is_file() and path.suffix.casefold() in M3U_EXTENSIONS
        ),
        key=lambda path: (path.name.casefold(), path.name),
    )
    return folder, files, blocking


def _resolve_file(
    path: Path,
    library_by_path: dict[str, int],
) -> tuple[list[int], int, str, list[str]]:
    warnings: list[str] = []
    try:
        entries, file_hash = _read_m3u(path)
    except OSError as exc:
        return [], 0, "", [f"Datei konnte nicht gelesen werden: {exc}"]
    base_dir = path.parent
    track_ids: list[int] = []
    missing = 0
    for entry in entries:
        location = _entry_path(entry, base_dir)
        if not location or not os.path.isfile(location):
            missing += 1
            continue
        track_id = library_by_path.get(location)
        if track_id is None:
            missing += 1
            continue
        track_ids.append(track_id)
    return track_ids, missing, file_hash, warnings


def _build_plan(
    connection: sqlite3.Connection,
    folder_text: str,
    mappings: dict[str, Any],
) -> dict[str, Any]:
    folder, files, blocking = _folder_entries(folder_text)
    warnings: list[str] = []
    library_by_path = _active_library_by_path(connection)
    playlists = _playlist_rows(connection)
    visible = {
        playlist_id: row
        for playlist_id, row in playlists.items()
        if row["hidden"] == 0
    }
    visible_names = {row["name"].casefold() for row in visible.values()}
    existing_mapping_dict = {
        str(key): dict(value)
        for key, value in mappings.items()
        if isinstance(value, dict)
    }
    claimed_ids: set[int] = set()
    claimed_names: set[str] = set()
    file_plans: list[dict[str, Any]] = []

    for path in files:
        file_name = path.name
        base_name = path.stem or file_name
        stored_key, stored = _stored_mapping_for(existing_mapping_dict, file_name)
        track_ids, missing_count, file_hash, read_warnings = _resolve_file(
            path, library_by_path
        )
        plan_warnings = list(read_warnings)
        if read_warnings:
            file_plans.append(
                {
                    "fileName": file_name,
                    "path": str(path),
                    "playlistAction": "skipped",
                    "playlistId": stored.get("playlistId") if stored else None,
                    "playlistName": stored.get("playlistName") if stored else None,
                    "trackCount": 0,
                    "missingCount": 0,
                    "added": 0,
                    "removed": 0,
                    "changed": False,
                    "canApply": False,
                    "warnings": plan_warnings,
                    "blocking": [],
                    "_path": path,
                    "_trackIds": [],
                    "_currentTrackIds": [],
                    "_mapping": stored,
                    "_create": False,
                    "_adopt": False,
                    "_update": False,
                }
            )
            continue

        if missing_count:
            song_label = "Song" if missing_count == 1 else "Songs"
            plan_warnings.append(
                f"{missing_count} {song_label} nicht in der Bibliothek oder am Speicherort "
                "gefunden und werden übersprungen."
            )

        target_id: int | None = None
        action = ""
        plan_blocking: list[str] = []
        intended_name = base_name
        stored_id = None
        if stored is not None:
            value = stored.get("playlistId")
            if isinstance(value, int) and value > 0:
                stored_id = value
                if value in playlists:
                    if playlists[value]["hidden"] != 0:
                        plan_blocking.append(
                            f"Playlist-ID {value} gehört zu einer versteckten Playlist."
                        )
                    elif value in claimed_ids:
                        plan_blocking.append(
                            f"Playlist-ID {value} ist bereits einer anderen M3U-Datei zugeordnet."
                        )
                    else:
                        target_id = value
                        intended_name = visible[value]["name"]
                        action = "update"
                else:
                    plan_warnings.append(
                        f"Die gespeicherte Playlist-ID {value} existiert nicht mehr."
                    )

        if target_id is None and not plan_blocking:
            candidates = [
                row
                for playlist_id, row in visible.items()
                if row["name"].casefold() == base_name.casefold()
                and playlist_id not in claimed_ids
            ]
            if candidates:
                chosen = sorted(candidates, key=lambda row: row["id"])[0]
                target_id = int(chosen["id"])
                intended_name = chosen["name"]
                action = "adopt"
                if len(candidates) > 1:
                    plan_warnings.append(
                        f"Mehrere Playlists heißen „{base_name}“; verwendet wird ID {target_id}."
                    )
            else:
                name = _unique_playlist_name(
                    base_name, visible_names | claimed_names
                )
                intended_name = name
                action = "create"
                claimed_names.add(name.casefold())

        if plan_blocking:
            file_plans.append(
                {
                    "fileName": file_name,
                    "path": str(path),
                    "playlistAction": "blocked",
                    "playlistId": stored.get("playlistId") if stored else None,
                    "playlistName": intended_name,
                    "trackCount": len(track_ids),
                    "missingCount": missing_count,
                    "added": 0,
                    "removed": 0,
                    "changed": False,
                    "canApply": False,
                    "warnings": plan_warnings,
                    "blocking": plan_blocking,
                    "_path": path,
                    "_trackIds": track_ids,
                    "_currentTrackIds": [],
                    "_mapping": stored,
                    "_create": False,
                    "_adopt": False,
                    "_update": False,
                }
            )
            continue

        if not track_ids:
            file_plans.append(
                {
                    "fileName": file_name,
                    "path": str(path),
                    "playlistAction": "skipped",
                    "playlistId": target_id,
                    "playlistName": intended_name if target_id is not None else None,
                    "trackCount": 0,
                    "missingCount": missing_count,
                    "added": 0,
                    "removed": 0,
                    "changed": False,
                    "canApply": False,
                    "warnings": plan_warnings
                    + [
                        "Keine vorhandenen Bibliothek-Tracks in der M3U-Datei; "
                        "die Playlist bleibt unverändert."
                    ],
                    "blocking": [],
                    "_path": path,
                    "_trackIds": [],
                    "_currentTrackIds": [],
                    "_mapping": stored,
                    "_create": False,
                    "_adopt": False,
                    "_update": False,
                }
            )
            continue

        current_ids = (
            _playlist_track_ids(connection, target_id)
            if target_id is not None
            else []
        )
        changed = action == "create" or current_ids != track_ids
        if action == "update" and not changed:
            action = "unchanged"
        if target_id is not None:
            claimed_ids.add(target_id)
        if target_id in visible:
            claimed_names.add(visible[target_id]["name"].casefold())

        added = len(set(track_ids) - set(current_ids))
        removed = len(set(current_ids) - set(track_ids))
        file_plans.append(
            {
                "fileName": file_name,
                "path": str(path),
                "playlistAction": action,
                "playlistId": target_id,
                "playlistName": intended_name,
                "trackCount": len(track_ids),
                "missingCount": missing_count,
                "added": added,
                "removed": removed,
                "changed": changed,
                "canApply": action in {"create", "adopt", "update"},
                "warnings": plan_warnings,
                "blocking": [],
                "_path": path,
                "_trackIds": track_ids,
                "_currentTrackIds": current_ids,
                "_mapping": stored,
                "_create": action == "create",
                "_adopt": action == "adopt",
                "_update": action == "update",
            }
        )

    has_changes = any(
        plan["_create"] or plan["_adopt"] or plan["_update"]
        for plan in file_plans
    )
    skipped_count = sum(
        1 for plan in file_plans if plan["playlistAction"] == "skipped"
    )
    blocked_count = sum(
        1 for plan in file_plans if plan["playlistAction"] == "blocked"
    )
    file_label = "M3U-Datei" if len(files) == 1 else "M3U-Dateien"
    summary = (
        f"{len(files)} {file_label} gefunden, "
        f"{sum(1 for plan in file_plans if plan['_create'])} neu, "
        f"{sum(1 for plan in file_plans if plan['_adopt'])} übernommen, "
        f"{sum(1 for plan in file_plans if plan['_update'])} aktualisiert."
        if files
        else "Im M3U-Ordner wurden keine M3U-Dateien gefunden."
    )
    if files and (skipped_count or blocked_count):
        summary += f" {skipped_count} übersprungen, {blocked_count} blockiert."
    if not has_changes and not skipped_count and not blocked_count:
        summary = (
            "Die M3U-Playlists sind bereits aktuell."
            if files
            else summary
        )
    return {
        "folder": str(folder) if folder is not None else str(folder_text or ""),
        "folderSet": bool(str(folder_text or "").strip()),
        "folderExists": folder is not None and folder.is_dir(),
        "files": file_plans,
        "blocking": blocking,
        "warnings": warnings,
        "hasChanges": has_changes,
        "summary": summary,
        "_filePlans": file_plans,
    }


def _public_file_plan(plan: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in plan.items() if not key.startswith("_")}


def _public_plan(plan: dict[str, Any]) -> dict[str, Any]:
    return {
        "folder": plan["folder"],
        "folderSet": plan["folderSet"],
        "folderExists": plan["folderExists"],
        "files": [_public_file_plan(item) for item in plan["_filePlans"]],
        "blocking": list(plan["blocking"]),
        "warnings": list(plan["warnings"]),
        "hasChanges": plan["hasChanges"],
        "canProceed": not plan["blocking"],
        "summary": plan["summary"],
    }


def _stored_mapping_status(
    mappings: dict[str, Any],
    file_names: set[str],
    playlists: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for file_name, value in sorted(mappings.items(), key=lambda item: str(item[0]).casefold()):
        if not isinstance(value, dict):
            continue
        playlist_id = value.get("playlistId")
        playlist = playlists.get(playlist_id) if isinstance(playlist_id, int) else None
        rows.append(
            {
                "fileName": str(file_name),
                "playlistId": playlist_id if isinstance(playlist_id, int) else None,
                "playlistName": playlist["name"] if playlist else value.get("playlistName"),
                "filePresent": str(file_name).casefold() in file_names,
                "playlistExists": playlist is not None and playlist["hidden"] == 0,
                "lastSync": value.get("lastSync"),
                "trackCount": value.get("trackCount"),
                "missingCount": value.get("missingCount"),
            }
        )
    return rows


def preview_m3u_sync(
    db_path: Path | str,
    folder: str,
    mappings: Any = None,
) -> dict[str, Any]:
    mapping_dict = {
        str(key): dict(value)
        for key, value in (mappings or {}).items()
        if isinstance(value, dict)
    }
    with connect_readonly(db_path) as connection:
        plan = _build_plan(connection, folder, mapping_dict)
        playlists = _playlist_rows(connection)
    result = _public_plan(plan)
    result["storedMappings"] = _stored_mapping_status(
        mapping_dict,
        {path.name.casefold() for path in _folder_entries(folder)[1]},
        playlists,
    )
    return result


def apply_m3u_sync(
    db_path: Path | str,
    folder: str,
    mappings: Any = None,
) -> dict[str, Any]:
    try:
        require_mixxx_closed()
    except RuntimeError as exc:
        raise M3uSyncError(str(exc)) from exc
    mapping_dict = {
        str(key): dict(value)
        for key, value in (mappings or {}).items()
        if isinstance(value, dict)
    }
    with connect_readonly(db_path) as connection:
        preview = _build_plan(connection, folder, mapping_dict)
    if preview["blocking"]:
        raise M3uSyncError(" ".join(preview["blocking"]))
    if not preview["hasChanges"]:
        result = _public_plan(preview)
        result["applied"] = False
        result["backupPath"] = None
        result["mappings"] = mapping_dict
        return result

    backup = create_database_backup(db_path, "m3u")
    connection = sqlite3.connect(
        Path(db_path).expanduser().resolve(), timeout=5.0, isolation_level=None
    )
    connection.row_factory = sqlite3.Row
    new_mappings = {key: dict(value) for key, value in mapping_dict.items()}
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("BEGIN IMMEDIATE")
        plan = _build_plan(connection, folder, mapping_dict)
        if plan["blocking"]:
            raise M3uSyncError(" ".join(plan["blocking"]))
        for file_plan in plan["_filePlans"]:
            action = file_plan["playlistAction"]
            if action not in {"create", "adopt", "update"}:
                continue
            if not file_plan["_trackIds"]:
                continue
            playlist_id = file_plan["playlistId"]
            if file_plan["_create"]:
                playlist_id = _create_playlist(connection, file_plan["playlistName"])
            elif playlist_id is None:
                continue
            if file_plan["_create"] or file_plan["_update"] or file_plan["_adopt"]:
                if file_plan["changed"] or file_plan["_create"]:
                    _write_playlist_tracks(
                        connection,
                        int(playlist_id),
                        list(file_plan["_trackIds"]),
                        touch_modified=True,
                    )
            file_plan["playlistId"] = playlist_id
            playlist_name = file_plan["playlistName"]
            new_mappings = dict(
                {
                    key: value
                    for key, value in new_mappings.items()
                    if str(key).casefold() != str(file_plan["fileName"]).casefold()
                }
            )
            _set_mapping(
                new_mappings,
                file_plan["fileName"],
                _mapping_entry(
                    int(playlist_id),
                    str(playlist_name or ""),
                    len(file_plan["_trackIds"]),
                    int(file_plan["missingCount"]),
                    str(file_plan.get("fileHash") or _hash_file(file_plan["_path"])),
                    now=datetime.now().isoformat(timespec="seconds"),
                ),
            )
        connection.execute("COMMIT")
    except (sqlite3.Error, M3uSyncError) as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise M3uSyncError(
            f"M3U-Sync fehlgeschlagen: {exc}. Sicherung: {backup}"
        ) from exc
    finally:
        connection.close()
    result = _public_plan(plan)
    result.update(
        {
            "applied": True,
            "backupPath": str(backup),
            "mappings": new_mappings,
        }
    )
    return result


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
