"""Near-real-time current track and mix suggestions."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .database import connect_readonly
from .insights import library_insights
from .mixxx_env import is_mixxx_running

POLL_SECONDS = 5
RECENT_LIMIT = 25
MAX_HISTORY_SUGGESTIONS = 3
MAX_SMART_SUGGESTIONS = 5


def _genre_key(value: str) -> str:
    return re.sub(r"[\W_]+", "", str(value or "").casefold(), flags=re.UNICODE)


def _song_key(artist: Any, title: Any) -> str:
    return f"{artist or ''} - {title or ''}"


def _fmt_number(value: float | None) -> str:
    if value is None:
        return "–"
    number = float(value)
    if abs(number - round(number)) < 0.005:
        return str(int(round(number)))
    return f"{number:.2f}".rstrip("0").rstrip(".").replace(".", ",")


_BASE_PITCH = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_MAJOR_CAMELOT = {
    0: (8, "B"),
    1: (3, "B"),
    2: (10, "B"),
    3: (5, "B"),
    4: (12, "B"),
    5: (7, "B"),
    6: (2, "B"),
    7: (9, "B"),
    8: (4, "B"),
    9: (11, "B"),
    10: (6, "B"),
    11: (1, "B"),
}
_MINOR_CAMELOT = {
    0: (5, "A"),
    1: (12, "A"),
    2: (7, "A"),
    3: (2, "A"),
    4: (9, "A"),
    5: (4, "A"),
    6: (11, "A"),
    7: (6, "A"),
    8: (1, "A"),
    9: (8, "A"),
    10: (3, "A"),
    11: (10, "A"),
}


def _camelot_parts(value: Any) -> tuple[int, str] | None:
    """Normalize Camelot, OpenKey and traditional key names to Camelot."""
    text = str(value or "").strip()
    if not text:
        return None
    compact = re.sub(r"\s+", "", text).replace("♯", "#").replace("♭", "b")
    if "/" in compact:
        # Some libraries store enharmonic alternatives like "D#m/Ebm".
        parsed = {_camelot_parts(part) for part in compact.split("/") if part}
        parsed.discard(None)
        return parsed.pop() if len(parsed) == 1 else None

    # Camelot / Lancelot: 8A, 8B.
    match = re.fullmatch(r"(\d{1,2})([ABab])", compact)
    if match:
        number = int(match.group(1))
        if 1 <= number <= 12:
            return number, match.group(2).upper()
        return None

    # OpenKey: 8d (major), 8m (minor).  OpenKey numbers are shifted by five
    # steps relative to Camelot/Lancelot numbers.
    match = re.fullmatch(r"(\d{1,2})([dmDM])", compact)
    if match:
        number = int(match.group(1))
        if not 1 <= number <= 12:
            return None
        camelot_number = number - 5
        if camelot_number < 1:
            camelot_number += 12
        major = match.group(2).casefold() == "d"
        return camelot_number, "B" if major else "A"

    # Traditional notation: C, Cm, F#m, Gbmaj, A minor, ...
    match = re.fullmatch(r"([A-Ga-g])([#b]*)([A-Za-z]*)", compact)
    if not match:
        return None
    root, accidentals, suffix = match.groups()
    if suffix == "":
        major = root.isupper()
    elif suffix == "M":
        major = True
    elif suffix == "m":
        major = False
    elif suffix.casefold() in {"min", "minor"}:
        major = False
    elif suffix.casefold() in {"maj", "major"}:
        major = True
    else:
        return None
    steps = sum(1 if character == "#" else -1 for character in accidentals)
    pitch = (_BASE_PITCH[root.upper()] + steps) % 12
    return (_MAJOR_CAMELOT if major else _MINOR_CAMELOT)[pitch]


def _camelot_label(value: Any) -> str:
    parts = _camelot_parts(value)
    return f"{parts[0]}{parts[1]}" if parts else ""


def _key_score(current_key: Any, candidate_key: Any) -> tuple[float, str | None]:
    current = _camelot_parts(current_key)
    candidate = _camelot_parts(candidate_key)
    if current is None or candidate is None:
        return 0.0, None
    current_text = f"{current[0]}{current[1]}"
    candidate_text = f"{candidate[0]}{candidate[1]}"
    if current == candidate:
        return 1.0, f"Camelot {current_text} = {candidate_text}"
    if current[1] == candidate[1]:
        distance = abs(current[0] - candidate[0])
        if distance in {1, 11}:
            return 0.85, (
                f"Camelot {current_text} → {candidate_text} (Nachbartonart)"
            )
    if current[0] == candidate[0] and current[1] != candidate[1]:
        return 0.75, (
            f"Camelot {current_text} → {candidate_text} (relative Tonart)"
        )
    return 0.0, None


def _bpm_score(current_bpm: Any, candidate_bpm: Any) -> tuple[float, str | None]:
    try:
        current = float(current_bpm or 0)
        candidate = float(candidate_bpm or 0)
    except (TypeError, ValueError):
        return 0.0, None
    if current <= 0 or candidate <= 0:
        return 0.0, None
    ratio = candidate / current
    if abs(ratio - 0.5) <= 0.02:
        return 0.75, f"Halbes Tempo ({_fmt_number(current)} → {_fmt_number(candidate)} BPM)"
    if abs(ratio - 2.0) <= 0.02:
        return 0.75, f"Doppeltes Tempo ({_fmt_number(current)} → {_fmt_number(candidate)} BPM)"
    difference = abs(candidate - current) / current
    if difference <= 0.02:
        score = 1.0
    elif difference <= 0.04:
        score = 0.85
    elif difference <= 0.08:
        score = 0.55
    elif difference <= 0.15:
        score = 0.25
    else:
        score = 0.0
    if score == 0.0:
        return 0.0, None
    return score, f"BPM {_fmt_number(current)} → {_fmt_number(candidate)}"


def _genre_score(current: Any, candidate: Any) -> tuple[float, str | None]:
    current_key = _genre_key(current)
    candidate_key = _genre_key(candidate)
    if not current_key or not candidate_key:
        return 0.0, None
    if current_key == candidate_key:
        return 1.0, f"Genre {str(candidate).strip()}"
    return 0.0, None


def _year_value(value: Any) -> int:
    match = re.search(r"\d{4}", str(value or ""))
    return int(match.group(0)) if match else 0


def _playable(location: Any) -> bool:
    try:
        return bool(location) and os.path.isfile(str(location))
    except (OSError, ValueError):
        return False


class LiveTracker:
    """Cache the expensive suggestion calculation per current track."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._cache_key: tuple[Any, ...] | None = None
        self._cache_payload: dict[str, Any] | None = None

    def invalidate(self) -> None:
        with self._lock:
            self._cache_key = None
            self._cache_payload = None

    def _history_playlist(self, connection: sqlite3.Connection) -> tuple[int, str] | None:
        row = connection.execute(
            """
            SELECT id, name
            FROM playlists
            WHERE hidden = 2
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        return int(row[0]), str(row[1] or "")

    def _current_track(self, connection: sqlite3.Connection) -> dict[str, Any] | None:
        playlist = self._history_playlist(connection)
        if playlist is None:
            return None
        playlist_id = playlist[0]
        row = connection.execute(
            """
            SELECT
                pt.track_id,
                pt.position,
                l.id AS id,
                COALESCE(l.artist, '') AS artist,
                COALESCE(l.title, '') AS title,
                COALESCE(l.genre, '') AS genre,
                COALESCE(l.bpm, 0) AS bpm,
                COALESCE(l.key, '') AS key,
                COALESCE(l.album, '') AS album,
                COALESCE(l.duration, 0) AS duration
            FROM playlisttracks pt
            JOIN library l ON l.id = pt.track_id
            WHERE pt.playlist_id = ?
            ORDER BY pt.position DESC, pt.id DESC
            LIMIT 1
            """,
            (playlist_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": int(row["id"]),
            "artist": str(row["artist"]),
            "title": str(row["title"]),
            "genre": str(row["genre"]),
            "bpm": float(row["bpm"] or 0),
            "key": str(row["key"]),
            "camelot": _camelot_label(row["key"]),
            "album": str(row["album"]),
            "duration": float(row["duration"] or 0),
            "historyPlaylist": playlist[1],
            "historyPosition": int(row["position"] or 0),
            "historyTrackId": int(row["track_id"]),
        }

    def _recent_ids(self, connection: sqlite3.Connection) -> list[int]:
        playlist = self._history_playlist(connection)
        if playlist is None:
            return []
        return [
            int(row[0])
            for row in connection.execute(
                """
                SELECT pt.track_id
                FROM playlisttracks pt
                WHERE pt.playlist_id = ?
                ORDER BY pt.position DESC
                LIMIT ?
                """,
                (playlist[0], RECENT_LIMIT),
            ).fetchall()
        ]

    def _candidates(self, connection: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = connection.execute(
            """
            SELECT
                l.id,
                COALESCE(l.artist, '') AS artist,
                COALESCE(l.title, '') AS title,
                COALESCE(l.genre, '') AS genre,
                COALESCE(l.bpm, 0) AS bpm,
                COALESCE(l.key, '') AS key,
                COALESCE(l.rating, 0) AS rating,
                COALESCE(l.timesplayed, 0) AS timesplayed,
                COALESCE(l.datetime_added, '') AS datetime_added,
                COALESCE(l.year, '') AS year,
                tl.location AS location
            FROM library l
            JOIN track_locations tl ON tl.id = l.location
            WHERE COALESCE(l.mixxx_deleted, 0) = 0
            """
        ).fetchall()
        return [
            {
                "id": int(row["id"]),
                "artist": str(row["artist"]),
                "title": str(row["title"]),
                "genre": str(row["genre"]),
                "bpm": float(row["bpm"] or 0),
                "key": str(row["key"]),
                "camelot": _camelot_label(row["key"]),
                "rating": int(row["rating"] or 0),
                "timesplayed": int(row["timesplayed"] or 0),
                "datetime_added": str(row["datetime_added"] or ""),
                "year": str(row["year"] or ""),
                "location": str(row["location"] or ""),
            }
            for row in rows
        ]

    def _history_transitions(
        self, db_path: Path | str, current: dict[str, Any]
    ) -> list[dict[str, Any]]:
        try:
            insights = library_insights(db_path)
        except Exception:
            return []
        source_song = _song_key(current["artist"], current["title"])
        for group in insights.get("groups") or []:
            if str(group.get("song") or "") != source_song:
                continue
            return list(group.get("transitions") or [])
        return []

    def _select_history_suggestions(
        self,
        transitions: list[dict[str, Any]],
        candidates_by_song: dict[str, dict[str, Any]],
        excluded: set[int],
    ) -> list[dict[str, Any]]:
        selected: list[dict[str, Any]] = []
        used: set[int] = set()
        for transition in transitions:
            song = str(transition.get("song") or "")
            candidate = candidates_by_song.get(song)
            if candidate is None:
                continue
            if candidate["id"] in excluded or candidate["id"] in used:
                continue
            if not _playable(candidate["location"]):
                continue
            selected.append(
                {
                    "id": candidate["id"],
                    "artist": candidate["artist"],
                    "title": candidate["title"],
                    "genre": candidate["genre"],
                    "bpm": candidate["bpm"],
                    "key": candidate["key"],
                    "camelot": candidate["camelot"],
                    "count": int(transition.get("count") or 0),
                    "reason": f"In History/Setlist: {int(transition.get('count') or 0)}× danach",
                }
            )
            used.add(candidate["id"])
            if len(selected) >= MAX_HISTORY_SUGGESTIONS:
                break
        return selected

    def _smart_suggestions(
        self,
        current: dict[str, Any],
        candidates: list[dict[str, Any]],
        transitions: list[dict[str, Any]],
        excluded: set[int],
    ) -> list[dict[str, Any]]:
        transition_counts: dict[str, int] = {}
        for transition in transitions:
            song = str(transition.get("song") or "")
            transition_counts[song] = max(
                transition_counts.get(song, 0), int(transition.get("count") or 0)
            )
        max_transition = max(transition_counts.values(), default=0)
        scored: list[dict[str, Any]] = []
        for candidate in candidates:
            if candidate["id"] in excluded:
                continue
            song = _song_key(candidate["artist"], candidate["title"])
            history_count = transition_counts.get(song, 0)
            history_score = (
                history_count / max_transition if max_transition > 0 else 0.0
            )
            genre_score, genre_reason = _genre_score(
                current["genre"], candidate["genre"]
            )
            bpm_score, bpm_reason = _bpm_score(current["bpm"], candidate["bpm"])
            key_score, key_reason = _key_score(current["key"], candidate["key"])
            score = (
                history_score * 0.35
                + genre_score * 0.20
                + bpm_score * 0.20
                + key_score * 0.25
            )
            bpm_delta = 0.0
            if current["bpm"] > 0 and candidate["bpm"] > 0:
                bpm_delta = round(candidate["bpm"] - current["bpm"], 2)
            reasons: list[str] = []
            if history_count:
                reasons.append(f"History/Setlist: {history_count}× danach")
            if genre_reason:
                reasons.append(genre_reason)
            if bpm_reason:
                reasons.append(bpm_reason)
            if key_reason:
                reasons.append(key_reason)
            if not reasons:
                reasons.append("Ähnliche Bibliothek")
            scored.append(
                {
                    "id": candidate["id"],
                    "artist": candidate["artist"],
                    "title": candidate["title"],
                    "genre": candidate["genre"],
                    "bpm": candidate["bpm"],
                    "key": candidate["key"],
                    "camelot": candidate["camelot"],
                    "rating": candidate["rating"],
                    "score": round(score, 4),
                    "genreScore": round(genre_score, 4),
                    "bpmScore": round(bpm_score, 4),
                    "keyScore": round(key_score, 4),
                    "historyScore": round(history_score, 4),
                    "bpmDelta": bpm_delta,
                    "reasons": reasons,
                    "datetimeAdded": str(candidate.get("datetime_added") or ""),
                    "year": str(candidate.get("year") or ""),
                    "location": candidate["location"],
                }
            )
        def newer_year(item: dict[str, Any]) -> int:
            year = _year_value(item.get("year"))
            return year or _year_value(item.get("datetimeAdded"))

        scored.sort(
            key=lambda item: (
                int(item["rating"]),
                int(item["id"]),
            ),
            reverse=True,
        )
        scored.sort(
            key=lambda item: (
                newer_year(item),
                str(item.get("datetimeAdded") or ""),
            ),
            reverse=True,
        )
        scored.sort(key=lambda item: float(item["score"]), reverse=True)
        playable: list[dict[str, Any]] = []
        for item in scored[:80]:
            if _playable(item["location"]):
                item = {
                    key: value
                    for key, value in item.items()
                    if key not in {"location", "datetimeAdded", "year"}
                }
                playable.append(item)
            if len(playable) >= MAX_SMART_SUGGESTIONS:
                break
        return playable

    def _build_payload(
        self, db_path: Path | str, connection: sqlite3.Connection
    ) -> dict[str, Any]:
        current = self._current_track(connection)
        if current is None:
            return {
                "status": "idle",
                "current": None,
                "history": [],
                "suggestions": [],
                "message": "Noch kein laufender Track in der Mixxx-History.",
            }
        candidates = self._candidates(connection)
        candidates_by_song = {
            _song_key(candidate["artist"], candidate["title"]): candidate
            for candidate in candidates
        }
        recent_ids = self._recent_ids(connection)
        excluded = set(recent_ids)
        excluded.add(current["id"])
        transitions = self._history_transitions(db_path, current)
        history = self._select_history_suggestions(
            transitions, candidates_by_song, excluded
        )
        suggestions = self._smart_suggestions(
            current, candidates, transitions, excluded
        )
        return {
            "status": "playing",
            "current": current,
            "history": history,
            "suggestions": suggestions,
            "message": "Aktueller Track aus der Mixxx-History.",
        }

    def read(self, db_path: Path | str) -> dict[str, Any]:
        process_state = is_mixxx_running()
        if process_state is False:
            return {
                "status": "mixxx_closed",
                "mixxxRunning": False,
                "current": None,
                "history": [],
                "suggestions": [],
                "message": "Mixxx ist nicht geöffnet.",
                "pollSeconds": POLL_SECONDS,
                "generatedAt": datetime.now(timezone.utc).isoformat(),
            }
        with connect_readonly(db_path) as connection:
            current = self._current_track(connection)
            cache_key = (
                str(Path(db_path).resolve()),
                current["id"] if current else None,
                current["historyPosition"] if current else None,
                current["historyTrackId"] if current else None,
            )
            with self._lock:
                if cache_key == self._cache_key and self._cache_payload is not None:
                    payload = dict(self._cache_payload)
                    payload["mixxxRunning"] = process_state
                    payload["pollSeconds"] = POLL_SECONDS
                    payload["generatedAt"] = datetime.now(timezone.utc).isoformat()
                    return payload
            payload = self._build_payload(db_path, connection)
        payload["mixxxRunning"] = process_state
        payload["pollSeconds"] = POLL_SECONDS
        payload["generatedAt"] = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._cache_key = cache_key
            self._cache_payload = dict(payload)
        return payload
