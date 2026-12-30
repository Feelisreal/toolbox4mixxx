"""One-click startup synchronization across the selected Studio tasks."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .genres import (
    GenreError,
    apply_genre_sync,
    preview_genre_sync,
)
from .m3u_sync import M3uSyncError, apply_m3u_sync, preview_m3u_sync
from .mixxx_env import is_mixxx_running, require_mixxx_closed
from .settings import STARTUP_TASK_ORDER
from .sync_service import (
    COMPONENT_DEFS,
    SyncError,
    normalize_selection,
    preview_restore,
    restore_from_folder,
)

TASK_LABELS = {
    "nextcloudLoad": "Sync-Paket laden",
    "m3uSync": "M3U-Playlists synchronisieren",
    "genreApply": "Genre-Crates synchronisieren",
}


class StartupError(RuntimeError):
    """A user-facing startup sync problem."""


def _tasks(raw: Any) -> dict[str, bool]:
    result = {task: True for task in STARTUP_TASK_ORDER}
    if isinstance(raw, dict):
        for task in STARTUP_TASK_ORDER:
            if isinstance(raw.get(task), bool):
                result[task] = raw[task]
    return result


def _feature_enabled(settings: dict[str, Any], feature: str) -> bool:
    features = settings.get("features")
    return bool(isinstance(features, dict) and features.get(feature))


def _visible_task_order(settings: dict[str, Any]) -> list[str]:
    order = ["nextcloudLoad", "m3uSync"]
    if _feature_enabled(settings, "genres"):
        order.append("genreApply")
    return order


def _effective_tasks(settings: dict[str, Any]) -> dict[str, bool]:
    tasks = _tasks(settings.get("startupTasks"))
    if not _feature_enabled(settings, "genres"):
        tasks["genreApply"] = False
    return tasks


def _step(
    task: str,
    *,
    selected: bool,
    summary: str = "",
    blocking: list[str] | None = None,
    warnings: list[str] | None = None,
    can_proceed: bool = True,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": task,
        "label": TASK_LABELS[task],
        "selected": selected,
        "summary": summary,
        "blocking": list(blocking or []),
        "warnings": list(warnings or []),
        "canProceed": can_proceed,
        "details": details or {},
    }


def _nextcloud_step(
    db_path: Path | str,
    settings: dict[str, Any],
    selected: bool,
) -> dict[str, Any]:
    if not selected:
        return _step("nextcloudLoad", selected=False, summary="Nicht ausgewählt.")
    folder = str(settings.get("syncFolder") or "").strip()
    selection = normalize_selection(settings.get("syncComponents"))
    if not folder:
        return _step(
            "nextcloudLoad",
            selected=True,
            summary="Kein Sync-Ordner eingestellt.",
            blocking=["Bitte zuerst im Sync-Bereich einen Sync-Ordner auswählen."],
            can_proceed=False,
        )
    try:
        preview = preview_restore(folder, selection, settings.get("dbPath") or None)
    except SyncError as exc:
        return _step(
            "nextcloudLoad",
            selected=True,
            summary="Paket konnte nicht geprüft werden.",
            blocking=[str(exc)],
            can_proceed=False,
        )
    bundle = preview.get("bundle") or {}
    changed = preview.get("comparison", {}).get("changedComponents", [])
    labels = [
        COMPONENT_DEFS.get(component, {}).get("label", component)
        for component in changed
    ]
    summary = (
        f"Paket {bundle.get('fileName') or 'MixxxSync.zip'} von "
        f"{bundle.get('device') or 'unbekanntem Gerät'}"
    )
    if labels:
        summary += "; lokal ersetzt: " + ", ".join(labels)
    else:
        summary += "; ausgewählte Bausteine sind lokal bereits identisch"
    return _step(
        "nextcloudLoad",
        selected=True,
        summary=summary,
        blocking=list(preview.get("blocking") or []),
        warnings=list(preview.get("warnings") or []),
        can_proceed=bool(preview.get("canProceed")),
        details={"bundle": bundle, "comparison": preview.get("comparison")},
    )


def _preview_m3u_step(
    db_path: Path | str,
    settings: dict[str, Any],
    selected: bool,
) -> dict[str, Any]:
    if not selected:
        return _step("m3uSync", selected=False, summary="Nicht ausgewählt.")
    folder = str(settings.get("m3uSyncFolder") or "").strip()
    mappings = settings.get("m3uPlaylists") or {}
    preview = preview_m3u_sync(db_path, folder, mappings)
    file_warnings: list[str] = []
    for file_plan in preview.get("files") or []:
        for message in [
            *(file_plan.get("blocking") or []),
            *(file_plan.get("warnings") or []),
        ]:
            file_warnings.append(f"{file_plan.get('fileName')}: {message}")
    return _step(
        "m3uSync",
        selected=True,
        summary=preview.get("summary") or "",
        blocking=list(preview.get("blocking") or []),
        warnings=list(preview.get("warnings") or []) + file_warnings,
        can_proceed=bool(preview.get("canProceed")),
        details=preview,
    )


def _preview_genre_step(
    db_path: Path | str,
    settings: dict[str, Any],
    selected: bool,
) -> dict[str, Any]:
    if not selected:
        return _step("genreApply", selected=False, summary="Nicht ausgewählt.")
    preview = preview_genre_sync(db_path, settings.get("genreSettings"))
    return _step(
        "genreApply",
        selected=True,
        summary=preview.get("summary") or "",
        blocking=list(preview.get("blocking") or []),
        warnings=list(preview.get("warnings") or []),
        can_proceed=bool(preview.get("canProceed")),
        details=preview,
    )


def preview_startup(
    db_path: Path | str,
    settings: dict[str, Any],
) -> dict[str, Any]:
    order = _visible_task_order(settings)
    tasks = _effective_tasks(settings)
    steps = [
        _nextcloud_step(db_path, settings, tasks["nextcloudLoad"]),
        _preview_m3u_step(db_path, settings, tasks["m3uSync"]),
    ]
    if "genreApply" in order:
        steps.append(
            _preview_genre_step(db_path, settings, tasks["genreApply"])
        )
    blockers: list[str] = []
    warnings: list[str] = []
    for step in steps:
        blockers.extend(step["blocking"])
        warnings.extend(step["warnings"])
    if not any(tasks[task] for task in order):
        blockers.append("Bitte mindestens eine Startup-Aufgabe auswählen.")
    running = is_mixxx_running()
    if running is True:
        blockers.append("Mixxx läuft. Schließe Mixxx, bevor du den Startup-Sync startest.")
    elif running is None:
        blockers.append(
            "Der Mixxx-Prozess konnte nicht geprüft werden. Bitte Mixxx schließen "
            "und erneut versuchen."
        )
    if tasks["nextcloudLoad"] and tasks["m3uSync"]:
        warnings.append(
            "Die Vorschau für M3U und weitere Schritte bezieht sich auf den aktuellen "
            "Datenbankstand. Beim Start wird zuerst das Sync-Paket geladen und "
            "danach werden die weiteren Schritte auf diesem Stand ausgeführt."
        )
    return {
        "tasks": {task: tasks[task] for task in order},
        "steps": steps,
        "blocking": list(dict.fromkeys(blockers)),
        "warnings": list(dict.fromkeys(warnings)),
        "canProceed": not blockers,
        "mixxxRunning": running,
    }


def run_startup(
    db_path: Path | str,
    settings: dict[str, Any],
    *,
    save_m3u_mappings: Callable[[dict[str, Any]], None],
    after_restore: Callable[[], None] | None = None,
) -> dict[str, Any]:
    order = _visible_task_order(settings)
    tasks = _effective_tasks(settings)
    if not any(tasks[task] for task in order):
        raise StartupError("Bitte mindestens eine Startup-Aufgabe auswählen.")
    preview = preview_startup(db_path, settings)
    if not preview["canProceed"]:
        raise StartupError(" ".join(preview["blocking"]))
    try:
        require_mixxx_closed()
    except RuntimeError as exc:
        raise StartupError(str(exc)) from exc

    steps: list[dict[str, Any]] = []
    for task in order:
        if not tasks[task]:
            steps.append(
                {
                    "id": task,
                    "label": TASK_LABELS[task],
                    "selected": False,
                    "state": "skipped",
                    "summary": "Nicht ausgewählt.",
                    "warnings": [],
                }
            )
            continue
        try:
            if task == "nextcloudLoad":
                folder = str(settings.get("syncFolder") or "").strip()
                selection = normalize_selection(settings.get("syncComponents"))
                result = restore_from_folder(
                    folder, selection, settings.get("dbPath") or None
                )
                if after_restore is not None:
                    after_restore()
                labels = [
                    COMPONENT_DEFS.get(component, {}).get("label", component)
                    for component in result.get("restoredComponents", [])
                ]
                step = {
                    "id": task,
                    "label": TASK_LABELS[task],
                    "selected": True,
                    "state": "done",
                    "summary": "Geladen: " + ", ".join(labels),
                    "warnings": list(result.get("warnings") or []),
                    "result": result,
                }
            elif task == "m3uSync":
                folder = str(settings.get("m3uSyncFolder") or "").strip()
                result = apply_m3u_sync(
                    db_path,
                    folder,
                    settings.get("m3uPlaylists") or {},
                )
                save_m3u_mappings(result.get("mappings") or {})
                step = {
                    "id": task,
                    "label": TASK_LABELS[task],
                    "selected": True,
                    "state": "done",
                    "summary": result.get("summary") or "",
                    "warnings": list(result.get("warnings") or []),
                    "result": result,
                }
            else:
                result = apply_genre_sync(db_path, settings.get("genreSettings"))
                step = {
                    "id": task,
                    "label": TASK_LABELS[task],
                    "selected": True,
                    "state": "done",
                    "summary": result.get("message") or "",
                    "warnings": [],
                    "result": result,
                }
        except (SyncError, M3uSyncError, GenreError, StartupError, OSError) as exc:
            steps.append(
                {
                    "id": task,
                    "label": TASK_LABELS[task],
                    "selected": True,
                    "state": "error",
                    "summary": "Fehlgeschlagen.",
                    "error": str(exc),
                    "warnings": [],
                }
            )
            break
        steps.append(step)
    ok = not any(step.get("state") == "error" for step in steps)
    return {
        "ok": ok,
        "steps": steps,
        "completed": [step["id"] for step in steps if step.get("state") == "done"],
        "message": (
            "Alle ausgewählten Schritte wurden ausgeführt."
            if ok
            else "Startup-Sync wurde bei einem Schritt abgebrochen."
        ),
    }
