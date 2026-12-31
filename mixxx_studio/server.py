"""Local HTTP server and JSON API for Toolbox4Mixxx."""

from __future__ import annotations

import copy
import hmac
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from . import __version__
from .browser import BrowserSession, launch_browser
from .coverart import get_cover_art
from .database import (
    MixxxDatabaseError,
    disconnected_info,
    inspect_database,
    library_summary,
)
from .exporter import (
    ExportError,
    ExportOptions,
    export_rekordbox,
)
from .genres import (
    GenreError,
    apply_genre_sync,
    inspect_genres,
    rename_genre,
    seeded_genre_config,
    list_assign_crate_songs,
    list_genre_songs,
    preview_genre_sync,
)
from .insights import library_activity
from .library_maintenance import (
    MaintenanceError,
    apply_maintenance,
    preview_maintenance,
)
from .live import LiveTracker
from .locator import expand_database_path, find_databases
from .m3u_sync import M3uSyncError, apply_m3u_sync, preview_m3u_sync
from .mixxx_env import is_mixxx_running
from .rekordbox_import import (
    RekordboxImportError,
    apply_import,
    preview_import,
)
from .sync_service import (
    SyncError,
    get_status as sync_status,
    normalize_selection,
    preview_restore,
    preview_save,
    restore_from_folder,
    save_to_folder,
)
from .paths import (
    APP_NAME,
    APP_ROOT,
    WEB_DIR,
    config_dir,
    documents_dir,
    logs_dir,
)
from .settings import SettingsError, SettingsStore
from .startup_sync import StartupError, preview_startup, run_startup

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 1024 * 1024
CSP = (
    "default-src 'self'; img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; "
    "connect-src 'self'; font-src 'self'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'none'"
)

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}


class ApiError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _log_known_error(exc: Exception) -> None:
    logger.warning("%s: %s", type(exc).__name__, exc)


def normalize_export_path(raw_path: str) -> Path:
    text = str(raw_path or "").strip()
    if not text:
        return Path()
    expanded = Path(os.path.expandvars(os.path.expanduser(text)))
    if text.endswith(("/", "\\")) or (expanded.exists() and expanded.is_dir()):
        expanded = expanded / "rekordbox.xml"
    if not expanded.is_absolute():
        expanded = documents_dir() / expanded
    if not expanded.suffix:
        expanded = expanded.with_suffix(".xml")
    try:
        return expanded.resolve(strict=False)
    except OSError:
        return expanded


def normalize_import_path(raw_path: str) -> Path:
    text = str(raw_path or "").strip()
    if not text:
        return Path()
    expanded = Path(os.path.expandvars(os.path.expanduser(text)))
    if not expanded.is_absolute():
        expanded = documents_dir() / expanded
    try:
        return expanded.resolve(strict=False)
    except OSError:
        return expanded


def _dialog_python() -> Path:
    if sys.platform == "win32":
        candidate = Path(sys.executable).with_name("python.exe")
        if candidate.is_file():
            return candidate
    return Path(sys.executable)


def run_native_dialog(
    kind: str,
    title: str,
    initial: str | None = None,
    initial_file: str | None = None,
) -> str:
    """Run the Tk file dialog in a child process and return the chosen path."""
    command = [
        str(_dialog_python()),
        "-m",
        "mixxx_studio.dialogs",
        kind,
        "--title",
        title,
    ]
    if initial:
        command.extend(["--initial", initial])
    if initial_file:
        command.extend(["--initial-file", initial_file])

    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(APP_ROOT) + (os.pathsep + existing if existing else "")
    env.setdefault("PYTHONUTF8", "1")
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

    try:
        completed = subprocess.run(
            command,
            cwd=str(APP_ROOT),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15 * 60,
            creationflags=creation_flags,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ApiError(
            500, "DIALOG_FAILED", f"Der Dateidialog konnte nicht geöffnet werden: {exc}"
        ) from exc

    if completed.returncode != 0:
        detail = (completed.stderr or "").strip().splitlines()
        logger.warning("Native dialog failed: %s", detail[-1] if detail else "unknown error")
        raise ApiError(
            500, "DIALOG_FAILED", "Der Dateidialog konnte nicht geöffnet werden."
        )
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    return lines[-1].strip() if lines else ""


def reveal_path(raw_path: str) -> None:
    """Reveal a file/folder in the platform file manager."""
    if not raw_path:
        raise ApiError(400, "PATH_EMPTY", "Es wurde kein Pfad angegeben.")
    path = Path(os.path.expandvars(os.path.expanduser(raw_path)))
    try:
        path = path.resolve(strict=False)
    except OSError:
        pass
    if not path.exists():
        parent = path.parent
        if parent.exists():
            path = parent
        else:
            raise ApiError(400, "PATH_NOT_FOUND", "Der Ordner wurde nicht gefunden.")

    try:
        if sys.platform == "win32":
            if path.is_file():
                subprocess.Popen(
                    ["explorer.exe", "/select,", str(path)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            command = ["open", "-R", str(path)] if path.is_file() else ["open", str(path)]
            subprocess.Popen(command)
        else:
            target = path.parent if path.is_file() else path
            subprocess.Popen(["xdg-open", str(target)])
    except OSError as exc:
        raise ApiError(
            500, "REVEAL_FAILED", f"Der Ordner konnte nicht geöffnet werden: {exc}"
        ) from exc


class AppState:
    """Shared state for the single-user local server."""

    def __init__(self, settings: SettingsStore, token: str) -> None:
        self.settings = settings
        self.token = token
        self.server: StudioHTTPServer | None = None
        self.port: int = 0
        self.database_info: dict[str, Any] | None = None
        self.last_heartbeat: float | None = None
        self.live = LiveTracker()
        self._sync_job: dict[str, Any] | None = None
        self._sync_job_lock = threading.Lock()
        self._lock = threading.RLock()

    # -- database state ---------------------------------------------------
    def _set_database_info(self, info: dict[str, Any]) -> None:
        self.database_info = info

    def _persist_db_path(self, path: str) -> None:
        try:
            self.settings.update({"dbPath": path})
        except SettingsError:
            logger.exception("Could not persist database path")

    def resolve_database(
        self, prefer_saved: bool = True
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Use the saved DB if valid, else auto-detect standard Mixxx paths."""
        with self._lock:
            saved = self.settings.get()["dbPath"]
            saved_info: dict[str, Any] | None = None
            saved_error: MixxxDatabaseError | None = None
            if saved:
                try:
                    saved_info = inspect_database(saved)
                except MixxxDatabaseError as exc:
                    saved_error = exc

            if prefer_saved and saved_info is not None:
                self._set_database_info(saved_info)
                return saved_info, []

            valid_candidates: list[dict[str, Any]] = []
            selected_info: dict[str, Any] | None = None
            for candidate in find_databases():
                try:
                    info = inspect_database(candidate.path)
                except MixxxDatabaseError as exc:
                    logger.info("Ignoring candidate %s: %s", candidate.path, exc.message)
                    continue
                valid_candidates.append(candidate.to_dict())
                if selected_info is None:
                    selected_info = info

            if selected_info is not None:
                if selected_info["path"] != saved:
                    self._persist_db_path(selected_info["path"])
                self._set_database_info(selected_info)
                return selected_info, valid_candidates

            # The saved database may live outside Mixxx's standard folders.
            if saved_info is not None:
                self._set_database_info(saved_info)
                return saved_info, []

            error_message: str | None = None
            if saved_error is not None:
                error_message = saved_error.message
            elif not saved:
                error_message = (
                    "Keine Mixxx-Datenbank gefunden. "
                    "Du kannst die Datei manuell auswählen."
                )
            info = disconnected_info(saved, error_message)
            self._set_database_info(info)
            return info, []

    def select_database(self, raw_path: str) -> dict[str, Any]:
        if not str(raw_path or "").strip():
            raise ApiError(
                400, "DB_PATH_EMPTY", "Bitte einen Pfad zur Mixxx-Datenbank angeben."
            )
        with self._lock:
            path = expand_database_path(raw_path)
            info = inspect_database(path)
            self.settings.update({"dbPath": info["path"]})
            self._set_database_info(info)
            self.live.invalidate()
            return info

    def require_database_path(self) -> str:
        with self._lock:
            info = self.database_info
            if (
                info is not None
                and info.get("connected")
                and info.get("path") == self.settings.get().get("dbPath")
            ):
                return str(info["path"])
            info, _ = self.resolve_database(prefer_saved=True)
            if not info.get("connected"):
                raise ApiError(
                    400,
                    "DB_NOT_CONNECTED",
                    info.get("error") or "Es ist keine Mixxx-Datenbank verbunden.",
                )
            return str(info["path"])

    # -- settings ---------------------------------------------------------
    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ApiError(400, "SETTINGS_INVALID", "Ungültige Einstellungen.")
        patch = dict(patch)
        if "dbPath" in patch:
            self.select_database(str(patch.get("dbPath") or ""))
            patch.pop("dbPath", None)
        if "exportPath" in patch:
            raw = str(patch.get("exportPath") or "")
            if raw.strip():
                patch["exportPath"] = str(normalize_export_path(raw))
            else:
                patch["exportPath"] = ""
        try:
            return self.settings.update(patch)
        except SettingsError as exc:
            raise ApiError(500, "SETTINGS_SAVE_FAILED", str(exc)) from exc

    # -- sync jobs and post-write refresh ---------------------------------
    def refresh_after_database_write(self) -> None:
        try:
            self.settings.reload()
        except Exception:
            logger.exception("Could not reload settings after write")
        try:
            self.resolve_database(prefer_saved=True)
        except Exception:
            logger.exception("Could not refresh database info after write")
        self.live.invalidate()

    def sync_job_status(self) -> dict[str, Any] | None:
        with self._sync_job_lock:
            if self._sync_job is None:
                return None
            return copy.deepcopy(self._sync_job)

    def start_sync_job(
        self,
        action: str,
        components: dict[str, bool] | None,
        folder: str,
    ) -> dict[str, Any]:
        if action not in {"save", "restore"}:
            raise ApiError(400, "SYNC_ACTION_INVALID", "Unbekannte Sync-Aktion.")
        selection = normalize_selection(components)
        with self._sync_job_lock:
            if self._sync_job and self._sync_job.get("state") == "running":
                raise ApiError(
                    409,
                    "SYNC_BUSY",
                    "Es läuft bereits ein Sync-Vorgang. Bitte warte, bis er fertig ist.",
                )
            job = {
                "id": uuid.uuid4().hex,
                "kind": action,
                "state": "running",
                "message": "Vorbereitung …",
                "progress": [],
                "result": None,
                "error": None,
                "createdAt": datetime.now(timezone.utc).isoformat(),
                "finishedAt": None,
            }
            self._sync_job = job

        def report(message: str) -> None:
            with self._sync_job_lock:
                current = self._sync_job
                if current is None or current.get("id") != job["id"]:
                    return
                current["message"] = message
                if not current["progress"] or current["progress"][-1] != message:
                    current["progress"].append(message)
                if len(current["progress"]) > 24:
                    current["progress"] = current["progress"][-24:]

        def work() -> None:
            try:
                db_path = self.settings.get().get("dbPath") or None
                if action == "save":
                    result = save_to_folder(
                        folder, selection, db_path=db_path, progress=report
                    )
                else:
                    result = restore_from_folder(
                        folder, selection, db_path=db_path, progress=report
                    )
                    self.refresh_after_database_write()
            except Exception as exc:
                logger.warning("Sync job %s failed: %s", action, exc)
                with self._sync_job_lock:
                    current = self._sync_job
                    if current is not None and current.get("id") == job["id"]:
                        current["state"] = "error"
                        current["error"] = str(exc) or "Der Sync-Vorgang ist fehlgeschlagen."
                        current["message"] = current["error"]
                        current["finishedAt"] = datetime.now(timezone.utc).isoformat()
            else:
                with self._sync_job_lock:
                    current = self._sync_job
                    if current is not None and current.get("id") == job["id"]:
                        current["state"] = "done"
                        current["message"] = "Fertig."
                        current["result"] = result
                        current["finishedAt"] = datetime.now(timezone.utc).isoformat()

        threading.Thread(
            target=work, name=f"mixxx-studio-sync-{action}", daemon=True
        ).start()
        return {"id": job["id"], "state": "running"}

    # -- browser heartbeat ------------------------------------------------
    def heartbeat(self) -> None:
        self.last_heartbeat = time.monotonic()

    def wait_for_fallback_browser(self, timeout: float = 300.0) -> None:
        """Keep the server alive until a normal browser tab stops heartbeating."""
        started = time.monotonic()
        while self.last_heartbeat is None and time.monotonic() - started < timeout:
            time.sleep(0.5)
        while True:
            heartbeat = self.last_heartbeat
            if heartbeat is None or time.monotonic() - heartbeat > timeout:
                return
            time.sleep(1.0)


class StudioHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        app: AppState,
    ) -> None:
        self.app = app
        super().__init__(server_address, handler)


class MixxxRequestHandler(BaseHTTPRequestHandler):
    server_version = f"Toolbox4Mixxx/{__version__}"
    protocol_version = "HTTP/1.1"

    @property
    def app(self) -> AppState:
        return self.server.app  # type: ignore[attr-defined]

    # -- infrastructure ---------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:
        logger.debug("%s - %s", self.address_string(), fmt % args)

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_binary(
        self,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers()
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_not_modified(self, etag: str, cache_control: str) -> None:
        self.send_response(304)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", cache_control)
        self._send_security_headers()
        self.end_headers()

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)

    def _validate_host(self) -> None:
        host = (self.headers.get("Host") or "").strip().lower()
        port = self.server.server_address[1]
        allowed = {
            f"127.0.0.1:{port}",
            f"localhost:{port}",
        }
        if host not in allowed:
            raise ApiError(403, "HOST_FORBIDDEN", "Ungültiger Host-Header.")

    def _validate_origin(self) -> None:
        origin = self.headers.get("Origin")
        if not origin:
            return
        port = self.server.server_address[1]
        allowed = {
            f"http://127.0.0.1:{port}",
            f"http://localhost:{port}",
        }
        if origin not in allowed:
            raise ApiError(403, "ORIGIN_FORBIDDEN", "Ungültiger Origin-Header.")

    def _require_token(self, *, allow_query: bool = False) -> None:
        supplied = self.headers.get("X-Mixxx-Studio-Token", "")
        if not supplied and allow_query:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            values = query.get("token") or []
            supplied = values[0] if values else ""
        if not supplied or not hmac.compare_digest(supplied, self.app.token):
            raise ApiError(401, "UNAUTHORIZED", "Ungültige App-Sitzung.")

    def _read_json(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length or "0")
        except ValueError as exc:
            raise ApiError(400, "INVALID_REQUEST", "Ungültiger Content-Length.") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", "Die Anfrage ist zu groß.")
        body = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ApiError(400, "INVALID_JSON", "Ungültige JSON-Anfrage.") from exc
        if not isinstance(data, dict):
            raise ApiError(400, "INVALID_JSON", "Ungültige JSON-Anfrage.")
        return data

    def _error_response(self, exc: Exception) -> None:
        if isinstance(exc, ApiError):
            self._send_json(exc.status, {"error": exc.message, "code": exc.code})
        elif isinstance(exc, MixxxDatabaseError):
            logger.warning("Database error: %s", exc.message)
            self._send_json(400, {"error": exc.message, "code": exc.code})
        elif isinstance(exc, ExportError):
            logger.warning("Export error: %s", exc)
            self._send_json(400, {"error": str(exc), "code": "EXPORT_FAILED"})
        elif isinstance(exc, SettingsError):
            logger.warning("Settings error: %s", exc)
            self._send_json(500, {"error": str(exc), "code": "SETTINGS_SAVE_FAILED"})
        elif isinstance(exc, SyncError):
            logger.warning("Sync error: %s", exc)
            self._send_json(400, {"error": str(exc), "code": "SYNC_FAILED"})
        elif isinstance(exc, RekordboxImportError):
            logger.warning("Rekordbox import error: %s", exc)
            self._send_json(
                400, {"error": str(exc), "code": "REKORDBOX_IMPORT_FAILED"}
            )
        elif isinstance(exc, MaintenanceError):
            logger.warning("Maintenance error: %s", exc)
            self._send_json(400, {"error": str(exc), "code": "MAINTENANCE_FAILED"})
        elif isinstance(exc, GenreError):
            logger.warning("Genre error: %s", exc)
            self._send_json(400, {"error": str(exc), "code": "GENRE_FAILED"})
        elif isinstance(exc, M3uSyncError):
            logger.warning("M3U sync error: %s", exc)
            self._send_json(400, {"error": str(exc), "code": "M3U_SYNC_FAILED"})
        elif isinstance(exc, StartupError):
            logger.warning("Startup sync error: %s", exc)
            self._send_json(400, {"error": str(exc), "code": "STARTUP_SYNC_FAILED"})
        else:
            logger.exception("Unhandled API error")
            self._send_json(
                500,
                {
                    "error": "Ein unerwarteter Fehler ist aufgetreten. Details stehen im Log.",
                    "code": "INTERNAL_ERROR",
                },
            )

    # -- HTTP verbs -------------------------------------------------------
    def do_GET(self) -> None:
        try:
            self._validate_host()
            path = urllib.parse.urlsplit(self.path).path
            if path == "/api/health":
                self._send_json(
                    200,
                    {"status": "ok", "name": APP_NAME, "version": __version__},
                )
                return
            if path.startswith("/api/"):
                self._validate_origin()
                self._require_token(allow_query=path == "/api/cover")
                self._api_get(path)
                return
            self._serve_static(path, include_body=True)
        except Exception as exc:
            self._error_response(exc)

    def do_HEAD(self) -> None:
        try:
            self._validate_host()
            path = urllib.parse.urlsplit(self.path).path
            if path.startswith("/api/"):
                if path != "/api/cover":
                    raise ApiError(405, "METHOD_NOT_ALLOWED", "Methode nicht erlaubt.")
                self._validate_origin()
                self._require_token(allow_query=True)
                self._api_get(path)
                return
            self._serve_static(path, include_body=False)
        except Exception as exc:
            self._error_response(exc)

    def do_POST(self) -> None:
        try:
            self._validate_host()
            path = urllib.parse.urlsplit(self.path).path
            if not path.startswith("/api/"):
                raise ApiError(404, "NOT_FOUND", "Nicht gefunden.")
            self._validate_origin()
            self._require_token()
            self._api_post(path)
        except Exception as exc:
            self._error_response(exc)

    def do_PATCH(self) -> None:
        try:
            self._validate_host()
            path = urllib.parse.urlsplit(self.path).path
            if path != "/api/settings":
                raise ApiError(404, "NOT_FOUND", "Nicht gefunden.")
            self._validate_origin()
            self._require_token()
            self._api_patch(path)
        except Exception as exc:
            self._error_response(exc)

    # -- API --------------------------------------------------------------
    def _genre_config(self) -> dict[str, Any]:
        settings = self.app.settings.get()
        config = settings.get("genreSettings")
        if not isinstance(config, dict):
            config = {"initialized": False, "mainGenres": [], "parents": {}}
        if not config.get("initialized"):
            db_path = self.app.require_database_path()
            seeded = seeded_genre_config(db_path, config)
            if seeded.get("initialized"):
                try:
                    updated = self.app.settings.update(
                        {"genreSettings": seeded}
                    )
                    config = updated.get("genreSettings") or seeded
                except SettingsError:
                    logger.exception("Could not persist initial main genres")
                    config = seeded
        return config

    def _genre_payload(self) -> dict[str, Any]:
        db_path = self.app.require_database_path()
        config = self._genre_config()
        payload = inspect_genres(db_path, config)
        payload["mixxxRunning"] = is_mixxx_running()
        payload["genreSettings"] = config
        return payload

    def _api_get(self, path: str) -> None:
        if path == "/api/bootstrap":
            info, _ = self.app.resolve_database(prefer_saved=True)
            settings = self.app.settings.get()
            self._send_json(
                200,
                {
                    "app": {
                        "name": APP_NAME,
                        "version": __version__,
                        "platform": sys.platform,
                        "configDir": str(config_dir()),
                        "settingsFile": str(self.app.settings.path),
                    },
                    "settings": settings,
                    "database": info,
                },
            )
        elif path == "/api/library/summary":
            db_path = self.app.require_database_path()
            config = self._genre_config()
            summary = library_summary(db_path, config.get("mainGenres") or [])
            self._send_json(200, {"summary": summary})
        elif path == "/api/dashboard":
            db_path = self.app.require_database_path()
            settings = self.app.settings.get()
            config = self._genre_config()
            main_genres = config.get("mainGenres") or []
            summary = library_summary(db_path, main_genres)
            activity = library_activity(db_path, main_genres)
            sync = sync_status(
                normalize_selection(settings.get("syncComponents")),
                str(settings.get("syncFolder") or ""),
                settings.get("dbPath") or None,
            )
            live = self.app.live.read(db_path)
            genres = None
            if (settings.get("features") or {}).get("genres"):
                genre_payload = inspect_genres(db_path, config)
                genres = {
                    "summary": genre_payload["summary"],
                    "mainGenres": config.get("mainGenres") or [],
                    "assignCrate": genre_payload["assignCrate"],
                }
            maintenance = None
            if (settings.get("features") or {}).get("library"):
                try:
                    maintenance = preview_maintenance(db_path, None)
                except Exception:
                    logger.exception("Could not build maintenance dashboard preview")
            self._send_json(
                200,
                {
                    "library": summary,
                    "playcount": {"summary": activity["summary"]},
                    "live": live,
                    "sync": sync,
                    "genres": genres,
                    "maintenance": maintenance,
                },
            )
        elif path == "/api/genres":
            self._send_json(200, self._genre_payload())
        elif path == "/api/genres/songs":
            db_path = self.app.require_database_path()
            query = urllib.parse.parse_qs(
                urllib.parse.urlsplit(self.path).query,
                keep_blank_values=True,
            )
            scope = (query.get("scope") or [""])[0]
            search = (query.get("search") or [""])[0]
            if scope == "assign":
                payload = list_assign_crate_songs(
                    db_path, search, self._genre_config()
                )
            else:
                genre = (
                    (query.get("genre") or [""])[0]
                    if "genre" in query
                    else None
                )
                payload = list_genre_songs(db_path, genre, search)
            self._send_json(200, payload)
        elif path == "/api/m3u":
            db_path = self.app.require_database_path()
            settings = self.app.settings.get()
            preview = preview_m3u_sync(
                db_path,
                str(settings.get("m3uSyncFolder") or ""),
                settings.get("m3uPlaylists") or {},
            )
            preview["mixxxRunning"] = is_mixxx_running()
            self._send_json(200, preview)
        elif path == "/api/cover":
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            raw_id = (query.get("id") or [""])[0]
            try:
                track_id = int(raw_id)
            except (TypeError, ValueError) as exc:
                raise ApiError(
                    400, "INVALID_TRACK_ID", "Ungültige Track-ID."
                ) from exc
            if track_id <= 0:
                raise ApiError(400, "INVALID_TRACK_ID", "Ungültige Track-ID.")
            cover = get_cover_art(self.app.require_database_path(), track_id)
            if cover is None:
                raise ApiError(404, "COVER_NOT_FOUND", "Track nicht gefunden.")
            cache_control = "private, max-age=300"
            if self.headers.get("If-None-Match", "").strip() == cover.etag:
                self._send_not_modified(cover.etag, cache_control)
                return
            self._send_binary(
                cover.data,
                cover.content_type,
                {"Cache-Control": cache_control, "ETag": cover.etag},
            )
        elif path == "/api/insights":
            db_path = self.app.require_database_path()
            config = self._genre_config()
            main_genres = config.get("mainGenres") or []
            self._send_json(
                200,
                {
                    "library": library_summary(db_path, main_genres),
                    "playcount": library_activity(db_path, main_genres),
                    "genreSettings": config,
                },
            )
        elif path == "/api/live":
            db_path = self.app.require_database_path()
            self._send_json(200, self.app.live.read(db_path))
        elif path == "/api/sync/status":
            settings = self.app.settings.get()
            status = sync_status(
                normalize_selection(settings.get("syncComponents")),
                str(settings.get("syncFolder") or ""),
                settings.get("dbPath") or None,
            )
            self._send_json(200, status)
        elif path == "/api/sync/job":
            self._send_json(200, {"job": self.app.sync_job_status()})
        elif path == "/api/maintenance":
            db_path = self.app.require_database_path()
            preview = preview_maintenance(db_path, None)
            preview["mixxxRunning"] = is_mixxx_running()
            self._send_json(200, preview)
        else:
            raise ApiError(404, "NOT_FOUND", "Nicht gefunden.")

    def _api_post(self, path: str) -> None:
        if path == "/api/database/detect":
            info, candidates = self.app.resolve_database(prefer_saved=False)
            self._send_json(
                200,
                {
                    "database": info,
                    "candidates": candidates,
                    "settings": self.app.settings.get(),
                },
            )
        elif path == "/api/database/select":
            body = self._read_json()
            info = self.app.select_database(str(body.get("path") or ""))
            self._send_json(
                200, {"database": info, "settings": self.app.settings.get()}
            )
        elif path == "/api/database/browse":
            initial = self.app.settings.get().get("dbPath") or ""
            selected = run_native_dialog(
                "open-db", "Mixxx-Datenbank auswählen", initial
            )
            if not selected:
                self._send_json(200, {"cancelled": True})
                return
            info = self.app.select_database(selected)
            self._send_json(
                200,
                {
                    "cancelled": False,
                    "database": info,
                    "settings": self.app.settings.get(),
                },
            )
        elif path == "/api/export":
            body = self._read_json()
            db_path = self.app.require_database_path()
            current_settings = self.app.settings.get()
            raw_path = str(body.get("path") or current_settings.get("exportPath") or "")
            if not raw_path.strip():
                raise ApiError(
                    400,
                    "EXPORT_PATH_EMPTY",
                    "Bitte einen Zielpfad für die XML-Datei angeben.",
                )
            output_path = normalize_export_path(raw_path)
            option_source = body.get("options")
            if not isinstance(option_source, dict):
                option_source = current_settings.get("exportOptions")
            options = ExportOptions.from_mapping(option_source)
            result = export_rekordbox(db_path, output_path, options)
            try:
                self.app.settings.update(
                    {
                        "exportPath": str(output_path),
                        "exportOptions": options.to_dict(),
                    }
                )
            except SettingsError:
                logger.exception("Could not persist export settings")
            self._send_json(200, {"export": result.to_dict()})
        elif path == "/api/dialogs/export-path":
            body = self._read_json()
            current = str(
                body.get("path") or self.app.settings.get().get("exportPath") or ""
            )
            normalized = normalize_export_path(current) if current.strip() else Path()
            initial = str(normalized) if normalized else str(documents_dir())
            selected = run_native_dialog(
                "save-xml",
                "Rekordbox-XML speichern unter",
                initial,
                initial.name if normalized and normalized.name else "rekordbox.xml",
            )
            if not selected:
                self._send_json(200, {"cancelled": True})
                return
            selected_path = normalize_export_path(selected)
            self._send_json(200, {"cancelled": False, "path": str(selected_path)})
        elif path == "/api/path/reveal":
            body = self._read_json()
            reveal_path(str(body.get("path") or ""))
            self._send_json(200, {"ok": True})
        elif path == "/api/dialogs/sync-folder":
            body = self._read_json()
            initial = str(
                body.get("path")
                or self.app.settings.get().get("syncFolder")
                or documents_dir()
            )
            selected = run_native_dialog(
                "choose-dir", "Sync-Ordner auswählen", initial
            )
            if not selected:
                self._send_json(200, {"cancelled": True})
                return
            self._send_json(
                200,
                {
                    "cancelled": False,
                    "path": str(Path(selected).expanduser().resolve(strict=False)),
                },
            )
        elif path == "/api/dialogs/m3u-folder":
            body = self._read_json()
            initial = str(
                body.get("path")
                or self.app.settings.get().get("m3uSyncFolder")
                or documents_dir()
            )
            selected = run_native_dialog(
                "choose-dir", "M3U-Ordner auswählen", initial
            )
            if not selected:
                self._send_json(200, {"cancelled": True})
                return
            self._send_json(
                200,
                {
                    "cancelled": False,
                    "path": str(Path(selected).expanduser().resolve(strict=False)),
                },
            )
        elif path == "/api/dialogs/rekordbox-xml":
            body = self._read_json()
            initial = str(
                body.get("path")
                or self.app.settings.get().get("rekordboxImportPath")
                or documents_dir()
            )
            selected = run_native_dialog(
                "open-xml", "Rekordbox-XML auswählen", initial
            )
            if not selected:
                self._send_json(200, {"cancelled": True})
                return
            selected_path = normalize_import_path(selected)
            try:
                self.app.settings.update(
                    {"rekordboxImportPath": str(selected_path)}
                )
            except SettingsError:
                logger.exception("Could not persist Rekordbox import path")
            self._send_json(
                200, {"cancelled": False, "path": str(selected_path)}
            )
        elif path == "/api/genres/apply":
            body = self._read_json()
            db_path = self.app.require_database_path()
            config = self._genre_config()
            if body.get("confirm") is True:
                result = apply_genre_sync(db_path, config)
                self.app.refresh_after_database_write()
                self._send_json(
                    200, {"result": result, "genres": self._genre_payload()}
                )
            else:
                preview = preview_genre_sync(db_path, config)
                preview["mixxxRunning"] = is_mixxx_running()
                self._send_json(200, {"preview": preview})
        elif path == "/api/genres/refresh-main":
            db_path = self.app.require_database_path()
            current = self._genre_config()
            refreshed = seeded_genre_config(db_path, current)
            if not refreshed.get("initialized"):
                raise ApiError(
                    400,
                    "NO_GENRES",
                    "Es wurden keine Genres in der Bibliothek gefunden.",
                )
            updated = self.app.settings.update({"genreSettings": refreshed})
            self._send_json(
                200,
                {
                    "genreSettings": updated.get("genreSettings") or refreshed,
                    "genres": self._genre_payload(),
                },
            )
        elif path == "/api/genres/rename":
            body = self._read_json()
            if body.get("confirm") is not True:
                raise ApiError(
                    400,
                    "CONFIRMATION_REQUIRED",
                    "Genre-Umbenennung muss bestätigt werden.",
                )
            old_name = str(body.get("old") or "")
            new_name = str(body.get("new") or "")
            result = rename_genre(
                self.app.require_database_path(), old_name, new_name
            )
            settings = self.app.settings.get()
            config = settings.get("genreSettings") or {}
            old_key = old_name.strip().casefold()
            main_genres = []
            seen: set[str] = set()
            for genre in config.get("mainGenres") or []:
                value = result["new"] if str(genre).casefold() == old_key else str(genre)
                if value.casefold() not in seen:
                    seen.add(value.casefold())
                    main_genres.append(value)
            parents: dict[str, str] = {}
            for child, parent in (config.get("parents") or {}).items():
                child_value = (
                    result["new"] if str(child).casefold() == old_key else str(child)
                )
                parent_value = (
                    result["new"] if str(parent).casefold() == old_key else str(parent)
                )
                parents[child_value] = parent_value
            genre_config = {
                **config,
                "initialized": True,
                "mainGenres": main_genres,
                "parents": parents,
            }
            self.app.settings.update({"genreSettings": genre_config})
            self.app.refresh_after_database_write()
            self._send_json(
                200,
                {
                    "result": result,
                    "genreSettings": genre_config,
                    "genres": self._genre_payload(),
                },
            )
        elif path == "/api/m3u/apply":
            body = self._read_json()
            if body.get("confirm") is not True:
                raise ApiError(
                    400,
                    "CONFIRMATION_REQUIRED",
                    "Bitte den M3U-Sync zuerst bestätigen.",
                )
            db_path = self.app.require_database_path()
            settings = self.app.settings.get()
            folder = str(settings.get("m3uSyncFolder") or "").strip()
            result = apply_m3u_sync(
                db_path, folder, settings.get("m3uPlaylists") or {}
            )
            updated_mappings = result.get("mappings")
            if isinstance(updated_mappings, dict):
                self.app.settings.update({"m3uPlaylists": updated_mappings})
            self.app.refresh_after_database_write()
            fresh = preview_m3u_sync(
                db_path,
                folder,
                updated_mappings
                if isinstance(updated_mappings, dict)
                else (settings.get("m3uPlaylists") or {}),
            )
            fresh["mixxxRunning"] = is_mixxx_running()
            self._send_json(200, {"result": result, "m3u": fresh})
        elif path == "/api/startup/preview":
            body = self._read_json() if (self.headers.get("Content-Length") or "0") != "0" else {}
            db_path = self.app.require_database_path()
            self._genre_config()
            preview = preview_startup(db_path, self.app.settings.get())
            preview["mixxxRunning"] = is_mixxx_running()
            self._send_json(200, preview)
        elif path == "/api/startup/run":
            body = self._read_json()
            if body.get("confirm") is not True:
                raise ApiError(
                    400,
                    "CONFIRMATION_REQUIRED",
                    "Bitte den Startup-Sync zuerst bestätigen.",
                )
            db_path = self.app.require_database_path()
            self._genre_config()
            settings = self.app.settings.get()

            def save_m3u_mappings(new_mappings: dict[str, Any]) -> None:
                try:
                    self.app.settings.update({"m3uPlaylists": new_mappings})
                except SettingsError as exc:
                    raise StartupError(str(exc)) from exc

            def after_restore() -> None:
                self.app.refresh_after_database_write()

            try:
                result = run_startup(
                    db_path,
                    settings,
                    save_m3u_mappings=save_m3u_mappings,
                    after_restore=after_restore,
                )
            finally:
                self.app.refresh_after_database_write()
            self._send_json(200, {"result": result})
        elif path == "/api/sync/preview":
            body = self._read_json()
            action = str(body.get("action") or "")
            if action not in {"save", "restore"}:
                raise ApiError(400, "SYNC_ACTION_INVALID", "Unbekannte Sync-Aktion.")
            settings = self.app.settings.get()
            raw_components = body.get("components")
            selection = normalize_selection(
                raw_components if isinstance(raw_components, dict) else settings.get("syncComponents")
            )
            folder = str(
                body.get("folder")
                if "folder" in body
                else (settings.get("syncFolder") or "")
            ).strip()
            if not folder:
                raise ApiError(
                    400, "SYNC_FOLDER_EMPTY", "Bitte einen Sync-Ordner auswählen."
                )
            if action == "save":
                result = preview_save(
                    folder, selection, settings.get("dbPath") or None
                )
            else:
                result = preview_restore(
                    folder, selection, settings.get("dbPath") or None
                )
            self._send_json(200, result)
        elif path == "/api/sync/start":
            body = self._read_json()
            if body.get("confirm") is not True:
                raise ApiError(
                    400,
                    "CONFIRMATION_REQUIRED",
                    "Bitte den Sync-Vorgang zuerst bestätigen.",
                )
            action = str(body.get("action") or "")
            if action not in {"save", "restore"}:
                raise ApiError(400, "SYNC_ACTION_INVALID", "Unbekannte Sync-Aktion.")
            settings = self.app.settings.get()
            raw_components = body.get("components")
            selection = normalize_selection(
                raw_components if isinstance(raw_components, dict) else settings.get("syncComponents")
            )
            folder = str(
                body.get("folder")
                if "folder" in body
                else (settings.get("syncFolder") or "")
            ).strip()
            if not folder:
                raise ApiError(
                    400, "SYNC_FOLDER_EMPTY", "Bitte einen Sync-Ordner auswählen."
                )
            started = self.app.start_sync_job(action, selection, folder)
            self._send_json(202, {"job": started})
        elif path == "/api/rekordbox/preview":
            body = self._read_json()
            db_path = self.app.require_database_path()
            raw_xml = str(
                body.get("path")
                or self.app.settings.get().get("rekordboxImportPath")
                or ""
            ).strip()
            if not raw_xml:
                raise ApiError(
                    400,
                    "REKORDBOX_PATH_EMPTY",
                    "Bitte eine Rekordbox-XML auswählen.",
                )
            xml_path = normalize_import_path(raw_xml)
            preview = preview_import(db_path, xml_path)
            try:
                self.app.settings.update(
                    {"rekordboxImportPath": str(xml_path)}
                )
            except SettingsError:
                logger.exception("Could not persist Rekordbox import path")
            self._send_json(200, preview)
        elif path == "/api/rekordbox/apply":
            body = self._read_json()
            if body.get("confirm") is not True:
                raise ApiError(
                    400,
                    "CONFIRMATION_REQUIRED",
                    "Bitte den Rekordbox-Import zuerst bestätigen.",
                )
            db_path = self.app.require_database_path()
            raw_xml = str(
                body.get("path")
                or self.app.settings.get().get("rekordboxImportPath")
                or ""
            ).strip()
            if not raw_xml:
                raise ApiError(
                    400,
                    "REKORDBOX_PATH_EMPTY",
                    "Bitte eine Rekordbox-XML auswählen.",
                )
            xml_path = normalize_import_path(raw_xml)
            result = apply_import(db_path, xml_path)
            try:
                self.app.settings.update(
                    {"rekordboxImportPath": str(xml_path)}
                )
            except SettingsError:
                logger.exception("Could not persist Rekordbox import path")
            self.app.refresh_after_database_write()
            self._send_json(200, result)
        elif path == "/api/maintenance/apply":
            body = self._read_json()
            if body.get("confirm") is not True:
                raise ApiError(
                    400,
                    "CONFIRMATION_REQUIRED",
                    "Bitte die Pflegeaktionen zuerst bestätigen.",
                )
            db_path = self.app.require_database_path()
            result = apply_maintenance(db_path, body.get("actions"))
            self.app.refresh_after_database_write()
            self._send_json(200, result)
        elif path == "/api/heartbeat":
            self.app.heartbeat()
            self._send_json(200, {"ok": True})
        else:
            raise ApiError(404, "NOT_FOUND", "Nicht gefunden.")

    def _api_patch(self, path: str) -> None:
        if path != "/api/settings":
            raise ApiError(404, "NOT_FOUND", "Nicht gefunden.")
        body = self._read_json()
        settings = self.app.update_settings(body)
        self._send_json(200, {"settings": settings})

    # -- static files -----------------------------------------------------
    def _resolve_static(self, url_path: str) -> tuple[Path, str] | None:
        if url_path in ("", "/", "/index.html"):
            target = WEB_DIR / "index.html"
        elif url_path == "/favicon.ico":
            target = WEB_DIR / "assets" / "favicon.ico"
        elif url_path.startswith("/assets/"):
            relative = urllib.parse.unquote(url_path[len("/assets/") :])
            assets_root = (WEB_DIR / "assets").resolve()
            target = (assets_root / relative).resolve()
            try:
                target.relative_to(assets_root)
            except ValueError:
                return None
        else:
            return None
        if not target.is_file():
            return None
        try:
            content = target.read_bytes()
        except OSError:
            return None
        mime = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        return target, mime

    def _serve_static(self, url_path: str, include_body: bool = True) -> None:
        resolved = self._resolve_static(url_path)
        if resolved is None:
            body = b"Not found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._send_security_headers()
            self.end_headers()
            if include_body and self.command != "HEAD":
                self.wfile.write(body)
            return
        target, mime = resolved
        try:
            content = target.read_bytes()
        except OSError:
            content = b""
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.end_headers()
        if include_body and self.command != "HEAD":
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError):
                pass


def create_server(
    app: AppState, host: str = "127.0.0.1", port: int = 0
) -> StudioHTTPServer:
    httpd = StudioHTTPServer((host, port), MixxxRequestHandler, app)
    app.server = httpd
    app.port = int(httpd.server_address[1])
    return httpd


def start_server_thread(httpd: StudioHTTPServer) -> threading.Thread:
    thread = threading.Thread(
        target=httpd.serve_forever,
        name="mixxx-studio-http",
        daemon=True,
    )
    thread.start()
    return thread


def configure_logging(write_file: bool = True) -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s",
        "%Y-%m-%d %H:%M:%S",
    )

    if write_file and not any(
        getattr(handler, "_mixxx_studio_file", False)
        for handler in root.handlers
    ):
        try:
            directory = logs_dir()
            directory.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                directory / "app.log",
                maxBytes=1_000_000,
                backupCount=2,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            file_handler._mixxx_studio_file = True  # type: ignore[attr-defined]
            root.addHandler(file_handler)
        except OSError:
            pass

    if not any(
        getattr(handler, "_mixxx_studio_console", False) for handler in root.handlers
    ):
        try:
            if sys.stderr is not None:
                console = logging.StreamHandler(sys.stderr)
                console.setFormatter(formatter)
                console._mixxx_studio_console = True  # type: ignore[attr-defined]
                root.addHandler(console)
        except Exception:
            pass


def run_app(
    settings: SettingsStore,
    token: str,
    port: int = 0,
    no_browser: bool = False,
    initial_db: str | None = None,
) -> int:
    """Run the server for a browser session and return a process exit code."""
    app = AppState(settings, token)
    if initial_db:
        app.select_database(initial_db)

    httpd = create_server(app, port=port)
    thread = start_server_thread(httpd)
    url = f"http://127.0.0.1:{app.port}/?token={urllib.parse.quote(token)}"
    logger.info("Toolbox4Mixxx %s listening on 127.0.0.1:%s", __version__, app.port)
    if no_browser:
        if sys.stdout is not None:
            print(url, flush=True)
        try:
            while thread.is_alive():
                thread.join(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            httpd.shutdown()
            httpd.server_close()
        return 0

    try:
        profile_dir = _create_browser_profile_dir()
    except OSError as exc:
        logger.exception("Could not create browser profile: %s", exc)
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass
        return 1

    session: BrowserSession = launch_browser(url, profile_dir)
    exit_code = 0
    try:
        if session.mode == "app" and session.process is not None:
            try:
                session.process.wait()
            except KeyboardInterrupt:
                pass
        elif session.mode == "fallback":
            logger.info(
                "Running with the default browser; server stops after the tab is closed."
            )
            app.wait_for_fallback_browser()
        else:
            logger.error("Toolbox4Mixxx could not open a browser.")
            exit_code = 1
    finally:
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass
        shutil.rmtree(profile_dir, ignore_errors=True)
        if session.process is not None and session.process.poll() is None:
            try:
                session.process.terminate()
            except OSError:
                pass
    return exit_code


def _create_browser_profile_dir() -> Path:
    """Create a unique browser profile directory.

    Windows uses the OS temp directory; if it is not writable (for example in
    a strict sandbox) we fall back to the app's per-user config directory.
    """
    candidates = [Path(tempfile.gettempdir()), config_dir() / "browser-profiles"]
    last_error: OSError | None = None
    for base in candidates:
        try:
            base.mkdir(parents=True, exist_ok=True)
            profile = base / f"mixxx-studio-{secrets.token_hex(6)}"
            mode = 0o777 if sys.platform == "win32" else 0o700
            profile.mkdir(mode=mode)
            return profile
        except OSError as exc:
            last_error = exc
            continue
    raise OSError(f"Browser profile could not be created: {last_error}")


def generate_token() -> str:
    return secrets.token_urlsafe(32)
