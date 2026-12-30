"""Command-line entry point for Toolbox4Mixxx."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .database import MixxxDatabaseError
from .paths import VERSION
from .server import configure_logging, generate_token, run_app
from .settings import SettingsStore

logger = logging.getLogger(__name__)


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Port muss eine Zahl sein.") from exc
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port muss zwischen 0 und 65535 liegen.")
    return port


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="toolbox4mixxx",
        description="Toolbox4Mixxx – Bibliothek, Rekordbox, Live und Sync.",
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Nur den lokalen Server starten (für Entwicklung und Tests).",
    )
    parser.add_argument(
        "--port",
        type=_port,
        default=0,
        help="Fester lokaler Port (Standard: freier Port).",
    )
    parser.add_argument(
        "--config-dir",
        default=None,
        help="Alternatives Verzeichnis für Einstellungen und Logs.",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Mixxx-Datenbank für diese Sitzung vorauswählen.",
    )
    args = parser.parse_args(argv)

    if args.config_dir:
        config_path = Path(args.config_dir).expanduser().resolve()
        os.environ["MIXXX_STUDIO_CONFIG_DIR"] = str(config_path)

    configure_logging()
    settings = SettingsStore()
    token = os.environ.get("MIXXX_STUDIO_TOKEN") or generate_token()

    no_browser = args.no_browser or os.environ.get("MIXXX_STUDIO_NO_BROWSER") == "1"
    try:
        return run_app(
            settings,
            token,
            port=args.port,
            no_browser=no_browser,
            initial_db=args.db,
        )
    except MixxxDatabaseError as exc:
        logger.error("Database error: %s", exc.message)
        if sys.stderr is not None:
            print(exc.message, file=sys.stderr)
        return 2
    except OSError as exc:
        logger.exception("Server could not start")
        if sys.stderr is not None:
            print(f"Server konnte nicht gestartet werden: {exc}", file=sys.stderr)
        return 3
    except Exception:
        logger.exception("Toolbox4Mixxx stopped unexpectedly")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
