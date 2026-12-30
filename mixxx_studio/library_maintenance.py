"""Previewable library maintenance: years, recently added and genre spellings."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from .backups import create_database_backup
from .database import connect_readonly
from .mixxx_env import require_mixxx_closed

ACTION_ORDER = (
    "trim_years",
    "recently_added",
    "normalize_genres",
)

ACTION_DEFS: dict[str, dict[str, str]] = {
    "trim_years": {
        "label": "Jahr bereinigen",
        "description": "Kürzt Jahresangaben mit mehr als vier Zeichen auf das Jahr.",
        "icon": "clock",
    },
    "recently_added": {
        "label": "Recently Added aktualisieren",
        "description": "Baut das Crate „Recently Added“ mit den letzten fünf Tagen neu auf.",
        "icon": "refresh",
    },
    "normalize_genres": {
        "label": "Genres normalisieren",
        "description": (
            "Führt Schreibweisen zusammen (Groß/Klein, Leerzeichen, Bindestriche) "
            "und verwendet bekannte Genre-Namen."
        ),
        "icon": "sparkles",
    },
}

GENRE_CANONICAL: dict[str, str] = {
    "afrohouse": "Afro House",
    "amapiano": "Amapiano",
    "3step": "3step",
    "gqom": "Gqom",
    "house": "House",
    "afrobeats": "Afrobeats",
    "electrocumbia": "Electrocumbia",
    "pop": "Pop",
    "vocals": "Vocals",
    "rap": "Rap",
    "maskandi": "Maskandi",
    "hiphop": "Hip-Hop",
    "afrofolk": "Afro-folk",
}

RECENTLY_ADDED_CRATE = "Recently Added"
RECENTLY_ADDED_DAYS = 5


class MaintenanceError(RuntimeError):
    """A user-facing maintenance problem."""


def _genre_key(value: str) -> str:
    return re.sub(r"[\W_]+", "", str(value).casefold(), flags=re.UNICODE)


def _normalize_actions(raw: Any) -> list[str]:
    if raw is None:
        return list(ACTION_ORDER)
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        raise MaintenanceError("Ungültige Auswahl für die Bibliothekspflege.")
    selected: list[str] = []
    for action in raw:
        if not isinstance(action, str) or action not in ACTION_DEFS:
            raise MaintenanceError(f"Unbekannte Pflegeaktion: {action}")
        if action not in selected:
            selected.append(action)
    return [action for action in ACTION_ORDER if action in selected]


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {
        str(row[1]).casefold()
        for row in connection.execute(f'PRAGMA table_info("{table}")').fetchall()
    }


def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone()
        is not None
    )


def _genre_targets(genres: list[tuple[str, int]]) -> dict[str, str]:
    """Return raw genre -> preferred normalized genre label for all variants."""
    grouped: dict[str, list[tuple[str, int]]] = {}
    for raw, count in genres:
        key = _genre_key(raw)
        if not key:
            continue
        grouped.setdefault(key, []).append((raw, count))
    result: dict[str, str] = {}
    for key, variants in grouped.items():
        if key in GENRE_CANONICAL:
            target = GENRE_CANONICAL[key]
        else:
            variants_sorted = sorted(
                variants,
                key=lambda item: (
                    -item[1],
                    -sum(character.isupper() for character in item[0]),
                    len(item[0].strip()),
                    item[0].casefold(),
                ),
            )
            target = variants_sorted[0][0].strip()
        for raw, _ in variants:
            result[raw] = target
    return result


def _all_genre_counts(connection: sqlite3.Connection) -> list[tuple[str, int]]:
    return [
        (str(row[0]), int(row[1]))
        for row in connection.execute(
            """
            SELECT genre, COUNT(*) AS count
            FROM library
            WHERE genre IS NOT NULL AND TRIM(genre) <> ''
            GROUP BY genre
            ORDER BY genre COLLATE NOCASE
            """
        ).fetchall()
    ]


def _genre_mapping(connection: sqlite3.Connection) -> dict[str, str]:
    return _genre_targets(_all_genre_counts(connection))


def _find_crate(
    connection: sqlite3.Connection, name: str
) -> tuple[int, str] | None:
    row = connection.execute(
        "SELECT id, name FROM crates WHERE name = ? COLLATE NOCASE ORDER BY id LIMIT 1",
        (name,),
    ).fetchone()
    if row is None:
        return None
    return int(row[0]), str(row[1])


def _ensure_crate(
    connection: sqlite3.Connection, name: str
) -> tuple[int, str, bool]:
    existing = _find_crate(connection, name)
    if existing is not None:
        return existing[0], existing[1], False
    columns = _columns(connection, "crates")
    data: list[tuple[str, Any]] = [("name", name)]
    if "count" in columns:
        data.append(("count", 0))
    if "show" in columns:
        data.append(("show", 1))
    placeholders = ", ".join("?" for _ in data)
    cursor = connection.execute(
        f"INSERT INTO crates ({', '.join(name for name, _ in data)}) "
        f"VALUES ({placeholders})",
        tuple(value for _, value in data),
    )
    return int(cursor.lastrowid), name, True


def _active_tracks(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        """
        SELECT l.id, l.artist, l.title, l.genre, l.datetime_added
        FROM library l
        WHERE COALESCE(l.mixxx_deleted, 0) = 0
        ORDER BY l.artist COLLATE NOCASE, l.title COLLATE NOCASE, l.id
        """
    ).fetchall()


def _preview_trim_years(connection: sqlite3.Connection) -> dict[str, Any]:
    row = connection.execute(
        "SELECT COUNT(*) FROM library WHERE year IS NOT NULL AND LENGTH(year) > 4"
    ).fetchone()
    count = int(row[0] or 0)
    return {
        "hasChanges": count > 0,
        "summary": (
            f"{count} Jahresangabe(n) werden auf vier Ziffern gekürzt."
            if count
            else "Alle Jahresangaben sind bereits auf vier Ziffern begrenzt."
        ),
        "details": {"count": count},
    }


def _preview_recently_added(
    connection: sqlite3.Connection, tracks: list[sqlite3.Row]
) -> dict[str, Any]:
    days = [
        str(row[0])
        for row in connection.execute(
            """
            SELECT DISTINCT DATE(datetime_added) AS day
            FROM library
            WHERE COALESCE(mixxx_deleted, 0) = 0
              AND datetime_added IS NOT NULL
              AND DATE(datetime_added) IS NOT NULL
            ORDER BY day DESC
            LIMIT ?
            """,
            (RECENTLY_ADDED_DAYS,),
        ).fetchall()
    ]
    target_ids = [
        int(track["id"])
        for track in tracks
        if track["datetime_added"] is not None
        and str(track["datetime_added"])[:10] in set(days)
    ]
    crate = _find_crate(connection, RECENTLY_ADDED_CRATE)
    current_count = 0
    if crate is not None:
        current_count = int(
            connection.execute(
                "SELECT COUNT(*) FROM crate_tracks WHERE crate_id = ?", (crate[0],)
            ).fetchone()[0]
            or 0
        )
    if not days:
        return {
            "hasChanges": False,
            "summary": "Es gibt keine nutzbaren Hinzufügedaten für das Crate.",
            "details": {"days": [], "tracks": 0, "currentTracks": current_count, "missingCrate": crate is None},
        }
    summary = (
        f"Das Crate wird mit {len(target_ids)} Tracks aus {len(days)} Tagen neu aufgebaut "
        f"(bisher {current_count})."
    )
    if crate is None:
        summary += " Das Crate wird angelegt."
    return {
        "hasChanges": target_ids != [],
        "summary": summary,
        "details": {
            "days": days,
            "tracks": len(target_ids),
            "currentTracks": current_count,
            "missingCrate": crate is None,
        },
    }


def _preview_normalize_genres(
    connection: sqlite3.Connection, mapping: dict[str, str]
) -> dict[str, Any]:
    counts = dict(_all_genre_counts(connection))
    changes = [
        {
            "from": raw,
            "to": target,
            "tracks": int(counts.get(raw, 0)),
        }
        for raw, target in sorted(mapping.items(), key=lambda item: item[0].casefold())
        if raw != target
    ]
    affected = sum(change["tracks"] for change in changes)
    return {
        "hasChanges": bool(changes),
        "summary": (
            f"{len(changes)} Schreibweise(n) mit insgesamt {affected} Track(s) werden zusammengeführt."
            if changes
            else "Die Genre-Schreibweisen sind bereits normalisiert."
        ),
        "details": {"changes": changes, "affectedTracks": affected},
    }


def _build_preview(connection: sqlite3.Connection, actions: list[str]) -> dict[str, Any]:
    tracks = _active_tracks(connection)
    mapping = _genre_mapping(connection)
    previews: dict[str, dict[str, Any]] = {
        "trim_years": _preview_trim_years(connection),
        "recently_added": _preview_recently_added(connection, tracks),
        "normalize_genres": _preview_normalize_genres(connection, mapping),
    }
    result_actions = []
    for action in actions:
        definition = ACTION_DEFS[action]
        preview = previews[action]
        result_actions.append(
            {
                "id": action,
                "label": definition["label"],
                "description": definition["description"],
                "icon": definition["icon"],
                **preview,
            }
        )
    return {
        "actions": result_actions,
        "genreMapping": mapping,
    }


def preview_maintenance(
    db_path: Path | str, actions: Any = None
) -> dict[str, Any]:
    selected = _normalize_actions(actions)
    try:
        with connect_readonly(db_path) as connection:
            return _build_preview(connection, selected)
    except sqlite3.Error as exc:
        raise MaintenanceError(
            f"Die Bibliothekspflege-Vorschau konnte nicht geladen werden: {exc}"
        ) from exc


def _apply_trim_years(connection: sqlite3.Connection) -> None:
    connection.execute(
        "UPDATE library SET year = SUBSTR(year, 1, 4) "
        "WHERE year IS NOT NULL AND LENGTH(year) > 4"
    )


def _apply_normalize_genres(connection: sqlite3.Connection) -> None:
    mapping = _genre_mapping(connection)
    for raw, target in mapping.items():
        if raw != target:
            connection.execute(
                "UPDATE library SET genre = ? WHERE genre = ?", (target, raw)
            )


def _apply_recently_added(connection: sqlite3.Connection) -> None:
    days = [
        str(row[0])
        for row in connection.execute(
            """
            SELECT DISTINCT DATE(datetime_added) AS day
            FROM library
            WHERE COALESCE(mixxx_deleted, 0) = 0
              AND datetime_added IS NOT NULL
              AND DATE(datetime_added) IS NOT NULL
            ORDER BY day DESC
            LIMIT ?
            """,
            (RECENTLY_ADDED_DAYS,),
        ).fetchall()
    ]
    if not days:
        return
    day_set = set(days)
    tracks = [
        row
        for row in _active_tracks(connection)
        if row["datetime_added"] is not None
        and str(row["datetime_added"])[:10] in day_set
    ]
    crate = _find_crate(connection, RECENTLY_ADDED_CRATE)
    if crate is None:
        crate_id, _, _ = _ensure_crate(connection, RECENTLY_ADDED_CRATE)
    else:
        crate_id = crate[0]
    connection.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (crate_id,))
    for track in tracks:
        connection.execute(
            "INSERT OR IGNORE INTO crate_tracks (crate_id, track_id) VALUES (?, ?)",
            (crate_id, int(track["id"])),
        )


_APPLY_ORDER = {
    "trim_years": _apply_trim_years,
    "normalize_genres": _apply_normalize_genres,
    "recently_added": _apply_recently_added,
}


def apply_maintenance(
    db_path: Path | str, actions: Any = None
) -> dict[str, Any]:
    selected = _normalize_actions(actions)
    try:
        require_mixxx_closed()
    except RuntimeError as exc:
        raise MaintenanceError(str(exc)) from exc
    try:
        with connect_readonly(db_path) as connection:
            before = _build_preview(connection, selected)
    except sqlite3.Error as exc:
        raise MaintenanceError(
            f"Die Bibliothekspflege konnte nicht vorbereitet werden: {exc}"
        ) from exc

    actions_with_changes = [
        action for action in before["actions"] if action.get("hasChanges")
    ]
    if not actions_with_changes:
        return {
            "applied": False,
            "backupPath": None,
            "actions": before["actions"],
            "message": "Es gibt nichts zu ändern.",
        }

    backup = create_database_backup(db_path, "bibliothek")
    processed: list[dict[str, str]] = []
    connection = sqlite3.connect(
        Path(db_path).expanduser().resolve(), timeout=5.0, isolation_level=None
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("BEGIN IMMEDIATE")
        for action in selected:
            if action not in {entry["id"] for entry in actions_with_changes}:
                continue
            _APPLY_ORDER[action](connection)
            processed.append({"id": action, "label": ACTION_DEFS[action]["label"]})
        connection.execute("COMMIT")
    except Exception as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise MaintenanceError(
            f"Die Bibliothekspflege ist fehlgeschlagen: {exc}. Sicherung: {backup}"
        ) from exc
    finally:
        connection.close()
    return {
        "applied": True,
        "backupPath": str(backup),
        "actions": before["actions"],
        "processed": processed,
        "message": "Ausgewählte Pflegeaktionen wurden angewendet.",
    }
