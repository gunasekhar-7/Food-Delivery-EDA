"""Failure-injection and staged-backfill drills."""

from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from fooddelivery import backfill as backfill_module
from fooddelivery.backfill import backfill_processed
from fooddelivery.cleaning.pipeline import run_cleaning
from fooddelivery.config import Settings, load_settings
from fooddelivery.faults import FailureInjection, InjectedFailure
from fooddelivery.generation.build import BuildResult


def _settings(build: BuildResult) -> Settings:
    base = load_settings()
    return replace(
        base,
        paths={**base.paths, "reference": build.reference_dir},
    )


def _digests(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_failure_before_write_leaves_no_snapshot(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"

    with pytest.raises(InjectedFailure, match="before_write"):
        run_cleaning(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=tmp_path / "reports",
            settings=_settings(build),
            fail_at="before_write",
        )

    assert not processed.exists() or not list(processed.iterdir())


def test_failure_after_first_table_leaves_whole_files(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"

    with pytest.raises(InjectedFailure, match="after_first_table"):
        run_cleaning(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=tmp_path / "reports",
            settings=_settings(build),
            fail_at="after_first_table",
        )

    orders = pd.read_csv(processed / "orders.csv")
    assert len(orders) > 0
    assert (processed / "orders.parquet").is_file()
    assert not (processed / "restaurants.csv").exists()
    assert not list(processed.glob(".*.tmp"))


def test_unknown_checkpoint_is_rejected_before_reading(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    with pytest.raises(ValueError, match="Unknown failure checkpoint"):
        run_cleaning(
            raw_dir=build.raw_dir,
            processed_dir=tmp_path / "processed",
            reports_dir=tmp_path / "reports",
            settings=_settings(build),
            fail_at="not-a-checkpoint",
        )


def test_environment_checkpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FOODDELIVERY_FAIL_AT", "after_tables")
    assert FailureInjection.from_environment().checkpoint == "after_tables"


def test_backfill_swaps_and_keeps_a_backup(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    settings = _settings(build)
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "sentinel.txt").write_text("previous snapshot", encoding="utf-8")
    reports = tmp_path / "reports"

    result = backfill_processed(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=reports,
        settings=settings,
    )

    assert result.cleaning.ok
    assert result.backup_dir is not None
    assert (result.backup_dir / "sentinel.txt").is_file()
    assert not (processed / "sentinel.txt").exists()
    assert (processed / "orders.parquet").is_file()
    assert len(pd.read_parquet(processed / "orders.parquet")) > 0
    assert (reports / "quality" / "data_validation_report.md").is_file()
    assert (reports / "cleaning_log" / "cleaning_log.csv").is_file()
    assert result.summary()["ok"] is True
    assert result.summary()["backup"] == result.backup_dir.as_posix()


def test_backfill_lock_rejects_a_second_writer(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "sentinel.txt").write_text("previous", encoding="utf-8")
    lock = backfill_module._acquire_snapshot_lock(processed)
    try:
        with pytest.raises(backfill_module.BackfillError, match="already running"):
            backfill_processed(
                raw_dir=build.raw_dir,
                processed_dir=processed,
                reports_dir=tmp_path / "reports",
                settings=_settings(build),
            )
    finally:
        backfill_module._release_snapshot_lock(lock)


def test_backfill_prunes_old_backups(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"
    processed.mkdir()
    for stamp in ("20200101T000000", "20200102T000000", "20200103T000000"):
        old = processed.with_name(f"processed.previous-{stamp}")
        old.mkdir()
        (old / "sentinel.txt").write_text(stamp, encoding="utf-8")

    result = backfill_processed(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=tmp_path / "reports",
        settings=_settings(build),
        backup_retention=2,
    )

    assert len(result.pruned_backups) == 2
    remaining = sorted(tmp_path.glob("processed.previous-*"))
    assert len(remaining) == 2
    assert (remaining[0] / "sentinel.txt").read_text(encoding="utf-8") == "20200103T000000"


def test_backfill_can_discard_the_backup(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "sentinel.txt").write_text("previous", encoding="utf-8")

    result = backfill_processed(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=tmp_path / "reports",
        settings=_settings(build),
        keep_backup=False,
    )

    assert result.backup_dir is None
    assert not list(tmp_path.glob("processed.previous-*"))
    assert (processed / "orders.parquet").is_file()


def test_backfill_failure_keeps_the_live_snapshot(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "sentinel.txt").write_text("live", encoding="utf-8")

    with pytest.raises(InjectedFailure, match="before_write"):
        backfill_processed(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=tmp_path / "reports",
            settings=_settings(build),
            fail_at="before_write",
        )

    assert (processed / "sentinel.txt").read_text(encoding="utf-8") == "live"
    assert not (processed / "orders.csv").exists()
    assert not list(tmp_path.glob(".processed.backfill-*"))


def test_partial_report_failure_restores_previous_report_set(
    small_builds: list[BuildResult],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = small_builds[0]
    settings = _settings(build)
    processed = tmp_path / "processed"
    reports = tmp_path / "reports"
    run_cleaning(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=reports,
        settings=settings,
    )
    (processed / "sentinel.txt").write_text("previous snapshot", encoding="utf-8")
    previous_reports = _digests(reports)

    original_copy = backfill_module._copy_report
    calls = {"count": 0}

    def fail_on_second(source: Path, target: Path) -> None:
        calls["count"] += 1
        if calls["count"] == 2:
            raise OSError("forced report failure after the first replacement")
        original_copy(source, target)

    monkeypatch.setattr(backfill_module, "_copy_report", fail_on_second)

    with pytest.raises(
        backfill_module.BackfillError, match="previous managed reports were restored"
    ):
        backfill_module.backfill_processed(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=reports,
            settings=settings,
        )

    assert _digests(reports) == previous_reports
    assert (processed / "sentinel.txt").exists() is False
    assert (processed / "orders.parquet").is_file()
    backups = list(tmp_path.glob("processed.previous-*"))
    assert len(backups) == 1
    assert (backups[0] / "sentinel.txt").read_text(encoding="utf-8") == "previous snapshot"
    assert not list(reports.rglob(".*.tmp"))


def test_cleaning_is_idempotent(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    settings = _settings(build)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_result = run_cleaning(
        raw_dir=build.raw_dir,
        processed_dir=first,
        reports_dir=tmp_path / "reports_first",
        settings=settings,
    )
    second_result = run_cleaning(
        raw_dir=build.raw_dir,
        processed_dir=second,
        reports_dir=tmp_path / "reports_second",
        settings=settings,
    )

    assert first_result.ok and second_result.ok
    assert _digests(first) == _digests(second)


def test_report_failure_after_swap_keeps_restorable_backup(
    small_builds: list[BuildResult],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = small_builds[0]
    settings = _settings(build)
    processed = tmp_path / "processed"
    run_cleaning(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=tmp_path / "reports",
        settings=settings,
    )
    (processed / "sentinel.txt").write_text("previous snapshot", encoding="utf-8")
    original = _digests(processed)

    def fail_publish(staging_reports: Path, reports_dir: Path) -> None:
        raise OSError("forced report publication failure")

    monkeypatch.setattr(backfill_module, "_publish_reports", fail_publish)

    with pytest.raises(backfill_module.BackfillError) as error:
        backfill_module.backfill_processed(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=tmp_path / "backfill_reports",
            settings=settings,
        )

    backups = list(tmp_path.glob("processed.previous-*"))
    assert len(backups) == 1
    backup = backups[0]
    assert str(backup) in str(error.value)
    assert (processed / "orders.parquet").is_file()
    assert not (processed / "sentinel.txt").exists()
    assert _digests(backup) == original

    failed = tmp_path / "processed.failed"
    os.replace(processed, failed)
    os.replace(backup, processed)

    assert _digests(processed) == original
    assert (processed / "sentinel.txt").read_text(encoding="utf-8") == "previous snapshot"
    assert (failed / "orders.parquet").is_file()


def test_report_failure_preserves_backup_even_when_no_backup_requested(
    small_builds: list[BuildResult],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = small_builds[0]
    settings = _settings(build)
    processed = tmp_path / "processed"
    run_cleaning(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=tmp_path / "reports",
        settings=settings,
    )
    (processed / "sentinel.txt").write_text("must survive failure", encoding="utf-8")

    def fail_publish(staging_reports: Path, reports_dir: Path) -> None:
        raise OSError("simulated report failure under --no-backup")

    monkeypatch.setattr(backfill_module, "_publish_reports", fail_publish)

    with pytest.raises(backfill_module.BackfillError) as error:
        backfill_module.backfill_processed(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=tmp_path / "backfill_reports",
            settings=settings,
            keep_backup=False,
        )

    # Backup must NOT be destroyed early; it must be available for rollback
    backups = list(tmp_path.glob("processed.previous-*"))
    assert len(backups) == 1
    assert str(backups[0]) in str(error.value)
    assert (backups[0] / "sentinel.txt").read_text(encoding="utf-8") == "must survive failure"


def test_acquire_snapshot_lock_creates_missing_parent_directory(tmp_path: Path) -> None:
    nested = tmp_path / "deeply" / "nested" / "processed"
    lock = backfill_module._acquire_snapshot_lock(nested)
    try:
        assert nested.parent.is_dir()
        assert backfill_module._lock_path(nested).is_file()
    finally:
        backfill_module._release_snapshot_lock(lock)


def test_backfill_prunes_numeric_suffixes_in_chronological_order(
    small_builds: list[BuildResult], tmp_path: Path
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"
    processed.mkdir()

    # Create synthetic backups simulating sub-second collisions
    b0 = processed.with_name("processed.previous-20260101T120000")
    b2 = processed.with_name("processed.previous-20260101T120000-2")
    b10 = processed.with_name("processed.previous-20260101T120000-10")
    for b, content in ((b0, "oldest"), (b2, "middle"), (b10, "newest")):
        b.mkdir()
        (b / "sentinel.txt").write_text(content, encoding="utf-8")

    result = backfill_module.backfill_processed(
        raw_dir=build.raw_dir,
        processed_dir=processed,
        reports_dir=tmp_path / "reports",
        settings=_settings(build),
        backup_retention=2,
    )

    # b10 (suffix 10) and the newly created backup must be kept, b0 must be pruned
    pruned_names = [p.name for p in result.pruned_backups]
    assert "processed.previous-20260101T120000" in pruned_names
    remaining = [p.name for p in tmp_path.glob("processed.previous-*")]
    assert "processed.previous-20260101T120000-10" in remaining


def test_swap_wraps_os_error_as_backfill_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    processed = tmp_path / "processed"
    staging = tmp_path / "staging"
    processed.mkdir()
    staging.mkdir()

    def deny_replace(src: Path, dst: Path) -> None:
        raise PermissionError("locked by reader")

    monkeypatch.setattr(backfill_module.os, "replace", deny_replace)
    with pytest.raises(backfill_module.BackfillError, match="Could not swap staged snapshot"):
        backfill_module._swap(processed, staging)


def test_report_failure_without_prior_snapshot_avoids_none_rollback_hint(
    small_builds: list[BuildResult],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = small_builds[0]
    processed = tmp_path / "processed"

    def fail_publish(staging_reports: Path, reports_dir: Path) -> None:
        raise OSError("simulated report failure on first run")

    monkeypatch.setattr(backfill_module, "_publish_reports", fail_publish)
    with pytest.raises(backfill_module.BackfillError) as error:
        backfill_module.backfill_processed(
            raw_dir=build.raw_dir,
            processed_dir=processed,
            reports_dir=tmp_path / "reports",
            settings=_settings(build),
        )
    assert "None" not in str(error.value)

