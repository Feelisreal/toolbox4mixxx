from __future__ import annotations

import http.client
import json
import logging
import os
import sqlite3
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mixxx_studio import sync_service
from mixxx_studio.server import AppState, create_server, start_server_thread
from mixxx_studio.settings import SettingsStore
from tests.fixture import build_fixture_db
from tests.test_tools import _mixxx_dir
from tests.tmpdir import new_temp_dir, remove_temp_dir, temp_dir

logging.disable(logging.CRITICAL)

TOKEN = "test-token"


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = new_temp_dir("server")
        cls.config_dir = new_temp_dir("server-config")
        cls.db_path = build_fixture_db(cls.tmp / "mixxxdb.sqlite")
        cls.store = SettingsStore(cls.config_dir)
        cls.app = AppState(cls.store, TOKEN)
        cls.app.select_database(str(cls.db_path))
        cls.httpd = create_server(cls.app, port=0)
        cls.thread = start_server_thread(cls.httpd)
        cls.port = cls.app.port

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        remove_temp_dir(cls.tmp)
        remove_temp_dir(cls.config_dir)

    def request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        token: str | None = TOKEN,
        origin: str | None = None,
        host: str | None = None,
    ) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers: dict[str, str] = {}
        if token is not None:
            headers["X-Mixxx-Studio-Token"] = token
        if origin:
            headers["Origin"] = origin
        if host:
            headers["Host"] = host
        payload = None
        if body is not None:
            payload = json.dumps(body)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        status = response.status
        connection.close()
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            data = {}
        return status, data

    def test_health_is_public(self) -> None:
        status, data = self.request("GET", "/api/health", token=None)
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")

    def test_bootstrap(self) -> None:
        status, data = self.request("GET", "/api/bootstrap")
        self.assertEqual(status, 200)
        self.assertEqual(data["database"]["connected"], True)
        self.assertEqual(data["database"]["name"], "mixxxdb.sqlite")
        self.assertEqual(data["database"]["trackCount"], 5)
        self.assertEqual(data["app"]["name"], "Toolbox4Mixxx")
        self.assertTrue(data["settings"]["exportPath"])
        self.assertEqual(
            Path(data["settings"]["dbPath"]).resolve(), self.db_path.resolve()
        )

    def test_api_requires_token(self) -> None:
        status, _ = self.request("GET", "/api/bootstrap", token=None)
        self.assertEqual(status, 401)
        status, _ = self.request("GET", "/api/bootstrap", token="wrong")
        self.assertEqual(status, 401)

    def test_rejects_foreign_origin(self) -> None:
        status, data = self.request(
            "POST",
            "/api/database/detect",
            body={},
            origin="http://evil.example",
        )
        self.assertEqual(status, 403)
        self.assertEqual(data["code"], "ORIGIN_FORBIDDEN")

    def test_rejects_foreign_host(self) -> None:
        status, data = self.request(
            "GET", "/api/bootstrap", host="evil.example"
        )
        self.assertEqual(status, 403)
        self.assertEqual(data["code"], "HOST_FORBIDDEN")

    def test_summary_and_insights(self) -> None:
        status, data = self.request("GET", "/api/library/summary")
        self.assertEqual(status, 200)
        self.assertEqual(data["summary"]["trackCount"], 5)

        status, data = self.request("GET", "/api/insights")
        self.assertEqual(status, 200)
        self.assertEqual(data["library"]["trackCount"], 5)
        self.assertEqual(data["playcount"]["summary"]["historySessions"], 4)
        self.assertEqual(data["playcount"]["summary"]["entries"], 13)
        self.assertEqual(data["playcount"]["topGenres"][0]["name"], "House")

    def test_settings_patch_is_persisted(self) -> None:
        status, data = self.request(
            "PATCH", "/api/settings", body={"theme": "light"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["settings"]["theme"], "light")
        stored = json.loads((self.config_dir / "settings.json").read_text("utf-8"))
        self.assertEqual(stored["theme"], "light")
        # Restore for other tests.
        self.request("PATCH", "/api/settings", body={"theme": "dark"})

    def test_database_select_rejects_foreign_file(self) -> None:
        foreign = self.tmp / "not-shareable.sqlite"
        with sqlite3.connect(foreign) as connection:
            connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, text TEXT)")
        status, data = self.request(
            "POST", "/api/database/select", body={"path": str(foreign)}
        )
        self.assertEqual(status, 400)
        self.assertEqual(data["code"], "DB_NOT_MIXXX")

        status, current = self.request("GET", "/api/bootstrap")
        self.assertEqual(status, 200)
        self.assertEqual(current["database"]["connected"], True)
        self.assertEqual(
            Path(current["database"]["path"]).resolve(), self.db_path.resolve()
        )

    def test_export_endpoint(self) -> None:
        export_dir = new_temp_dir("server-export")
        output = export_dir / "rekordbox.xml"
        try:
            status, data = self.request(
                "POST",
                "/api/export",
                body={
                    "path": str(output),
                    "options": {"beatgrid": True, "hotcues": True, "playlists": True},
                },
            )
            self.assertEqual(status, 200)
            self.assertTrue(output.is_file())
            self.assertEqual(data["export"]["tracks"], 5)
            self.assertEqual(data["export"]["hotcues"], 3)
            self.assertEqual(data["export"]["beatgrids"], 2)
            self.assertEqual(data["export"]["playlists"], 6)
            settings = self.app.settings.get()
            self.assertEqual(
                Path(settings["exportPath"]).resolve(), output.resolve()
            )
        finally:
            remove_temp_dir(export_dir)

    def test_auto_detect_via_environment(self) -> None:
        with temp_dir("auto-config") as config_dir:
            store = SettingsStore(config_dir)
            state = AppState(store, "token")
            with patch.dict(
                os.environ, {"MIXXX_STUDIO_DB_PATH": str(self.db_path)}
            ):
                info, candidates = state.resolve_database(prefer_saved=True)
            self.assertTrue(info["connected"])
            self.assertEqual(Path(info["path"]).resolve(), self.db_path.resolve())
            self.assertTrue(candidates)
            self.assertEqual(
                Path(store.get()["dbPath"]).resolve(), self.db_path.resolve()
            )


class ServerToolsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = new_temp_dir("server-tools")
        cls.config_dir = new_temp_dir("server-tools-config")
        cls.data = _mixxx_dir(cls.tmp)
        cls.db_path = cls.data / "mixxxdb.sqlite"
        connection = sqlite3.connect(cls.db_path)
        try:
            connection.execute(
                "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
                "VALUES (200, '2026-12-27', 200, 2, '2026-12-27 12:00:00', '2026-12-27 12:00:00')"
            )
            connection.execute(
                "INSERT INTO playlisttracks (playlist_id, track_id, position) "
                "VALUES (200, 1, 1)"
            )
            connection.commit()
        finally:
            connection.close()
        cls.xml_path = cls.tmp / "rekordbox-probe.xml"
        cls.xml_path.write_text(
            """<?xml version="1.0" encoding="UTF-8"?>
<DJ_PLAYLISTS Version="1.0.0">
  <PRODUCT Name="rekordbox" Version="7.1.3" Company="AlphaTheta"/>
  <COLLECTION Entries="1">
    <TRACK TrackID="1" Name="Midnight Drive" Artist="Nova" PlayCount="15"
           Rating="204" Colour="0xFF0000"
           Location="file://localhost/C:/Music/Nova - Midnight Drive.mp3">
      <POSITION_MARK Name="Intro" Type="0" Start="5.4" Num="0" Red="255" Green="0" Blue="0"/>
    </TRACK>
  </COLLECTION>
</DJ_PLAYLISTS>
""",
            encoding="utf-8",
        )
        cls.env = patch.dict(
            os.environ,
            {
                "MIXXX_STUDIO_CONFIG_DIR": str(cls.config_dir),
                "MIXXX_STUDIO_MIXXX_DIR": str(cls.data),
                "MIXXX_STUDIO_MIXXX_RUNNING": "0",
            },
        )
        cls.env.start()
        cls.store = SettingsStore(cls.config_dir)
        cls.app = AppState(cls.store, TOKEN)
        cls.app.select_database(str(cls.db_path))
        cls.httpd = create_server(cls.app, port=0)
        cls.thread = start_server_thread(cls.httpd)
        cls.port = cls.app.port

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        remove_temp_dir(cls.tmp)
        remove_temp_dir(cls.config_dir)

    def request(
        self, method: str, path: str, body: dict | None = None
    ) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"X-Mixxx-Studio-Token": TOKEN}
        payload = None
        if body is not None:
            payload = json.dumps(body)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        status = response.status
        connection.close()
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            data = {}
        return status, data

    def test_sync_status_preview_and_save_job(self) -> None:
        folder = self.tmp / "Nextcloud" / "Sync"
        status, data = self.request(
            "PATCH", "/api/settings", body={"syncFolder": str(folder)}
        )
        self.assertEqual(status, 200)
        status, data = self.request("GET", "/api/sync/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["mixxxClosed"])
        self.assertFalse(data["bundleExists"])
        components = data["selection"]
        self.assertTrue(all(components.values()))

        status, preview = self.request(
            "POST",
            "/api/sync/preview",
            body={"action": "save", "folder": str(folder), "components": components},
        )
        self.assertEqual(status, 200)
        self.assertTrue(preview["canProceed"], preview)

        status, started = self.request(
            "POST",
            "/api/sync/start",
            body={
                "action": "save",
                "folder": str(folder),
                "components": components,
                "confirm": True,
            },
        )
        self.assertEqual(status, 202)
        self.assertTrue(started["job"]["id"])
        job = None
        for _ in range(100):
            _, job_result = self.request("GET", "/api/sync/job")
            job = job_result["job"]
            if job and job["state"] != "running":
                break
            time.sleep(0.05)
        self.assertIsNotNone(job)
        self.assertEqual(job["state"], "done", job)
        self.assertTrue((folder / "MixxxSync.zip").is_file())
        self.assertEqual(job["kind"], "save")

        status, data = self.request("GET", "/api/sync/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["bundleExists"])
        self.assertEqual(data["bundle"]["components"], [
            "database", "analysis", "settings", "studioSettings", "audio", "samplers", "controllers", "effects"
        ])

        status, preview = self.request(
            "POST",
            "/api/sync/preview",
            body={"action": "restore", "folder": str(folder), "components": components},
        )
        self.assertEqual(status, 200)
        self.assertTrue(preview["canProceed"], preview)

    def test_sync_start_requires_confirmation(self) -> None:
        status, data = self.request(
            "POST",
            "/api/sync/start",
            body={"action": "save", "folder": str(self.tmp / "Sync")},
        )
        self.assertEqual(status, 400)
        self.assertEqual(data["code"], "CONFIRMATION_REQUIRED")

    def test_maintenance_endpoint(self) -> None:
        status, data = self.request("GET", "/api/maintenance")
        self.assertEqual(status, 200)
        self.assertFalse(data["mixxxRunning"])
        ids = {action["id"] for action in data["actions"]}
        self.assertEqual(
            ids,
            {
                "trim_years",
                "recently_added",
                "normalize_genres",
            },
        )

    def test_live_endpoint_reads_current_history_track(self) -> None:
        with patch.dict(os.environ, {"MIXXX_STUDIO_MIXXX_RUNNING": "1"}), patch(
            "mixxx_studio.live._playable", return_value=True
        ):
            status, data = self.request("GET", "/api/live")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "playing")
        self.assertEqual(data["current"]["id"], 1)
        self.assertEqual(data["pollSeconds"], 5)
        self.assertTrue(data["suggestions"])

    def test_rekordbox_preview_endpoint(self) -> None:
        status, data = self.request(
            "POST",
            "/api/rekordbox/preview",
            body={"path": str(self.xml_path)},
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["hasChanges"])
        self.assertEqual(data["summary"]["matchedTracks"], 1)
        self.assertGreaterEqual(data["summary"]["playcountAdded"], 1)


class GenreServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = new_temp_dir("genre-server")
        cls.config_dir = new_temp_dir("genre-server-config")
        cls.db_path = build_fixture_db(cls.tmp / "mixxxdb.sqlite")
        connection = sqlite3.connect(cls.db_path)
        try:
            connection.execute("UPDATE library SET genre = 'House' WHERE id IN (1, 3, 6)")
            connection.execute("UPDATE library SET genre = 'Trance' WHERE id = 2")
            connection.execute("UPDATE library SET genre = 'Techno' WHERE id = 4")
            connection.execute("UPDATE library SET genre = 'Dance' WHERE id = 5")
            connection.executemany(
                "INSERT INTO crates (id, name, count, show) VALUES (?, ?, 0, 1)",
                [(10, "House"), (11, "Techno")],
            )
            connection.executemany(
                "INSERT INTO crate_tracks (crate_id, track_id) VALUES (?, ?)",
                [(10, 1), (10, 3), (11, 4)],
            )
            connection.commit()
        finally:
            connection.close()
        cls.env = patch.dict(
            os.environ,
            {
                "MIXXX_STUDIO_CONFIG_DIR": str(cls.config_dir),
                "MIXXX_STUDIO_MIXXX_DIR": str(cls.tmp),
                "MIXXX_STUDIO_MIXXX_RUNNING": "0",
            },
        )
        cls.env.start()
        cls.store = SettingsStore(cls.config_dir)
        cls.app = AppState(cls.store, TOKEN)
        cls.app.select_database(str(cls.db_path))
        cls.httpd = create_server(cls.app, port=0)
        cls.thread = start_server_thread(cls.httpd)
        cls.port = cls.app.port

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        remove_temp_dir(cls.tmp)
        remove_temp_dir(cls.config_dir)

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"X-Mixxx-Studio-Token": TOKEN}
        payload = None
        if body is not None:
            payload = json.dumps(body)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        status = response.status
        connection.close()
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            data = {}
        return status, data

    def test_genre_structure_and_sync_endpoint(self) -> None:
        status, data = self.request("GET", "/api/genres")
        self.assertEqual(status, 200)
        rows = {item["name"]: item for item in data["genres"]}
        self.assertEqual(rows["House"]["role"], "main")
        self.assertEqual(rows["Techno"]["role"], "main")
        self.assertEqual(rows["Trance"]["role"], "main")
        self.assertEqual(data["assignCrate"]["name"], "Genre Zuordnen")
        self.assertEqual(data["assignCrate"]["trackCount"], 0)
        self.assertTrue(self.store.get()["genreSettings"]["initialized"])
        self.assertEqual(
            set(self.store.get()["genreSettings"]["mainGenres"]),
            {"House", "Techno", "Trance", "Dance"},
        )

        status, data = self.request(
            "PATCH",
            "/api/settings",
            body={
                "genreSettings": {
                    "initialized": True,
                    "mainGenres": ["House", "Techno"],
                    "parents": {"Trance": "House", "Dance": "Techno"},
                }
            },
        )
        self.assertEqual(status, 200)

        status, data = self.request(
            "POST", "/api/genres/apply", body={"confirm": False}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["preview"]["hasChanges"])
        self.assertTrue(data["preview"]["canProceed"])
        self.assertIn(
            "Genre Zuordnen",
            {item["crate"] for item in data["preview"]["createdCrates"]},
        )

        status, data = self.request(
            "POST", "/api/genres/apply", body={"confirm": True}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["result"]["applied"])
        self.assertTrue(data["result"]["backupPath"])
        rows = {item["name"]: item for item in data["genres"]["genres"]}
        self.assertEqual(rows["House"]["role"], "main")
        self.assertEqual(rows["Techno"]["role"], "main")
        self.assertEqual(rows["Trance"]["role"], "sub")
        self.assertEqual(rows["Trance"]["parents"], ["House"])
        self.assertEqual(rows["Dance"]["role"], "sub")
        self.assertEqual(rows["Dance"]["parents"], ["Techno"])
        self.assertTrue(data["genres"]["assignCrate"]["upToDate"])

        connection = sqlite3.connect(self.db_path)
        try:
            def members(name: str) -> set[int]:
                crate_id = connection.execute(
                    "SELECT id FROM crates WHERE name = ?", (name,)
                ).fetchone()[0]
                return {
                    int(row[0])
                    for row in connection.execute(
                        "SELECT track_id FROM crate_tracks WHERE crate_id = ?",
                        (crate_id,),
                    ).fetchall()
                }

            self.assertEqual(members("House"), {1, 2, 3})
            self.assertEqual(members("Techno"), {4, 5})
            self.assertEqual(members("Genre Zuordnen"), set())
            self.assertIsNone(
                connection.execute(
                    "SELECT id FROM crates WHERE name = 'Trance'"
                ).fetchone()
            )
        finally:
            connection.close()


class StudioFeatureServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = new_temp_dir("studio-feature-server")
        cls.config_dir = new_temp_dir("studio-feature-server-config")
        cls.data = _mixxx_dir(cls.tmp)
        cls.db_path = cls.data / "mixxxdb.sqlite"
        audio_dir = cls.tmp / "audio"
        audio_dir.mkdir()
        connection = sqlite3.connect(cls.db_path)
        try:
            for track_id in range(1, 6):
                audio = audio_dir / f"track-{track_id}.mp3"
                audio.write_bytes(b"audio")
                location_id = connection.execute(
                    "SELECT location FROM library WHERE id = ?", (track_id,)
                ).fetchone()[0]
                connection.execute(
                    "UPDATE track_locations SET location = ? WHERE id = ?",
                    (str(audio), location_id),
                )
            connection.commit()
        finally:
            connection.close()
        cls.m3u_folder = cls.tmp / "m3u"
        cls.m3u_folder.mkdir()
        (cls.m3u_folder / "Server Set.m3u").write_text(
            "#EXTM3U\n"
            + "\n".join(str(audio_dir / f"track-{track_id}.mp3") for track_id in range(1, 4))
            + "\n",
            encoding="utf-8",
        )
        cls.env = patch.dict(
            os.environ,
            {
                "MIXXX_STUDIO_CONFIG_DIR": str(cls.config_dir),
                "MIXXX_STUDIO_MIXXX_DIR": str(cls.data),
                "MIXXX_STUDIO_MIXXX_RUNNING": "0",
            },
        )
        cls.env.start()
        cls.sync_folder = cls.tmp / "Sync"
        cls.sync_folder.mkdir(parents=True, exist_ok=True)
        sync_service.save_to_folder(
            cls.sync_folder, sync_service.default_selection()
        )
        cls.store = SettingsStore(cls.config_dir)
        cls.store.update(
            {
                "syncFolder": str(cls.sync_folder),
                "syncComponents": sync_service.default_selection(),
                "m3uSyncFolder": str(cls.m3u_folder),
                "features": {"library": True, "genres": True},
            }
        )
        cls.app = AppState(cls.store, TOKEN)
        cls.app.select_database(str(cls.db_path))
        cls.httpd = create_server(cls.app, port=0)
        cls.thread = start_server_thread(cls.httpd)
        cls.port = cls.app.port

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        remove_temp_dir(cls.tmp)
        remove_temp_dir(cls.config_dir)

    def request(
        self, method: str, path: str, body: dict | None = None
    ) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"X-Mixxx-Studio-Token": TOKEN}
        payload = None
        if body is not None:
            payload = json.dumps(body)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        status = response.status
        connection.close()
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            data = {}
        return status, data

    def test_1_song_list_and_genre_sync_api(self) -> None:
        status, data = self.request("GET", "/api/genres/songs")
        self.assertEqual(status, 200)
        self.assertEqual(data["total"], 5)
        self.assertEqual(
            {song["id"] for song in data["songs"]}, {1, 2, 3, 4, 5}
        )

        status, data = self.request("GET", "/api/genres/songs?genre=House")
        self.assertEqual(status, 200)
        self.assertEqual({song["id"] for song in data["songs"]}, {1, 3})

        status, data = self.request("GET", "/api/genres/songs?scope=assign")
        self.assertEqual(status, 200)
        self.assertEqual(data["scope"], "assign")
        self.assertEqual({song["id"] for song in data["songs"]}, set())

        status, data = self.request("GET", "/api/genres")
        self.assertEqual(status, 200)
        self.assertEqual(data["assignCrate"]["name"], "Genre Zuordnen")
        self.assertFalse(data["assignCrate"]["exists"])
        self.assertEqual(data["assignCrate"]["trackCount"], 0)

        status, data = self.request(
            "POST", "/api/genres/apply", body={"confirm": False}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["preview"]["hasChanges"])
        self.assertIn(
            "Genre Zuordnen",
            {item["crate"] for item in data["preview"]["createdCrates"]},
        )

        status, data = self.request(
            "POST", "/api/genres/apply", body={"confirm": True}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["result"]["applied"])
        self.assertTrue(data["genres"]["assignCrate"]["upToDate"])

    def test_2_m3u_preview_and_apply_api(self) -> None:
        status, data = self.request("GET", "/api/m3u")
        self.assertEqual(status, 200)
        self.assertTrue(data["folderSet"])
        self.assertTrue(data["hasChanges"])
        plan = data["files"][0]
        self.assertEqual(plan["fileName"], "Server Set.m3u")
        self.assertEqual(plan["playlistAction"], "create")
        self.assertEqual(plan["trackCount"], 3)

        status, data = self.request(
            "POST", "/api/m3u/apply", body={"confirm": True}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["result"]["applied"])
        mapping = self.store.get()["m3uPlaylists"]["Server Set.m3u"]
        self.assertGreater(mapping["playlistId"], 0)

        status, data = self.request("GET", "/api/m3u")
        self.assertEqual(status, 200)
        self.assertFalse(data["hasChanges"])
        self.assertEqual(data["files"][0]["playlistAction"], "unchanged")
        self.assertEqual(data["files"][0]["playlistId"], mapping["playlistId"])

    def test_3_startup_preview_and_run_api(self) -> None:
        status, data = self.request("POST", "/api/startup/preview", body={})
        self.assertEqual(status, 200)
        self.assertTrue(data["canProceed"], data)
        self.assertEqual(
            [step["id"] for step in data["steps"]],
            ["nextcloudLoad", "m3uSync", "genreApply"],
        )

        status, data = self.request(
            "POST", "/api/startup/run", body={"confirm": True}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["result"]["ok"], data)
        self.assertEqual(
            data["result"]["completed"],
            ["nextcloudLoad", "m3uSync", "genreApply"],
        )
        stored = self.store.get()
        self.assertIn("Server Set.m3u", stored["m3uPlaylists"])
        self.assertTrue(stored["genreSettings"]["initialized"])

        status, data = self.request("GET", "/api/m3u")
        self.assertEqual(status, 200)
        self.assertFalse(data["hasChanges"])
        self.assertTrue(data["storedMappings"])

        status, data = self.request("GET", "/api/genres")
        self.assertEqual(status, 200)
        self.assertTrue(data["assignCrate"]["exists"])




class CoverServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = new_temp_dir("cover-server")
        cls.config_dir = new_temp_dir("cover-server-config")
        cls.data = _mixxx_dir(cls.tmp)
        cls.db_path = cls.data / "mixxxdb.sqlite"
        cls.image_path = cls.tmp / "cover.png"
        cls.image_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"cover-server-image")
        connection = sqlite3.connect(cls.db_path)
        try:
            connection.execute(
                "UPDATE library SET coverart_type = 2, coverart_location = ? "
                "WHERE id = 1",
                (str(cls.image_path),),
            )
            connection.commit()
        finally:
            connection.close()
        cls.env = patch.dict(
            os.environ,
            {
                "MIXXX_STUDIO_CONFIG_DIR": str(cls.config_dir),
                "MIXXX_STUDIO_MIXXX_DIR": str(cls.data),
                "MIXXX_STUDIO_MIXXX_RUNNING": "0",
            },
        )
        cls.env.start()
        cls.store = SettingsStore(cls.config_dir)
        cls.app = AppState(cls.store, TOKEN)
        cls.app.select_database(str(cls.db_path))
        cls.httpd = create_server(cls.app, port=0)
        cls.thread = start_server_thread(cls.httpd)
        cls.port = cls.app.port

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        remove_temp_dir(cls.tmp)
        remove_temp_dir(cls.config_dir)

    def _get(
        self, path: str, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        status = response.status
        connection.close()
        return status, response_headers, body

    def test_cover_endpoint_with_query_token_and_etag(self) -> None:
        status, headers, body = self._get(
            f"/api/cover?id=1&token={TOKEN}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/png")
        self.assertEqual(body, self.image_path.read_bytes())
        etag = headers["etag"]
        self.assertTrue(etag)

        status, headers, body = self._get(
            f"/api/cover?id=1&token={TOKEN}",
            {"If-None-Match": etag},
        )
        self.assertEqual(status, 304)
        self.assertEqual(body, b"")

    def test_cover_endpoint_requires_token(self) -> None:
        status, _, _ = self._get("/api/cover?id=1")
        self.assertEqual(status, 401)

    def test_cover_endpoint_returns_placeholder(self) -> None:
        status, headers, body = self._get(
            f"/api/cover?id=2&token={TOKEN}"
        )
        self.assertEqual(status, 200)
        self.assertIn("image/svg+xml", headers["content-type"])
        self.assertIn(b"<svg", body)

    def test_cover_endpoint_rejects_invalid_track_id(self) -> None:
        status, _, _ = self._get(
            f"/api/cover?id=not-a-number&token={TOKEN}"
        )
        self.assertEqual(status, 400)




if __name__ == "__main__":
    unittest.main()
