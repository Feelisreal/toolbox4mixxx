from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from mixxx_studio import (
    genres,
    library_maintenance,
    live,
    m3u_sync,
    rekordbox_import,
    startup_sync,
    sync_service,
)
from mixxx_studio.settings import SETTINGS_VERSION, SettingsStore, STARTUP_TASK_ORDER
from mixxx_studio.live import LiveTracker
from mixxx_studio.rekordbox_import import apply_import, preview_import
from mixxx_studio.sync_service import (
    BUNDLE_NAME,
    MANIFEST_NAME,
    preview_restore,
    preview_save,
    restore_from_folder,
    save_to_folder,
)
from tests.fixture import build_fixture_db
from tests.tmpdir import new_temp_dir, remove_temp_dir


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _mixxx_dir(base: Path, schema: int = 40) -> Path:
    data = base / "Mixxx"
    data.mkdir(parents=True, exist_ok=True)
    database = build_fixture_db(data / "mixxxdb.sqlite")
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "UPDATE settings SET value = ? WHERE name = 'mixxx.schema.version'",
            (str(schema),),
        )
        connection.commit()
    finally:
        connection.close()
    (data / "mixxx.cfg").write_text(
        "[Config]\nVersion=2.6.1\n\n[Library]\nPath=C:/Music\n", encoding="utf-8"
    )
    (data / "soundconfig.xml").write_text(
        '<SoundManagerConfig api="Windows WDM-KS" samplerate="44100">'
        '<SoundDevice name="Speakers"/></SoundManagerConfig>',
        encoding="utf-8",
    )
    (data / "effects.xml").write_text(
        "<Effects><Rack/></Effects>\n", encoding="utf-8"
    )
    (data / "controllers").mkdir(exist_ok=True)
    (data / "controllers" / "custom.midi.xml").write_text(
        "<controller/>", encoding="utf-8"
    )
    (data / "controllers" / "custom.js").write_text(
        "// custom mapping\n", encoding="utf-8"
    )
    (data / "effects").mkdir(exist_ok=True)
    (data / "effects" / "preset.xml").write_text(
        "<effect/>", encoding="utf-8"
    )
    (data / "analysis").mkdir(exist_ok=True)
    (data / "analysis" / "1").write_bytes(b"analysis-waveform")
    (data / "analysis" / "2").write_bytes(b"analysis-overview")
    samples = data / "Djay Samples"
    samples.mkdir(exist_ok=True)
    wav = samples / "sample.wav"
    wav.write_bytes(b"RIFF" + bytes(range(64)))
    samplers = data / "samplers.xml"
    samplers.write_text(
        '<samplerbank>'
        f'<sampler group="[Sampler1]" repeat="1" quantize="1" location="{wav.as_posix()}"/>'
        '<sampler group="[Sampler2]" repeat="0" quantize="0"/>'
        '</samplerbank>',
        encoding="utf-8",
    )
    return data


def _attach_audio_files(test: "BaseToolsTest", count: int = 5) -> list[Path]:
    audio_dir = test.base / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    connection = sqlite3.connect(test.data / "mixxxdb.sqlite")
    try:
        for track_id in range(1, count + 1):
            path = audio_dir / f"track-{track_id}.mp3"
            path.write_bytes(b"audio")
            location_id = connection.execute(
                "SELECT location FROM library WHERE id = ?", (track_id,)
            ).fetchone()[0]
            connection.execute(
                "UPDATE track_locations SET location = ?, fs_deleted = 0 WHERE id = ?",
                (str(path), location_id),
            )
            files.append(path)
        connection.commit()
    finally:
        connection.close()
    return files


class BaseToolsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dirs: list[Path] = []
        self.config = new_temp_dir("tools-config")
        self.base = new_temp_dir("tools-base")
        self.dirs.extend([self.config, self.base])
        self.data = _mixxx_dir(self.base)
        self._env = patch.dict(
            os.environ,
            {
                "MIXXX_STUDIO_CONFIG_DIR": str(self.config),
                "MIXXX_STUDIO_MIXXX_DIR": str(self.data),
                "MIXXX_STUDIO_MIXXX_RUNNING": "0",
            },
        )
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()
        for path in self.dirs:
            remove_temp_dir(path)


class SyncToolsTests(BaseToolsTest):
    def test_save_restore_roundtrip_and_selection(self) -> None:
        folder = self.base / "Nextcloud" / "Sync"
        result = save_to_folder(folder, sync_service.default_selection())
        self.assertTrue(result["path"].endswith(BUNDLE_NAME))
        self.assertIn("database", result["components"])
        self.assertIn("analysis", result["components"])
        self.assertIn("samplers", result["components"])
        bundle = folder / BUNDLE_NAME
        self.assertTrue(bundle.is_file())
        with zipfile.ZipFile(bundle) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME))
            names = set(archive.namelist())
            analysis_entry = archive.getinfo("analysis/1")
        self.assertEqual(manifest["formatVersion"], 1)
        self.assertEqual(
            set(manifest["components"]),
            {
                "database",
                "analysis",
                "settings",
                "audio",
                "samplers",
                "controllers",
                "effects",
            },
        )
        self.assertIn("controllers/custom.js", names)
        self.assertIn("analysis/1", names)
        self.assertEqual(analysis_entry.compress_type, zipfile.ZIP_STORED)
        self.assertIn("samplers.xml", names)
        self.assertTrue(any(name.startswith("sampler-files/") for name in names))
        self.assertIn("[Sampler1]", manifest["samplerFiles"])

        unchanged = preview_restore(folder, sync_service.default_selection())
        self.assertTrue(unchanged["canProceed"])
        self.assertEqual(unchanged["comparison"]["changedComponents"], [])

        # Make local state different.
        connection = sqlite3.connect(self.data / "mixxxdb.sqlite")
        try:
            connection.execute("UPDATE library SET timesplayed = 999 WHERE id = 1")
            connection.commit()
        finally:
            connection.close()
        (self.data / "mixxx.cfg").write_text("[Config]\nVersion=2.6.1\n# changed\n")
        (self.data / "effects.xml").write_text("<changed/>")
        (self.data / "controllers" / "extra.js").write_text("// extra")
        original_controller = (self.data / "controllers" / "custom.js").read_text()
        (self.data / "controllers" / "custom.js").write_text("// changed")
        original_analysis = (self.data / "analysis" / "1").read_bytes()
        (self.data / "analysis" / "1").write_bytes(b"changed-analysis")
        (self.data / "analysis" / "extra").write_bytes(b"extra-analysis")

        restore = restore_from_folder(folder, sync_service.default_selection())
        self.assertIn("database", restore["restoredComponents"])
        self.assertTrue(Path(restore["backupPath"]).is_file())
        with sqlite3.connect(self.data / "mixxxdb.sqlite") as connection:
            plays = connection.execute(
                "SELECT timesplayed FROM library WHERE id = 1"
            ).fetchone()[0]
        self.assertEqual(plays, 12)
        self.assertEqual(
            (self.data / "mixxx.cfg").read_text(),
            "[Config]\nVersion=2.6.1\n\n[Library]\nPath=C:/Music\n",
        )
        self.assertEqual((self.data / "effects.xml").read_text(), "<Effects><Rack/></Effects>\n")
        self.assertFalse((self.data / "controllers" / "extra.js").exists())
        self.assertEqual(
            (self.data / "controllers" / "custom.js").read_text(), original_controller
        )
        self.assertEqual(
            (self.data / "analysis" / "1").read_bytes(), original_analysis
        )
        self.assertFalse((self.data / "analysis" / "extra").exists())
        root = ET.parse(self.data / "samplers.xml").getroot()
        sampler = root.find("sampler")
        location = Path(sampler.get("location"))
        self.assertTrue(location.is_file())
        self.assertEqual(location.parent.name, "samplers")

        # Database in the package matches the restored database.
        manifest = sync_service.read_bundle(folder)[0]
        db_entry = next(e for e in manifest["files"] if e["archive"] == "mixxxdb.sqlite")
        self.assertEqual(_sha256(self.data / "mixxxdb.sqlite"), db_entry["sha256"])

        # Saving only a selection omits the other components.
        partial = self.base / "Partial"
        save_to_folder(partial, {"database": True, "settings": True})
        partial_manifest = sync_service.read_bundle(partial)[0]
        self.assertEqual(set(partial_manifest["components"]), {"database", "settings"})

    def test_bundle_is_assembled_outside_sync_folder(self) -> None:
        folder = self.base / "Sync"
        folder.mkdir()
        captured: dict[str, Path] = {}
        publish = sync_service._publish_bundle

        def record_publish(source: Path, target: Path) -> None:
            captured["source"] = Path(source)
            captured["target"] = Path(target)
            publish(source, target)

        messages: list[str] = []
        with patch.object(sync_service, "_publish_bundle", side_effect=record_publish):
            save_to_folder(
                folder,
                sync_service.default_selection(),
                progress=messages.append,
            )
        self.assertNotEqual(captured["source"].parent, folder)
        self.assertEqual(captured["target"], folder / BUNDLE_NAME)
        self.assertEqual(
            sorted(path.name for path in folder.iterdir()),
            [BUNDLE_NAME],
        )
        self.assertLess(len(messages), 30)

    def test_publish_bundle_retries_transient_file_lock(self) -> None:
        source = self.base / "incoming.zip"
        target = self.base / "target.zip"
        source.write_bytes(b"package")
        replace = os.replace
        calls = 0

        def flaky_replace(src, dst):
            nonlocal calls
            calls += 1
            if calls < 3:
                raise PermissionError("file is temporarily in use")
            return replace(src, dst)

        with patch.object(sync_service.os, "replace", side_effect=flaky_replace), patch.object(
            sync_service.time, "sleep"
        ):
            sync_service._publish_bundle(source, target)
        self.assertEqual(calls, 3)
        self.assertEqual(target.read_bytes(), b"package")
        self.assertFalse(source.exists())

    def test_analysis_restore_warns_without_database(self) -> None:
        folder = self.base / "Sync"
        save_to_folder(folder, sync_service.default_selection())
        preview = preview_restore(folder, {"analysis": True})
        self.assertTrue(preview["canProceed"])
        self.assertTrue(
            any("ohne Datenbank" in message for message in preview["warnings"])
        )

    def test_restore_blocks_newer_database_schema(self) -> None:
        folder = self.base / "Sync"
        save_to_folder(folder, sync_service.default_selection())
        target_base = new_temp_dir("target")
        self.dirs.append(target_base)
        target = _mixxx_dir(target_base, schema=39)
        with patch.dict(
            os.environ,
            {"MIXXX_STUDIO_MIXXX_DIR": str(target), "MIXXX_STUDIO_CONFIG_DIR": str(self.config)},
        ):
            preview = preview_restore(folder, sync_service.default_selection())
        self.assertFalse(preview["canProceed"])
        self.assertTrue(any("Datenbank-Schema" in message for message in preview["blocking"]))

    def test_checksum_mismatch_blocks_restore(self) -> None:
        folder = self.base / "Sync"
        save_to_folder(folder, sync_service.default_selection())
        bundle = folder / BUNDLE_NAME
        with zipfile.ZipFile(bundle) as archive:
            content = {name: archive.read(name) for name in archive.namelist()}
        content["samplers.xml"] = b"<tampered/>"
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in content.items():
                archive.writestr(name, data)
        preview = preview_restore(folder, sync_service.default_selection())
        self.assertFalse(preview["canProceed"])
        self.assertTrue(
            any(
                "Prüfsumme" in message or "Dateigröße" in message
                for message in preview["blocking"]
            )
        )


class RekordboxImportTests(BaseToolsTest):
    def _xml(self, path: Path, playcount: int) -> None:
        content = f"""<?xml version="1.0" encoding="UTF-8"?>
<DJ_PLAYLISTS Version="1.0.0">
  <PRODUCT Name="rekordbox" Version="7.1.3" Company="AlphaTheta"/>
  <COLLECTION Entries="2">
    <TRACK TrackID="1" Name="Midnight Drive" Artist="Nova" PlayCount="{playcount}"
           Rating="204" Colour="0xFF0000"
           Location="file://localhost/C:/Music/Nova - Midnight Drive.mp3">
      <POSITION_MARK Name="Intro" Type="0" Start="5.4" Num="0" Red="255" Green="0" Blue="0"/>
      <POSITION_MARK Name="Drop!" Type="0" Start="60.5" Num="1" Red="0" Green="170" Blue="255"/>
      <POSITION_MARK Name="New" Type="0" Start="90.0" Num="2" Red="255" Green="255" Blue="0"/>
    </TRACK>
    <TRACK TrackID="2" Name="Missing" Artist="Nobody" PlayCount="4"
           Location="file://localhost/C:/Music/nope.mp3"/>
  </COLLECTION>
</DJ_PLAYLISTS>
"""
        path.write_text(content, encoding="utf-8")

    def test_preview_diff_and_additive_playcounts(self) -> None:
        xml = self.base / "rekordbox.xml"
        self._xml(xml, 15)
        preview = preview_import(self.data / "mixxxdb.sqlite", xml)
        summary = preview["summary"]
        self.assertEqual(summary["matchedTracks"], 1)
        self.assertEqual(summary["unmatchedTracks"], 1)
        # First import: there is no baseline yet, so the complete Rekordbox
        # count is added (not reset). Later imports only add the delta.
        self.assertEqual(summary["playcountAdded"], 15)
        self.assertEqual(summary["hotcuesAdded"], 1)
        self.assertEqual(summary["hotcuesUpdated"], 2)
        self.assertEqual(summary["ratingsChanged"], 1)
        self.assertEqual(summary["colorsChanged"], 1)
        self.assertTrue(preview["warnings"])
        track = preview["changes"][0]
        self.assertEqual(track["title"], "Midnight Drive")
        kinds = [item["kind"] for item in track["items"]]
        self.assertIn("playcount", kinds)
        self.assertIn("hotcue", kinds)

        result = apply_import(self.data / "mixxxdb.sqlite", xml)
        self.assertTrue(result["applied"])
        self.assertTrue(Path(result["backupPath"]).is_file())
        with sqlite3.connect(self.data / "mixxxdb.sqlite") as connection:
            plays, rating, color = connection.execute(
                "SELECT timesplayed, rating, color FROM library WHERE id = 1"
            ).fetchone()
            cues = connection.execute(
                "SELECT hotcue, position, label, color FROM cues "
                "WHERE track_id = 1 AND type = 1 ORDER BY hotcue"
            ).fetchall()
            baseline = connection.execute(
                f"SELECT last_playcount FROM {rekordbox_import.STATE_TABLE}"
            ).fetchone()[0]
        self.assertEqual(plays, 27)
        self.assertEqual(rating, 4)
        self.assertEqual(color, 0xFF0000)
        self.assertTrue({0, 1, 2}.issubset({cue[0] for cue in cues}))
        self.assertAlmostEqual(cues[0][1] / (2 * 44100), 5.4, places=2)
        self.assertEqual(cues[1][2], "Drop!")
        self.assertEqual(baseline, 15)

        again = preview_import(self.data / "mixxxdb.sqlite", xml)
        self.assertFalse(again["hasChanges"])
        self.assertEqual(again["summary"]["playcountAdded"], 0)

        self._xml(xml, 18)
        later = preview_import(self.data / "mixxxdb.sqlite", xml)
        self.assertEqual(later["summary"]["playcountAdded"], 3)
        self.assertTrue(later["hasChanges"])
        self.assertEqual(later["summary"]["matchedTracks"], 1)


class MaintenanceTests(BaseToolsTest):
    def test_normalize_genres_without_genre_playlists(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        connection = sqlite3.connect(database)
        try:
            connection.execute("UPDATE library SET genre = ' hip hop ' WHERE id = 1")
            connection.execute("UPDATE library SET genre = 'Hip Hop' WHERE id = 3")
            connection.commit()
        finally:
            connection.close()
        with self.assertRaises(library_maintenance.MaintenanceError):
            library_maintenance.preview_maintenance(database, ["genre_playlists"])

        preview = library_maintenance.preview_maintenance(database, ["normalize_genres"])
        self.assertEqual([action["id"] for action in preview["actions"]], ["normalize_genres"])
        normalize = preview["actions"][0]
        self.assertTrue(normalize["hasChanges"])
        targets = {item["from"]: item["to"] for item in normalize["details"]["changes"]}
        self.assertEqual(targets[" hip hop "], "Hip-Hop")
        self.assertEqual(targets["Hip Hop"], "Hip-Hop")

        result = library_maintenance.apply_maintenance(database, ["normalize_genres"])
        self.assertTrue(result["applied"])
        self.assertTrue(Path(result["backupPath"]).is_file())
        connection = sqlite3.connect(database)
        try:
            genres = [row[0] for row in connection.execute(
                "SELECT genre FROM library WHERE id IN (1, 3) ORDER BY id"
            )]
            playlist = connection.execute(
                "SELECT id FROM playlists WHERE name = 'Genre: Hip-Hop'"
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(genres, ["Hip-Hop", "Hip-Hop"])
        self.assertIsNone(playlist)

    def test_trim_years_and_recently_added(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        with sqlite3.connect(database) as connection:
            connection.execute("UPDATE library SET year = '2024-01-01' WHERE id = 2")
            connection.execute("UPDATE library SET year = '2025 ' WHERE id = 3")
        preview = library_maintenance.preview_maintenance(
            database, ["trim_years", "recently_added"]
        )
        trim = next(a for a in preview["actions"] if a["id"] == "trim_years")
        self.assertEqual(trim["details"]["count"], 2)
        recent = next(a for a in preview["actions"] if a["id"] == "recently_added")
        self.assertTrue(recent["hasChanges"])

        result = library_maintenance.apply_maintenance(
            database, ["trim_years", "recently_added"]
        )
        self.assertTrue(result["applied"])
        with sqlite3.connect(database) as connection:
            years = dict(connection.execute("SELECT id, year FROM library WHERE id IN (2, 3)"))
            crate_ids = dict(connection.execute("SELECT name, id FROM crates"))
            recently = {row[0] for row in connection.execute(
                "SELECT track_id FROM crate_tracks WHERE crate_id = ?",
                (crate_ids["Recently Added"],),
            )}
        self.assertEqual(years[2], "2024")
        self.assertEqual(years[3], "2025")
        self.assertEqual(recently, {1, 2, 3, 4, 5})


class GenreTests(BaseToolsTest):
    def setUp(self) -> None:
        super().setUp()
        database = self.data / "mixxxdb.sqlite"
        connection = sqlite3.connect(database)
        try:
            connection.execute("UPDATE library SET genre = 'House' WHERE id IN (1, 3, 6)")
            connection.execute("UPDATE library SET genre = 'Trance' WHERE id = 2")
            connection.execute("UPDATE library SET genre = 'Techno' WHERE id = 4")
            connection.execute("UPDATE library SET genre = 'Dance' WHERE id = 5")
            connection.executemany(
                "INSERT INTO crates (id, name, count, show) VALUES (?, ?, 0, 1)",
                [(10, "House"), (11, "Trance"), (12, "Techno")],
            )
            connection.executemany(
                "INSERT INTO crate_tracks (crate_id, track_id) VALUES (?, ?)",
                [(10, 1), (10, 3), (10, 2), (11, 2), (12, 4)],
            )
            connection.commit()
        finally:
            connection.close()

    def _crate_id(self, database: Path, name: str) -> int | None:
        connection = sqlite3.connect(database)
        try:
            row = connection.execute(
                "SELECT id FROM crates WHERE name = ?", (name,)
            ).fetchone()
            return int(row[0]) if row else None
        finally:
            connection.close()

    def _crate_tracks(self, database: Path, name: str) -> set[int]:
        connection = sqlite3.connect(database)
        try:
            crate_id = self._crate_id(database, name)
            if crate_id is None:
                return set()
            return {
                int(row[0])
                for row in connection.execute(
                    "SELECT track_id FROM crate_tracks WHERE crate_id = ?", (crate_id,)
                ).fetchall()
            }
        finally:
            connection.close()

    def _config(
        self,
        main: tuple[str, ...] = ("House", "Techno"),
        parents: dict[str, str] | None = None,
    ) -> dict:
        return {
            "initialized": True,
            "mainGenres": list(main),
            "parents": dict(parents or {}),
        }

    def test_structure_comes_from_config(self) -> None:
        config = self._config(parents={"Trance": "House", "Dance": "Techno"})
        payload = genres.inspect_genres(self.data / "mixxxdb.sqlite", config)
        rows = {row["name"]: row for row in payload["genres"]}
        self.assertEqual(rows["House"]["role"], "main")
        self.assertEqual(rows["House"]["parents"], [])
        self.assertEqual(rows["Techno"]["role"], "main")
        self.assertEqual(rows["Trance"]["role"], "sub")
        self.assertEqual(rows["Trance"]["parents"], ["House"])
        self.assertFalse(rows["Trance"]["ownCrate"])
        self.assertEqual(rows["Dance"]["role"], "sub")
        self.assertEqual(rows["Dance"]["parents"], ["Techno"])
        self.assertEqual(payload["summary"]["main"], 2)
        self.assertEqual(payload["summary"]["sub"], 2)
        self.assertEqual(payload["summary"]["unassigned"], 0)
        self.assertEqual(payload["summary"]["crates"], 2)
        self.assertEqual(payload["assignCrate"]["trackCount"], 0)
        self.assertFalse(payload["assignCrate"]["exists"])
        self.assertNotIn("openGenres", payload)

    def test_existing_crates_do_not_infer_assignments(self) -> None:
        config = self._config()
        payload = genres.inspect_genres(self.data / "mixxxdb.sqlite", config)
        rows = {row["name"]: row for row in payload["genres"]}
        self.assertEqual(rows["Trance"]["role"], "unassigned")
        self.assertEqual(rows["Dance"]["role"], "unassigned")
        self.assertEqual(payload["assignCrate"]["trackCount"], 2)

    def test_sync_creates_deletes_and_assigns_subgenres(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        config = self._config(parents={"Trance": "House", "Dance": "Techno"})
        preview = genres.preview_genre_sync(database, config)
        self.assertTrue(preview["hasChanges"])
        self.assertTrue(preview["canProceed"])
        self.assertEqual(
            {item["crate"] for item in preview["createdCrates"]},
            {"Genre Zuordnen"},
        )
        self.assertEqual(
            [item["crate"] for item in preview["deletedCrates"]],
            ["Trance"],
        )

        result = genres.apply_genre_sync(database, config)
        self.assertTrue(result["applied"])
        self.assertTrue(Path(result["backupPath"]).is_file())
        self.assertIsNone(self._crate_id(database, "Trance"))
        self.assertEqual(self._crate_tracks(database, "House"), {1, 2, 3})
        self.assertEqual(self._crate_tracks(database, "Techno"), {4, 5})
        self.assertEqual(self._crate_tracks(database, "Genre Zuordnen"), set())

        after = {
            row["name"]: row
            for row in genres.inspect_genres(database, config)["genres"]
        }
        self.assertFalse(after["Trance"]["ownCrate"])
        self.assertEqual(after["Trance"]["parents"], ["House"])
        self.assertEqual(after["Dance"]["parents"], ["Techno"])

        self.assertFalse(genres.preview_genre_sync(database, config)["hasChanges"])
        self.assertFalse(genres.apply_genre_sync(database, config)["applied"])

    def test_main_genre_can_be_subgenre_and_includes_nested_children(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        connection = sqlite3.connect(database)
        try:
            connection.execute("UPDATE library SET genre = 'Deephouse' WHERE id = 4")
            connection.execute("UPDATE library SET genre = 'Melodic' WHERE id = 5")
            connection.commit()
        finally:
            connection.close()
        config = self._config(
            main=("House", "Deephouse"),
            parents={"Deephouse": "House", "Melodic": "Deephouse"},
        )
        payload = genres.inspect_genres(database, config)
        rows = {row["name"]: row for row in payload["genres"]}
        self.assertEqual(rows["Deephouse"]["role"], "main")
        self.assertTrue(rows["Deephouse"]["ownCrate"])
        self.assertEqual(rows["Deephouse"]["parents"], ["House"])
        self.assertEqual(rows["Melodic"]["role"], "sub")
        self.assertEqual(rows["Melodic"]["parents"], ["Deephouse"])
        self.assertIn("Deephouse", rows["House"]["children"])
        self.assertIn("Melodic", rows["Deephouse"]["children"])
        self.assertEqual(payload["summary"]["main"], 2)
        self.assertEqual(payload["summary"]["sub"], 1)
        self.assertEqual(payload["summary"]["crates"], 2)
        self.assertEqual(payload["assignCrate"]["trackCount"], 1)

        result = genres.apply_genre_sync(database, config)
        self.assertTrue(result["applied"])
        self.assertEqual(self._crate_tracks(database, "House"), {1, 3, 4, 5})
        self.assertEqual(self._crate_tracks(database, "Deephouse"), {4, 5})
        self.assertEqual(self._crate_tracks(database, "Genre Zuordnen"), {2})
        self.assertIsNone(self._crate_id(database, "Trance"))

    def test_parent_cycles_are_ignored(self) -> None:
        config = self._config(
            main=("House", "Techno", "Trance"),
            parents={"House": "Techno", "Techno": "House", "Trance": "House"},
        )
        payload = genres.inspect_genres(self.data / "mixxxdb.sqlite", config)
        rows = {row["name"]: row for row in payload["genres"]}
        self.assertEqual(rows["House"]["parents"], ["Techno"])
        self.assertEqual(rows["Techno"]["parents"], [])
        self.assertEqual(rows["Trance"]["parents"], ["House"])

    def test_seeded_config_keeps_main_subordination(self) -> None:
        seeded = genres.seeded_genre_config(
            self.data / "mixxxdb.sqlite",
            {"initialized": True, "mainGenres": [], "parents": {"House": "Techno"}},
        )
        self.assertEqual(seeded["parents"], {"House": "Techno"})
        self.assertTrue(seeded["initialized"])

    def test_genre_change_moves_song_to_correct_crate(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        config = self._config(parents={"Trance": "House"})
        first = genres.apply_genre_sync(database, config)
        self.assertTrue(first["applied"])
        self.assertEqual(self._crate_tracks(database, "Genre Zuordnen"), {5})

        connection = sqlite3.connect(database)
        try:
            connection.execute("UPDATE library SET genre = 'House' WHERE id = 5")
            connection.commit()
        finally:
            connection.close()

        preview = genres.preview_genre_sync(database, config)
        self.assertTrue(preview["hasChanges"])
        self.assertIn(
            "House",
            {item["crate"] for item in preview["updatedCrates"]},
        )
        genres.apply_genre_sync(database, config)
        self.assertEqual(self._crate_tracks(database, "House"), {1, 2, 3, 5})
        self.assertNotIn(5, self._crate_tracks(database, "Genre Zuordnen"))


class CamelotTests(unittest.TestCase):
    def test_keys_are_normalized_to_camelot(self) -> None:
        cases = {
            "8A": (8, "A"),
            "12B": (12, "B"),
            "Em": (9, "A"),
            "Fm": (4, "A"),
            "Dm": (7, "A"),
            "Am": (8, "A"),
            "F#m": (11, "A"),
            "Gbmaj": (2, "B"),
            "1d": (8, "B"),
            "12m": (7, "A"),
            "D♯m/E♭m": (2, "A"),
        }
        for key, expected in cases.items():
            self.assertEqual(live._camelot_parts(key), expected, key)

    def test_camelot_compatibility_scores(self) -> None:
        self.assertEqual(live._key_score("8A", "8A")[0], 1.0)
        self.assertEqual(live._key_score("8A", "9A")[0], 0.85)
        self.assertEqual(live._key_score("12A", "1A")[0], 0.85)
        self.assertEqual(live._key_score("8A", "8B")[0], 0.75)
        self.assertEqual(live._key_score("8A", "2B")[0], 0.0)
        self.assertEqual(live._key_score("Em", "Am")[0], 0.85)
        self.assertIn("Camelot 9A", live._key_score("Em", "Em")[1])


class LiveTests(BaseToolsTest):
    def _add_history(self) -> None:
        with sqlite3.connect(self.data / "mixxxdb.sqlite") as connection:
            connection.execute(
                "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
                "VALUES (100, '2026-12-27', 100, 2, '2026-12-27 12:00:00', '2026-12-27 12:00:00')"
            )
            connection.execute(
                "INSERT INTO playlisttracks (playlist_id, track_id, position) VALUES (100, 1, 1)"
            )

    def test_current_track_and_suggestions(self) -> None:
        self._add_history()
        tracker = LiveTracker()
        with patch.dict(os.environ, {"MIXXX_STUDIO_MIXXX_RUNNING": "1"}), patch.object(
            live, "_playable", return_value=True
        ):
            payload = tracker.read(self.data / "mixxxdb.sqlite")
        self.assertEqual(payload["status"], "playing")
        self.assertEqual(payload["current"]["id"], 1)
        self.assertEqual(payload["pollSeconds"], 5)
        self.assertEqual(payload["history"][0]["id"], 2)
        self.assertTrue(payload["suggestions"])
        first = payload["suggestions"][0]
        self.assertIn("reasons", first)
        self.assertGreaterEqual(first["score"], 0)

    def test_smart_suggestions_expose_scores_and_prefer_newer_ties(self) -> None:
        tracker = LiveTracker()
        current = {"genre": "House", "bpm": 124.0, "key": "8A"}

        def candidate(
            track_id: int,
            year: str,
            added: str,
            rating: int,
            *,
            bpm: float = 124.0,
            key: str = "8A",
        ) -> dict:
            return {
                "id": track_id,
                "artist": f"Artist {track_id}",
                "title": f"Title {track_id}",
                "genre": "House",
                "bpm": bpm,
                "key": key,
                "camelot": key,
                "rating": rating,
                "timesplayed": 0,
                "datetime_added": added,
                "year": year,
                "location": f"track-{track_id}.mp3",
            }

        candidates = [
            candidate(10, "2020", "2025-01-01 00:00:00", 5),
            candidate(11, "2025", "2024-01-01 00:00:00", 0),
            candidate(12, "2025", "2025-06-01 00:00:00", 0, bpm=130.0, key="9A"),
        ]
        with patch.object(live, "_playable", return_value=True):
            suggestions = tracker._smart_suggestions(
                current, candidates, [], set()
            )
        self.assertEqual([item["id"] for item in suggestions], [11, 10, 12])
        self.assertEqual(suggestions[0]["genreScore"], 1.0)
        self.assertEqual(suggestions[0]["bpmScore"], 1.0)
        self.assertEqual(suggestions[0]["keyScore"], 1.0)
        self.assertEqual(suggestions[2]["bpmDelta"], 6.0)
        self.assertEqual(suggestions[2]["keyScore"], 0.85)

    def test_setlist_transition_is_used_for_live_suggestions(self) -> None:
        connection = sqlite3.connect(self.data / "mixxxdb.sqlite")
        try:
            connection.execute(
                "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
                "VALUES (101, '2027-01-01', 101, 2, '2027-01-01 12:00:00', '2027-01-01 12:00:00')"
            )
            connection.execute(
                "INSERT INTO playlisttracks (playlist_id, track_id, position) VALUES (101, 5, 1)"
            )
            connection.execute(
                "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
                "VALUES (900, '[Setlist] Test', 900, 0, '2026-12-27 12:00:00', '2026-12-27 12:00:00')"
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
        tracker = LiveTracker()
        with patch.dict(os.environ, {"MIXXX_STUDIO_MIXXX_RUNNING": "1"}), patch.object(
            live, "_playable", return_value=True
        ):
            payload = tracker.read(self.data / "mixxxdb.sqlite")
        self.assertEqual(payload["current"]["id"], 5)
        self.assertTrue(payload["history"])
        self.assertEqual(payload["history"][0]["id"], 2)
        self.assertIn("History/Setlist", payload["history"][0]["reason"])

    def test_closed_mixxx_needs_no_database_query(self) -> None:
        with patch.dict(os.environ, {"MIXXX_STUDIO_MIXXX_RUNNING": "0"}):
            payload = LiveTracker().read(self.data / "mixxxdb.sqlite")
        self.assertEqual(payload["status"], "mixxx_closed")
        self.assertFalse(payload["mixxxRunning"])


class SongListAndAssignCrateTests(BaseToolsTest):
    def setUp(self) -> None:
        super().setUp()
        connection = sqlite3.connect(self.data / "mixxxdb.sqlite")
        try:
            connection.execute("UPDATE library SET genre = 'House' WHERE id IN (1, 3)")
            connection.execute("UPDATE library SET genre = 'Trance' WHERE id = 2")
            connection.execute("UPDATE library SET genre = 'Techno' WHERE id = 4")
            connection.execute("UPDATE library SET genre = 'Dance' WHERE id = 5")
            connection.executemany(
                "INSERT INTO crates (id, name, count, show) VALUES (?, ?, 0, 1)",
                [(10, "House"), (11, "Trance"), (12, "Techno")],
            )
            connection.executemany(
                "INSERT INTO crate_tracks (crate_id, track_id) VALUES (?, ?)",
                [(10, 1), (10, 3), (10, 2), (11, 2), (12, 4)],
            )
            extra_tracks = [
                (
                    7,
                    207,
                    "C:/Music/Retro Act - Retro Song.mp3",
                    "Retro Act",
                    "Retro Song",
                    "Retro",
                ),
                (
                    8,
                    208,
                    "C:/Music/No Genre - Untagged.mp3",
                    "No Genre",
                    "Untagged",
                    "",
                ),
            ]
            for track_id, location_id, location, artist, title, genre in extra_tracks:
                connection.execute(
                    "INSERT INTO track_locations "
                    "(id, location, filename, directory, filesize, fs_deleted, needs_verification) "
                    "VALUES (?, ?, ?, ?, 0, 0, 0)",
                    (
                        location_id,
                        location,
                        Path(location).name,
                        str(Path(location).parent),
                    ),
                )
                connection.execute(
                    "INSERT INTO library "
                    "(id, artist, title, genre, location, mixxx_deleted, timesplayed) "
                    "VALUES (?, ?, ?, ?, ?, 0, 0)",
                    (track_id, artist, title, genre, location_id),
                )
            connection.commit()
        finally:
            connection.close()

    def _crate_tracks(self, name: str) -> set[int]:
        connection = sqlite3.connect(self.data / "mixxxdb.sqlite")
        try:
            crate_id = connection.execute(
                "SELECT id FROM crates WHERE name = ?", (name,)
            ).fetchone()[0]
            return {
                int(row[0])
                for row in connection.execute(
                    "SELECT track_id FROM crate_tracks WHERE crate_id = ?", (crate_id,)
                ).fetchall()
            }
        finally:
            connection.close()

    def _config(self) -> dict:
        return {
            "initialized": True,
            "mainGenres": ["House", "Techno"],
            "parents": {"Trance": "House"},
        }

    def test_song_lists_filter_all_genre_blank_and_assign_scope(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        config = self._config()

        all_songs = genres.list_genre_songs(database)
        self.assertEqual(all_songs["total"], 7)
        self.assertEqual({song["id"] for song in all_songs["songs"]}, {1, 2, 3, 4, 5, 7, 8})
        self.assertEqual(
            {song["id"] for song in genres.list_genre_songs(database, "House")["songs"]},
            {1, 3},
        )
        blank = genres.list_genre_songs(database, "")
        self.assertEqual(blank["label"], "Ohne Genre")
        self.assertEqual({song["id"] for song in blank["songs"]}, {8})

        search = genres.list_genre_songs(database, search="nova")
        self.assertEqual({song["id"] for song in search["songs"]}, {1, 3})

        assign_songs = genres.list_assign_crate_songs(database, "", config)
        self.assertEqual(assign_songs["scope"], "assign")
        self.assertEqual({song["id"] for song in assign_songs["songs"]}, {5, 7, 8})
        self.assertIn("Genre Zuordnen", assign_songs["label"])

    def test_genre_zuordnen_crate_contains_unassigned_tracks(self) -> None:
        database = self.data / "mixxxdb.sqlite"
        config = self._config()
        payload = genres.inspect_genres(database, config)
        crate_info = payload["assignCrate"]
        self.assertEqual(crate_info["name"], "Genre Zuordnen")
        self.assertFalse(crate_info["exists"])
        self.assertEqual(crate_info["trackCount"], 3)

        preview = genres.preview_genre_sync(database, config)
        self.assertTrue(preview["hasChanges"])
        self.assertIn(
            "Genre Zuordnen",
            {item["crate"] for item in preview["createdCrates"]},
        )

        result = genres.apply_genre_sync(database, config)
        self.assertTrue(result["applied"])
        self.assertTrue(Path(result["backupPath"]).is_file())
        self.assertEqual(
            self._crate_tracks("Genre Zuordnen"), {5, 7, 8}
        )
        connection = sqlite3.connect(database)
        try:
            old_crate = connection.execute(
                "SELECT id FROM crates WHERE name = ?", ("Studio: Zuordnen",)
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNone(old_crate)

        current = genres.preview_genre_sync(database, config)
        self.assertFalse(current["hasChanges"])
        self.assertFalse(genres.apply_genre_sync(database, config)["applied"])


class M3uSyncTests(BaseToolsTest):
    def setUp(self) -> None:
        super().setUp()
        self.audio_files = _attach_audio_files(self)
        self.database = self.data / "mixxxdb.sqlite"

    def _write_m3u(self, folder: Path, name: str, entries: list[Path]) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text(
            "#EXTM3U\n" + "\n".join(str(item) for item in entries) + "\n",
            encoding="utf-8",
        )
        return path

    def test_apply_creates_updates_and_skips_missing_tracks(self) -> None:
        folder = self.base / "m3u"
        orphan = self.base / "audio" / "orphan.mp3"
        orphan.write_bytes(b"not in library")
        missing = self.base / "audio" / "missing.mp3"
        m3u_path = self._write_m3u(
            folder,
            "Set A.m3u",
            [self.audio_files[0], self.audio_files[1], orphan, missing],
        )
        original_bytes = m3u_path.read_bytes()

        preview = m3u_sync.preview_m3u_sync(self.database, str(folder), {})
        self.assertTrue(preview["canProceed"])
        self.assertTrue(preview["hasChanges"])
        file_plan = preview["files"][0]
        self.assertEqual(file_plan["playlistAction"], "create")
        self.assertEqual(file_plan["trackCount"], 2)
        self.assertEqual(file_plan["missingCount"], 2)

        result = m3u_sync.apply_m3u_sync(self.database, str(folder), {})
        self.assertTrue(result["applied"])
        mapping = result["mappings"]["Set A.m3u"]
        playlist_id = mapping["playlistId"]
        self.assertGreater(playlist_id, 0)
        self.assertEqual(mapping["playlistName"], "Set A")
        self.assertEqual(result["files"][0]["playlistId"], playlist_id)
        self.assertEqual(m3u_path.read_bytes(), original_bytes)
        connection = sqlite3.connect(self.database)
        try:
            tracks = connection.execute(
                "SELECT track_id FROM playlisttracks WHERE playlist_id = ? "
                "ORDER BY position, id",
                (playlist_id,),
            ).fetchall()
            duplicates = connection.execute(
                "SELECT COUNT(*) FROM playlists WHERE name = ?", ("Set A",)
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual([int(row[0]) for row in tracks], [1, 2])
        self.assertEqual(duplicates, 1)

        unchanged = m3u_sync.preview_m3u_sync(
            self.database, str(folder), result["mappings"]
        )
        self.assertFalse(unchanged["hasChanges"])
        self.assertEqual(unchanged["files"][0]["playlistAction"], "unchanged")
        self.assertEqual(unchanged["files"][0]["playlistId"], playlist_id)

        self._write_m3u(
            folder,
            "Set A.m3u",
            [self.audio_files[0], self.audio_files[4], orphan],
        )
        updated_preview = m3u_sync.preview_m3u_sync(
            self.database, str(folder), result["mappings"]
        )
        self.assertTrue(updated_preview["hasChanges"])
        self.assertEqual(updated_preview["files"][0]["playlistAction"], "update")
        updated = m3u_sync.apply_m3u_sync(
            self.database, str(folder), result["mappings"]
        )
        self.assertTrue(updated["applied"])
        self.assertEqual(updated["mappings"]["Set A.m3u"]["playlistId"], playlist_id)
        self.assertEqual(updated["mappings"]["Set A.m3u"]["trackCount"], 2)
        connection = sqlite3.connect(self.database)
        try:
            tracks = connection.execute(
                "SELECT track_id FROM playlisttracks WHERE playlist_id = ? "
                "ORDER BY position, id",
                (playlist_id,),
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual([int(row[0]) for row in tracks], [1, 5])

    def test_existing_visible_playlist_is_adopted(self) -> None:
        folder = self.base / "m3u-adopt"
        self._write_m3u(folder, "Set vorbereiten.m3u", [self.audio_files[2], self.audio_files[3]])
        preview = m3u_sync.preview_m3u_sync(self.database, str(folder), {})
        self.assertTrue(preview["canProceed"])
        self.assertEqual(preview["files"][0]["playlistAction"], "adopt")
        self.assertEqual(preview["files"][0]["playlistId"], 5)
        result = m3u_sync.apply_m3u_sync(self.database, str(folder), {})
        self.assertTrue(result["applied"])
        self.assertEqual(result["mappings"]["Set vorbereiten.m3u"]["playlistId"], 5)
        connection = sqlite3.connect(self.database)
        try:
            tracks = connection.execute(
                "SELECT track_id FROM playlisttracks WHERE playlist_id = 5 "
                "ORDER BY position, id"
            ).fetchall()
            playlist_count = connection.execute(
                "SELECT COUNT(*) FROM playlists WHERE name = ?", ("Set vorbereiten",)
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual([int(row[0]) for row in tracks], [3, 4])
        self.assertEqual(playlist_count, 1)


class StartupSyncTests(BaseToolsTest):
    def setUp(self) -> None:
        super().setUp()
        self.database = self.data / "mixxxdb.sqlite"
        self.audio_files = _attach_audio_files(self)
        self.m3u_folder = self.base / "m3u-startup"
        self.m3u_folder.mkdir()
        (self.m3u_folder / "Startup Set.m3u").write_text(
            "#EXTM3U\n"
            + "\n".join(str(item) for item in self.audio_files[:3])
            + "\n",
            encoding="utf-8",
        )
        self.sync_folder = self.base / "Nextcloud" / "Sync"
        self.sync_folder.mkdir(parents=True, exist_ok=True)
        sync_service.save_to_folder(
            self.sync_folder, sync_service.default_selection()
        )
        connection = sqlite3.connect(self.database)
        try:
            connection.execute("UPDATE library SET timesplayed = 999 WHERE id = 1")
            connection.commit()
        finally:
            connection.close()

    def _settings(self) -> dict:
        store = SettingsStore(self.config)
        settings = store.get()
        settings.update(
            {
                "dbPath": str(self.database),
                "syncFolder": str(self.sync_folder),
                "syncComponents": sync_service.default_selection(),
                "m3uSyncFolder": str(self.m3u_folder),
                "m3uPlaylists": {},
                "startupTasks": {task: True for task in STARTUP_TASK_ORDER},
                "features": {"library": True, "genres": True},
                "genreSettings": {
                    "initialized": True,
                    "mainGenres": ["House", "Techno", "Trance"],
                    "parents": {},
                },
            }
        )
        return settings

    def test_preview_and_run_include_all_selected_tasks(self) -> None:
        settings = self._settings()
        preview = startup_sync.preview_startup(self.database, settings)
        self.assertTrue(preview["canProceed"], preview)
        self.assertTrue(all(step["selected"] for step in preview["steps"]))

        saved_mappings: dict = {}
        restored: list[bool] = []
        result = startup_sync.run_startup(
            self.database,
            settings,
            save_m3u_mappings=lambda mappings: saved_mappings.update(mappings),
            after_restore=lambda: restored.append(True),
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(
            result["completed"],
            ["nextcloudLoad", "m3uSync", "genreApply"],
        )
        self.assertEqual(len(restored), 1)
        self.assertIn("Startup Set.m3u", saved_mappings)
        connection = sqlite3.connect(self.database)
        try:
            plays = connection.execute(
                "SELECT timesplayed FROM library WHERE id = 1"
            ).fetchone()[0]
            playlist_id = saved_mappings["Startup Set.m3u"]["playlistId"]
            playlist_tracks = connection.execute(
                "SELECT track_id FROM playlisttracks WHERE playlist_id = ? "
                "ORDER BY position, id",
                (playlist_id,),
            ).fetchall()
            crate_id = connection.execute(
                "SELECT id FROM crates WHERE name = ?", ("Genre Zuordnen",)
            ).fetchone()[0]
            crate_tracks = {
                int(row[0])
                for row in connection.execute(
                    "SELECT track_id FROM crate_tracks WHERE crate_id = ?",
                    (crate_id,),
                ).fetchall()
            }
        finally:
            connection.close()
        self.assertEqual(plays, 12)
        self.assertEqual([int(row[0]) for row in playlist_tracks], [1, 2, 3])
        self.assertEqual(crate_tracks, set())

    def test_no_tasks_selected_blocks_startup(self) -> None:
        settings = self._settings()
        settings["startupTasks"] = {task: False for task in STARTUP_TASK_ORDER}
        preview = startup_sync.preview_startup(self.database, settings)
        self.assertFalse(preview["canProceed"])
        self.assertIn(
            "Bitte mindestens eine Startup-Aufgabe auswählen.",
            preview["blocking"],
        )

    def test_genre_tasks_are_hidden_when_feature_is_disabled(self) -> None:
        settings = self._settings()
        settings["features"] = {"library": False, "genres": False}
        preview = startup_sync.preview_startup(self.database, settings)
        self.assertEqual(
            [step["id"] for step in preview["steps"]],
            ["nextcloudLoad", "m3uSync"],
        )
        self.assertEqual(set(preview["tasks"]), {"nextcloudLoad", "m3uSync"})


class StudioSettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = new_temp_dir("studio-settings")

    def tearDown(self) -> None:
        remove_temp_dir(self.config)

    def test_startup_tasks_and_m3u_mappings_are_normalized_and_persisted(self) -> None:
        store = SettingsStore(self.config)
        defaults = store.get()
        self.assertEqual(defaults["version"], SETTINGS_VERSION)
        self.assertEqual(
            defaults["startupTasks"], {task: True for task in STARTUP_TASK_ORDER}
        )
        self.assertEqual(defaults["features"], {"library": False, "genres": True})
        self.assertEqual(defaults["m3uPlaylists"], {})
        self.assertTrue(defaults["syncComponents"]["analysis"])
        self.assertTrue(defaults["syncComponents"]["studioSettings"])
        self.assertEqual(defaults["theme"], "dark")
        self.assertEqual(defaults["language"], "auto")
        self.assertFalse(defaults["genreSettings"]["initialized"])

        updated = store.update(
            {
                "theme": "light",
                "features": {"genres": True},
                "genreSettings": {
                    "initialized": True,
                    "mainGenres": ["House"],
                    "parents": {"Dance": "House"},
                },
                "startupTasks": {"m3uSync": False},
                "m3uSyncFolder": " C:/Playlists ",
                "m3uPlaylists": {
                    "Set A.m3u": {
                        "playlistId": 8,
                        "playlistName": "Set A",
                        "trackCount": 3,
                        "missingCount": 1,
                        "lastSync": "2026-12-27T18:00:00",
                    },
                    "bad.m3u": {"playlistId": "not-an-id"},
                },
            }
        )
        self.assertEqual(updated["theme"], "light")
        self.assertEqual(updated["features"], {"library": False, "genres": True})
        self.assertFalse(updated["startupTasks"]["m3uSync"])
        self.assertTrue(updated["startupTasks"]["nextcloudLoad"])
        self.assertEqual(updated["m3uSyncFolder"], "C:/Playlists")
        self.assertEqual(
            set(updated["m3uPlaylists"]), {"Set A.m3u"}
        )
        self.assertEqual(updated["m3uPlaylists"]["Set A.m3u"]["playlistId"], 8)
        self.assertEqual(updated["genreSettings"]["mainGenres"], ["House"])
        self.assertEqual(updated["genreSettings"]["parents"], {"Dance": "House"})
        reloaded = SettingsStore(self.config).get()
        self.assertEqual(reloaded["theme"], "light")
        self.assertEqual(reloaded["features"], {"library": False, "genres": True})
        self.assertFalse(reloaded["startupTasks"]["m3uSync"])
        self.assertEqual(reloaded["m3uPlaylists"]["Set A.m3u"]["trackCount"], 3)
        self.assertEqual(reloaded["genreSettings"]["mainGenres"], ["House"])

    def test_main_genres_can_be_subordinate_without_cycles(self) -> None:
        store = SettingsStore(self.config)
        updated = store.update(
            {
                "genreSettings": {
                    "initialized": True,
                    "mainGenres": ["House", "Deephouse"],
                    "parents": {"Deephouse": "House"},
                }
            }
        )
        self.assertEqual(
            updated["genreSettings"]["parents"], {"Deephouse": "House"}
        )
        cycle = store.update(
            {
                "genreSettings": {
                    "initialized": True,
                    "mainGenres": ["House", "Deephouse"],
                    "parents": {
                        "Deephouse": "House",
                        "House": "Deephouse",
                    },
                }
            }
        )
        self.assertEqual(cycle["genreSettings"]["parents"], {"Deephouse": "House"})


if __name__ == "__main__":
    unittest.main()
