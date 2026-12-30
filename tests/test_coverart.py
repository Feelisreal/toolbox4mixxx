from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from mixxx_studio.coverart import get_cover_art
from tests.fixture import build_fixture_db
from tests.tmpdir import new_temp_dir, remove_temp_dir

FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"fake-jpeg-cover"
FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"fake-png-cover"


def _synchsafe_size(value: int) -> bytes:
    return bytes(
        (
            (value >> 21) & 0x7F,
            (value >> 14) & 0x7F,
            (value >> 7) & 0x7F,
            value & 0x7F,
        )
    )


def _id3_tag(image: bytes, major: int = 4) -> bytes:
    payload = (
        b"\x00"
        + b"image/jpeg\x00"
        + b"\x03cover\x00"
        + image
    )
    if major == 4:
        frame_size = _synchsafe_size(len(payload))
    else:
        frame_size = len(payload).to_bytes(4, "big")
    frame = b"APIC" + frame_size + b"\x00\x00" + payload
    return b"ID3" + bytes((major, 0, 0)) + _synchsafe_size(len(frame)) + frame


def _atom(atom_type: bytes, payload: bytes) -> bytes:
    return (len(payload) + 8).to_bytes(4, "big") + atom_type + payload


def _m4a_cover(image: bytes) -> bytes:
    data = (
        b"\x00\x00\x00\x0d"
        + b"\x00\x00\x00\x00"
        + image
    )
    covr = _atom(b"covr", _atom(b"data", data))
    ilst = _atom(b"ilst", covr)
    meta = _atom(b"meta", b"\x00\x00\x00\x00" + ilst)
    udta = _atom(b"udta", meta)
    moov = _atom(b"moov", udta)
    return _atom(b"ftyp", b"M4A \x00\x00\x00\x00M4A mp42") + moov


class CoverArtTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = new_temp_dir("cover-art")
        self.db_path = build_fixture_db(self.tmp / "mixxxdb.sqlite")

    def tearDown(self) -> None:
        remove_temp_dir(self.tmp)

    def _set_track_file(
        self,
        track_id: int,
        path: Path,
        *,
        filetype: str = "mp3",
        coverart_type: int = 1,
        coverart_location: str | None = None,
        coverart_color: int | None = None,
    ) -> None:
        connection = sqlite3.connect(self.db_path)
        try:
            location_id = connection.execute(
                "SELECT location FROM library WHERE id = ?", (track_id,)
            ).fetchone()[0]
            connection.execute(
                "UPDATE track_locations SET location = ?, filename = ?, "
                "directory = ?, filesize = ? WHERE id = ?",
                (
                    str(path),
                    path.name,
                    str(path.parent),
                    path.stat().st_size,
                    location_id,
                ),
            )
            connection.execute(
                "UPDATE library SET filetype = ?, coverart_type = ?, "
                "coverart_location = ?, coverart_color = ? WHERE id = ?",
                (
                    filetype,
                    coverart_type,
                    coverart_location,
                    coverart_color,
                    track_id,
                ),
            )
            connection.commit()
        finally:
            connection.close()

    def test_id3v2_3_and_v2_4_apic(self) -> None:
        for major in (3, 4):
            path = self.tmp / f"track-v{major}.mp3"
            image = FAKE_JPEG + bytes((major,))
            path.write_bytes(_id3_tag(image, major))
            self._set_track_file(1, path, filetype="mp3")
            cover = get_cover_art(self.db_path, 1)
            self.assertIsNotNone(cover)
            self.assertFalse(cover.placeholder)
            self.assertEqual(cover.content_type, "image/jpeg")
            self.assertEqual(cover.data, image)

    def test_mp4_covr(self) -> None:
        path = self.tmp / "track.m4a"
        path.write_bytes(_m4a_cover(FAKE_PNG))
        self._set_track_file(2, path, filetype="m4a")
        cover = get_cover_art(self.db_path, 2)
        self.assertIsNotNone(cover)
        self.assertFalse(cover.placeholder)
        self.assertEqual(cover.content_type, "image/png")
        self.assertEqual(cover.data, FAKE_PNG)

    def test_file_cover_relative_and_absolute(self) -> None:
        music = self.tmp / "music"
        music.mkdir()
        track = music / "track.mp3"
        track.write_bytes(b"audio")
        image = music / "cover.png"
        image.write_bytes(FAKE_PNG)
        self._set_track_file(
            3,
            track,
            filetype="mp3",
            coverart_type=2,
            coverart_location="cover.png",
        )
        relative = get_cover_art(self.db_path, 3)
        self.assertIsNotNone(relative)
        self.assertFalse(relative.placeholder)
        self.assertEqual(relative.data, FAKE_PNG)

        self._set_track_file(
            3,
            track,
            filetype="mp3",
            coverart_type=2,
            coverart_location=str(image),
        )
        absolute = get_cover_art(self.db_path, 3)
        self.assertIsNotNone(absolute)
        self.assertEqual(absolute.data, FAKE_PNG)

    def test_missing_cover_returns_colored_placeholder(self) -> None:
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                "UPDATE library SET coverart_type = 0, coverart_location = NULL, "
                "coverart_color = ?, artist = ?, title = ? WHERE id = 4",
                (0x112233, "Alpha/Beta", "Gamma"),
            )
            connection.commit()
        finally:
            connection.close()
        cover = get_cover_art(self.db_path, 4)
        self.assertIsNotNone(cover)
        self.assertTrue(cover.placeholder)
        self.assertEqual(cover.content_type, "image/svg+xml; charset=utf-8")
        self.assertIn(b"AB", cover.data)
        self.assertIn(b"#112233", cover.data)

    def test_unknown_track(self) -> None:
        self.assertIsNone(get_cover_art(self.db_path, 999999))
