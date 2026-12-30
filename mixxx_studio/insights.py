"""Library and playcount insights for Toolbox4Mixxx.

The transition analysis remains the data source for the Live suggestions.
The Insights page uses the separate monthly history activity and genre
timeline from ``library_activity``, grouped by the configured main genres.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .database import connect_readonly

SETLIST_PATTERN = "instr(lower(COALESCE(p.name, '')), '[setlist]') > 0"
ANALYSIS_PATTERN = (
    "(p.name GLOB '202[3-9]*' OR p.name GLOB '2030*' "
    f"OR {SETLIST_PATTERN})"
)

HISTORY_ACTIVITY_CTE = """
WITH History AS (
    SELECT
        p.id,
        p.name,
        p.date_created,
        CASE
            WHEN p.name GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]*'
                THEN substr(p.name, 1, 7)
            WHEN COALESCE(p.date_created, '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]*'
                THEN substr(p.date_created, 1, 7)
            ELSE 'unbekannt'
        END AS month,
        CASE
            WHEN p.name GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                THEN substr(p.name, 1, 10)
            WHEN COALESCE(p.date_created, '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                THEN substr(p.date_created, 1, 10)
            ELSE NULL
        END AS played_on
    FROM playlists p
    WHERE (
        p.hidden = 2
        OR p.name GLOB '202[3-9]*'
        OR p.name GLOB '2030*'
    )
    AND instr(lower(COALESCE(p.name, '')), '[setlist]') = 0
),
Entries AS (
    SELECT
        h.id AS playlist_id,
        h.name AS playlist_name,
        h.month,
        CASE
            WHEN h.played_on IS NULL THEN NULL
            ELSE CAST(strftime('%w', h.played_on) AS INTEGER)
        END AS weekday,
        pt.track_id,
        COALESCE(l.duration, 0) AS duration_seconds,
        COALESCE(NULLIF(TRIM(l.genre), ''), 'Ohne Genre') AS genre,
        COALESCE(NULLIF(TRIM(l.artist), ''), 'Unbekannter Artist') AS artist,
        COALESCE(NULLIF(TRIM(l.title), ''), 'Unbekannter Track') AS title
    FROM History h
    JOIN playlisttracks pt ON pt.playlist_id = h.id
    JOIN library l ON l.id = pt.track_id
)
"""

WEEKDAYS = (
    (1, "Montag", "Mo"),
    (2, "Dienstag", "Di"),
    (3, "Mittwoch", "Mi"),
    (4, "Donnerstag", "Do"),
    (5, "Freitag", "Fr"),
    (6, "Samstag", "Sa"),
    (0, "Sonntag", "So"),
)

TRANSITION_SQL = f"""
WITH HistoryPlaylists AS (
    SELECT
        p.id,
        pt.track_id,
        pt.position,
        CASE WHEN {SETLIST_PATTERN} THEN 1 ELSE 0 END AS is_setlist
    FROM playlists p
    JOIN playlisttracks pt ON p.id = pt.playlist_id
    WHERE {ANALYSIS_PATTERN}
),
SongPairs AS (
    SELECT
        lp1.artist || ' - ' || lp1.title AS Song1,
        MIN(lp1.id) AS Song1Id,
        lp2.artist || ' - ' || lp2.title AS Song2,
        MIN(lp2.id) AS Song2Id,
        COUNT(*) AS mix_count,
        SUM(hp1.is_setlist) AS setlist_count
    FROM HistoryPlaylists hp1
    JOIN HistoryPlaylists hp2
      ON hp1.id = hp2.id AND hp1.position + 1 = hp2.position
    JOIN library lp1 ON hp1.track_id = lp1.id
    JOIN library lp2 ON hp2.track_id = lp2.id
    WHERE COALESCE(lp1.artist, '') || ' - ' || COALESCE(lp1.title, '') <> ' - '
      AND COALESCE(lp2.artist, '') || ' - ' || COALESCE(lp2.title, '') <> ' - '
    GROUP BY Song1, Song2
    HAVING COUNT(*) > 1 OR SUM(hp1.is_setlist) > 0
),
TopMixes AS (
    SELECT Song1, Song1Id, Song2, Song2Id, mix_count, setlist_count,
           ROW_NUMBER() OVER (
               PARTITION BY Song1 ORDER BY mix_count DESC, Song2 ASC
           ) AS row_num
    FROM SongPairs
)
SELECT Song1, Song1Id, Song2, Song2Id, mix_count, setlist_count, row_num
FROM TopMixes
WHERE row_num <= 3
ORDER BY Song1 COLLATE NOCASE ASC, row_num ASC
"""


def library_insights(path: Path | str) -> dict[str, Any]:
    """Return the top follow-up tracks for every frequently mixed source song."""
    with connect_readonly(path) as connection:
        history_playlists = int(
            connection.execute(
                f"SELECT COUNT(*) FROM playlists p WHERE {ANALYSIS_PATTERN}"
            ).fetchone()[0]
        )
        setlist_playlists = int(
            connection.execute(
                f"SELECT COUNT(*) FROM playlists p WHERE {SETLIST_PATTERN}"
            ).fetchone()[0]
        )
        history_entries = int(
            connection.execute(
                f"""
                SELECT COUNT(*)
                FROM playlists p
                JOIN playlisttracks pt ON p.id = pt.playlist_id
                WHERE {ANALYSIS_PATTERN}
                """
            ).fetchone()[0]
        )
        history_tracks = int(
            connection.execute(
                f"""
                SELECT COUNT(DISTINCT pt.track_id)
                FROM playlists p
                JOIN playlisttracks pt ON p.id = pt.playlist_id
                WHERE {ANALYSIS_PATTERN}
                """
            ).fetchone()[0]
        )

        groups: dict[str, dict[str, Any]] = {}
        rows = connection.execute(TRANSITION_SQL).fetchall()
        for row in rows:
            source = str(row["Song1"] or "")
            target = str(row["Song2"] or "")
            group = groups.setdefault(
                source,
                {
                    "song": source,
                    "songId": int(row["Song1Id"]),
                    "transitions": [],
                },
            )
            group["transitions"].append(
                {
                    "song": target,
                    "songId": int(row["Song2Id"]),
                    "count": int(row["mix_count"]),
                    "setlistCount": int(row["setlist_count"] or 0),
                    "rank": int(row["row_num"]),
                }
            )

    ordered_groups = [groups[key] for key in sorted(groups, key=str.casefold)]
    return {
        "groups": ordered_groups,
        "groupCount": len(ordered_groups),
        "transitionCount": len(rows),
        "historyPlaylists": history_playlists,
        "setlistPlaylists": setlist_playlists,
        "historyEntries": history_entries,
        "historyTracks": history_tracks,
        "lookback": "Jahres-History + [Setlist]",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }


def _share(value: float, total: float) -> float:
    if total <= 0:
        return 0.0
    return value / total


def library_activity(
    path: Path | str,
    main_genres: list[str] | None = None,
) -> dict[str, Any]:
    """Return monthly history activity, genre timeline and listening statistics."""
    main_map: dict[str, str] | None = None
    if main_genres is not None:
        main_map = {}
        for name in main_genres:
            if isinstance(name, str) and name.strip():
                main_map.setdefault(name.strip().casefold(), name.strip())
    with connect_readonly(path) as connection:
        history_sessions = int(
            connection.execute(
                HISTORY_ACTIVITY_CTE
                + " SELECT COUNT(DISTINCT playlist_id) FROM Entries"
            ).fetchone()[0]
        )
        summary_row = connection.execute(
            HISTORY_ACTIVITY_CTE
            + """
            SELECT
                COUNT(*) AS entries,
                COALESCE(SUM(duration_seconds), 0) AS duration_seconds,
                COUNT(DISTINCT track_id) AS unique_tracks,
                COUNT(DISTINCT artist) AS unique_artists,
                COUNT(DISTINCT genre) AS unique_genres
            FROM Entries
            """
        ).fetchone()
        entries = int(summary_row["entries"] or 0)
        duration_seconds = float(summary_row["duration_seconds"] or 0)
        unique_tracks = int(summary_row["unique_tracks"] or 0)
        unique_artists = int(summary_row["unique_artists"] or 0)
        unique_genres = int(summary_row["unique_genres"] or 0)
        library_tracks = int(
            connection.execute(
                "SELECT COUNT(*) FROM library WHERE mixxx_deleted = 0"
            ).fetchone()[0]
        )

        month_rows = connection.execute(
            HISTORY_ACTIVITY_CTE
            + """
            SELECT
                month,
                COUNT(*) AS track_count,
                COALESCE(SUM(duration_seconds), 0) AS duration_seconds,
                COUNT(DISTINCT playlist_id) AS session_count,
                COUNT(DISTINCT track_id) AS unique_tracks
            FROM Entries
            GROUP BY month
            ORDER BY month ASC
            """
        ).fetchall()
        months: list[dict[str, Any]] = []
        for row in month_rows:
            month_duration = float(row["duration_seconds"] or 0)
            months.append(
                {
                    "month": str(row["month"] or "unbekannt"),
                    "trackCount": int(row["track_count"] or 0),
                    "durationSeconds": month_duration,
                    "sessionCount": int(row["session_count"] or 0),
                    "uniqueTracks": int(row["unique_tracks"] or 0),
                    "genres": [],
                }
            )

        month_genre_rows = connection.execute(
            HISTORY_ACTIVITY_CTE
            + """
            SELECT
                month,
                genre,
                COUNT(*) AS track_count,
                COALESCE(SUM(duration_seconds), 0) AS duration_seconds
            FROM Entries
            GROUP BY month, genre
            ORDER BY month ASC, duration_seconds DESC, track_count DESC, genre COLLATE NOCASE ASC
            """
        ).fetchall()
        group_totals: dict[str, dict[str, Any]] = {}
        month_genres: dict[str, dict[str, dict[str, Any]]] = {}
        for row in month_genre_rows:
            raw_name = str(row["genre"] or "Ohne Genre")
            group = (
                main_map.get(raw_name.strip().casefold(), "Sonstige")
                if main_map is not None
                else raw_name
            )
            count = int(row["track_count"] or 0)
            item_duration = float(row["duration_seconds"] or 0)
            total = group_totals.setdefault(
                group,
                {
                    "name": group,
                    "trackCount": 0,
                    "durationSeconds": 0.0,
                    "isOther": main_map is not None and group == "Sonstige",
                },
            )
            total["trackCount"] += count
            total["durationSeconds"] += item_duration
            month_item = month_genres.setdefault(
                str(row["month"] or "unbekannt"), {}
            ).setdefault(
                group,
                {
                    "name": group,
                    "trackCount": 0,
                    "durationSeconds": 0.0,
                    "isOther": main_map is not None and group == "Sonstige",
                },
            )
            month_item["trackCount"] += count
            month_item["durationSeconds"] += item_duration

        top_genre_order = sorted(
            group_totals,
            key=lambda name: (
                group_totals[name]["isOther"],
                -group_totals[name]["durationSeconds"],
                -group_totals[name]["trackCount"],
                name.casefold(),
            ),
        )
        top_genres = [
            {
                "name": name,
                "trackCount": group_totals[name]["trackCount"],
                "durationSeconds": group_totals[name]["durationSeconds"],
                "share": _share(
                    group_totals[name]["durationSeconds"], duration_seconds
                ),
                "isOther": group_totals[name]["isOther"],
            }
            for name in top_genre_order
        ]

        for month in months:
            total_month_duration = float(month["durationSeconds"] or 0)
            by_name = month_genres.get(month["month"], {})
            segments: list[dict[str, Any]] = []
            for name in top_genre_order:
                item = by_name.get(name)
                if item is None:
                    continue
                item["share"] = _share(item["durationSeconds"], total_month_duration)
                segments.append(item)
            month["genres"] = segments

        top_artists = [
            {
                "artist": str(row["artist"] or "Unbekannter Artist"),
                "trackCount": int(row["track_count"] or 0),
                "durationSeconds": float(row["duration_seconds"] or 0),
            }
            for row in connection.execute(
                HISTORY_ACTIVITY_CTE
                + """
                SELECT
                    artist,
                    COUNT(*) AS track_count,
                    COALESCE(SUM(duration_seconds), 0) AS duration_seconds
                FROM Entries
                GROUP BY artist
                ORDER BY track_count DESC, duration_seconds DESC, artist COLLATE NOCASE ASC
                LIMIT 5
                """
            ).fetchall()
        ]
        top_tracks = [
            {
                "trackId": int(row["track_id"]),
                "artist": str(row["artist"] or "Unbekannter Artist"),
                "title": str(row["title"] or "Unbekannter Track"),
                "trackCount": int(row["track_count"] or 0),
                "durationSeconds": float(row["duration_seconds"] or 0),
            }
            for row in connection.execute(
                HISTORY_ACTIVITY_CTE
                + """
                SELECT
                    track_id,
                    artist,
                    title,
                    COUNT(*) AS track_count,
                    COALESCE(SUM(duration_seconds), 0) AS duration_seconds
                FROM Entries
                GROUP BY track_id, artist, title
                ORDER BY track_count DESC, duration_seconds DESC, artist COLLATE NOCASE ASC, title COLLATE NOCASE ASC
                LIMIT 5
                """
            ).fetchall()
        ]

        weekday_rows = {
            int(row["weekday"]): row
            for row in connection.execute(
                HISTORY_ACTIVITY_CTE
                + """
                SELECT
                    weekday,
                    COUNT(DISTINCT playlist_id) AS session_count,
                    COUNT(*) AS track_count,
                    COALESCE(SUM(duration_seconds), 0) AS duration_seconds
                FROM Entries
                WHERE weekday IS NOT NULL
                GROUP BY weekday
                """
            ).fetchall()
        }
        weekdays = []
        for weekday, label, short in WEEKDAYS:
            row = weekday_rows.get(weekday)
            weekdays.append(
                {
                    "weekday": weekday,
                    "label": label,
                    "short": short,
                    "sessionCount": int(row["session_count"] or 0) if row else 0,
                    "trackCount": int(row["track_count"] or 0) if row else 0,
                    "durationSeconds": float(row["duration_seconds"] or 0) if row else 0.0,
                }
            )

        longest_row = connection.execute(
            HISTORY_ACTIVITY_CTE
            + """
            SELECT
                playlist_id,
                playlist_name,
                month,
                COUNT(*) AS track_count,
                COALESCE(SUM(duration_seconds), 0) AS duration_seconds
            FROM Entries
            GROUP BY playlist_id, playlist_name, month
            ORDER BY duration_seconds DESC, track_count DESC, playlist_name COLLATE NOCASE ASC
            LIMIT 1
            """
        ).fetchone()
        longest_session = None
        if longest_row is not None:
            longest_session = {
                "playlistId": int(longest_row["playlist_id"]),
                "name": str(longest_row["playlist_name"] or ""),
                "month": str(longest_row["month"] or "unbekannt"),
                "trackCount": int(longest_row["track_count"] or 0),
                "durationSeconds": float(longest_row["duration_seconds"] or 0),
            }

    average_session_duration = (
        duration_seconds / history_sessions if history_sessions > 0 else 0.0
    )
    coverage_percent = (
        unique_tracks / library_tracks * 100 if library_tracks > 0 else 0.0
    )
    return {
        "summary": {
            "historySessions": history_sessions,
            "entries": entries,
            "durationSeconds": duration_seconds,
            "activeMonths": len(months),
            "uniqueTracks": unique_tracks,
            "uniqueArtists": unique_artists,
            "uniqueGenres": unique_genres,
            "libraryTracks": library_tracks,
            "coveragePercent": coverage_percent,
            "averageSessionDuration": average_session_duration,
            "longestSession": longest_session,
            "firstMonth": months[0]["month"] if months else None,
            "lastMonth": months[-1]["month"] if months else None,
        },
        "months": months,
        "topGenres": top_genres,
        "topArtists": top_artists,
        "topTracks": top_tracks,
        "weekdays": weekdays,
        "lookback": "History-Playlists",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
    }


def sqlite_supports_window_functions() -> bool:
    try:
        with sqlite3.connect(":memory:") as connection:
            connection.execute("SELECT ROW_NUMBER() OVER ()")
        return True
    except sqlite3.Error:
        return False
