"""Tests for the profiling and reporting layers.

Profiling must describe the data without repairing it: the same measurement
functions run before and after cleaning, which is what makes the comparison in
`reports/quality/before_after_quality.md` meaningful.
"""

from __future__ import annotations

import pandas as pd
import pytest

from fooddelivery.config import load_schema, load_settings
from fooddelivery.generation.build import BuildResult
from fooddelivery.ingestion.loaders import read_raw_tables
from fooddelivery.profiling.profile import (
    detect_issues,
    profile_columns,
    quality_metrics,
    scorecard,
)
from fooddelivery.reporting import (
    render_before_after,
    render_cleaning_log,
    render_raw_profile,
    render_validation_report,
)

CLEAN_METRICS = {
    "orders_rows": 1000.0,
    "duplicate_rows": 0.0,
    "duplicate_order_ids": 0.0,
    "required_null_pct": 0.0,
    "invalid_ratings": 0.0,
    "distance_not_numeric": 0.0,
    "distance_missing": 0.0,
    "duration_outliers": 0.0,
    "status_variant_values": 0.0,
    "city_variant_values": 0.0,
    "foreign_currency_rows": 0.0,
    "fk_orphans": 0.0,
    "tie_out_failures": 0.0,
    "delivery_before_pickup": 0.0,
}


def test_profile_columns_describes_nulls_and_distinct_values() -> None:
    frame = pd.DataFrame({"a": [1, 2, None], "b": ["x", "x", "y"]})
    profile = profile_columns({"t": frame}).set_index("column")
    assert profile.loc["a", "non_null"] == 2
    assert profile.loc["a", "null_pct"] == pytest.approx(33.33)
    assert profile.loc["b", "distinct"] == 2
    assert profile.loc["b", "top_value"] == "x"
    assert profile.loc["b", "top_share_pct"] == pytest.approx(66.67)


def test_clean_metrics_score_100() -> None:
    assert scorecard(CLEAN_METRICS)["overall"] == pytest.approx(100.0)


def test_scorecard_penalises_each_dimension() -> None:
    dirty = dict(CLEAN_METRICS, duplicate_rows=50.0, invalid_ratings=100.0, fk_orphans=10.0)
    score = scorecard(dirty)
    assert score["uniqueness"] < 100.0
    assert score["validity"] < 100.0
    assert score["consistency"] < 100.0
    assert score["overall"] < 100.0


def test_detect_issues_finds_the_injected_defects(small_builds: list[BuildResult]) -> None:
    build = small_builds[0]
    tables = read_raw_tables(load_settings(), build.raw_dir)
    issues = {issue.issue_id: issue for issue in detect_issues(tables)}

    for issue_id in ("Q01", "Q02", "Q05", "Q07", "Q11", "Q14"):
        assert issue_id in issues, f"expected issue {issue_id} was not detected"
        assert issues[issue_id].affected > 0

    assert issues["Q01"].severity in {"low", "medium", "high"}
    assert issues["Q14"].column == "order_status"

    # The detected volume must agree with what the generator injected.
    counts = {record.defect_id: record.rows_affected for record in build.defects}
    assert issues["Q01"].affected <= counts["DQ01"]
    # Duplicate order keys cover both the exact and the near-duplicate classes.
    assert issues["Q02"].affected <= counts["DQ01"] + counts["DQ02"]
    assert issues["Q05"].affected <= counts["DQ06"]
    assert issues["Q11"].affected <= counts["DQ09"]

    # Q14 is measured independently: rows whose status is not one of the six
    # contract values. It must count exactly those rows.
    domain = set(load_schema()["tables"]["orders"]["columns"]["order_status"]["domain"])
    outside = int((~tables["orders"]["order_status"].isin(domain)).sum())
    assert issues["Q14"].affected == outside

    # Referential integrity is clean in the source, so its absence is expected.
    assert "Q17" not in issues


def test_quality_metrics_on_raw_data_shows_work_to_do(small_builds: list[BuildResult]) -> None:
    build = small_builds[0]
    metrics = quality_metrics(read_raw_tables(load_settings(), build.raw_dir))
    assert metrics["duplicate_order_ids"] > 0
    assert metrics["distance_not_numeric"] > 0
    assert metrics["foreign_currency_rows"] > 0
    assert scorecard(metrics)["overall"] < 100.0


def test_render_raw_profile_contains_every_section(small_builds: list[BuildResult]) -> None:
    build = small_builds[0]
    tables = read_raw_tables(load_settings(), build.raw_dir)
    report = render_raw_profile(
        profile_columns(tables),
        detect_issues(tables),
        scorecard(quality_metrics(tables)),
        quality_metrics(tables),
        generated_at="2024-01-01T00:00:00Z",
    )
    assert report.startswith("# Raw Data Profiling Report")
    for heading in ("Quality scorecard", "Headline measurements", "Detected issues", "Column profile"):
        assert heading in report


def test_render_cleaning_log_lists_every_step() -> None:
    from fooddelivery.cleaning.dedupe import drop_exact_duplicates

    _, records = drop_exact_duplicates(pd.DataFrame({"order_id": ["A", "A"]}))
    report = render_cleaning_log(records)
    assert "# Data Cleaning Log" in report
    assert "C02" in report
    assert "Rows modified" in report


def test_render_validation_report_states_pass_and_fail() -> None:
    passing = render_validation_report(
        {"orders": []}, {"referential_integrity": []}, {"rows": 10}
    )
    assert "**Schema contract:** PASS" in passing
    assert "**Domain rules:** PASS" in passing

    failing = render_validation_report(
        {"orders": ["expected float, found string"]},
        {"amount_tie_out": ["2 orders do not tie out"]},
        {"rows": 10},
    )
    assert "**Schema contract:** FAIL" in failing
    assert "2 orders do not tie out" in failing


def test_render_before_after_reports_the_delta() -> None:
    recovery = pd.DataFrame(
        [
            {
                "column": "total_amount",
                "compared": 10,
                "matched": 10,
                "match_pct": 100.0,
                "matched_excluding_flagged": 10,
                "match_pct_excluding_flagged": 100.0,
            }
        ]
    )
    report = render_before_after(
        {"duplicate_rows": 5.0},
        {"duplicate_rows": 0.0},
        {"overall": 90.0},
        {"overall": 100.0},
        recovery,
        {"rows_compared": 10.0},
        generated_at="2024-01-01T00:00:00Z",
    )
    assert "# Before / After Quality Comparison" in report
    assert "+10.00" in report
    assert "total_amount" in report
