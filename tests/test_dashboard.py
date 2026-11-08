"""Tests for the Phase 5 dashboard data layer, charts and app render."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from fooddelivery.analysis.prep import analysis_frame
from fooddelivery.visualization import charts
from fooddelivery.visualization.data import (
    EDA_ENV,
    INSIGHTS_ENV,
    PROCESSED_ENV,
    dashboard_kpis,
    filter_orders,
    format_inr,
    format_minutes,
    format_pct,
    hourly_profile,
    insight_rows,
    load_dashboard_data,
    outcome_mix,
    reconciliation_summary,
    restaurant_table,
    zone_table,
)
from fooddelivery.visualization.launch import (
    APP_PATH,
    build_dashboard_command,
    dashboard_environment,
)
from tests.fixtures_analysis import tables


@pytest.fixture()
def frame() -> pd.DataFrame:
    return analysis_frame(tables())


def _write_processed(root: Path) -> Path:
    processed = root / "processed"
    processed.mkdir()
    for name, table in tables().items():
        table.to_parquet(processed / f"{name}.parquet", index=False)
    return processed


def test_kpis_use_the_delivered_denominator(frame: pd.DataFrame) -> None:
    kpis = dashboard_kpis(frame)
    assert kpis.orders == 8
    assert kpis.delivered == 6
    assert kpis.delivered_pct == 75.0
    assert kpis.late_orders == 3
    assert kpis.late_pct == 50.0
    assert kpis.median_total_min == 43.5
    assert kpis.aov == 575.0
    assert kpis.mean_rating == pytest.approx(3.75)
    assert kpis.rating_coverage_pct == 100.0
    assert kpis.non_delivered_pct == 25.0


def test_kpis_tolerate_an_empty_population(frame: pd.DataFrame) -> None:
    empty = filter_orders(frame, cities=["Atlantis"])
    kpis = dashboard_kpis(empty)
    assert kpis.orders == 0
    assert pd.isna(kpis.late_pct)
    assert pd.isna(kpis.aov)


def test_filters_compose(frame: pd.DataFrame) -> None:
    assert len(filter_orders(frame, cities=["Pune"])) == 8
    assert len(filter_orders(frame, zone_ids=["Z2"])) == 4
    assert len(filter_orders(frame, restaurant_ids=["R2"])) == 5
    assert len(filter_orders(frame, start="2024-01-02", end="2024-01-02")) == 2
    assert len(filter_orders(frame, cities=["Pune"], zone_ids=["Z1"])) == 4
    assert len(filter_orders(frame, cities=["Atlantis"])) == 0


def test_hourly_profile_covers_every_hour(frame: pd.DataFrame) -> None:
    profile = hourly_profile(frame)
    assert len(profile) == 24
    assert int(profile["orders"].sum()) == 8
    evening = profile.set_index("order_hour").loc[19]
    assert evening["orders"] == 2
    assert evening["delivered"] == 2
    assert evening["late_pct"] == 100.0


def test_outcome_mix_is_ordered_and_complete(frame: pd.DataFrame) -> None:
    mix = outcome_mix(frame)
    assert int(mix["orders"].sum()) == 8
    assert mix.iloc[0]["order_status"] == "Delivered"
    assert mix.iloc[0]["share_pct"] == 75.0
    assert set(mix["order_status"]) == {"Delivered", "Cancelled by Customer", "Rejected"}


def test_volume_guard_removes_thin_units(frame: pd.DataFrame) -> None:
    assert len(zone_table(frame, 1)) == 2
    assert len(zone_table(frame, 100)) == 0
    assert len(restaurant_table(frame, 1)) == 2
    assert len(restaurant_table(frame, 100)) == 0


def test_insight_rows_flatten_the_catalogue() -> None:
    payload = {
        "insights": [
            {
                "rank": 1,
                "insight_id": "IN03",
                "status": "actionable",
                "title": "Lateness costs stars",
                "population": {"orders": 10},
                "cost": {"revenue_exposed_inr": 100.0},
                "confidence": "high",
            },
            {
                "rank": 0,
                "insight_id": "IN04",
                "status": "not_supported",
                "title": "Supply does not explain zones",
                "population": {"orders": 5},
                "cost": {},
                "confidence": "medium",
            },
        ]
    }
    rows = insight_rows(payload)
    assert list(rows["id"]) == ["IN03", "IN04"]
    assert rows.loc[0, "affected_orders"] == 10
    assert pd.isna(rows.loc[1, "revenue_exposed_inr"])


def test_reconciliation_summary_counts_matches() -> None:
    payload = {
        "reconciliation": [
            {"metric": "orders", "match": True},
            {"metric": "late_pct", "match": True},
        ]
    }
    summary = reconciliation_summary(payload)
    assert summary.checks == 2
    assert summary.matched == 2
    assert summary.all_match is True
    assert reconciliation_summary(None).all_match is False


def test_formatting_helpers() -> None:
    assert format_inr(1234.4) == "₹1,234"
    assert format_pct(31.394) == "31.4%"
    assert format_minutes(43.45) == "43.5 min"
    assert format_inr(None) == "—"
    assert format_pct(float("nan")) == "—"


def test_load_dashboard_data_without_artefacts(tmp_path: Path) -> None:
    processed = _write_processed(tmp_path)
    data = load_dashboard_data(
        processed_dir=processed,
        eda_metrics_path=tmp_path / "missing_eda.json",
        insights_path=tmp_path / "missing_insights.json",
    )
    assert len(data.frame) == 8
    assert data.eda is None
    assert data.insights is None
    assert data.processed_dir == processed


def test_charts_are_built_from_the_frames(frame: pd.DataFrame) -> None:
    profile = hourly_profile(frame)
    assert charts.demand_by_hour_chart(profile).to_dict()["mark"]["type"] == "bar"
    assert charts.lateness_by_hour_chart(profile).to_dict()["mark"]["type"] == "line"
    assert charts.outcome_chart(outcome_mix(frame)).to_dict()["mark"]["type"] == "bar"
    assert charts.zone_chart(zone_table(frame, 1)).to_dict()["mark"]["type"] == "bar"
    assert (
        charts.restaurant_chart(restaurant_table(frame, 1)).to_dict()["mark"]["type"]
        == "bar"
    )
    stage = charts.stage_mix_chart(
        {
            "performance": {
                "stages": [
                    {
                        "stage": "Preparation",
                        "mean_min": 17.9,
                        "median_min": 17.3,
                        "share_of_total_pct": 49.9,
                    }
                ]
            }
        }
    )
    assert stage is not None
    assert stage.to_dict()["mark"]["type"] == "bar"
    assert charts.stage_mix_chart(None) is None


def test_launch_command_and_environment(tmp_path: Path) -> None:
    command = build_dashboard_command(port=8600, address="127.0.0.1")
    assert command[0] == sys.executable
    assert command[1:4] == ["-m", "streamlit", "run"]
    assert command[4] == str(APP_PATH)
    assert command[command.index("--server.port") + 1] == "8600"
    assert command[command.index("--server.address") + 1] == "127.0.0.1"
    assert "--server.headless" in command

    env = dashboard_environment(
        processed_dir=tmp_path / "processed",
        eda_metrics=tmp_path / "eda.json",
        insights=tmp_path / "insights.json",
        base={},
    )
    assert env[PROCESSED_ENV] == str(tmp_path / "processed")
    assert env[EDA_ENV] == str(tmp_path / "eda.json")
    assert env[INSIGHTS_ENV] == str(tmp_path / "insights.json")


def test_streamlit_app_renders_with_fixture_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    processed = _write_processed(tmp_path)
    monkeypatch.setenv(PROCESSED_ENV, str(processed))
    monkeypatch.setenv(EDA_ENV, str(tmp_path / "missing_eda.json"))
    monkeypatch.setenv(INSIGHTS_ENV, str(tmp_path / "missing_insights.json"))

    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    assert not app.exception, [str(error.value) for error in app.exception]
    assert app.title[0].value == "Food Delivery Operations"
    labels = [metric.label for metric in app.metric]
    assert "Orders" in labels
    assert "Late" in labels
    assert any("8" in str(metric.value) for metric in app.metric)
