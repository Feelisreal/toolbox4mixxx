"""Build the isolated fixture used by the CDP browser tests.

Run from the project root:

    python tools/e2e_fixture.py

The fixture is created under ``.tmp/e2e-deep`` and contains a small Mixxx data
directory, synthetic track files, a current history playlist and a Rekordbox
XML with a few pending changes.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tests.test_tools import _mixxx_dir  # noqa: E402

ROOT = PROJECT_ROOT / ".tmp" / "e2e-deep"


def main() -> int:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ROOT.mkdir(parents=True)

    data = _mixxx_dir(ROOT)
    db = data / "mixxxdb.sqlite"
    music = ROOT / "Music"
    music.mkdir()

    connection = sqlite3.connect(db)
    try:
        rows = connection.execute(
            "SELECT l.id, tl.id, tl.location "
            "FROM library l JOIN track_locations tl ON tl.id = l.location"
        ).fetchall()
        locations: dict[int, str] = {}
        for track_id, location_id, original in rows:
            suffix = Path(str(original)).suffix or ".mp3"
            target = music / f"track-{track_id}{suffix}"
            target.write_bytes(b"RIFF" + b"0" * 5000)
            location = target.resolve().as_posix()
            locations[track_id] = location
            connection.execute(
                "UPDATE track_locations SET location = ?, filename = ?, directory = ?, filesize = ? "
                "WHERE id = ?",
                (location, target.name, target.parent.as_posix(), target.stat().st_size, location_id),
            )
        connection.execute(
            "INSERT INTO playlists (id, name, position, hidden, date_created, date_modified) "
            "VALUES (900, '2026-12-27', 900, 2, '2026-12-27 12:00:00', '2026-12-27 12:00:00')"
        )
        connection.execute(
            "INSERT INTO playlisttracks (playlist_id, track_id, position) VALUES (900, 1, 1)"
        )
        connection.commit()
    finally:
        connection.close()

    xml = ROOT / "import-rekordbox.xml"
    xml.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<DJ_PLAYLISTS Version="1.0.0">
  <PRODUCT Name="rekordbox" Version="7.1.3" Company="AlphaTheta"/>
  <COLLECTION Entries="1">
    <TRACK TrackID="1" Name="Midnight Drive" Artist="Nova" PlayCount="15"
           Rating="204" Colour="0xFF0000"
           Location="file://localhost/{locations[1]}">
      <POSITION_MARK Name="Intro" Type="0" Start="5.4" Num="0" Red="255" Green="0" Blue="0"/>
      <POSITION_MARK Name="Drop!" Type="0" Start="60.5" Num="1" Red="0" Green="170" Blue="255"/>
      <POSITION_MARK Name="Hook" Type="0" Start="90.0" Num="2" Red="255" Green="255" Blue="0"/>
    </TRACK>
  </COLLECTION>
</DJ_PLAYLISTS>
""",
        encoding="utf-8",
    )

    sync = ROOT / "Nextcloud-Sync"
    sync.mkdir()

    print(
        json.dumps(
            {
                "root": str(ROOT),
                "data": str(data),
                "config": str(ROOT / "config"),
                "liveConfig": str(ROOT / "config-live"),
                "db": str(db),
                "sync": str(sync),
                "xml": str(xml),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
