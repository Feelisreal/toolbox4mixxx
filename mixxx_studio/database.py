"""Read-only access to a Mixxx SQLite library."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DB_FILENAME = "mixxxdb.sqlite"

REQUIRED_TABLES = {
    "library",
    "track_locations",
    "playlists",
    "playlisttracks",
    "cues",
    "crates",
    "crate_tracks",
}

BPM_BUCKETS = (
    ("< 90", 0, 90),
    ("90–99", 90, 100),
    ("100–109", 100, 110),
    ("110–119", 110, 120),
    ("120–129", 120, 130),
    ("130–139", 130, 140),
    ("140–149", 140, 150),
    ("150+", 150, None),
)


class MixxxDatabaseError(RuntimeError):
    """A database problem with a stable API code and user-facing message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _uri_for(path: Path) -> str:
    return path.resolve().as_uri() + "?mode=ro"


@contextmanager
def connect_readonly(path: Path | str) -> Iterator[sqlite3.Connection]:
    path = Path(path)
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            _uri_for(path),
            uri=True,
            timeout=3.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA busy_timeout = 3000")
        yield connection
    except sqlite3.DatabaseError as exc:
        raise MixxxDatabaseError("DB_INVALID", _friendly_db_error(exc)) from exc
    finally:
        if connection is not None:
            try:
                connection.close()
            except sqlite3.Error:
                pass


def _friendly_db_error(exc: Exception) -> str:
    text = str(exc)
    lowered = text.lower()
    if "not a database" in lowered or "malformed" in lowered:
        return "Die Datei ist keine gültige SQLite-Datenbank."
    if "unable to open" in lowered:
        return (
            "Die Datenbank konnte nicht geöffnet werden. "
            "Eventuell fehlen Leserechte oder die Datei ist gesperrt."
        )
    if "locked" in lowered:
        return "Die Datenbank ist gerade gesperrt. Bitte Mixxx schließen und erneut versuchen."
    return f"Die Datenbank konnte nicht gelesen werden: {text}"


def _table_names(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    return {str(row[0]).lower() for row in rows}


def _column_names(connection: sqlite3.Connection, table: str) -> set[str]:
    rows = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
    return {str(row[1]).lower() for row in rows}


def _active_clause(alias: str = "l") -> str:
    return f"COALESCE({alias}.mixxx_deleted, 0) = 0"


def _schema_version(connection: sqlite3.Connection, tables: set[str]) -> int | None:
    if "settings" not in tables:
        return None
    try:
        row = connection.execute(
            "SELECT value FROM settings WHERE name = 'mixxx.schema.version'"
        ).fetchone()
        if row is None:
            return None
        return int(str(row[0]))
    except (sqlite3.Error, TypeError, ValueError):
        return None


def inspect_database(path: Path | str) -> dict[str, Any]:
    """Validate a Mixxx DB and return information for the connection badge."""
    path = Path(path).expanduser()
    if not path.exists():
        raise MixxxDatabaseError(
            "DB_NOT_FOUND",
            f"Die Datenbankdatei wurde nicht gefunden:\n{path}",
        )
    if not path.is_file():
        raise MixxxDatabaseError(
            "DB_NOT_A_FILE",
            f"Der gewählte Pfad ist keine Datei:\n{path}",
        )
    if path.stat().st_size == 0:
        raise MixxxDatabaseError(
            "DB_INVALID", "Die ausgewählte Datei ist leer."
        )

    with connect_readonly(path) as connection:
        tables = _table_names(connection)
        missing_tables = sorted(REQUIRED_TABLES - tables)
        if missing_tables:
            raise MixxxDatabaseError(
                "DB_NOT_MIXXX",
                "Diese Datei ist keine Mixxx-Datenbank "
                f"(Tabelle „{missing_tables[0]}“ fehlt).",
            )

        library_columns = _column_names(connection, "library")
        required_columns = {"id", "title", "artist", "location"}
        missing_columns = sorted(required_columns - library_columns)
        if missing_columns:
            raise MixxxDatabaseError(
                "DB_NOT_MIXXX",
                "Diese Datei ist keine Mixxx-Datenbank "
                f"(Spalte „{missing_columns[0]}“ fehlt).",
            )

        location_columns = _column_names(connection, "track_locations")
        if not {"id", "location"} <= location_columns:
            raise MixxxDatabaseError(
                "DB_NOT_MIXXX",
                "Diese Datei ist keine Mixxx-Datenbank "
                "die Tabelle „track_locations“ ist unvollständig.",
            )

        schema_version = _schema_version(connection, tables)
        track_count = int(
            connection.execute(
                "SELECT COUNT(*) FROM library l "
                f"WHERE {_active_clause()}"
            ).fetchone()[0]
        )

    try:
        stat = path.stat()
        modified = datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat()
    except OSError:
        stat = None
        modified = None

    return {
        "connected": True,
        "path": str(path.resolve()),
        "name": path.name,
        "schemaVersion": schema_version,
        "trackCount": track_count,
        "fileSize": stat.st_size if stat else None,
        "modified": modified,
        "error": None,
    }


def disconnected_info(path: str = "", error: str | None = None) -> dict[str, Any]:
    return {
        "connected": False,
        "path": path,
        "name": Path(path).name if path else None,
        "schemaVersion": None,
        "trackCount": None,
        "fileSize": None,
        "modified": None,
        "error": error,
    }


def _text(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    return str(value)


def library_summary(
    path: Path | str,
    main_genres: list[str] | None = None,
) -> dict[str, Any]:
    """Collect dashboard statistics in a small number of read-only queries."""
    with connect_readonly(path) as connection:
        active = _active_clause()

        counts = connection.execute(
            f"""
            SELECT
                COUNT(*) AS tracks,
                COUNT(DISTINCT CASE
                    WHEN TRIM(COALESCE(l.artist, '')) <> '' THEN l.artist
                END) AS artists,
                COUNT(DISTINCT CASE
                    WHEN TRIM(COALESCE(l.album, '')) <> '' THEN l.album
                END) AS albums,
                COALESCE(SUM(COALESCE(l.timesplayed, 0)), 0) AS plays,
                COALESCE(SUM(COALESCE(l.duration, 0)), 0) AS duration,
                COALESCE(SUM(CASE WHEN COALESCE(l.bpm, 0) > 0 THEN 1 ELSE 0 END), 0)
                    AS with_bpm
            FROM library l
            WHERE {active}
            """
        ).fetchone()

        playlist_count = int(
            connection.execute(
                "SELECT COUNT(*) FROM playlists "
                "WHERE COALESCE(hidden, 0) = 0"
            ).fetchone()[0]
        )
        crate_count = int(
            connection.execute("SELECT COUNT(*) FROM crates").fetchone()[0]
        )

        cue_counts = connection.execute(
            f"""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(CASE WHEN c.type = 1 THEN 1 ELSE 0 END), 0)
                    AS hotcues
            FROM cues c
            JOIN library l ON c.track_id = l.id
            WHERE {active}
              AND c.position >= 0
              AND COALESCE(l.samplerate, 0) > 0
              AND c.position <= 2.0 * l.samplerate * (COALESCE(l.duration, 0) + 1.0)
            """
        ).fetchone()

        genre_rows = connection.execute(
            f"""
            SELECT
                CASE
                    WHEN TRIM(COALESCE(l.genre, '')) = '' THEN 'Ohne Genre'
                    ELSE TRIM(l.genre)
                END AS name,
                COUNT(*) AS count
            FROM library l
            WHERE {active}
            GROUP BY name
            ORDER BY count DESC, name COLLATE NOCASE ASC
            """
        ).fetchall()
        if main_genres is None:
            genres = [
                {"name": _text(row["name"], "Ohne Genre"), "count": int(row["count"])}
                for row in genre_rows[:7]
            ]
        else:
            main_names: list[str] = []
            main_map: dict[str, str] = {}
            for raw_name in main_genres:
                if not isinstance(raw_name, str):
                    continue
                name = raw_name.strip()
                if not name or name.casefold() in main_map:
                    continue
                main_map[name.casefold()] = name
                main_names.append(name)
            grouped: dict[str, int] = {}
            for row in genre_rows:
                raw_name = _text(row["name"], "Ohne Genre")
                name = main_map.get(raw_name.strip().casefold(), "Sonstige")
                grouped[name] = grouped.get(name, 0) + int(row["count"])
            genres = [
                {"name": name, "count": grouped[name]}
                for name in main_names
                if grouped.get(name)
            ]
            genres.sort(key=lambda item: (-int(item["count"]), item["name"].casefold()))
            if grouped.get("Sonstige"):
                genres.append({"name": "Sonstige", "count": grouped["Sonstige"]})

        top_artists = [
            {
                "name": _text(row["artist"]),
                "count": int(row["count"]),
                "plays": int(row["plays"] or 0),
            }
            for row in connection.execute(
                f"""
                SELECT
                    l.artist AS artist,
                    COUNT(*) AS count,
                    COALESCE(SUM(COALESCE(l.timesplayed, 0)), 0) AS plays
                FROM library l
                WHERE {active} AND TRIM(COALESCE(l.artist, '')) <> ''
                GROUP BY l.artist
                ORDER BY count DESC, artist COLLATE NOCASE ASC
                LIMIT 6
                """
            ).fetchall()
        ]

        top_tracks = []
        for row in connection.execute(
            f"""
            SELECT
                l.id AS id,
                COALESCE(l.title, '') AS title,
                COALESCE(l.artist, '') AS artist,
                COALESCE(l.timesplayed, 0) AS plays,
                COALESCE(l.bpm, 0) AS bpm,
                COALESCE(l."key", '') AS musical_key,
                COALESCE(l.rating, 0) AS rating
            FROM library l
            WHERE {active}
            ORDER BY
                COALESCE(l.timesplayed, 0) DESC,
                COALESCE(l.rating, 0) DESC,
                COALESCE(l.datetime_added, '') DESC
            LIMIT 6
            """
        ).fetchall():
            top_tracks.append(
                {
                    "id": int(row["id"]),
                    "title": _text(row["title"]),
                    "artist": _text(row["artist"]),
                    "plays": int(row["plays"] or 0),
                    "bpm": float(row["bpm"]) if row["bpm"] is not None else 0.0,
                    "key": _text(row["musical_key"]),
                    "rating": int(row["rating"] or 0),
                }
            )

        bpm_values = [
            float(row[0])
            for row in connection.execute(
                f"SELECT l.bpm FROM library l "
                f"WHERE {active} AND COALESCE(l.bpm, 0) > 0"
            ).fetchall()
        ]

    bpm_buckets = []
    for label, low, high in BPM_BUCKETS:
        count = sum(
            1
            for bpm in bpm_values
            if bpm >= low and (high is None or bpm < high)
        )
        bpm_buckets.append({"label": label, "count": count})

    return {
        "trackCount": int(counts["tracks"]),
        "artistCount": int(counts["artists"]),
        "albumCount": int(counts["albums"]),
        "playCount": int(counts["plays"]),
        "totalDurationSeconds": float(counts["duration"] or 0),
        "tracksWithBpm": int(counts["with_bpm"]),
        "playlistCount": playlist_count,
        "crateCount": crate_count,
        "cueCount": int(cue_counts["total"]),
        "hotcueCount": int(cue_counts["hotcues"]),
        "genres": genres,
        "bpmBuckets": bpm_buckets,
        "topArtists": top_artists,
        "topTracks": top_tracks,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }
