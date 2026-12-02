"""Staged rebuild and swap of the processed snapshot.

`clean` writes each table atomically, but a failure between files can leave a
snapshot that mixes two runs. Backfill builds a complete replacement in a staging
directory, validates it, swaps the directory as a unit and keeps the previous
snapshot as a named backup.

Reports are written into a staging reports directory too, then copied into place
after the swap. They are not part of the snapshot contract, but publishing them
only after the swap keeps the live report set from describing staged data.
"""

from __future__ import annotations

import importlib
import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from fooddelivery.cleaning.pipeline import CleaningResult, run_cleaning
from fooddelivery.config import Settings, load_settings
from fooddelivery.io_utils import ensure_dir

REPORT_FILES = (
    ("cleaning_log", "cleaning_log.csv"),
    ("cleaning_log", "cleaning_log.md"),
    ("quality", "before_after_quality.md"),
    ("quality", "data_validation_report.md"),
    ("quality", "phase2_summary.json"),
)


class BackfillError(RuntimeError):
    """Raised when a staged rebuild cannot be published safely."""


@dataclass
class BackfillResult:
    """The outcome of one staged rebuild."""

    processed_dir: Path
    backup_dir: Path | None
    reports_dir: Path
    cleaning: CleaningResult
    pruned_backups: list[Path] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "processed": self.processed_dir.as_posix(),
            "backup": self.backup_dir.as_posix() if self.backup_dir else None,
            "pruned_backups": [path.as_posix() for path in self.pruned_backups],
            "reports": self.reports_dir.as_posix(),
            "ok": self.cleaning.ok,
            "orders": int(len(self.cleaning.tables["orders"])),
            "quarantined": int(len(self.cleaning.quarantined)),
            "recovery": self.cleaning.recovery_headline,
        }


def _lock_path(processed: Path) -> Path:
    return processed.parent / f".{processed.name}.backfill.lock"


def _acquire_snapshot_lock(processed: Path) -> Any:
    """Take an OS-level, non-blocking lock for one processed snapshot."""
    lock_file = _lock_path(processed)
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_file.open("a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            msvcrt = importlib.import_module("msvcrt")
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl = importlib.import_module("fcntl")
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise BackfillError(
            f"Another snapshot writer is already running for {processed}."
        ) from exc
    return handle


def _release_snapshot_lock(handle: Any) -> None:
    try:
        if os.name == "nt":
            msvcrt = importlib.import_module("msvcrt")
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl = importlib.import_module("fcntl")
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


@contextmanager
def snapshot_lock(processed: Path) -> Iterator[None]:
    """Acquire the OS-level non-blocking snapshot lock for the duration of a block."""
    handle = _acquire_snapshot_lock(processed)
    try:
        yield
    finally:
        _release_snapshot_lock(handle)


def _backup_sort_key(path: Path) -> tuple[str, int, float]:
    name = path.name
    marker = ".previous-"
    idx = name.find(marker)
    if idx != -1:
        rest = name[idx + len(marker) :]
        parts = rest.split("-", 1)
        stamp = parts[0]
        suffix = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = 0.0
        return (stamp, suffix, mtime)
    return (name, 0, 0.0)


def _prune_backups(processed: Path, keep: int) -> list[Path]:
    """Keep the newest ``keep`` snapshot backups and remove the rest."""
    backups = sorted(
        (
            path
            for path in processed.parent.glob(f"{processed.name}.previous-*")
            if path.is_dir()
        ),
        key=_backup_sort_key,
    )
    pruned = backups[:-keep] if keep else backups
    for path in pruned:
        shutil.rmtree(path)
    return pruned


def _swap(processed: Path, staging: Path) -> Path | None:
    """Replace the processed directory, keeping a rollback copy when asked."""
    backup: Path | None = None
    try:
        if processed.exists():
            stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
            backup = processed.with_name(f"{processed.name}.previous-{stamp}")
            suffix = 1
            while backup.exists():
                backup = processed.with_name(f"{processed.name}.previous-{stamp}-{suffix}")
                suffix += 1
            os.replace(processed, backup)

        try:
            os.replace(staging, processed)
        except OSError:
            if backup is not None and not processed.exists():
                os.replace(backup, processed)
            raise
    except OSError as exc:
        raise BackfillError(f"Could not swap staged snapshot into {processed}: {exc}") from exc

    return backup


def _copy_report(source: Path, target: Path) -> None:
    """Replace one report atomically, cleaning up its temporary file on failure."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.tmp")
    try:
        shutil.copy2(source, temp)
        os.replace(temp, target)
    except OSError:
        temp.unlink(missing_ok=True)
        raise


def _publish_reports(staging_reports: Path, reports_dir: Path) -> None:
    """Publish the managed report set transactionally with rollback on failure."""
    sources: list[tuple[Path, Path]] = []
    missing: list[str] = []
    for folder, filename in REPORT_FILES:
        source = staging_reports / folder / filename
        if not source.is_file():
            missing.append(source.as_posix())
        sources.append((source, reports_dir / folder / filename))
    if missing:
        raise BackfillError("Staged report is missing: " + ", ".join(missing))

    reports_dir.mkdir(parents=True, exist_ok=True)
    backup_root = Path(
        tempfile.mkdtemp(prefix=".reports.publish-", dir=reports_dir.parent)
    )
    existed: dict[Path, bool] = {}
    replaced: list[Path] = []
    try:
        for _, target in sources:
            existed[target] = target.is_file()
            if existed[target]:
                backup_target = backup_root / target.relative_to(reports_dir)
                backup_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup_target)

        for source, target in sources:
            _copy_report(source, target)
            replaced.append(target)
    except OSError as exc:
        restore_errors: list[str] = []
        for target in replaced:
            try:
                if existed[target]:
                    backup_target = backup_root / target.relative_to(reports_dir)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(backup_target, target)
                else:
                    target.unlink(missing_ok=True)
            except OSError as restore_exc:
                restore_errors.append(f"{target}: {restore_exc}")
        detail = (
            " Restore errors: " + "; ".join(restore_errors) if restore_errors else ""
        )
        raise BackfillError(
            "Report publication failed; previous managed reports were restored." + detail
        ) from exc
    finally:
        shutil.rmtree(backup_root, ignore_errors=True)


def backfill_processed(
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    keep_backup: bool = True,
    fail_at: str | None = None,
    backup_retention: int = 5,
) -> BackfillResult:
    """Rebuild the snapshot in staging, validate it, then swap it into place."""
    if backup_retention < 1:
        raise ValueError("backup_retention must be at least 1")
    settings = settings or load_settings()
    processed = (
        Path(processed_dir) if processed_dir is not None else settings.path("processed")
    )
    ensure_dir(processed.parent)
    with snapshot_lock(processed):
        return _backfill_processed_locked(
            raw_dir=raw_dir,
            processed_dir=processed_dir,
            reports_dir=reports_dir,
            settings=settings,
            keep_backup=keep_backup,
            fail_at=fail_at,
            backup_retention=backup_retention,
        )


def _backfill_processed_locked(
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    keep_backup: bool = True,
    fail_at: str | None = None,
    backup_retention: int = 5,
) -> BackfillResult:
    settings = settings or load_settings()
    raw_base = Path(raw_dir) if raw_dir is not None else settings.path("raw")
    processed = (
        Path(processed_dir) if processed_dir is not None else settings.path("processed")
    )
    reports = Path(reports_dir) if reports_dir is not None else settings.path("reports")
    ensure_dir(reports.parent)

    staging = Path(
        tempfile.mkdtemp(prefix=f".{processed.name}.backfill-", dir=processed.parent)
    )
    staged_reports = Path(
        tempfile.mkdtemp(prefix=".reports.backfill-", dir=reports.parent)
    )
    try:
        cleaning = run_cleaning(
            raw_dir=raw_base,
            processed_dir=staging,
            reports_dir=staged_reports,
            settings=settings,
            fail_at=fail_at,
        )
        if not cleaning.ok:
            raise BackfillError(
                "Staged cleaning failed validation; the live snapshot was not touched. "
                f"Inspect the staged result at {staging} and the violations in the summary."
            )

        backup = _swap(processed, staging)
        try:
            _publish_reports(staged_reports, reports)
        except (BackfillError, OSError) as exc:
            rollback_hint = (
                f"Roll back from {backup} if needed"
                if backup is not None
                else f"Remove the newly created {processed} if needed"
            )
            raise BackfillError(
                f"The snapshot was swapped but reports could not be published. {rollback_hint}: {exc}"
            ) from exc

        if backup is not None and not keep_backup:
            shutil.rmtree(backup, ignore_errors=True)
            backup = None

        pruned = _prune_backups(processed, backup_retention)
        return BackfillResult(
            processed_dir=processed,
            backup_dir=backup,
            reports_dir=reports,
            cleaning=cleaning,
            pruned_backups=pruned,
        )
    finally:
        for path in (staging, staged_reports):
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
