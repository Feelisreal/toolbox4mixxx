"""Main-genre selection and genre crate synchronisation.

The main genres and their manually assigned subgenres live in Toolbox4Mixxx
settings. Mixxx crates are rebuilt from that configuration, never inferred
from existing crate membership.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable

from .backups import create_database_backup
from .database import connect_readonly
from .mixxx_env import require_mixxx_closed

NO_GENRE_LABEL = "Ohne Genre"
ASSIGN_CRATE_NAME = "Genre Zuordnen"

ROLE_MAIN = "main"
ROLE_SUB = "sub"
ROLE_UNASSIGNED = "unassigned"


class GenreError(RuntimeError):
    """A user-facing genre configuration problem."""


def genre_key(value: Any) -> str:
    """Case-insensitive, whitespace-trimmed key used for lookups."""
    return str(value or "").strip().casefold()


def genre_label(value: Any) -> str:
    text = str(value or "")
    return NO_GENRE_LABEL if not text.strip() else text


def _clean_genre(raw: Any) -> str:
    if raw is None:
        return ""
    text = str(raw)
    return text if text.strip() else ""


def _load_context(connection: sqlite3.Connection) -> dict[str, Any]:
    entries: dict[str, int] = {}
    tracks_by_genre: dict[str, set[int]] = {}
    active_rows = connection.execute(
        """
        SELECT l.id, l.genre
        FROM library l
        WHERE COALESCE(l.mixxx_deleted, 0) = 0
        """
    ).fetchall()
    for row in active_rows:
        genre = _clean_genre(row["genre"])
        entries[genre] = entries.get(genre, 0) + 1
        tracks_by_genre.setdefault(genre, set()).add(int(row["id"]))
    crate_names = {
        int(row["id"]): str(row["name"])
        for row in connection.execute("SELECT id, name FROM crates ORDER BY id").fetchall()
    }

    catch_all_crate_id = next(
        (
            crate_id
            for crate_id in sorted(crate_names)
            if genre_key(crate_names[crate_id]) == genre_key(ASSIGN_CRATE_NAME)
        ),
        None,
    )

    genres_by_key: dict[str, list[str]] = {}
    for genre in entries:
        if genre.strip():
            genres_by_key.setdefault(genre_key(genre), []).append(genre)

    own_crate_by_genre: dict[str, int] = {}
    warnings: list[str] = []
    for crate_id in sorted(crate_names, key=lambda item: (crate_names[item].casefold(), item)):
        if crate_id == catch_all_crate_id:
            continue
        crate_name = crate_names[crate_id]
        candidates = genres_by_key.get(genre_key(crate_name), [])
        if not candidates:
            continue
        ordered = sorted(
            candidates,
            key=lambda value: (
                0 if value == crate_name else 1,
                -entries.get(value, 0),
                value.casefold(),
            ),
        )
        owner = ordered[0]
        if owner in own_crate_by_genre:
            warnings.append(
                f"Mehrere Crates passen zu „{owner}“; verwendet wird "
                f"„{crate_names[own_crate_by_genre[owner]]}“."
            )
            continue
        own_crate_by_genre[owner] = crate_id
        if len(candidates) > 1:
            warnings.append(
                f"Crate „{crate_name}“ passt zu mehreren Schreibweisen; "
                f"verwendet wird „{owner}“."
            )

    return {
        "entries": entries,
        "genres": [genre for genre in entries if genre.strip()],
        "tracks_by_genre": tracks_by_genre,
        "crate_names": crate_names,
        "own_crate_by_genre": own_crate_by_genre,
        "catch_all_crate_id": catch_all_crate_id,
        "warnings": warnings,
    }


def _acyclic_parents(parent_of: dict[str, str]) -> dict[str, str]:
    """Drop parent links that would create a cycle."""
    resolved: dict[str, str] = {}
    for child, parent in parent_of.items():
        current = parent
        seen: set[str] = set()
        creates_cycle = False
        while True:
            if current == child:
                creates_cycle = True
                break
            if current in seen or current not in resolved:
                break
            seen.add(current)
            current = resolved[current]
        if not creates_cycle:
            resolved[child] = parent
    return resolved


def _config_assignments(
    context: dict[str, Any],
    config: Any,
    warnings: list[str],
) -> dict[str, dict[str, Any]]:
    by_key = {genre_key(genre): genre for genre in context["genres"]}
    data = config if isinstance(config, dict) else {}
    main_set: set[str] = set()
    for raw_name in data.get("mainGenres") if isinstance(data.get("mainGenres"), list) else []:
        if not isinstance(raw_name, str):
            continue
        name = by_key.get(genre_key(raw_name))
        if name is None:
            warnings.append(f"Unbekanntes Hauptgenre „{raw_name}“ wird ignoriert.")
            continue
        main_set.add(name)
    parent_of: dict[str, str] = {}
    raw_parents = data.get("parents") if isinstance(data.get("parents"), dict) else {}
    for raw_child, raw_parent in raw_parents.items():
        if not isinstance(raw_child, str) or not isinstance(raw_parent, str):
            continue
        child = by_key.get(genre_key(raw_child))
        parent = by_key.get(genre_key(raw_parent))
        if child is None or parent is None:
            warnings.append(
                f"Unbekannte Genre-Zuordnung „{raw_child}“ → „{raw_parent}“ wird ignoriert."
            )
            continue
        if child == parent or parent not in main_set:
            continue
        parent_of[child] = parent
    parent_of = _acyclic_parents(parent_of)
    result: dict[str, dict[str, Any]] = {}
    for genre in context["genres"]:
        own_crate = genre in main_set
        parent = parent_of.get(genre)
        result[genre] = {
            "ownCrate": own_crate,
            "parents": [parent] if parent else [],
        }
    return result


def seeded_genre_config(
    db_path: Path | str,
    current: Any = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Build a main-genre selection from the most frequent active genres."""
    with connect_readonly(db_path) as connection:
        context = _load_context(connection)
        ordered = sorted(
            context["genres"],
            key=lambda name: (-context["entries"].get(name, 0), name.casefold()),
        )
        main_genres = ordered[: max(0, int(limit))]
        by_key = {genre_key(genre): genre for genre in context["genres"]}
        main_keys = {genre_key(genre) for genre in main_genres}
        parents: dict[str, str] = {}
        if isinstance(current, dict) and isinstance(current.get("parents"), dict):
            for raw_child, raw_parent in current["parents"].items():
                if not isinstance(raw_child, str) or not isinstance(raw_parent, str):
                    continue
                child = by_key.get(genre_key(raw_child))
                parent = by_key.get(genre_key(raw_parent))
                if (
                    child
                    and parent
                    and child != parent
                    and genre_key(parent) in main_keys
                ):
                    parents[child] = parent
        parents = _acyclic_parents(parents)
        if not main_genres:
            return {"initialized": False, "mainGenres": [], "parents": {}}
        return {
            "initialized": True,
            "mainGenres": main_genres,
            "parents": parents,
        }


def rename_genre(
    db_path: Path | str,
    old_name: str,
    new_name: str,
) -> dict[str, Any]:
    """Rename a genre in the Mixxx library; crates are rebuilt by the next sync."""
    old = _clean_genre(old_name)
    new = _clean_genre(new_name)
    if not old or not new:
        raise GenreError("Genre-Name darf nicht leer sein.")
    if old == new:
        raise GenreError("Der neue Genre-Name ist identisch.")
    try:
        require_mixxx_closed()
    except RuntimeError as exc:
        raise GenreError(str(exc)) from exc

    with connect_readonly(db_path) as connection:
        old_row = connection.execute(
            "SELECT COUNT(*) FROM library WHERE genre = ?", (old,)
        ).fetchone()
        if int(old_row[0] or 0) == 0:
            raise GenreError(f"Genre „{old}“ wurde nicht gefunden.")
        target_row = connection.execute(
            "SELECT COUNT(*) FROM library WHERE genre = ? COLLATE NOCASE AND genre <> ?",
            (new, old),
        ).fetchone()
        if int(target_row[0] or 0) > 0:
            raise GenreError(
                f"Das Zielgenre „{new}“ existiert bereits. Bitte einen freien Namen wählen."
            )

    backup = create_database_backup(db_path, "genre-rename")
    connection = sqlite3.connect(
        Path(db_path).expanduser().resolve(), timeout=5.0, isolation_level=None
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(
            "UPDATE library SET genre = ? WHERE genre = ?", (new, old)
        )
        changed = int(cursor.rowcount or 0)
        connection.execute("COMMIT")
    except sqlite3.Error as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise GenreError(
            f"Genre „{old}“ konnte nicht umbenannt werden: {exc}. Sicherung: {backup}"
        ) from exc
    finally:
        connection.close()
    return {
        "old": old,
        "new": new,
        "tracksChanged": changed,
        "backupPath": str(backup),
    }


def _desired_crate_sets(
    context: dict[str, Any],
    assignments: dict[str, dict[str, Any]],
) -> tuple[dict[str, set[int]], set[int]]:
    tracks_by_genre = context["tracks_by_genre"]
    desired_by_genre: dict[str, set[int]] = {
        genre: set(tracks_by_genre.get(genre, set()))
        for genre, value in assignments.items()
        if value["ownCrate"]
    }
    for genre, value in assignments.items():
        track_ids = tracks_by_genre.get(genre, set())
        if not track_ids:
            continue
        seen = {genre}
        parent = value["parents"][0] if value["parents"] else None
        while parent and parent in desired_by_genre and parent not in seen:
            desired_by_genre[parent] |= track_ids
            seen.add(parent)
            parent_rule = assignments.get(parent) or {}
            parents = parent_rule.get("parents") or []
            parent = parents[0] if parents else None

    assigned_genres = {
        genre
        for genre, value in assignments.items()
        if value["ownCrate"] or value["parents"]
    }
    catch_all: set[int] = set()
    for genre, track_ids in tracks_by_genre.items():
        if not genre.strip() or genre not in assigned_genres:
            catch_all |= track_ids
    return desired_by_genre, catch_all


def _all_crate_memberships(
    connection: sqlite3.Connection,
    crate_ids: Iterable[int],
) -> dict[int, set[int]]:
    ids = sorted({int(crate_id) for crate_id in crate_ids})
    result: dict[int, set[int]] = {crate_id: set() for crate_id in ids}
    if not ids:
        return result
    placeholders = ", ".join("?" for _ in ids)
    for row in connection.execute(
        f"SELECT crate_id, track_id FROM crate_tracks WHERE crate_id IN ({placeholders})",
        ids,
    ).fetchall():
        result[int(row[0])].add(int(row[1]))
    return result


def _catch_all_status(
    connection: sqlite3.Connection,
    context: dict[str, Any],
    assignments: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    _, desired = _desired_crate_sets(context, assignments)
    crate_id = context["catch_all_crate_id"]
    current: set[int] = set()
    if crate_id is not None:
        current = _all_crate_memberships(connection, [crate_id]).get(crate_id, set())
    added = desired - current
    removed = current - desired
    exists = crate_id is not None
    up_to_date = exists and not added and not removed
    track_label = "Track" if len(desired) == 1 else "Tracks"
    if not exists:
        summary = (
            f"Crate „{ASSIGN_CRATE_NAME}“ wird mit {len(desired)} {track_label} angelegt."
        )
    elif up_to_date:
        summary = f"Crate „{ASSIGN_CRATE_NAME}“ ist aktuell ({len(desired)} {track_label})."
    else:
        summary = (
            f"Crate „{ASSIGN_CRATE_NAME}“: {len(desired)} {track_label}, "
            f"{len(added)} neu, {len(removed)} entfernt."
        )
    return {
        "name": ASSIGN_CRATE_NAME,
        "exists": exists,
        "upToDate": up_to_date,
        "hasChanges": not up_to_date,
        "trackCount": len(desired),
        "currentCount": len(current),
        "added": len(added),
        "removed": len(removed),
        "summary": summary,
    }


def _sync_plan(
    connection: sqlite3.Connection,
    config: Any,
) -> dict[str, Any]:
    context = _load_context(connection)
    warnings = list(context["warnings"])
    assignments = _config_assignments(context, config, warnings)
    desired_by_genre, catch_all = _desired_crate_sets(context, assignments)

    own_crate_by_genre = context["own_crate_by_genre"]
    crate_names = context["crate_names"]
    created_crates: list[dict[str, Any]] = []
    deleted_crates: list[dict[str, Any]] = []
    updated_crates: list[dict[str, Any]] = []

    managed_ids: set[int] = set()
    desired_existing: dict[int, set[int]] = {}
    for genre, value in assignments.items():
        own_current = own_crate_by_genre.get(genre)
        if value["ownCrate"]:
            if own_current is None:
                created_crates.append(
                    {"crate": genre, "tracks": len(desired_by_genre.get(genre, set()))}
                )
            else:
                desired_existing[own_current] = desired_by_genre.get(genre, set())
                managed_ids.add(own_current)
        elif own_current is not None:
            deleted_crates.append(
                {
                    "crate": crate_names.get(own_current, genre),
                    "tracks": len(
                        _all_crate_memberships(connection, [own_current]).get(
                            own_current, set()
                        )
                    ),
                }
            )

    current_memberships = _all_crate_memberships(connection, managed_ids)
    for crate_id, desired in desired_existing.items():
        current_ids = current_memberships.get(crate_id, set())
        added = desired - current_ids
        removed = current_ids - desired
        if added or removed:
            updated_crates.append(
                {
                    "crate": crate_names.get(crate_id, str(crate_id)),
                    "added": len(added),
                    "removed": len(removed),
                }
            )

    catch_all_id = context["catch_all_crate_id"]
    catch_current = (
        _all_crate_memberships(connection, [catch_all_id]).get(catch_all_id, set())
        if catch_all_id is not None
        else set()
    )
    catch_added = catch_all - catch_current
    catch_removed = catch_current - catch_all
    catch_created = catch_all_id is None
    if catch_created:
        created_crates.append(
            {"crate": ASSIGN_CRATE_NAME, "tracks": len(catch_all)}
        )
    elif catch_added or catch_removed:
        updated_crates.append(
            {
                "crate": ASSIGN_CRATE_NAME,
                "added": len(catch_added),
                "removed": len(catch_removed),
            }
        )

    has_changes = bool(created_crates or deleted_crates or updated_crates)
    if has_changes:
        parts: list[str] = []
        if updated_crates:
            crate_label = "Crate" if len(updated_crates) == 1 else "Crates"
            parts.append(f"{len(updated_crates)} {crate_label} aktualisiert")
        if created_crates:
            parts.append(f"{len(created_crates)} neu angelegt")
        if deleted_crates:
            parts.append(f"{len(deleted_crates)} gelöscht")
        added_total = sum(item.get("added", 0) for item in updated_crates)
        removed_total = sum(item.get("removed", 0) for item in updated_crates)
        added_total += sum(item.get("tracks", 0) for item in created_crates)
        if added_total:
            assignment_label = "Zuordnung" if added_total == 1 else "Zuordnungen"
            parts.append(f"{added_total} {assignment_label} ergänzt")
        if removed_total:
            parts.append(f"{removed_total} entfernt")
        summary = "; ".join(parts) + "."
    else:
        summary = "Alle Genre-Crates sind aktuell."

    return {
        "assignments": assignments,
        "canProceed": True,
        "hasChanges": has_changes,
        "summary": summary,
        "blocking": [],
        "warnings": list(dict.fromkeys(warnings)),
        "createdCrates": created_crates,
        "deletedCrates": deleted_crates,
        "updatedCrates": updated_crates,
        "catchAll": {
            "name": ASSIGN_CRATE_NAME,
            "created": catch_created,
            "added": len(catch_added),
            "removed": len(catch_removed),
            "trackCount": len(catch_all),
        },
        "_context": context,
        "_desired": desired_by_genre,
        "_catchAll": catch_all,
        "_desiredExisting": desired_existing,
        "_catchAllId": catch_all_id,
    }


def _public_plan(plan: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in plan.items() if not key.startswith("_")}


def inspect_genres(db_path: Path | str, config: Any) -> dict[str, Any]:
    """Read the current genre assignment state from the provided settings."""
    with connect_readonly(db_path) as connection:
        context = _load_context(connection)
        warnings = list(context["warnings"])
        current = _config_assignments(context, config, warnings)
        catch_status = _catch_all_status(connection, context, current)

    children: dict[str, list[str]] = {genre: [] for genre in current}
    for genre, value in current.items():
        for parent in value["parents"]:
            children.setdefault(parent, []).append(genre)

    rows: list[dict[str, Any]] = []
    for genre in sorted(
        current,
        key=lambda name: (
            0 if current[name]["ownCrate"] or current[name]["parents"] else 1,
            -context["entries"].get(name, 0),
            name.casefold(),
        ),
    ):
        value = current[genre]
        own_crate_id = context["own_crate_by_genre"].get(genre)
        if value["ownCrate"]:
            role = ROLE_MAIN
        elif value["parents"]:
            role = ROLE_SUB
        else:
            role = ROLE_UNASSIGNED
        rows.append(
            {
                "name": genre,
                "label": genre_label(genre),
                "count": context["entries"].get(genre, 0),
                "ownCrate": value["ownCrate"],
                "ownCrateName": context["crate_names"].get(own_crate_id)
                if own_crate_id is not None
                else None,
                "parents": list(value["parents"]),
                "children": sorted(children.get(genre, []), key=str.casefold),
                "role": role,
            }
        )

    return {
        "genres": rows,
        "assignCrate": catch_status,
        "warnings": list(dict.fromkeys(warnings)),
        "summary": {
            "main": sum(1 for row in rows if row["role"] == ROLE_MAIN),
            "sub": sum(1 for row in rows if row["role"] == ROLE_SUB),
            "unassigned": sum(1 for row in rows if row["role"] == ROLE_UNASSIGNED),
            "crates": sum(1 for row in rows if row["ownCrate"]),
            "catchAllTracks": catch_status["trackCount"],
            "tracks": sum(context["entries"].values()),
        },
    }


def preview_genre_sync(
    db_path: Path | str,
    config: Any,
) -> dict[str, Any]:
    with connect_readonly(db_path) as connection:
        plan = _sync_plan(connection, config)
    return _public_plan(plan)


def _delete_crate(connection: sqlite3.Connection, crate_id: int) -> None:
    connection.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (crate_id,))
    connection.execute("DELETE FROM crates WHERE id = ?", (crate_id,))


def _apply_sync_plan(
    connection: sqlite3.Connection,
    plan: dict[str, Any],
) -> None:
    context = plan["_context"]
    assignments = plan["assignments"]

    for genre, value in assignments.items():
        if not value["ownCrate"]:
            crate_id = context["own_crate_by_genre"].get(genre)
            if crate_id is not None:
                _delete_crate(connection, crate_id)

    for genre, value in assignments.items():
        if not value["ownCrate"]:
            continue
        crate_id = context["own_crate_by_genre"].get(genre)
        if crate_id is None:
            crate_id = _ensure_crate(connection, genre)
        connection.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (crate_id,))
        _insert_crate_tracks(
            connection,
            crate_id,
            plan["_desired"].get(genre, set()),
        )

    catch_all_id = context["catch_all_crate_id"]
    if catch_all_id is None:
        catch_all_id = _ensure_crate(connection, ASSIGN_CRATE_NAME)
    connection.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (catch_all_id,))
    _insert_crate_tracks(connection, catch_all_id, plan["_catchAll"])


def apply_genre_sync(
    db_path: Path | str,
    config: Any,
) -> dict[str, Any]:
    try:
        require_mixxx_closed()
    except RuntimeError as exc:
        raise GenreError(str(exc)) from exc
    with connect_readonly(db_path) as connection:
        plan = _sync_plan(connection, config)
    if not plan["hasChanges"]:
        return {
            "applied": False,
            "backupPath": None,
            "preview": _public_plan(plan),
            "message": plan["summary"],
        }

    backup = create_database_backup(db_path, "genres")
    connection = sqlite3.connect(
        Path(db_path).expanduser().resolve(), timeout=5.0, isolation_level=None
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("BEGIN IMMEDIATE")
        current_plan = _sync_plan(connection, config)
        _apply_sync_plan(connection, current_plan)
        connection.execute("COMMIT")
    except sqlite3.Error as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise GenreError(
            f"Die Genre-Crates konnten nicht aktualisiert werden: {exc}. "
            f"Sicherung: {backup}"
        ) from exc
    finally:
        connection.close()
    return {
        "applied": True,
        "backupPath": str(backup),
        "preview": _public_plan(current_plan),
        "message": current_plan["summary"],
    }


def _active_song_entries(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        {
            "id": int(row["id"]),
            "artist": str(row["artist"] or ""),
            "title": str(row["title"] or ""),
            "album": str(row["album"] or ""),
            "genre": _clean_genre(row["genre"]),
            "bpm": float(row["bpm"] or 0),
            "key": str(row["key"] or ""),
            "duration": float(row["duration"] or 0),
            "location": str(row["location"] or ""),
        }
        for row in connection.execute(
            """
            SELECT
                l.id,
                l.artist,
                l.title,
                l.album,
                l.genre,
                l.bpm,
                l.key,
                l.duration,
                tl.location
            FROM library l
            LEFT JOIN track_locations tl ON tl.id = l.location
            WHERE COALESCE(l.mixxx_deleted, 0) = 0
            """
        ).fetchall()
    ]


def _filter_song_entries(
    songs: list[dict[str, Any]],
    search: str,
) -> list[dict[str, Any]]:
    needle = str(search or "").strip().casefold()
    if needle:
        songs = [
            song
            for song in songs
            if needle in song["artist"].casefold()
            or needle in song["title"].casefold()
            or needle in song["genre"].casefold()
        ]
    return sorted(
        songs,
        key=lambda song: (
            song["artist"].casefold(),
            song["title"].casefold(),
            song["id"],
        ),
    )


def _song_payload(
    songs: list[dict[str, Any]],
    *,
    scope: str,
    genre: str | None,
    label: str,
    total: int,
    search: str,
) -> dict[str, Any]:
    return {
        "scope": scope,
        "genre": genre,
        "label": label,
        "count": len(songs),
        "total": total,
        "search": str(search or ""),
        "songs": songs,
    }


def list_genre_songs(
    db_path: Path | str,
    genre: str | None = None,
    search: str = "",
) -> dict[str, Any]:
    with connect_readonly(db_path) as connection:
        songs = _active_song_entries(connection)
    if genre is not None:
        wanted = _clean_genre(genre)
        songs = [song for song in songs if song["genre"] == wanted]
        label = genre_label(genre)
        scope = "genre"
    else:
        label = "Alle Songs"
        scope = "all"
    total = len(songs)
    songs = _filter_song_entries(songs, search)
    return _song_payload(
        songs, scope=scope, genre=genre, label=label, total=total, search=search
    )


def list_assign_crate_songs(
    db_path: Path | str,
    search: str,
    config: Any,
) -> dict[str, Any]:
    with connect_readonly(db_path) as connection:
        context = _load_context(connection)
        warnings: list[str] = []
        current = _config_assignments(context, config, warnings)
        _, desired = _desired_crate_sets(context, current)
        songs = _active_song_entries(connection)
    total = len([song for song in songs if song["id"] in desired])
    songs = [song for song in songs if song["id"] in desired]
    songs = _filter_song_entries(songs, search)
    return _song_payload(
        songs,
        scope="assign",
        genre=None,
        label=f"Crate „{ASSIGN_CRATE_NAME}“",
        total=total,
        search=search,
    )


def _find_crate(connection: sqlite3.Connection, name: str) -> tuple[int, str] | None:
    row = connection.execute(
        "SELECT id, name FROM crates WHERE name = ? COLLATE NOCASE ORDER BY id LIMIT 1",
        (name,),
    ).fetchone()
    if row is None:
        return None
    return int(row["id"]), str(row["name"])


def _ensure_crate(connection: sqlite3.Connection, name: str) -> int:
    existing = _find_crate(connection, name)
    if existing is not None:
        return existing[0]
    columns = {
        str(row[1]).casefold()
        for row in connection.execute('PRAGMA table_info("crates")').fetchall()
    }
    data: list[tuple[str, Any]] = [("name", name)]
    if "count" in columns:
        data.append(("count", 0))
    if "show" in columns:
        data.append(("show", 1))
    cursor = connection.execute(
        f"INSERT INTO crates ({', '.join(item[0] for item in data)}) "
        f"VALUES ({', '.join('?' for _ in data)})",
        tuple(item[1] for item in data),
    )
    return int(cursor.lastrowid)


def _insert_crate_tracks(
    connection: sqlite3.Connection, crate_id: int, track_ids: Iterable[int]
) -> None:
    values = [(int(crate_id), int(track_id)) for track_id in track_ids]
    if values:
        connection.executemany(
            "INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)",
            values,
        )
