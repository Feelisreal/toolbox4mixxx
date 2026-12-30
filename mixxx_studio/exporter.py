"""Rekordbox XML exporter.

Reads the Mixxx database strictly read-only and writes a Rekordbox-compatible
DJ_PLAYLISTS XML file.
"""

from __future__ import annotations

import math
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr

from .beatgrid import calculate_beat_inizio
from .database import MixxxDatabaseError, connect_readonly, inspect_database

_INVALID_XML_CHARS = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")
_RATING_MAP = {0: 0, 1: 51, 2: 102, 3: 153, 4: 204, 5: 255}
_KIND_BY_EXTENSION = {
    "mp3": "MP3 File",
    "m4a": "M4A File",
    "aac": "AAC File",
    "wav": "WAV File",
    "wave": "WAV File",
    "aif": "AIFF File",
    "aiff": "AIFF File",
    "flac": "FLAC File",
    "ogg": "OGG File",
    "oga": "OGG File",
    "opus": "Ogg Opus File",
    "wma": "WMA File",
}


class ExportError(RuntimeError):
    """Raised for local file or validation errors during export."""


@dataclass
class ExportOptions:
    beatgrid: bool = True
    hotcues: bool = True
    playlists: bool = True

    @classmethod
    def from_mapping(cls, value: dict[str, Any] | None) -> "ExportOptions":
        if not isinstance(value, dict):
            return cls()
        return cls(
            beatgrid=value.get("beatgrid", True) is True,
            hotcues=value.get("hotcues", True) is True,
            playlists=value.get("playlists", True) is True,
        )

    def to_dict(self) -> dict[str, bool]:
        return {
            "beatgrid": self.beatgrid,
            "hotcues": self.hotcues,
            "playlists": self.playlists,
        }


@dataclass
class ExportResult:
    path: str
    tracks: int
    hotcues: int
    beatgrids: int
    playlists: int
    crates: int
    playlistEntries: int
    sizeBytes: int
    options: dict[str, bool]

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "tracks": self.tracks,
            "hotcues": self.hotcues,
            "beatgrids": self.beatgrids,
            "playlists": self.playlists,
            "crates": self.crates,
            "playlistEntries": self.playlistEntries,
            "sizeBytes": self.sizeBytes,
            "options": self.options,
        }


def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray, memoryview)):
        try:
            value = bytes(value).decode("utf-8", "replace")
        except Exception:
            value = ""
    text = str(value)
    text = _INVALID_XML_CHARS.sub("", text)
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def _attr(name: str, value: Any) -> str:
    return f" {name}={quoteattr(_clean(value))}"


def _row_value(row: Any, name: str, default: Any = None) -> Any:
    try:
        return row[name]
    except (IndexError, KeyError):
        return default


def _format_decimal(value: Any, decimals: int = 6) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    return f"{number:.{decimals}f}".rstrip("0").rstrip(".")


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _colour_from_mixxx(value: Any) -> str:
    if value is None:
        return ""
    try:
        rgb = int(value) & 0xFFFFFF
    except (TypeError, ValueError):
        return ""
    return f"0x{rgb:06X}"


def _rating(value: Any) -> int:
    try:
        rating = int(value)
    except (TypeError, ValueError):
        return 0
    if rating <= 0:
        return 0
    if rating >= 5:
        return 255
    return _RATING_MAP.get(rating, 255)


def _kind(filetype: Any, location: Any) -> str:
    file_type = str(filetype or "").strip().lower().lstrip(".")
    if file_type in ("aif", "aiff"):
        return "AIFF File"
    if file_type and file_type not in ("?", "unknown"):
        return _KIND_BY_EXTENSION.get(
            file_type, f"{file_type.upper()} File"
        )
    suffix = Path(str(location or "")).suffix.lower().lstrip(".")
    return _KIND_BY_EXTENSION.get(suffix, f"{suffix.upper()} File" if suffix else "")


def rekordbox_location(location: Any) -> str:
    """Turn a Mixxx track location into the file URL Rekordbox expects."""
    raw = _clean(location).replace("\\", "/").strip()
    if not raw:
        return ""
    if raw.lower().startswith("file://localhost/"):
        return "file://localhost/" + raw[len("file://localhost/") :]
    if raw.lower().startswith("file:///"):
        return "file://localhost/" + raw[len("file:///") :]
    if raw.lower().startswith("file://"):
        return "file://localhost/" + raw[len("file://") :].lstrip("/")
    if raw.startswith("/"):
        return "file://localhost" + raw
    return "file://localhost/" + raw.lstrip("/")


def _date_added(value: Any) -> str:
    text = _clean(value).strip()
    if len(text) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", text):
        return text[:10]
    return ""


def _track_attributes(row: Any) -> dict[str, Any]:
    location = _row_value(row, "__location")
    filetype = _row_value(row, "filetype")
    bpm = _to_float(_row_value(row, "bpm"))
    return {
        "TrackID": _to_int(_row_value(row, "id")),
        "Name": _clean(_row_value(row, "title")),
        "Artist": _clean(_row_value(row, "artist")),
        "Composer": _clean(_row_value(row, "composer")),
        "Album": _clean(_row_value(row, "album")),
        "Grouping": _clean(_row_value(row, "grouping")),
        "Genre": _clean(_row_value(row, "genre")),
        "Kind": _kind(filetype, location),
        "Size": _to_int(_row_value(row, "__filesize")),
        "TotalTime": int(round(_to_float(_row_value(row, "duration")))),
        "DiscNumber": "",
        "TrackNumber": _clean(_row_value(row, "tracknumber")),
        "Year": _clean(_row_value(row, "year")),
        "AverageBpm": _format_decimal(bpm),
        "DateAdded": _date_added(_row_value(row, "datetime_added")),
        "BitRate": _to_int(_row_value(row, "bitrate")),
        "SampleRate": _to_int(_row_value(row, "samplerate")),
        "Comments": _clean(_row_value(row, "comment")),
        "PlayCount": _to_int(_row_value(row, "timesplayed")),
        "Rating": _rating(_row_value(row, "rating")),
        "Location": rekordbox_location(location),
        "Remixer": "",
        "Tonality": _clean(_row_value(row, "key")),
        "Label": "",
        "Mix": "",
        "Colour": _colour_from_mixxx(_row_value(row, "color")),
    }


def _cue_rows(connection: Any, options: ExportOptions) -> dict[int, list[dict[str, Any]]]:
    if not options.hotcues:
        return {}
    cues: dict[int, list[dict[str, Any]]] = {}
    rows = connection.execute(
        """
        SELECT
            c.track_id AS track_id,
            c.label AS label,
            c.position AS position,
            c.hotcue AS hotcue,
            c.color AS color,
            l.samplerate AS samplerate,
            l.duration AS duration
        FROM cues c
        JOIN library l ON c.track_id = l.id
        WHERE c.type = 1
          AND COALESCE(l.mixxx_deleted, 0) = 0
          AND c.position >= 0
          AND COALESCE(l.samplerate, 0) > 0
        ORDER BY c.track_id, c.hotcue, c.id
        """
    ).fetchall()
    for row in rows:
        sample_rate = _to_float(row["samplerate"])
        if sample_rate <= 0:
            continue
        start_seconds = _to_float(row["position"]) / (2.0 * sample_rate)
        duration = _to_float(row["duration"])
        # Mixxx stores unused/cleared hotcue slots with a sentinel position far
        # beyond the end of the track. Never write those to Rekordbox.
        if duration > 0 and start_seconds > duration + 1.0:
            continue
        colour = _to_int(row["color"], 0xFFFF0000) & 0xFFFFFF
        cues.setdefault(int(row["track_id"]), []).append(
            {
                "Name": _clean(row["label"]),
                "Num": _to_int(row["hotcue"]),
                "Start": f"{start_seconds:.3f}",
                "Red": (colour >> 16) & 0xFF,
                "Green": (colour >> 8) & 0xFF,
                "Blue": colour & 0xFF,
            }
        )
    return cues


def _playlist_groups(
    connection: Any, options: ExportOptions
) -> list[dict[str, Any]]:
    if not options.playlists:
        return []

    groups: list[dict[str, Any]] = []

    playlist_rows = connection.execute(
        """
        SELECT
            p.id AS playlist_id,
            p.name AS playlist_name,
            pt.track_id AS track_id,
            pt.position AS position
        FROM playlists p
        JOIN playlisttracks pt ON p.id = pt.playlist_id
        JOIN library l ON pt.track_id = l.id
        JOIN track_locations tl ON l.location = tl.id
        WHERE COALESCE(p.hidden, 0) = 0
          AND COALESCE(l.mixxx_deleted, 0) = 0
        ORDER BY p.id, pt.position, pt.id
        """
    ).fetchall()
    by_key: dict[tuple[str, int], dict[str, Any]] = {}
    for row in playlist_rows:
        key = ("playlist", int(row["playlist_id"]))
        group = by_key.get(key)
        if group is None:
            group = {
                "kind": "playlist",
                "id": int(row["playlist_id"]),
                "name": _clean(row["playlist_name"]),
                "tracks": [],
            }
            by_key[key] = group
            groups.append(group)
        group["tracks"].append(int(row["track_id"]))

    crate_rows = connection.execute(
        """
        SELECT
            c.id AS crate_id,
            c.name AS crate_name,
            ct.track_id AS track_id
        FROM crates c
        JOIN crate_tracks ct ON c.id = ct.crate_id
        JOIN library l ON ct.track_id = l.id
        JOIN track_locations tl ON l.location = tl.id
        WHERE COALESCE(l.mixxx_deleted, 0) = 0
        ORDER BY c.id, ct.track_id
        """
    ).fetchall()
    crate_groups: dict[int, dict[str, Any]] = {}
    for row in crate_rows:
        crate_id = int(row["crate_id"])
        group = crate_groups.get(crate_id)
        if group is None:
            group = {
                "kind": "crate",
                "id": crate_id,
                "name": _clean(row["crate_name"]),
                "tracks": [],
            }
            crate_groups[crate_id] = group
            groups.append(group)
        group["tracks"].append(int(row["track_id"]))

    return groups


def export_rekordbox(
    db_path: Path | str,
    output_path: Path | str,
    options: ExportOptions | None = None,
) -> ExportResult:
    """Export the Mixxx library to a Rekordbox XML file.

    The output is written to a temporary file next to the destination and
    moved into place only after the export succeeded.
    """
    options = options or ExportOptions()
    db_path = Path(db_path).expanduser()
    output_path = Path(
        os.path.expandvars(os.path.expanduser(str(output_path)))
    )
    if not str(output_path).strip():
        raise ExportError("Bitte einen Zielpfad für die XML-Datei angeben.")
    if output_path.exists() and output_path.is_dir():
        raise ExportError("Der Zielpfad ist ein Ordner. Bitte eine XML-Datei angeben.")
    try:
        if output_path.resolve(strict=False) == db_path.resolve(strict=False):
            raise ExportError("Die XML-Datei darf nicht die Mixxx-Datenbank überschreiben.")
    except OSError:
        pass

    # Validate first so the user gets a clear message if the DB is not Mixxx.
    inspect_database(db_path)

    destination = output_path.expanduser()
    try:
        output_abs = destination.resolve(strict=False)
    except OSError:
        output_abs = destination
    parent = output_abs.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ExportError(
            f"Der Zielordner konnte nicht angelegt werden: {exc}"
        ) from exc

    tmp_name: str | None = None
    tracks_written = 0
    hotcues_written = 0
    beatgrids_written = 0
    playlist_entry_count = 0
    playlist_count = 0
    crate_count = 0

    try:
        with connect_readonly(db_path) as connection:
            cue_map = _cue_rows(connection, options)
            groups = _playlist_groups(connection, options)
            playlist_count = sum(
                1 for group in groups if group["kind"] == "playlist"
            )
            crate_count = sum(
                1 for group in groups if group["kind"] == "crate"
            )
            playlist_entry_count = sum(len(group["tracks"]) for group in groups)

            track_total = int(
                connection.execute(
                    """
                    SELECT COUNT(*)
                    FROM library l
                    JOIN track_locations tl ON l.location = tl.id
                    WHERE COALESCE(l.mixxx_deleted, 0) = 0
                    """
                ).fetchone()[0]
            )

            track_sql = """
                SELECT l.*, tl.location AS __location, tl.filesize AS __filesize
                FROM library l
                JOIN track_locations tl ON l.location = tl.id
                WHERE COALESCE(l.mixxx_deleted, 0) = 0
                ORDER BY l.id
            """

            temp_path = parent / f".{output_abs.name}.{uuid.uuid4().hex}.tmp"
            tmp_name = str(temp_path)
            with open(
                temp_path, "x", encoding="utf-8", newline="\n"
            ) as handle:

                def write(line: str = "") -> None:
                    handle.write(line)
                    handle.write("\n")

                write('<?xml version="1.0" encoding="UTF-8"?>')
                write('<DJ_PLAYLISTS Version="1.0.0">')
                write(
                    '  <PRODUCT Name="rekordbox" Version="6.7.7" '
                    'Company="AlphaTheta"/>'
                )
                write(f'  <COLLECTION Entries="{track_total}">')

                track_cursor = connection.execute(track_sql)
                for row in track_cursor:
                    attrs = _track_attributes(row)
                    track_id = int(attrs["TrackID"])
                    parts = ["    <TRACK"]
                    for name, value in attrs.items():
                        parts.append(_attr(name, value))
                    parts.append(">")

                    children: list[str] = []

                    bpm = _to_float(_row_value(row, "bpm"))
                    beats = _row_value(row, "beats")
                    tempo = None
                    if options.beatgrid and beats and bpm > 0:
                        tempo = calculate_beat_inizio(
                            beats, _row_value(row, "samplerate"), bpm
                        )
                    if tempo is not None:
                        beatgrids_written += 1
                        children.append(
                            "      <TEMPO"
                            + _attr("Inizio", f"{tempo:.3f}")
                            + _attr("Bpm", _format_decimal(bpm))
                            + _attr("Metro", "4/4")
                            + _attr("Battito", "1")
                            + "/>"
                        )

                    for cue in cue_map.get(track_id, []):
                        hotcues_written += 1
                        children.append(
                            "      <POSITION_MARK"
                            + _attr("Name", cue["Name"])
                            + _attr("Type", "0")
                            + _attr("Start", cue["Start"])
                            + _attr("Num", cue["Num"])
                            + _attr("Red", cue["Red"])
                            + _attr("Green", cue["Green"])
                            + _attr("Blue", cue["Blue"])
                            + "/>"
                        )

                    tracks_written += 1
                    if children:
                        write("".join(parts))
                        for child in children:
                            write(child)
                        write("    </TRACK>")
                    else:
                        write("".join(parts[:-1]) + "/>")

                write("  </COLLECTION>")
                write("  <PLAYLISTS>")
                if groups:
                    write(
                        '    <NODE Name="ROOT" Type="0" '
                        f'Count="{len(groups)}">'
                    )
                    for group in groups:
                        write(
                            "      <NODE"
                            + _attr("Name", group["name"])
                            + _attr("Type", "1")
                            + _attr("KeyType", "0")
                            + _attr("Entries", str(len(group["tracks"])))
                            + ">"
                        )
                        for track_id in group["tracks"]:
                            write("        <TRACK" + _attr("Key", track_id) + "/>")
                        write("      </NODE>")
                    write("    </NODE>")
                else:
                    write('    <NODE Name="ROOT" Type="0" Count="0"/>')
                write("  </PLAYLISTS>")
                write("</DJ_PLAYLISTS>")
                handle.flush()
                os.fsync(handle.fileno())

        os.replace(tmp_name, output_abs)
        tmp_name = None
    except MixxxDatabaseError:
        raise
    except OSError as exc:
        raise ExportError(f"Die XML-Datei konnte nicht geschrieben werden: {exc}") from exc
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass

    try:
        size_bytes = output_abs.stat().st_size
    except OSError:
        size_bytes = 0

    return ExportResult(
        path=str(output_abs),
        tracks=tracks_written,
        hotcues=hotcues_written,
        beatgrids=beatgrids_written,
        playlists=playlist_count,
        crates=crate_count,
        playlistEntries=playlist_entry_count,
        sizeBytes=size_bytes,
        options=options.to_dict(),
    )
