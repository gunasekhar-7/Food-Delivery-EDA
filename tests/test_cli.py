"""End-to-end CLI tests.

Each command is exercised against a temporary project root, so the test proves
the whole path - generate, verify, profile, clean, docs, eda, insights, dashboard -
works without writing to the repository or depending on a pre-existing dataset.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from fooddelivery import cli
from fooddelivery.config import Settings, load_settings


@pytest.fixture()
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Point every configured path at a temporary directory."""
    base = load_settings()
    paths = {name: tmp_path / name for name in base.paths}
    settings = replace(base, paths=paths)
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    return settings


def test_commands_run_end_to_end(project: Settings) -> None:
    assert (
        cli.main(
            [
                "generate",
                "--orders",
                "400",
                "--no-sample",
                "--raw-dir",
                str(project.path("raw")),
                "--reference-dir",
                str(project.path("reference")),
            ]
        )
        == 0
    )
    assert (project.path("raw") / "orders.csv").is_file()
    assert (project.path("reference") / "orders_truth.csv").is_file()

    assert cli.main(["verify"]) == 0
    assert (project.path("quality") / "phase1_summary.md").is_file()

    assert cli.main(["profile"]) == 0
    assert (project.path("quality") / "raw_profile.md").is_file()
    assert (project.path("quality") / "raw_profile.csv").is_file()

    assert cli.main(["clean"]) == 0
    assert (project.path("processed") / "orders.csv").is_file()
    assert (project.path("processed") / "orders.parquet").is_file()
    assert (project.path("processed") / "orders_quarantined.csv").is_file()
    reports = project.path("reports")
    assert (reports / "cleaning_log" / "cleaning_log.csv").is_file()
    assert (reports / "quality" / "before_after_quality.md").is_file()
    assert (reports / "quality" / "data_validation_report.md").is_file()

    assert cli.main(["docs"]) == 0
    assert (project.path("docs") / "DATA_DICTIONARY.md").is_file()

    assert cli.main(["eda", "--min-orders", "1"]) == 0
    assert (project.path("eda") / "eda_report.md").is_file()
    assert (project.path("eda") / "tables" / "restaurants.csv").is_file()
    assert (project.path("figures") / "demand_by_hour.png").is_file()

    assert cli.main(["insights", "--min-orders", "1"]) == 0
    assert (project.path("insights") / "insights.md").is_file()
    assert (project.path("insights") / "insights.csv").is_file()
    assert (project.path("insights") / "insights.json").is_file()

    assert cli.main(["backfill", "--no-backup"]) == 0
    assert (project.path("processed") / "orders.parquet").is_file()
    assert not list(project.path("processed").parent.glob("processed.previous-*"))

    assert cli.main(["audit"]) == 0
    assert (project.path("docs") / "DOCUMENTATION_AUDIT.md").is_file()


def test_clean_failure_injection_returns_a_drill_status(project: Settings) -> None:
    cli.main(
        [
            "generate",
            "--orders",
            "300",
            "--no-sample",
            "--raw-dir",
            str(project.path("raw")),
            "--reference-dir",
            str(project.path("reference")),
        ]
    )

    assert cli.main(["clean", "--fail-at", "before_write"]) == 3
    assert not (project.path("processed") / "orders.csv").exists()


def test_dashboard_command_launches_streamlit(project: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_call(command: list[str], env: dict[str, str] | None = None) -> int:
        captured["command"] = command
        captured["env"] = env
        return 0

    monkeypatch.setattr("fooddelivery.cli.subprocess.call", fake_call)
    assert cli.main(["dashboard", "--port", "8601"]) == 0

    command = captured["command"]
    assert isinstance(command, list)
    assert command[1:4] == ["-m", "streamlit", "run"]
    assert "8601" in command
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["FOODDELIVERY_DASHBOARD_PROCESSED"] == str(project.path("processed"))


def test_parquet_preserves_the_enforced_dtypes(project: Settings) -> None:
    cli.main(
        [
            "generate",
            "--orders",
            "300",
            "--no-sample",
            "--raw-dir",
            str(project.path("raw")),
            "--reference-dir",
            str(project.path("reference")),
        ]
    )
    assert cli.main(["clean"]) == 0

    frame = pd.read_parquet(project.path("processed") / "orders.parquet")
    assert str(frame["item_count"].dtype) == "Int64"
    assert str(frame["is_late"].dtype) == "boolean"
    assert pd.api.types.is_datetime64_any_dtype(frame["order_placed_at"])
    assert pd.api.types.is_datetime64_any_dtype(frame["order_date"])


def test_verify_fails_cleanly_without_a_dataset(project: Settings) -> None:
    assert cli.main(["verify"]) == 1


def test_missing_input_returns_a_usage_error(project: Settings) -> None:
    assert cli.main(["profile"]) == 2
