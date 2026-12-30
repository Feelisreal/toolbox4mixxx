"""Build a small synthetic Mixxx database for tests and UI screenshots."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from mixxx_studio.beatgrid import encode_beatgrid

SCHEMA = """
CREATE TABLE settings (
    name TEXT UNIQUE NOT NULL,
    value TEXT,
    locked INTEGER DEFAULT 0,
    hidden INTEGER DEFAULT 0
);
CREATE TABLE track_locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    location VARCHAR(512) UNIQUE,
    filename VARCHAR(512),
    directory VARCHAR(512),
    filesize INTEGER,
    fs_deleted INTEGER,
    needs_verification INTEGER
);
CREATE TABLE library (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    artist TEXT,
    title TEXT,
    album TEXT,
    year TEXT,
    genre TEXT,
    tracknumber TEXT,
    location INTEGER,
    comment TEXT,
    duration REAL,
    bitrate INTEGER,
    samplerate INTEGER,
    bpm REAL,
    wavesummaryhex BLOB,
    channels INTEGER,
    datetime_added TEXT,
    mixxx_deleted INTEGER DEFAULT 0,
    timesplayed INTEGER DEFAULT 0,
    rating INTEGER DEFAULT 0,
    key TEXT,
    beats BLOB,
    filetype TEXT,
    composer TEXT,
    grouping TEXT,
    album_artist TEXT,
    coverart_source INTEGER DEFAULT 0,
    coverart_type INTEGER DEFAULT 0,
    coverart_location TEXT,
    coverart_hash INTEGER,
    coverart_color INTEGER,
    coverart_digest BLOB,
    color INTEGER
);
CREATE TABLE cues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    track_id INTEGER NOT NULL,
    type INTEGER DEFAULT 0 NOT NULL,
    position INTEGER DEFAULT -1 NOT NULL,
    length INTEGER DEFAULT 0 NOT NULL,
    hotcue INTEGER DEFAULT -1 NOT NULL,
    label TEXT DEFAULT '' NOT NULL,
    color INTEGER DEFAULT 4294901760 NOT NULL
);
CREATE TABLE playlists (
    id INTEGER PRIMARY KEY,
    name TEXT,
    position INTEGER,
    hidden INTEGER DEFAULT 0 NOT NULL,
    date_created TEXT,
    date_modified TEXT
);
CREATE TABLE playlisttracks (
    id INTEGER PRIMARY KEY,
    playlist_id INTEGER,
    track_id INTEGER,
    position INTEGER
);
CREATE TABLE crates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    count INTEGER DEFAULT 0,
    show INTEGER DEFAULT 1
);
CREATE TABLE crate_tracks (
    crate_id INTEGER NOT NULL,
    track_id INTEGER NOT NULL,
    UNIQUE (crate_id, track_id)
);
"""

TRACKS = [
    # id, artist, title, album, year, genre, tracknumber, location id, path,
    # duration, bitrate, samplerate, bpm, plays, rating, key, beats, filetype,
    # composer, grouping, color, file size, added
    (
        1, "Nova", "Midnight Drive", "After Hours", "2025", "House", "1",
        100, "C:/Music/Nova - Midnight Drive.mp3", 245.6, 320, 44100, 124.0,
        12, 5, "8A", encode_beatgrid(11025, 124.0), "mp3", "N. Producer",
        "Club", 0xFF3B30, 9_000_000, "2025-01-02 03:04:05",
    ),
    (
        2, "A & B", 'Sun & Moon <Live> "Edit"', "Signs", "2024", "Trance", "2",
        101, "C:/Musik/Ä&Ö - Sun & Moon.m4a", 183.2, 256, 48000, 138.0,
        3, 4, "10A", encode_beatgrid(240000, 138.0), "m4a", "A. Composer",
        "Main Room", 0x00FF00, 7_500_000, "2025-02-03 04:05:06",
    ),
    (
        3, "Nova", "Late Reply", "After Hours", "2025", "House", "3",
        102, "C:/Music/Nova - Late Reply.flac", 301.0, 900, 44100, 126.0,
        7, 3, "9A", None, "flac", "", "", None, 24_000_000,
        "2025-03-04 05:06:07",
    ),
    (
        4, "Mira", "Peak Time", "Neon", "2023", "Techno", "1",
        103, "C:/Music/Mira - Peak Time.wav", 214.0, 1411, 44100, 132.0,
        2, 0, "4A", None, "wav", "", "", 0x3366FF, 35_000_000,
        "2025-04-05 06:07:08",
    ),
    (
        5, "Mira", "Afterglow", "Neon", "2023", "Techno", "2",
        104, "C:/Music/Mira - Afterglow.aiff", 228.5, 1411, 48000, 128.0,
        0, 0, "5A", None, "aiff", "", "", None, 31_000_000,
        "2025-05-06 07:08:09",
    ),
    (
        6, "Old", "Deleted Track", "Archive", "2020", "House", "1",
        105, "C:/Music/Old - Deleted Track.mp3", 200.0, 192, 44100, 120.0,
        0, 0, "1A", None, "mp3", "", "", None, 4_000_000,
        "2019-01-01 00:00:00",
    ),
]

PLAYLISTS = [
    (1, "2024-01-01", 0),
    (2, "2024-02-01", 0),
    (3, "2024-03-01", 0),
    (4, "2022-12-31", 0),
    (5, "Set vorbereiten", 0),
    (6, "Hidden Set", 1),
    (7, "2030-01-01", 0),
]

PLAYLIST_TRACKS = {
    1: [1, 2, 3, 4],
    2: [1, 2, 3, 5],
    3: [1, 2],
    4: [1, 4, 5],
    5: [2, 1, 6],
    6: [1, 3],
    7: [3, 4, 5],
}


def build_fixture_db(path: Path | str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        connection.execute(
            "INSERT INTO settings (name, value) VALUES ('mixxx.schema.version', '40')"
        )

        for (
            track_id, artist, title, album, year, genre, tracknumber, location_id,
            location, duration, bitrate, samplerate, bpm, plays, rating, key,
            beats, filetype, composer, grouping, color, filesize, added,
        ) in TRACKS:
            connection.execute(
                """
                INSERT INTO track_locations
                    (id, location, filename, directory, filesize, fs_deleted, needs_verification)
                VALUES (?, ?, ?, ?, ?, 0, 0)
                """,
                (
                    location_id,
                    location,
                    Path(location).name,
                    str(Path(location).parent),
                    filesize,
                ),
            )
            connection.execute(
                """
                INSERT INTO library (
                    id, artist, title, album, year, genre, tracknumber, location,
                    comment, duration, bitrate, samplerate, bpm, datetime_added,
                    mixxx_deleted, timesplayed, rating, key, beats, filetype,
                    composer, grouping, color
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    track_id, artist, title, album, year, genre, tracknumber,
                    location_id, f"Comment {track_id}", duration, bitrate,
                    samplerate, bpm, added, 1 if track_id == 6 else 0, plays,
                    rating, key, beats, filetype, composer, grouping, color,
                ),
            )

        for playlist_id, name, hidden in PLAYLISTS:
            connection.execute(
                "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
                "VALUES (?, ?, ?, ?, '2024-01-01 00:00:00', '2024-01-01 00:00:00')",
                (playlist_id, name, playlist_id, hidden),
            )
            for position, track_id in enumerate(PLAYLIST_TRACKS[playlist_id], start=1):
                connection.execute(
                    "INSERT INTO playlisttracks (playlist_id, track_id, position) "
                    "VALUES (?, ?, ?)",
                    (playlist_id, track_id, position),
                )

        connection.executemany(
            "INSERT INTO crates (id, name, count, show) VALUES (?, ?, ?, 1)",
            [(1, "Peak Time", 3), (2, "Warmup", 1)],
        )
        connection.executemany(
            "INSERT INTO crate_tracks (crate_id, track_id) VALUES (?, ?)",
            [(1, 1), (1, 3), (1, 4), (2, 2)],
        )

        connection.executemany(
            """
            INSERT INTO cues (track_id, type, position, length, hotcue, label, color)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                # Mixxx stores cue positions as engine samples (interleaved),
                # i.e. two channels per frame.
                (1, 1, int(5.25 * 2 * 44100), 0, 0, "Intro", 0xFF3B30),
                (1, 1, int(60.5 * 2 * 44100), 0, 1, "Drop", 0x00AAFF),
                (1, 4, int(75.0 * 2 * 44100), 0, 2, "Loop", 0xCCCCCC),
                # A cleared hotcue slot, as found in real Mixxx libraries.
                (1, 1, 378816115419, 0, 99, "", 0),
                (2, 1, int(10.0 * 2 * 48000), 0, 0, "Here & Now", 0x00FF00),
                (6, 1, int(20.0 * 2 * 44100), 0, 0, "Deleted cue", 0xFF0000),
            ],
        )
        connection.commit()
    finally:
        connection.close()
    return path
