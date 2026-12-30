"""Import hotcues, ratings, colours and additional playcounts from Rekordbox."""

from __future__ import annotations

import os
import re
import sqlite3
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from .backups import create_database_backup
from .mixxx_env import require_mixxx_closed

STATE_TABLE = "mixxx_studio_rekordbox_playcounts"


class RekordboxImportError(RuntimeError):
    """A user-facing Rekordbox import problem."""


def _decode_location(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if text.casefold().startswith("file:"):
        parsed = urllib.parse.urlparse(text)
        text = urllib.parse.unquote(parsed.path)
        if re.match(r"^/[A-Za-z]:", text):
            text = text[1:]
        return text
    return urllib.parse.unquote(text)


def _path_key(raw: str) -> str:
    text = str(raw or "").strip().replace("\\", "/")
    text = re.sub(r"/+", "/", text)
    if os.name == "nt":
        text = text.casefold()
    return text


def _rating_from_xml(value: str | None) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        raw = int(float(value))
    except (TypeError, ValueError):
        return None
    mapping = {0: 0, 51: 1, 102: 2, 153: 3, 204: 4, 255: 5}
    if raw in mapping:
        return mapping[raw]
    return max(0, min(5, round(raw / 51)))


def _color_from_xml(value: str | None) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.casefold() in {"none", "null"}:
        return None
    try:
        return int(text, 16) & 0xFFFFFF
    except ValueError:
        return None


def _parse_int(value: str | None) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _parse_float(value: str | None) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _cue_color(node: ET.Element) -> int:
    red = _parse_int(node.get("Red")) or 0
    green = _parse_int(node.get("Green")) or 0
    blue = _parse_int(node.get("Blue")) or 0
    return ((max(0, min(255, red)) << 16) | (max(0, min(255, green)) << 8)
            | max(0, min(255, blue)))


def parse_rekordbox_xml(xml_path: Path | str) -> dict[str, Any]:
    path = Path(xml_path).expanduser()
    if not path.is_file():
        raise RekordboxImportError(f"Die Rekordbox-XML wurde nicht gefunden: {path}")
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise RekordboxImportError(
            f"Die Rekordbox-XML konnte nicht gelesen werden: {exc}"
        ) from exc
    if root.tag != "DJ_PLAYLISTS":
        raise RekordboxImportError(
            "Die Datei ist keine Rekordbox-XML (DJ_PLAYLISTS fehlt)."
        )

    collection = root.find("COLLECTION")
    if collection is None:
        raise RekordboxImportError("Die Rekordbox-XML enthält keine COLLECTION.")
    product = root.find("PRODUCT")
    tracks: list[dict[str, Any]] = []
    warnings: list[str] = []
    for node in collection.findall("TRACK"):
        raw_location = node.get("Location") or ""
        location = _decode_location(raw_location)
        if not location:
            warnings.append("Ein Track in der XML hat keinen Dateipfad und wird übersprungen.")
            continue
        hotcues: list[dict[str, Any]] = []
        for mark in node.findall("POSITION_MARK"):
            number = _parse_int(mark.get("Num"))
            if number is None or number < 0:
                continue  # Memory cues (Num=-1) and invalid entries are ignored.
            start = _parse_float(mark.get("Start"))
            if start is None or start < 0:
                warnings.append(
                    f"Hotcue {number} bei „{node.get('Name') or 'Unbekannt'}“ hat "
                    "keine gültige Startzeit und wird übersprungen."
                )
                continue
            hotcues.append(
                {
                    "number": number,
                    "start": start,
                    "label": str(mark.get("Name") or ""),
                    "color": _cue_color(mark),
                }
            )
        tracks.append(
            {
                "location": location,
                "key": _path_key(location),
                "title": str(node.get("Name") or ""),
                "artist": str(node.get("Artist") or ""),
                "playcount": _parse_int(node.get("PlayCount")),
                "rating": _rating_from_xml(node.get("Rating")),
                "color": _color_from_xml(node.get("Colour")),
                "hotcues": hotcues,
            }
        )
    return {
        "path": str(path),
        "product": {
            "name": product.get("Name") if product is not None else None,
            "version": product.get("Version") if product is not None else None,
        },
        "trackCount": len(tracks),
        "tracks": tracks,
        "warnings": warnings,
    }


def _table_exists(connection: sqlite3.Connection, name: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def _read_baselines(connection: sqlite3.Connection) -> dict[str, int]:
    if not _table_exists(connection, STATE_TABLE):
        return {}
    try:
        return {
            str(row[0]): int(row[1] or 0)
            for row in connection.execute(
                f"SELECT track_location, last_playcount FROM {STATE_TABLE}"
            ).fetchall()
        }
    except sqlite3.Error:
        return {}


def _existing_cue(
    cues: list[sqlite3.Row],
    number: int,
    sample_rate: float,
    duration: float,
) -> sqlite3.Row | None:
    matching = [
        row
        for row in cues
        if row["hotcue"] is not None and int(row["hotcue"]) == number
    ]
    if not matching:
        return None
    valid_limit = 2.0 * sample_rate * (float(duration or 0) + 1.0) if sample_rate > 0 else 0
    for row in matching:
        position = int(row["position"] if row["position"] is not None else -1)
        if sample_rate > 0 and 0 <= position <= valid_limit:
            return row
    return matching[0]


def _cue_start_seconds(row: sqlite3.Row, sample_rate: float) -> float | None:
    if sample_rate <= 0:
        return None
    position = int(row["position"] if row["position"] is not None else 0)
    return position / (2.0 * sample_rate)


def _cue_is_valid(
    row: sqlite3.Row, sample_rate: float, duration: float
) -> bool:
    if sample_rate <= 0:
        return False
    position = int(row["position"] if row["position"] is not None else -1)
    return 0 <= position <= 2.0 * sample_rate * (float(duration or 0) + 1.0)


def _cue_payload(row: sqlite3.Row | None, sample_rate: float) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "cueId": int(row["id"]),
        "seconds": _cue_start_seconds(row, sample_rate),
        "label": str(row["label"] or ""),
        "color": int(row["color"] or 0),
    }


def _hotcue_changes(
    track: dict[str, Any],
    existing_cues: list[sqlite3.Row],
    xml_hotcues: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    sample_rate = float(track["samplerate"] or 0)
    duration = float(track["duration"] or 0)
    for hotcue in xml_hotcues:
        number = int(hotcue["number"])
        existing = _existing_cue(existing_cues, number, sample_rate, duration)
        new_seconds = float(hotcue["start"])
        new_position = int(round(new_seconds * 2.0 * sample_rate)) if sample_rate > 0 else 0
        new_label = str(hotcue["label"] or "")
        new_color = int(hotcue["color"] or 0)
        if existing is None:
            changes.append(
                {
                    "kind": "hotcue",
                    "action": "add",
                    "trackId": int(track["id"]),
                    "number": number,
                    "new": {
                        "seconds": round(new_seconds, 3),
                        "label": new_label,
                        "color": new_color,
                        "position": new_position,
                    },
                }
            )
            continue
        old_seconds = _cue_start_seconds(existing, sample_rate)
        old_label = str(existing["label"] or "")
        old_color = int(existing["color"] or 0)
        valid = _cue_is_valid(existing, sample_rate, duration)
        moved = (
            old_seconds is None
            or abs(old_seconds - new_seconds) > 0.005
            or new_position != int(existing["position"] or 0)
        )
        label_changed = old_label != new_label
        color_changed = old_color != new_color
        if not (moved or label_changed or color_changed):
            continue
        changed_fields: list[str] = []
        if moved:
            changed_fields.append("position")
        if label_changed:
            changed_fields.append("label")
        if color_changed:
            changed_fields.append("color")
        changes.append(
            {
                "kind": "hotcue",
                "action": "update",
                "trackId": int(track["id"]),
                "number": number,
                "cueId": int(existing["id"]),
                "oldValid": valid,
                "changedFields": changed_fields,
                "old": {
                    "seconds": round(old_seconds, 3) if old_seconds is not None else None,
                    "label": old_label,
                    "color": old_color,
                    "position": int(existing["position"] or 0),
                },
                "new": {
                    "seconds": round(new_seconds, 3),
                    "label": new_label,
                    "color": new_color,
                    "position": new_position,
                },
            }
        )
    return changes


def _color_hex(value: Any) -> str:
    number = int(value or 0) & 0xFFFFFF
    return f"#{number:06X}"


def _build_plan(db_path: Path | str, xml_path: Path | str) -> dict[str, Any]:
    database = Path(db_path).expanduser()
    if not database.is_file():
        raise RekordboxImportError(f"Die Mixxx-Datenbank wurde nicht gefunden: {database}")
    parsed = parse_rekordbox_xml(xml_path)
    connection = sqlite3.connect(
        database.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=5.0,
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only = ON")
        library_rows = connection.execute(
            """
            SELECT l.id, l.artist, l.title, l.rating, l.color, l.timesplayed,
                   l.samplerate, l.duration, l.mixxx_deleted,
                   tl.location AS track_location
            FROM library l
            JOIN track_locations tl ON tl.id = l.location
            WHERE COALESCE(l.mixxx_deleted, 0) = 0
            """
        ).fetchall()
        tracks_by_key = {
            _path_key(row["track_location"]): row for row in library_rows
        }
        active_ids = {int(row["id"]) for row in library_rows}
        cue_rows = connection.execute(
            "SELECT id, track_id, position, hotcue, label, color FROM cues WHERE type = 1"
        ).fetchall()
        cues_by_track: dict[int, list[sqlite3.Row]] = {}
        for cue in cue_rows:
            track_id = int(cue["track_id"])
            if track_id in active_ids:
                cues_by_track.setdefault(track_id, []).append(cue)
        baselines = _read_baselines(connection)
    except sqlite3.Error as exc:
        raise RekordboxImportError(
            f"Die Mixxx-Datenbank konnte nicht gelesen werden: {exc}"
        ) from exc
    finally:
        connection.close()

    changes: list[dict[str, Any]] = []
    warnings = list(parsed["warnings"])
    unmatched: list[dict[str, Any]] = []
    state_updates: dict[str, int] = {}
    matched_track_ids: set[int] = set()
    baseline_warning = False
    summary = {
        "xmlTracks": parsed["trackCount"],
        "matchedTracks": 0,
        "unmatchedTracks": 0,
        "changedTracks": 0,
        "hotcuesAdded": 0,
        "hotcuesUpdated": 0,
        "ratingsChanged": 0,
        "colorsChanged": 0,
        "playcountsChanged": 0,
        "playcountAdded": 0,
        "totalChanges": 0,
    }

    for xml_track in parsed["tracks"]:
        library = tracks_by_key.get(xml_track["key"])
        if library is None:
            summary["unmatchedTracks"] += 1
            if len(unmatched) < 20:
                unmatched.append(
                    {
                        "artist": xml_track["artist"],
                        "title": xml_track["title"],
                        "location": xml_track["location"],
                    }
                )
            continue
        track_id = int(library["id"])
        matched_track_ids.add(track_id)
        summary["matchedTracks"] += 1
        track_changes: list[dict[str, Any]] = []
        sample_rate = float(library["samplerate"] or 0)
        duration = float(library["duration"] or 0)
        track_changes.extend(
            _hotcue_changes(
                dict(library), cues_by_track.get(track_id, []), xml_track["hotcues"]
            )
        )

        existing_rating = int(library["rating"] or 0)
        if xml_track["rating"] is not None and xml_track["rating"] != existing_rating:
            track_changes.append(
                {
                    "kind": "rating",
                    "trackId": track_id,
                    "old": existing_rating,
                    "new": int(xml_track["rating"]),
                }
            )
            summary["ratingsChanged"] += 1

        existing_color = int(library["color"] or 0)
        if xml_track["color"] is not None and xml_track["color"] != existing_color:
            track_changes.append(
                {
                    "kind": "color",
                    "trackId": track_id,
                    "old": existing_color,
                    "new": int(xml_track["color"]),
                    "oldHex": _color_hex(existing_color),
                    "newHex": _color_hex(xml_track["color"]),
                }
            )
            summary["colorsChanged"] += 1

        playcount = xml_track["playcount"]
        if playcount is not None:
            key = _path_key(library["track_location"])
            state_updates[key] = playcount
            baseline = int(baselines.get(key, 0) or 0)
            if playcount > baseline:
                delta = playcount - baseline
                current = int(library["timesplayed"] or 0)
                if key not in baselines:
                    baseline_warning = True
                track_changes.append(
                    {
                        "kind": "playcount",
                        "trackId": track_id,
                        "old": current,
                        "new": current + delta,
                        "delta": delta,
                        "baseline": baseline,
                        "rekordboxPlayCount": playcount,
                    }
                )
                summary["playcountsChanged"] += 1
                summary["playcountAdded"] += delta

        if track_changes:
            for change in track_changes:
                kind = change["kind"]
                if kind == "hotcue":
                    if change["action"] == "add":
                        summary["hotcuesAdded"] += 1
                    else:
                        summary["hotcuesUpdated"] += 1
                summary["totalChanges"] += 1
            summary["changedTracks"] += 1
            changes.append(
                {
                    "trackId": track_id,
                    "artist": str(library["artist"] or xml_track["artist"] or ""),
                    "title": str(library["title"] or xml_track["title"] or ""),
                    "location": str(library["track_location"] or xml_track["location"]),
                    "items": track_changes,
                }
            )

    if baseline_warning:
        warnings.append(
            "Für mindestens einen Track liegt noch kein Rekordbox-Importverlauf vor. "
            "Die aktuellen Rekordbox-PlayCounts werden beim ersten Import addiert."
        )
    if unmatched:
        warnings.append(
            f"{summary['unmatchedTracks']} Track(s) aus der XML wurden in der "
            "Mixxx-Bibliothek nicht anhand des Dateipfads gefunden."
        )
    return {
        "xml": {
            "path": parsed["path"],
            "productName": parsed["product"].get("name"),
            "productVersion": parsed["product"].get("version"),
            "trackCount": parsed["trackCount"],
        },
        "summary": summary,
        "changes": changes,
        "unmatched": unmatched,
        "warnings": warnings,
        "stateUpdates": state_updates,
        "matchedTrackIds": sorted(matched_track_ids),
    }


def preview_import(db_path: Path | str, xml_path: Path | str) -> dict[str, Any]:
    plan = _build_plan(db_path, xml_path)
    return {
        "xml": plan["xml"],
        "summary": plan["summary"],
        "changes": plan["changes"],
        "unmatched": plan["unmatched"],
        "warnings": plan["warnings"],
        "hasChanges": bool(plan["changes"]),
    }


def _apply_plan(connection: sqlite3.Connection, plan: dict[str, Any]) -> None:
    for group in plan["changes"]:
        track_id = int(group["trackId"])
        for item in group["items"]:
            kind = item["kind"]
            if kind == "hotcue":
                if item["action"] == "add":
                    new = item["new"]
                    connection.execute(
                        """
                        INSERT INTO cues (track_id, type, position, length, hotcue, label, color)
                        VALUES (?, 1, ?, 0, ?, ?, ?)
                        """,
                        (
                            track_id,
                            int(new["position"]),
                            int(item["number"]),
                            str(new["label"]),
                            int(new["color"]),
                        ),
                    )
                else:
                    new = item["new"]
                    connection.execute(
                        """
                        UPDATE cues
                        SET position = ?, label = ?, color = ?
                        WHERE id = ? AND track_id = ?
                        """,
                        (
                            int(new["position"]),
                            str(new["label"]),
                            int(new["color"]),
                            int(item["cueId"]),
                            track_id,
                        ),
                    )
            elif kind == "rating":
                connection.execute(
                    "UPDATE library SET rating = ? WHERE id = ?",
                    (int(item["new"]), track_id),
                )
            elif kind == "color":
                connection.execute(
                    "UPDATE library SET color = ? WHERE id = ?",
                    (int(item["new"]), track_id),
                )
            elif kind == "playcount":
                connection.execute(
                    "UPDATE library SET timesplayed = COALESCE(timesplayed, 0) + ? "
                    "WHERE id = ?",
                    (int(item["delta"]), track_id),
                )
    connection.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {STATE_TABLE} (
            track_location TEXT PRIMARY KEY,
            last_playcount INTEGER NOT NULL
        )
        """
    )
    for key, value in plan["stateUpdates"].items():
        connection.execute(
            f"""
            INSERT INTO {STATE_TABLE} (track_location, last_playcount)
            VALUES (?, ?)
            ON CONFLICT(track_location) DO UPDATE SET
                last_playcount = MAX(last_playcount, excluded.last_playcount)
            """,
            (key, int(value)),
        )


def apply_import(db_path: Path | str, xml_path: Path | str) -> dict[str, Any]:
    try:
        require_mixxx_closed()
    except RuntimeError as exc:
        raise RekordboxImportError(str(exc)) from exc
    plan = _build_plan(db_path, xml_path)
    if not plan["changes"]:
        return {
            "xml": plan["xml"],
            "summary": plan["summary"],
            "changes": [],
            "unmatched": plan["unmatched"],
            "warnings": plan["warnings"],
            "hasChanges": False,
            "applied": False,
            "backupPath": None,
        }
    backup = create_database_backup(db_path, "rekordbox-import")
    connection = sqlite3.connect(
        Path(db_path).expanduser().resolve(), timeout=5.0, isolation_level=None
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("BEGIN IMMEDIATE")
        _apply_plan(connection, plan)
        connection.execute("COMMIT")
    except Exception as exc:
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise RekordboxImportError(
            f"Der Rekordbox-Import ist fehlgeschlagen: {exc}. Sicherung: {backup}"
        ) from exc
    finally:
        connection.close()
    return {
        "xml": plan["xml"],
        "summary": plan["summary"],
        "changes": plan["changes"],
        "unmatched": plan["unmatched"],
        "warnings": plan["warnings"],
        "hasChanges": True,
        "applied": True,
        "backupPath": str(backup),
    }
