from __future__ import annotations

import json
import logging
import sqlite3
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from mixxx_studio.beatgrid import (
    calculate_beat_inizio,
    encode_beatgrid,
    parse_first_beat_frame_position,
)
from mixxx_studio.database import (
    MixxxDatabaseError,
    inspect_database,
    library_summary,
)
from mixxx_studio.exporter import (
    ExportOptions,
    export_rekordbox,
    rekordbox_location,
)
from mixxx_studio.insights import library_activity, library_insights
from mixxx_studio.locator import expand_database_path, find_databases
from mixxx_studio.settings import SETTINGS_VERSION, STARTUP_TASK_ORDER, SettingsStore
from tests.fixture import build_fixture_db
from tests.tmpdir import new_temp_dir, remove_temp_dir, temp_dir

logging.disable(logging.CRITICAL)


class FixtureTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = new_temp_dir("fixture")
        cls.db_path = build_fixture_db(cls.tmp / "mixxxdb.sqlite")

    @classmethod
    def tearDownClass(cls) -> None:
        remove_temp_dir(cls.tmp)


class DatabaseTests(FixtureTestCase):
    def test_inspect_database(self) -> None:
        info = inspect_database(self.db_path)
        self.assertTrue(info["connected"])
        self.assertEqual(info["schemaVersion"], 40)
        self.assertEqual(info["trackCount"], 5)
        self.assertEqual(info["name"], "mixxxdb.sqlite")
        self.assertEqual(info["error"], None)

    def test_inspect_rejects_empty_file(self) -> None:
        empty = self.tmp / "empty.sqlite"
        empty.write_bytes(b"")
        with self.assertRaises(MixxxDatabaseError) as ctx:
            inspect_database(empty)
        self.assertEqual(ctx.exception.code, "DB_INVALID")

    def test_inspect_rejects_missing_file(self) -> None:
        with self.assertRaises(MixxxDatabaseError) as ctx:
            inspect_database(self.tmp / "does-not-exist.sqlite")
        self.assertEqual(ctx.exception.code, "DB_NOT_FOUND")

    def test_inspect_rejects_foreign_sqlite(self) -> None:
        other = self.tmp / "other.sqlite"
        with sqlite3.connect(other) as connection:
            connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, text TEXT)")
        with self.assertRaises(MixxxDatabaseError) as ctx:
            inspect_database(other)
        self.assertEqual(ctx.exception.code, "DB_NOT_MIXXX")

    def test_summary(self) -> None:
        summary = library_summary(self.db_path)
        self.assertEqual(summary["trackCount"], 5)
        self.assertEqual(summary["artistCount"], 3)
        self.assertEqual(summary["albumCount"], 3)
        self.assertEqual(summary["playCount"], 24)
        self.assertEqual(summary["tracksWithBpm"], 5)
        self.assertEqual(summary["playlistCount"], 6)
        self.assertEqual(summary["crateCount"], 2)
        self.assertEqual(summary["hotcueCount"], 3)
        self.assertEqual(summary["cueCount"], 4)

        genres = [(row["name"], row["count"]) for row in summary["genres"]]
        self.assertEqual(genres[:2], [("House", 2), ("Techno", 2)])
        self.assertIn(("Trance", 1), genres)

        artists = [row["name"] for row in summary["topArtists"]]
        self.assertEqual(artists[:3], ["Mira", "Nova", "A & B"])

        tracks = [row["title"] for row in summary["topTracks"]]
        self.assertEqual(
            tracks,
            [
                "Midnight Drive",
                "Late Reply",
                "Sun & Moon <Live> \"Edit\"",
                "Peak Time",
                "Afterglow",
            ],
        )
        self.assertEqual(summary["topTracks"][0]["plays"], 12)
        self.assertEqual(summary["topTracks"][0]["key"], "8A")

        buckets = {row["label"]: row["count"] for row in summary["bpmBuckets"]}
        self.assertEqual(buckets["120–129"], 3)
        self.assertEqual(buckets["130–139"], 2)
        self.assertEqual(buckets["140–149"], 0)
        self.assertEqual(sum(buckets.values()), 5)


class ExportTests(FixtureTestCase):
    def test_export_full(self) -> None:
        output = self.tmp / "exports" / "rekordbox.xml"
        result = export_rekordbox(
            self.db_path, output, ExportOptions(True, True, True)
        )
        self.assertTrue(output.is_file())
        self.assertEqual(result.path, str(output.resolve()))
        self.assertEqual(result.tracks, 5)
        self.assertEqual(result.hotcues, 3)
        self.assertEqual(result.beatgrids, 2)
        self.assertEqual(result.playlists, 6)
        self.assertEqual(result.crates, 2)
        self.assertEqual(result.playlistEntries, 22)

        root = ET.parse(output).getroot()
        self.assertEqual(root.tag, "DJ_PLAYLISTS")
        self.assertEqual(root.attrib["Version"], "1.0.0")
        self.assertEqual(root.find("PRODUCT").attrib["Name"], "rekordbox")
        collection = root.find("COLLECTION")
        self.assertEqual(collection.attrib["Entries"], "5")
        tracks = collection.findall("TRACK")
        self.assertEqual(len(tracks), 5)

        first = tracks[0]
        self.assertEqual(first.attrib["Name"], "Midnight Drive")
        self.assertEqual(first.attrib["Artist"], "Nova")
        self.assertEqual(first.attrib["Grouping"], "Club")
        self.assertEqual(first.attrib["Colour"], "0xFF3B30")
        self.assertEqual(first.attrib["Rating"], "255")
        self.assertEqual(first.attrib["PlayCount"], "12")
        self.assertEqual(
            first.attrib["Location"],
            "file://localhost/C:/Music/Nova - Midnight Drive.mp3",
        )
        self.assertEqual(first.attrib["Tonality"], "8A")
        tempo = first.find("TEMPO")
        self.assertIsNotNone(tempo)
        self.assertEqual(tempo.attrib["Inizio"], "0.250")
        self.assertEqual(tempo.attrib["Bpm"], "124")
        marks = first.findall("POSITION_MARK")
        self.assertEqual(len(marks), 2)
        self.assertEqual(marks[0].attrib["Name"], "Intro")
        self.assertEqual(marks[0].attrib["Start"], "5.250")
        self.assertEqual(marks[1].attrib["Start"], "60.500")
        self.assertEqual(marks[1].attrib["Type"], "0")

        second = tracks[1]
        self.assertEqual(second.attrib["Name"], 'Sun & Moon <Live> "Edit"')
        self.assertEqual(second.attrib["Artist"], "A & B")
        self.assertEqual(
            second.attrib["Location"],
            "file://localhost/C:/Musik/Ä&Ö - Sun & Moon.m4a",
        )

        playlists = root.find("PLAYLISTS")
        root_node = playlists.find("NODE")
        self.assertEqual(root_node.attrib["Name"], "ROOT")
        self.assertEqual(root_node.attrib["Count"], "8")
        nodes = root_node.findall("NODE")
        self.assertEqual(len(nodes), 8)
        by_name = {node.attrib["Name"]: node for node in nodes}
        self.assertEqual(len(by_name["Set vorbereiten"].findall("TRACK")), 2)
        self.assertNotIn("Hidden Set", by_name)
        self.assertEqual(
            [track.attrib["Key"] for track in by_name["Set vorbereiten"].findall("TRACK")],
            ["2", "1"],
        )
        self.assertEqual(by_name["2030-01-01"].attrib["Entries"], "3")
        self.assertIn("Peak Time", by_name)
        self.assertIn("Warmup", by_name)

        # No temporary files should remain next to the export.
        self.assertEqual(
            [path.name for path in output.parent.iterdir()],
            ["rekordbox.xml"],
        )

    def test_export_without_optional_parts(self) -> None:
        output = self.tmp / "exports" / "minimal.xml"
        result = export_rekordbox(
            self.db_path, output, ExportOptions(False, False, False)
        )
        self.assertEqual(result.hotcues, 0)
        self.assertEqual(result.beatgrids, 0)
        self.assertEqual(result.playlists, 0)
        self.assertEqual(result.crates, 0)
        self.assertEqual(result.playlistEntries, 0)

        root = ET.parse(output).getroot()
        for track in root.find("COLLECTION").findall("TRACK"):
            self.assertIsNone(track.find("TEMPO"))
            self.assertIsNone(track.find("POSITION_MARK"))
        root_node = root.find("PLAYLISTS").find("NODE")
        self.assertEqual(root_node.attrib["Count"], "0")

    def test_location_forms(self) -> None:
        self.assertEqual(
            rekordbox_location("C:\\Music\\A & B.mp3"),
            "file://localhost/C:/Music/A & B.mp3",
        )
        self.assertEqual(
            rekordbox_location("/home/dj/Music/A.mp3"),
            "file://localhost/home/dj/Music/A.mp3",
        )
        self.assertEqual(
            rekordbox_location("D:/Music/Test.wav"),
            "file://localhost/D:/Music/Test.wav",
        )
        self.assertEqual(
            rekordbox_location("file:///C:/Music/Test.wav"),
            "file://localhost/C:/Music/Test.wav",
        )

    def test_export_refuses_to_overwrite_database(self) -> None:
        from mixxx_studio.exporter import ExportError

        with self.assertRaises(ExportError):
            export_rekordbox(self.db_path, self.db_path, ExportOptions())


class InsightsTests(FixtureTestCase):
    def test_main_genre_grouping(self) -> None:
        summary = library_summary(self.db_path, ["House"])
        self.assertEqual({item["name"] for item in summary["genres"]}, {"House", "Sonstige"})
        self.assertEqual(sum(item["count"] for item in summary["genres"]), 5)

        activity = library_activity(self.db_path, ["House"])
        self.assertEqual(
            {item["name"] for item in activity["topGenres"]},
            {"House", "Sonstige"},
        )
        self.assertTrue(any(item["isOther"] for item in activity["topGenres"]))

    def test_transition_insights(self) -> None:
        insights = library_insights(self.db_path)
        self.assertEqual(insights["historyPlaylists"], 4)
        self.assertEqual(insights["historyEntries"], 13)
        self.assertEqual(insights["historyTracks"], 5)
        self.assertEqual(insights["groupCount"], 3)
        self.assertEqual(insights["transitionCount"], 3)

        groups = {group["song"]: group for group in insights["groups"]}
        self.assertEqual(
            list(groups)[0],
            'A & B - Sun & Moon <Live> "Edit"',
        )
        midnight = groups["Nova - Midnight Drive"]
        self.assertEqual(midnight["songId"], 1)
        self.assertEqual(len(midnight["transitions"]), 1)
        self.assertEqual(
            midnight["transitions"][0],
            {
                "song": 'A & B - Sun & Moon <Live> "Edit"',
                "songId": 2,
                "count": 3,
                "setlistCount": 0,
                "rank": 1,
            },
        )
        self.assertEqual(
            groups["Nova - Late Reply"]["transitions"][0]["song"],
            "Mira - Peak Time",
        )
        self.assertEqual(
            groups["Nova - Late Reply"]["transitions"][0]["count"], 2
        )

    def test_setlist_playlists_contribute_transitions(self) -> None:
        def cleanup() -> None:
            connection = sqlite3.connect(self.db_path)
            try:
                connection.execute("DELETE FROM playlisttracks WHERE playlist_id = 900")
                connection.execute("DELETE FROM playlists WHERE id = 900")
                connection.commit()
            finally:
                connection.close()

        self.addCleanup(cleanup)
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
                "VALUES (900, '[Setlist] Warmup', 900, 0, '2026-12-27 12:00:00', '2026-12-27 12:00:00')"
            )
            connection.execute(
                "INSERT INTO playlisttracks (playlist_id, track_id, position) VALUES (900, 5, 1)"
            )
            connection.execute(
                "INSERT INTO playlisttracks (playlist_id, track_id, position) VALUES (900, 2, 2)"
            )
            connection.commit()
        finally:
            connection.close()

        insights = library_insights(self.db_path)
        self.assertEqual(insights["historyPlaylists"], 5)
        self.assertEqual(insights["setlistPlaylists"], 1)
        self.assertEqual(insights["historyEntries"], 15)
        self.assertEqual(insights["historyTracks"], 5)
        groups = {group["song"]: group for group in insights["groups"]}
        transition = groups["Mira - Afterglow"]["transitions"][0]
        self.assertEqual(transition["song"], "A & B - Sun & Moon <Live> \"Edit\"")
        self.assertEqual(transition["songId"], 2)
        self.assertEqual(transition["count"], 1)
        self.assertEqual(transition["setlistCount"], 1)

    def test_activity_timeline(self) -> None:
        activity = library_activity(self.db_path)
        summary = activity["summary"]
        self.assertEqual(summary["historySessions"], 4)
        self.assertEqual(summary["entries"], 13)
        self.assertEqual(summary["activeMonths"], 4)
        self.assertEqual(summary["uniqueTracks"], 5)
        self.assertEqual(summary["libraryTracks"], 5)
        self.assertAlmostEqual(summary["durationSeconds"], 3074.4, places=1)
        self.assertEqual(summary["firstMonth"], "2024-01")
        self.assertEqual(summary["lastMonth"], "2030-01")
        self.assertEqual(summary["longestSession"]["name"], "2024-02-01")

        months = {month["month"]: month for month in activity["months"]}
        self.assertEqual(months["2024-01"]["trackCount"], 4)
        self.assertEqual(
            {genre["name"] for genre in months["2024-01"]["genres"]},
            {"House", "Techno", "Trance"},
        )
        self.assertEqual(activity["topGenres"][0]["name"], "House")
        self.assertEqual(activity["topGenres"][0]["trackCount"], 6)
        self.assertEqual(activity["topArtists"][0]["artist"], "Nova")
        self.assertEqual(activity["topTracks"][0]["trackCount"], 3)
        weekday_counts = {
            day["short"]: day["sessionCount"] for day in activity["weekdays"]
        }
        self.assertEqual(weekday_counts["Mo"], 1)
        self.assertEqual(weekday_counts["Do"], 1)
        self.assertEqual(weekday_counts["Fr"], 1)


class BeatGridTests(unittest.TestCase):
    def test_parse_frame_position(self) -> None:
        blob = encode_beatgrid(11025, 124.0)
        self.assertEqual(parse_first_beat_frame_position(blob), 11025)

    def test_parse_negative_position(self) -> None:
        blob = encode_beatgrid(-22050, 120.0)
        self.assertEqual(parse_first_beat_frame_position(blob), -22050)

    def test_parse_corrupt_blob(self) -> None:
        self.assertIsNone(parse_first_beat_frame_position(b"\x12\xff\xff"))
        self.assertIsNone(parse_first_beat_frame_position(b""))
        self.assertIsNone(parse_first_beat_frame_position(encode_beatgrid(None, 120.0)))

    def test_inizio_normalization(self) -> None:
        self.assertAlmostEqual(
            calculate_beat_inizio(encode_beatgrid(11025, 124.0), 44100, 124.0),
            0.25,
        )
        self.assertAlmostEqual(
            calculate_beat_inizio(encode_beatgrid(44100, 120.0), 44100, 120.0),
            0.0,
        )
        self.assertIsNone(calculate_beat_inizio(None, 44100, 120.0))
        self.assertIsNone(calculate_beat_inizio(encode_beatgrid(1, 120.0), 0, 120.0))
        self.assertIsNone(calculate_beat_inizio(encode_beatgrid(1, 0.0), 44100, 0.0))


class LocatorTests(unittest.TestCase):
    def test_windows_locations_and_duplicates(self) -> None:
        with temp_dir() as home:
            local = home / "LocalAppData"
            roaming = home / "AppData" / "Roaming"
            local_db = local / "Mixxx" / "mixxxdb.sqlite"
            roaming_db = roaming / "Mixxx" / "mixxxdb.sqlite"
            for db in (local_db, roaming_db):
                db.parent.mkdir(parents=True, exist_ok=True)
                db.write_bytes(b"not actually read by the locator")
            found = find_databases(
                platform="win32",
                env={
                    "LOCALAPPDATA": str(local),
                    "APPDATA": str(roaming),
                },
                home=home,
            )
            self.assertEqual([item.path for item in found], [str(local_db), str(roaming_db)])
            self.assertEqual(find_databases(
                platform="win32",
                env={"LOCALAPPDATA": str(local), "APPDATA": str(roaming)},
                home=home,
            )[0].source, "Windows (lokal)")

    def test_linux_and_macos_locations(self) -> None:
        with temp_dir() as home:
            xdg = home / "xdg"
            linux_db = xdg / "mixxx" / "mixxxdb.sqlite"
            linux_db.parent.mkdir(parents=True)
            linux_db.write_bytes(b"x")
            found = find_databases(
                platform="linux",
                env={"XDG_DATA_HOME": str(xdg)},
                home=home,
            )
            self.assertEqual(found[0].path, str(linux_db))

            mac_db = home / "Library" / "Application Support" / "Mixxx" / "mixxxdb.sqlite"
            mac_db.parent.mkdir(parents=True)
            mac_db.write_bytes(b"x")
            found_mac = find_databases(platform="darwin", env={}, home=home)
            self.assertEqual(found_mac[0].path, str(mac_db))

    def test_expand_database_path_accepts_directory(self) -> None:
        with temp_dir() as directory:
            expanded = expand_database_path(str(directory))
            self.assertEqual(expanded.name, "mixxxdb.sqlite")
            self.assertEqual(expanded.parent, directory.resolve())


class SettingsTests(unittest.TestCase):
    def test_roundtrip_and_validation(self) -> None:
        with temp_dir() as directory:
            store = SettingsStore(directory)
            defaults = store.get()
            self.assertEqual(defaults["version"], SETTINGS_VERSION)
            self.assertEqual(defaults["theme"], "dark")
            self.assertEqual(
                defaults["features"],
                {"library": False, "genres": True},
            )
            self.assertEqual(defaults["language"], "auto")
            self.assertEqual(
                defaults["genreSettings"],
                {"initialized": False, "mainGenres": [], "parents": {}},
            )
            self.assertEqual(
                defaults["exportOptions"],
                {"beatgrid": True, "hotcues": True, "playlists": True},
            )

            updated = store.update(
                {
                    "theme": "light",
                    "features": {"library": True},
                    "exportOptions": {
                        "beatgrid": False,
                        "hotcues": "yes",
                        "playlists": True,
                    },
                    "openFolderAfterExport": False,
                    "lastRoute": "insights",
                    "unknown": "ignored",
                }
            )
            self.assertEqual(updated["theme"], "light")
            self.assertEqual(
                updated["features"],
                {"library": True, "genres": True},
            )
            self.assertEqual(
                updated["exportOptions"],
                {"beatgrid": False, "hotcues": True, "playlists": True},
            )
            self.assertEqual(updated["lastRoute"], "insights")

            reloaded = SettingsStore(directory).get()
            self.assertEqual(reloaded, updated)
            raw_settings = json.loads((directory / "settings.json").read_text("utf-8"))
            self.assertEqual(raw_settings["theme"], "light")
            self.assertNotIn("unknown", raw_settings)

    def test_invalid_values_fall_back(self) -> None:
        with temp_dir() as directory:
            store = SettingsStore(directory)
            updated = store.update({"theme": "neon", "lastRoute": "nope"})
            self.assertEqual(updated["theme"], "dark")
            self.assertEqual(updated["lastRoute"], "dashboard")
            self.assertEqual(updated["features"], {"library": False, "genres": True})

    def test_old_settings_are_migrated_and_new_defaults_are_saved(self) -> None:
        with temp_dir() as directory:
            old = {
                "version": 1,
                "theme": "light",
                "accent": "cyan",
                "lastRoute": "genres",
                "dbPath": "",
            }
            (directory / "settings.json").write_text(
                json.dumps(old), encoding="utf-8"
            )
            store = SettingsStore(directory)
            data = store.get()
            self.assertEqual(data["version"], SETTINGS_VERSION)
            self.assertEqual(data["theme"], "light")
            self.assertEqual(data["features"], {"library": False, "genres": True})
            self.assertEqual(data["genreSettings"]["initialized"], False)
            self.assertEqual(data["lastRoute"], "dashboard")
            self.assertEqual(
                data["startupTasks"],
                {task: True for task in STARTUP_TASK_ORDER},
            )
            self.assertNotIn("accent", data)
            stored = json.loads((directory / "settings.json").read_text("utf-8"))
            self.assertEqual(stored["version"], SETTINGS_VERSION)
            self.assertIn("features", stored)
            self.assertNotIn("accent", stored)

    def test_newer_settings_are_preserved_and_ignored(self) -> None:
        with temp_dir() as directory:
            future = {
                "version": SETTINGS_VERSION + 5,
                "features": {"library": True, "genres": True},
                "futureField": "keep me",
            }
            (directory / "settings.json").write_text(
                json.dumps(future), encoding="utf-8"
            )
            store = SettingsStore(directory)
            data = store.get()
            self.assertEqual(data["version"], SETTINGS_VERSION)
            self.assertEqual(data["features"], {"library": False, "genres": True})
            backups = list(directory.glob("settings.json.v*.newer"))
            self.assertEqual(len(backups), 1)
            preserved = json.loads(backups[0].read_text("utf-8"))
            self.assertEqual(preserved["futureField"], "keep me")

    def test_corrupt_settings_are_backed_up(self) -> None:
        with temp_dir() as directory:
            (directory / "settings.json").write_text("{not json", encoding="utf-8")
            store = SettingsStore(directory)
            self.assertEqual(store.get()["theme"], "dark")
            self.assertTrue((directory / "settings.json.corrupt").exists())


if __name__ == "__main__":
    unittest.main()
