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

import os
import shutil
import tempfile
from dataclasses import dataclass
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

    def summary(self) -> dict[str, Any]:
        return {
            "processed": self.processed_dir.as_posix(),
            "backup": self.backup_dir.as_posix() if self.backup_dir else None,
            "reports": self.reports_dir.as_posix(),
            "ok": self.cleaning.ok,
            "orders": int(len(self.cleaning.tables["orders"])),
            "quarantined": int(len(self.cleaning.quarantined)),
            "recovery": self.cleaning.recovery_headline,
        }


def _swap(processed: Path, staging: Path, keep_backup: bool) -> Path | None:
    """Replace the processed directory, keeping a rollback copy when asked."""
    backup: Path | None = None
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

    if backup is not None and not keep_backup:
        shutil.rmtree(backup)
        return None
    return backup


def _publish_reports(staging_reports: Path, reports_dir: Path) -> None:
    """Copy staged reports into place, atomically per file."""
    for folder, filename in REPORT_FILES:
        source = staging_reports / folder / filename
        if not source.is_file():
            raise BackfillError(f"Staged report is missing: {source}")
        target = reports_dir / folder / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(f".{target.name}.tmp")
        shutil.copy2(source, temp)
        os.replace(temp, target)


def backfill_processed(
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    keep_backup: bool = True,
    fail_at: str | None = None,
) -> BackfillResult:
    """Rebuild the snapshot in staging, validate it, then swap it into place."""
    settings = settings or load_settings()
    raw_base = Path(raw_dir) if raw_dir is not None else settings.path("raw")
    processed = (
        Path(processed_dir) if processed_dir is not None else settings.path("processed")
    )
    reports = Path(reports_dir) if reports_dir is not None else settings.path("reports")
    ensure_dir(processed.parent)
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

        backup = _swap(processed, staging, keep_backup)
        try:
            _publish_reports(staged_reports, reports)
        except (BackfillError, OSError) as exc:
            raise BackfillError(
                "The snapshot was swapped but reports could not be published. "
                f"Roll back from {backup} if needed: {exc}"
            ) from exc

        return BackfillResult(
            processed_dir=processed,
            backup_dir=backup,
            reports_dir=reports,
            cleaning=cleaning,
        )
    finally:
        for path in (staging, staged_reports):
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
