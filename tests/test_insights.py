"""Tests for the Phase 4 insight catalogue.

Each expected number is derived from the eight-order fixture in
`tests/fixtures_analysis.py`, not from the code's own output.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fooddelivery.analysis.eda import EdaResult, run_eda
from fooddelivery.analysis.geography import zone_scorecard
from fooddelivery.analysis.prep import analysis_frame, delivered
from fooddelivery.analysis.restaurants import restaurant_scorecard
from fooddelivery.insights.catalog import Evidence, build_insights
from fooddelivery.insights.pipeline import InsightError, run_insights
from tests.fixtures_analysis import tables


@pytest.fixture()
def evidence() -> Evidence:
    frame = analysis_frame(tables())
    return Evidence(
        frame=frame,
        delivered=delivered(frame),
        aov=575.0,
        zones=zone_scorecard(frame, min_orders=1),
        restaurants=restaurant_scorecard(frame, min_orders=1),
    )


def test_catalogue_ranks_by_affected_orders(evidence: Evidence) -> None:
    insights = build_insights(evidence)
    ranked = [insight for insight in insights if insight.status == "actionable"]
    rejected = [insight for insight in insights if insight.status != "actionable"]
    assert len(insights) == 7
    assert len(ranked) == 6
    assert len(rejected) == 1
    assert [insight.rank for insight in ranked] == [1, 2, 3, 4, 5, 6]
    assert rejected[0].insight_id == "IN04"
    assert rejected[0].rank == 0
    assert [insight.population for insight in ranked] == sorted(
        [insight.population for insight in ranked], reverse=True
    )
    assert {insight.insight_id for insight in insights} == {
        "IN01",
        "IN02",
        "IN03",
        "IN04",
        "IN05",
        "IN06",
        "IN07",
    }
    for insight in insights:
        assert insight.finding
        assert insight.recommendation
        assert insight.evidence
        assert insight.caveats
        assert insight.cost["revenue_exposed_inr"] >= 0


def test_peak_window_insight(evidence: Evidence) -> None:
    peak = {insight.insight_id: insight for insight in build_insights(evidence)}["IN01"]
    assert peak.population == 3
    assert peak.metrics["window_late_pct"] == 100.0
    assert peak.cost["excess_late_minutes"] == 67.0
    assert peak.cost["revenue_exposed_inr"] == 1725.0


def test_kitchen_insight(evidence: Evidence) -> None:
    kitchen = {insight.insight_id: insight for insight in build_insights(evidence)}["IN02"]
    assert kitchen.population == 3
    assert kitchen.metrics["late_prep_median_min"] == 20.0
    assert kitchen.metrics["on_time_prep_median_min"] == 10.0


def test_rating_insight_uses_the_measured_counterfactual(evidence: Evidence) -> None:
    rating = {insight.insight_id: insight for insight in build_insights(evidence)}["IN03"]
    assert rating.population == 3
    assert rating.metrics["mean_on_time"] == 4.5
    assert rating.metrics["mean_late"] == 3.0
    assert "1.50 stars" in rating.title
    assert rating.cost["rating_lift_stars"] == 0.75


def test_zone_supply_and_restaurant_concentration(evidence: Evidence) -> None:
    by_id = {insight.insight_id: insight for insight in build_insights(evidence)}
    assert by_id["IN04"].population == 2
    assert by_id["IN04"].metrics["zones_compared"] == 2
    assert by_id["IN04"].status == "not_supported"
    assert by_id["IN04"].rank == 0
    assert by_id["IN05"].population == 3
    assert by_id["IN05"].metrics["late_share_pct"] == 100.0


def test_non_delivery_and_weather_insights(evidence: Evidence) -> None:
    by_id = {insight.insight_id: insight for insight in build_insights(evidence)}
    assert by_id["IN06"].population == 2
    assert by_id["IN06"].metrics["non_delivered_pct"] == 25.0
    assert by_id["IN06"].cost["revenue_exposed_inr"] == 1150.0
    assert by_id["IN07"].population == 3
    assert by_id["IN07"].metrics["bad_condition_late_pct"] == 100.0
    assert by_id["IN07"].metrics["clear_condition_late_pct"] == 0.0


def _processed(tmp_path: Path) -> Path:
    processed = tmp_path / "processed"
    processed.mkdir()
    for name, frame in tables().items():
        frame.to_parquet(processed / f"{name}.parquet", index=False)
    return processed


def _eda(tmp_path: Path, processed: Path) -> EdaResult:
    return run_eda(
        processed_dir=processed,
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "eda",
        min_orders=1,
    )


def test_run_insights_publishes_and_reconciles(tmp_path: Path) -> None:
    processed = _processed(tmp_path)
    eda = _eda(tmp_path, processed)
    result = run_insights(
        processed_dir=processed,
        reports_dir=tmp_path / "insights",
        eda_metrics_path=eda.metrics_path,
        min_orders=1,
    )

    assert result.report_path.is_file()
    assert result.json_path.is_file()
    assert result.csv_path.is_file()
    report = result.report_path.read_text(encoding="utf-8")
    for heading in (
        "# Business Insights",
        "## Executive summary",
        "## How to read the cost numbers",
        "## Hypotheses that did not hold",
        "## Reconciliation with the EDA",
        "## Method and limitations",
    ):
        assert heading in report
    assert "Revenue exposed" in report

    metrics = json.loads(result.json_path.read_text(encoding="utf-8"))
    assert len(metrics["insights"]) == 7
    assert metrics["input"]["aov_inr"] == 575.0
    assert metrics["dataset"] == {"orders": 8, "delivered": 6}
    assert all(check["match"] for check in metrics["reconciliation"])

    summary = result.summary()
    assert summary["insights"] == 7
    assert summary["ranked"] == 6
    assert summary["rejected"] == 1
    assert summary["all_reconciled"] is True


def test_run_insights_refuses_a_stale_eda(tmp_path: Path) -> None:
    processed = _processed(tmp_path)
    eda = _eda(tmp_path, processed)
    payload = json.loads(eda.metrics_path.read_text(encoding="utf-8"))
    payload["performance"]["lateness"]["late_pct"] = 99.0
    stale = tmp_path / "stale_metrics.json"
    stale.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(InsightError, match="late_pct"):
        run_insights(
            processed_dir=processed,
            reports_dir=tmp_path / "insights",
            eda_metrics_path=stale,
            min_orders=1,
        )


def test_run_insights_requires_eda_metrics(tmp_path: Path) -> None:
    processed = _processed(tmp_path)
    with pytest.raises(FileNotFoundError, match="eda"):
        run_insights(
            processed_dir=processed,
            reports_dir=tmp_path / "insights",
            eda_metrics_path=tmp_path / "missing.json",
            min_orders=1,
        )
