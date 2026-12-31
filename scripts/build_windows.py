"""Build the portable Windows folder and ZIP for Toolbox4Mixxx.

This bundles a slim copy of a local CPython installation plus the application
and a tiny launcher EXE. Run it on Windows with any Python 3.11+; the target
runtime is supplied explicitly with ``--python-runtime`` or the environment
variable ``MIXXX_STUDIO_PYTHON_RUNTIME``.

Example:
    python scripts/build_windows.py \
        --python-runtime C:\\path\\to\\python
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mixxx_studio import __version__ as VERSION

APP_PACKAGE = ROOT / "mixxx_studio"
DIST_ROOT = ROOT / "dist"
DIST_NAME = "Toolbox4Mixxx"

EXCLUDED_LIB_NAMES = {
    "site-packages",
    "__pycache__",
    "idlelib",
    "ensurepip",
    "lib2to3",
    "turtledemo",
    "pydoc_data",
    "test",
    "tests",
    "venv",
    "msilib",
    "tkinter/test",
}

RUNTIME_ROOT_FILES = [
    "python.exe",
    "pythonw.exe",
    "python3.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "LICENSE.txt",
]


def _runtime_files(python_runtime: Path) -> list[str]:
    version_dlls = sorted(
        path.name for path in python_runtime.glob("python3*.dll") if path.is_file()
    )
    if not version_dlls:
        raise SystemExit(
            f"Keine python3*.dll in der Python-Laufzeit gefunden: {python_runtime}"
        )
    return RUNTIME_ROOT_FILES + version_dlls


def _ignore_pycache(_directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name == "__pycache__" or name.endswith(".pyc") or name.endswith(".pyo")
    }


def _ignore_lib(_directory: str, names: list[str]) -> set[str]:
    ignored = _ignore_pycache(_directory, names)
    ignored.update(name for name in names if name in EXCLUDED_LIB_NAMES)
    return ignored


def _ignore_tcl(_directory: str, names: list[str]) -> set[str]:
    # Tcl's timezone database is hundreds of small files and is not used by the
    # app; Tk only needs its dialogs.
    ignored = _ignore_pycache(_directory, names)
    if "tzdata" in names:
        ignored.add("tzdata")
    return ignored


def _copy_tree(source: Path, destination: Path, ignore) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=ignore)


def _find_csc() -> Path:
    candidates = [
        Path(os.environ.get("WINDIR", r"C:\Windows"))
        / "Microsoft.NET"
        / "Framework64"
        / "v4.0.30319"
        / "csc.exe",
        Path(os.environ.get("WINDIR", r"C:\Windows"))
        / "Microsoft.NET"
        / "Framework"
        / "v4.0.30319"
        / "csc.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit("csc.exe (.NET Framework 4.x) wurde nicht gefunden.")


def _compile_launcher(output: Path, icon: Path) -> None:
    compiler = _find_csc()
    command = [
        str(compiler),
        "/nologo",
        "/target:winexe",
        "/platform:anycpu",
        "/optimize+",
        f"/out:{output}",
        f"/win32icon:{icon}",
        "/reference:System.Windows.Forms.dll",
        "/reference:System.dll",
        str(ROOT / "tools" / "launcher.cs"),
    ]
    completed = None
    for attempt in range(6):
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode == 0:
            return
        if attempt < 5:
            time.sleep(0.5)
    assert completed is not None
    raise SystemExit(
        "Launcher konnte nicht kompiliert werden:\n"
        + (completed.stdout or "")
        + (completed.stderr or "")
    )


def build(python_runtime: Path) -> None:
    if sys.platform != "win32":
        raise SystemExit("Der Windows-Build kann nur unter Windows erstellt werden.")
    if not python_runtime.is_dir():
        raise SystemExit(f"Python-Laufzeit nicht gefunden: {python_runtime}")
    runtime_files = _runtime_files(python_runtime)
    for name in runtime_files:
        if name != "LICENSE.txt" and not (python_runtime / name).is_file():
            raise SystemExit(f"Pflichtdatei fehlt in der Python-Laufzeit: {name}")

    icon = ROOT / "build" / "app.ico"
    if not icon.is_file():
        icon = APP_PACKAGE / "web" / "assets" / "favicon.ico"
    if not icon.is_file():
        raise SystemExit("Kein App-Icon gefunden (build/app.ico oder favicon.ico).")

    DIST_ROOT.mkdir(parents=True, exist_ok=True)
    target = DIST_ROOT / DIST_NAME
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)

    runtime_target = target / "runtime"
    runtime_target.mkdir()
    for name in runtime_files:
        source = python_runtime / name
        if source.is_file():
            shutil.copy2(source, runtime_target / name)

    # The Tk file dialogs load these VC runtime files on some Windows builds.
    for name in ("msvcp140.dll",):
        source = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / name
        if source.is_file():
            shutil.copy2(source, runtime_target / name)

    _copy_tree(python_runtime / "DLLs", runtime_target / "DLLs", _ignore_pycache)
    _copy_tree(python_runtime / "Lib", runtime_target / "Lib", _ignore_lib)
    _copy_tree(python_runtime / "tcl", runtime_target / "tcl", _ignore_tcl)
    (runtime_target / "Lib" / "site-packages").mkdir(exist_ok=True)

    app_target = target / "app"
    app_target.mkdir()
    _copy_tree(APP_PACKAGE, app_target / "mixxx_studio", _ignore_pycache)

    for name in (
        "README.md",
        "DISCLAIMER.md",
        "LICENSE",
        "THIRD_PARTY_NOTICES.md",
    ):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, target / name)
    if (ROOT / "docs").is_dir():
        shutil.copytree(ROOT / "docs", target / "docs", dirs_exist_ok=True)

    (target / "Start Toolbox4Mixxx.cmd").write_text(
        "@echo off\r\n"
        "cd /d \"%~dp0app\"\r\n"
        "start \"\" \"%~dp0runtime\\pythonw.exe\" -m mixxx_studio\r\n",
        encoding="utf-8",
    )

    _compile_launcher(target / "Toolbox4Mixxx.exe", icon)

    archive = DIST_ROOT / f"{DIST_NAME}-{VERSION}-windows-x64"
    archive_file = Path(str(archive) + ".zip")
    if archive_file.exists():
        archive_file.unlink()
    shutil.make_archive(str(archive), "zip", root_dir=DIST_ROOT, base_dir=DIST_NAME)

    print(f"Ordner: {target}")
    print(f"ZIP:    {archive_file}")
    print(f"Größe:  {archive_file.stat().st_size / 1024 / 1024:.1f} MB")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python-runtime",
        default=os.environ.get("MIXXX_STUDIO_PYTHON_RUNTIME", ""),
        help="Pfad zu einer Python-Installation, deren Laufzeit gebündelt wird.",
    )
    args = parser.parse_args()
    if not args.python_runtime:
        raise SystemExit(
            "Bitte --python-runtime angeben oder MIXXX_STUDIO_PYTHON_RUNTIME setzen."
        )
    build(Path(args.python_runtime).expanduser().resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
