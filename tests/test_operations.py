"""Failure-injection and staged-backfill drills."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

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
