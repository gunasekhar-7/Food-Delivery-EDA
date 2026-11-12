"""Tests for the Phase 5 dashboard data layer, charts and app render."""

from __future__ import annotations

import importlib
import json
import sys
from datetime import date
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


def _write_analysis_artifacts(root: Path) -> tuple[Path, Path]:
    eda = {
        "performance": {
            "stages": [
                {
                    "stage": "Preparation",
                    "mean_min": 17.9,
                    "median_min": 17.3,
                    "share_of_total_pct": 49.9,
                },
                {
                    "stage": "Last mile",
                    "mean_min": 20.4,
                    "median_min": 19.1,
                    "share_of_total_pct": 50.1,
                },
            ]
        }
    }
    insights = {
        "reconciliation": [{"metric": "orders", "match": True}],
        "insights": [
            {
                "rank": 1,
                "insight_id": "IN01",
                "status": "actionable",
                "title": "Late orders cost stars",
                "finding": "Late deliveries rate lower than on-time deliveries.",
                "evidence": ["Late mean 3.0 vs 4.5 on time."],
                "population": {"orders": 10, "label": "late deliveries"},
                "cost": {
                    "revenue_exposed_inr": 1000.0,
                    "excess_late_minutes": 25.0,
                    "rating_lift_stars": 0.1,
                },
                "confidence": "high",
                "confidence_basis": "Ten late orders with ratings.",
                "caveats": ["Ratings are non-response-prone."],
                "recommendation": "Protect the ETA and track the rating gap.",
            },
            {
                "rank": 0,
                "insight_id": "IN02",
                "status": "not_supported",
                "title": "Supply does not explain zones",
                "finding": "Rider supply does not separate slow zones.",
                "evidence": ["Slow and fast zones overlap on supply."],
                "population": {"orders": 5, "label": "zone-hours"},
                "cost": {},
                "confidence": "medium",
                "confidence_basis": "Five zone-hours.",
                "caveats": [],
                "recommendation": "Keep this as a negative result.",
            },
        ],
    }
    eda_path = root / "eda_metrics.json"
    insights_path = root / "insights.json"
    eda_path.write_text(json.dumps(eda), encoding="utf-8")
    insights_path.write_text(json.dumps(insights), encoding="utf-8")
    return eda_path, insights_path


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


def test_app_module_runs_in_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the real script in the main thread so line coverage is measured.

    Streamlit's AppTest executes the script in an isolated runner, which does
    not expose its lines to pytest-cov. Importing the module in-process covers
    the same render path and complements the AppTest assertions.
    """
    processed = _write_processed(tmp_path)
    eda_path, insights_path = _write_analysis_artifacts(tmp_path)
    monkeypatch.setenv(PROCESSED_ENV, str(processed))
    monkeypatch.setenv(EDA_ENV, str(eda_path))
    monkeypatch.setenv(INSIGHTS_ENV, str(insights_path))

    module_name = "fooddelivery.visualization.app"
    sys.modules.pop(module_name, None)
    module = importlib.import_module(module_name)
    assert callable(module.main)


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
    assert len(app.tabs) == 4
    labels = [metric.label for metric in app.metric]
    assert "Orders" in labels
    assert "Late" in labels
    assert any("8" in str(metric.value) for metric in app.metric)
    infos = [str(message.value) for message in app.info]
    assert any("Stage mix is unavailable" in message for message in infos)
    assert any("No insight catalogue found" in message for message in infos)


def test_streamlit_app_renders_published_analysis_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    processed = _write_processed(tmp_path)
    eda_path, insights_path = _write_analysis_artifacts(tmp_path)
    monkeypatch.setenv(PROCESSED_ENV, str(processed))
    monkeypatch.setenv(EDA_ENV, str(eda_path))
    monkeypatch.setenv(INSIGHTS_ENV, str(insights_path))

    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    assert not app.exception, [str(error.value) for error in app.exception]
    assert len(app.tabs) == 4
    labels = [metric.label for metric in app.metric]
    assert "Affected orders" in labels
    assert "Revenue exposed" in labels
    assert "Confidence" in labels
    success = [str(message.value) for message in app.success]
    assert any("1/1 insight metrics reconcile" in message for message in success)
    subheaders = [str(message.value) for message in app.subheader]
    assert any("Late orders cost stars" in message for message in subheaders)
    expanders = [str(message.label) for message in app.expander]
    assert any("Supply does not explain zones" in message for message in expanders)
    assert not any("Stage mix is unavailable" in str(message.value) for message in app.info)


def test_streamlit_app_filters_recompute_the_views(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    processed = _write_processed(tmp_path)
    eda_path, insights_path = _write_analysis_artifacts(tmp_path)
    monkeypatch.setenv(PROCESSED_ENV, str(processed))
    monkeypatch.setenv(EDA_ENV, str(eda_path))
    monkeypatch.setenv(INSIGHTS_ENV, str(insights_path))

    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    assert not app.exception, [str(error.value) for error in app.exception]

    app.sidebar.multiselect[1].select("Z2")
    app.sidebar.date_input[0].set_value((date(2024, 1, 2), date(2024, 1, 2)))
    app.sidebar.slider[0].set_value(100)
    app.run()

    assert not app.exception, [str(error.value) for error in app.exception]
    orders = [metric for metric in app.metric if metric.label == "Orders"]
    assert orders and orders[0].value == "1"
    infos = [str(message.value) for message in app.info]
    assert any("No zone clears" in message for message in infos)
    assert any("No restaurant clears" in message for message in infos)
