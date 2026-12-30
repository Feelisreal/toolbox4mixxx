"""Native file dialogs, run in a short-lived helper process.

Tkinter is part of Python's standard library and works on Windows, macOS and
Linux. Running the dialog in a separate process keeps Tk's main-thread
requirements out of the HTTP server.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _initial_dir(value: str | None) -> str:
    if not value:
        return ""
    path = Path(value).expanduser()
    if path.is_file():
        return str(path.parent)
    if path.is_dir():
        return str(path)
    return str(path.parent) if path.parent.exists() else ""


def run(kind: str, title: str, initial: str | None, initial_file: str | None) -> str:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        root.update()
    except tk.TclError:
        pass

    try:
        if kind == "open-db":
            selected = filedialog.askopenfilename(
                parent=root,
                title=title,
                initialdir=_initial_dir(initial),
                filetypes=[
                    ("Mixxx-Datenbank", "mixxxdb.sqlite"),
                    ("SQLite-Datenbanken", "*.sqlite *.sqlite3 *.db"),
                    ("Alle Dateien", "*.*"),
                ],
            )
        elif kind == "save-xml":
            selected = filedialog.asksaveasfilename(
                parent=root,
                title=title,
                initialdir=_initial_dir(initial),
                initialfile=initial_file or "rekordbox.xml",
                defaultextension=".xml",
                filetypes=[("Rekordbox-XML", "*.xml"), ("Alle Dateien", "*.*")],
            )
        elif kind == "open-xml":
            selected = filedialog.askopenfilename(
                parent=root,
                title=title,
                initialdir=_initial_dir(initial),
                filetypes=[
                    ("Rekordbox-XML", "*.xml"),
                    ("Alle Dateien", "*.*"),
                ],
            )
        elif kind == "choose-dir":
            selected = filedialog.askdirectory(
                parent=root,
                title=title,
                initialdir=_initial_dir(initial),
                mustexist=True,
            )
        else:
            raise ValueError(f"Unknown dialog type: {kind}")
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
    return selected or ""


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("kind", choices=["open-db", "save-xml", "open-xml", "choose-dir"])
    parser.add_argument("--title", default="Datei auswählen")
    parser.add_argument("--initial", default="")
    parser.add_argument("--initial-file", default="")
    try:
        args = parser.parse_args()
        selected = run(args.kind, args.title, args.initial, args.initial_file)
    except Exception as exc:  # printed to stderr and captured by the server
        print(f"Dialog error: {exc}", file=sys.stderr)
        return 1
    # The server reads the last stdout line; a path may itself contain newlines
    # only in pathological cases, but Tk returns a normal path.
    print(selected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
