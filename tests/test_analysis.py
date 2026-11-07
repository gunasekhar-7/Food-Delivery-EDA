"""Tests for the Phase 3 analysis layer.

The fixtures are small enough to reason about by hand, so every expected number
in this file can be checked from the fixture itself. That is deliberate: an EDA
whose tests merely snapshot its own output proves nothing.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fooddelivery.analysis.eda import run_eda
from fooddelivery.analysis.figures import (
    plot_demand_by_hour,
    plot_demand_by_weekday,
    plot_lateness_by_hour,
    plot_lateness_distribution,
    plot_monthly_trend,
    plot_outcomes,
    plot_restaurant_lateness,
    plot_satisfaction_bands,
    plot_stage_breakdown,
    plot_zone_lateness,
)
from fooddelivery.analysis.geography import city_summary, zone_scorecard, zone_type_summary
from fooddelivery.analysis.operations import (
    cancellation_reasons,
    outcome_mix,
    traffic_impact,
    weather_impact,
)
from fooddelivery.analysis.performance import eta_bias, lateness_summary, stage_summary
from fooddelivery.analysis.prep import AnalysisError, analysis_frame, delivered, scorecard
from fooddelivery.analysis.restaurants import cuisine_comparison, restaurant_scorecard
from fooddelivery.analysis.satisfaction import lateness_bands, rating_coverage, rating_effect
from fooddelivery.analysis.stats import (
    bootstrap_diff_ci,
    bootstrap_mean_ci,
    cohens_d,
    wilson_interval,
)
from fooddelivery.analysis.temporal import (
    demand_by_hour,
    demand_by_weekday,
    growth_summary,
    monthly_trend,
)

TIMESTAMPS = pd.to_datetime(
    [
        "2024-01-01 12:00:00",
        "2024-01-01 12:30:00",
        "2024-01-01 13:00:00",
        "2024-01-01 19:00:00",
        "2024-01-02 19:30:00",
        "2024-01-02 20:00:00",
        "2024-02-01 12:00:00",
        "2024-02-01 13:00:00",
    ]
)


def _orders() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "order_id": [f"ORD-2024-{index:06d}" for index in range(1, 9)],
            "customer_id": ["C1", "C1", "C2", "C2", "C3", "C3", "C4", "C4"],
            "restaurant_id": ["R1", "R1", "R1", "R2", "R2", "R2", "R2", "R2"],
            "rider_id": ["RD1", "RD1", "RD1", "RD2", "RD2", "RD2", None, None],
            "zone_id": ["Z1", "Z1", "Z2", "Z2", "Z1", "Z2", "Z1", "Z2"],
            "order_status": ["Delivered"] * 6
            + ["Cancelled by Customer", "Rejected"],
            "cancellation_reason": [None] * 6
            + ["Customer changed mind", "Restaurant too busy"],
            "order_placed_at": TIMESTAMPS,
            "order_date": TIMESTAMPS.normalize(),
            "order_hour": TIMESTAMPS.hour,
            "order_day_of_week": TIMESTAMPS.day_name(),
            "is_weekend": TIMESTAMPS.dayofweek >= 5,
            "is_late": pd.array([False, False, False, True, True, True, None, None], dtype="boolean"),
            "late_by_min": [0.0, 0.0, 0.0, 12.0, 20.0, 35.0, np.nan, np.nan],
            "total_time_min": [30.0, 40.0, 25.0, 47.0, 55.0, 70.0, np.nan, np.nan],
            "preparation_time_min": [10.0, 12.0, 8.0, 15.0, 20.0, 25.0, np.nan, np.nan],
            "rider_assignment_wait_min": [2.0, 2.0, 2.0, 3.0, 3.0, 3.0, np.nan, np.nan],
            "pickup_wait_min": [3.0, 3.0, 3.0, 4.0, 4.0, 4.0, np.nan, np.nan],
            "last_mile_time_min": [15.0, 23.0, 12.0, 25.0, 28.0, 38.0, np.nan, np.nan],
            "promised_eta_min": [35, 45, 30, 35, 35, 35, 30, 30],
            "customer_rating": [5.0, 4.5, 4.0, 3.0, 2.0, 4.0, np.nan, np.nan],
            "total_amount": [500.0, 600.0, 300.0, 450.0, 700.0, 900.0, 200.0, 150.0],
            "distance_km": [1.0, 2.0, 1.5, 3.0, 4.0, 5.0, 2.0, 3.0],
            "weather": ["Clear"] * 4 + ["Rain"] * 4,
            "traffic_density": ["Low", "Low", "High", "Jam", "High", "Jam", "Low", "High"],
            "delivery_mode": ["Platform Rider"] * 6 + ["Restaurant Rider"] * 2,
            "cuisine": ["North Indian"] * 3 + ["Chinese"] * 5,
            "is_festival": [False] * 8,
            "is_refund": [False] * 6 + [True, True],
        }
    )


def _tables() -> dict[str, pd.DataFrame]:
    return {
        "orders": _orders(),
        "restaurants": pd.DataFrame(
            {
                "restaurant_id": ["R1", "R2"],
                "restaurant_name": ["Alpha Kitchen", "Beta Wok"],
                "cuisine_primary": ["North Indian", "Chinese"],
                "quality_score": [4.2, 3.8],
                "kitchen_capacity_per_hour": [20, 30],
                "zone_id": ["Z1", "Z2"],
            }
        ),
        "zones": pd.DataFrame(
            {
                "zone_id": ["Z1", "Z2"],
                "zone_name": ["Downtown", "Suburb"],
                "zone_type": ["commercial", "residential"],
                "city": ["Pune", "Pune"],
                "rider_supply_index": [1.0, 0.8],
                "demand_weight": [1.5, 1.1],
            }
        ),
        "customers": pd.DataFrame(
            {
                "customer_id": ["C1", "C2", "C3", "C4"],
                "customer_tier": ["loyal", "new", "returning", "new"],
                "is_subscriber": [True, False, False, True],
            }
        ),
        "riders": pd.DataFrame(
            {
                "rider_id": ["RD1", "RD2"],
                "vehicle_type": ["Bike", "Scooter"],
                "avg_rating": [4.8, 4.4],
            }
        ),
        "calendar": pd.DataFrame(
            {
                "calendar_date": pd.to_datetime(["2024-01-01", "2024-01-02"]),
                "is_holiday": [True, False],
                "holiday_name": ["New Year", None],
                "is_payday_window": [True, True],
                "is_festival": [False, False],
                "festival_name": [None, None],
            }
        ),
    }


@pytest.fixture()
def analysis() -> pd.DataFrame:
    return analysis_frame(_tables())


def test_analysis_frame_joins_every_dimension(analysis: pd.DataFrame) -> None:
    assert len(analysis) == 8
    assert set(analysis["restaurant_name"]) == {"Alpha Kitchen", "Beta Wok"}
    assert set(analysis["zone_name"]) == {"Downtown", "Suburb"}
    assert analysis["customer_tier"].notna().all()
    assert analysis["rider_avg_rating"].isna().sum() == 2
    assert bool(analysis.loc[0, "is_holiday"]) is True
    assert pd.isna(analysis.loc[6, "is_holiday"])


def test_analysis_frame_rejects_a_missing_derived_column() -> None:
    tables = _tables()
    tables["orders"] = tables["orders"].drop(columns="is_late")
    with pytest.raises(AnalysisError, match="is_late"):
        analysis_frame(tables)


def test_scorecard_uses_delivered_denominators(analysis: pd.DataFrame) -> None:
    table = scorecard(analysis, "restaurant_id").set_index("restaurant_id")
    assert table.loc["R1", "orders"] == 3
    assert table.loc["R1", "late_pct"] == 0.0
    assert table.loc["R2", "orders"] == 5
    assert table.loc["R2", "delivered"] == 3
    assert table.loc["R2", "late_pct"] == 100.0


def test_restaurant_and_cuisine_rankings_respect_the_volume_guard(
    analysis: pd.DataFrame,
) -> None:
    ranked = restaurant_scorecard(analysis, min_orders=1)
    assert list(ranked["restaurant_name"]) == ["Beta Wok", "Alpha Kitchen"]
    assert list(ranked["rank"]) == [1, 2]

    guarded = restaurant_scorecard(analysis, min_orders=4)
    assert list(guarded["restaurant_id"]) == ["R2"]

    empty = restaurant_scorecard(analysis, min_orders=99)
    assert empty.empty and "late_pct" in empty.columns

    assert len(cuisine_comparison(analysis, min_orders=1)) == 2


def test_zone_and_city_summaries(analysis: pd.DataFrame) -> None:
    zones = zone_scorecard(analysis, min_orders=1).set_index("zone_id")
    assert zones.loc["Z2", "late_pct"] == 66.67
    assert zones.loc["Z1", "late_pct"] == 33.33
    assert zones.loc["Z2", "zone_name"] == "Suburb"

    cities = city_summary(analysis)
    assert len(cities) == 1 and cities.loc[0, "orders"] == 8
    assert len(zone_type_summary(analysis)) == 2


def test_stage_summary_and_lateness(analysis: pd.DataFrame) -> None:
    stages = stage_summary(delivered(analysis)).set_index("stage")
    assert stages.loc["Preparation", "mean_min"] == 15.0
    assert stages.loc["Preparation", "median_min"] == 13.5
    assert stages.loc["Last mile", "mean_min"] == 23.5
    assert stages.loc["Preparation", "share_of_total_pct"] == pytest.approx(33.71, abs=0.01)

    summary = lateness_summary(delivered(analysis))
    assert summary["late_orders"] == 3
    assert summary["late_pct"] == 50.0
    assert summary["median_late_min"] == 20.0
    assert 15.0 < summary["late_pct_ci_low"] < 25.0
    assert 75.0 < summary["late_pct_ci_high"] < 85.0


def test_eta_bias_is_signed(analysis: pd.DataFrame) -> None:
    bias = eta_bias(delivered(analysis))
    assert bias["median_delta_min"] == 3.5
    assert bias["within_5_min_pct"] == 50.0


def test_demand_profiles(analysis: pd.DataFrame) -> None:
    hours = demand_by_hour(analysis)
    assert hours["orders"].sum() == 8
    assert hours["share_pct"].sum() == pytest.approx(100.0, abs=0.01)
    assert int(hours.loc[hours["order_hour"].eq(12), "orders"].iloc[0]) == 3

    weekdays = demand_by_weekday(analysis)
    assert list(weekdays["order_day_of_week"]) == ["Monday", "Tuesday", "Thursday"]

    monthly = monthly_trend(analysis)
    assert len(monthly) == 2
    assert int(monthly.iloc[0]["orders"]) == 6

    growth = growth_summary(monthly)
    assert growth["months"] == 2
    assert growth["orders_change_pct"] == pytest.approx(-66.67, abs=0.01)


def test_growth_needs_two_months() -> None:
    assert growth_summary(pd.DataFrame({"orders": [1]}))["months"] == 1


def test_operations_tables(analysis: pd.DataFrame) -> None:
    outcomes = outcome_mix(analysis)
    assert outcomes.loc[outcomes["order_status"].eq("Delivered"), "share_pct"].iloc[0] == 75.0
    assert outcomes["share_pct"].sum() == pytest.approx(100.0, abs=0.01)

    reasons = cancellation_reasons(analysis)
    assert len(reasons) == 2
    assert reasons["share_pct"].sum() == pytest.approx(100.0, abs=0.01)

    weather = weather_impact(analysis).set_index("weather")
    assert weather.loc["Clear", "late_pct"] == 25.0
    assert weather.loc["Rain", "late_pct"] == 100.0
    assert len(traffic_impact(analysis)) == 3


def test_operations_handle_no_orders() -> None:
    empty = pd.DataFrame(columns=["order_status", "cancellation_reason"])
    assert outcome_mix(empty).empty
    assert cancellation_reasons(empty).empty


def test_satisfaction_bands_and_effect(analysis: pd.DataFrame) -> None:
    bands = lateness_bands(delivered(analysis)).set_index("band")
    assert bands.loc["On time", "mean_rating"] == 4.5
    assert bands.loc["11-20 min late", "orders"] == 2
    assert bands.loc["11-20 min late", "mean_rating"] == 2.5
    assert bands.loc["30+ min late", "orders"] == 1

    effect = rating_effect(delivered(analysis))
    assert effect["mean_on_time"] == 4.5
    assert effect["mean_late"] == 3.0
    assert effect["mean_diff"] == 1.5
    assert effect["cohens_d"] > 1.5
    assert effect["diff_ci_low"] > 0

    coverage = rating_coverage(delivered(analysis))
    assert coverage["coverage_pct"] == 100.0
    assert coverage["mean_rating"] == 3.75
    assert coverage["low_rating_pct"] == 16.67


def test_satisfaction_handles_no_ratings() -> None:
    frame = pd.DataFrame(
        {
            "order_id": ["A"],
            "customer_rating": [np.nan],
            "is_late": [pd.NA],
            "late_by_min": [np.nan],
        }
    )
    assert lateness_bands(frame).empty
    assert rating_effect(frame)["rated_orders"] == 0
    assert rating_coverage(frame)["rated_orders"] == 0


def test_statistics_helpers() -> None:
    low, high = wilson_interval(50, 100)
    assert low == pytest.approx(0.4038, abs=0.001)
    assert high == pytest.approx(0.5962, abs=0.001)
    assert np.isnan(wilson_interval(0, 0)[0])

    values = np.arange(1, 11, dtype=float)
    ci_low, ci_high = bootstrap_mean_ci(values)
    assert ci_low < values.mean() < ci_high

    diff_low, diff_high = bootstrap_diff_ci([5.0] * 6, [1.0] * 6)
    assert diff_low == pytest.approx(4.0)
    assert diff_high == pytest.approx(4.0)
    assert np.isnan(bootstrap_diff_ci([1.0], [2.0])[0])

    assert cohens_d([5.0, 4.5, 4.0], [3.0, 2.0, 4.0]) > 1.5
    assert np.isnan(cohens_d([1.0], [2.0]))
    assert cohens_d([2.0, 2.0], [2.0, 2.0]) == 0.0


@pytest.mark.parametrize(
    ("plot", "frame"),
    [
        (plot_demand_by_hour, pd.DataFrame()),
        (plot_demand_by_weekday, pd.DataFrame()),
        (plot_monthly_trend, pd.DataFrame()),
        (plot_stage_breakdown, pd.DataFrame()),
        (plot_lateness_distribution, pd.DataFrame({"late_by_min": []})),
        (plot_lateness_by_hour, pd.DataFrame({"late_pct": []})),
        (plot_restaurant_lateness, pd.DataFrame()),
        (plot_zone_lateness, pd.DataFrame()),
        (plot_satisfaction_bands, pd.DataFrame()),
        (plot_outcomes, pd.DataFrame()),
    ],
)
def test_empty_frames_produce_no_figure(
    plot: Callable[[pd.DataFrame, Path], Path | None], frame: pd.DataFrame, tmp_path: Path
) -> None:
    assert plot(frame, tmp_path / "figure.png") is None


def test_run_eda_publishes_tables_figures_and_report(tmp_path: Path) -> None:
    processed = tmp_path / "processed"
    processed.mkdir()
    for name, frame in _tables().items():
        frame.to_parquet(processed / f"{name}.parquet", index=False)

    result = run_eda(
        processed_dir=processed,
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "eda",
        min_orders=1,
    )

    assert result.report_path.is_file()
    assert result.metrics_path.is_file()
    assert len(result.tables) == 16
    assert len(result.figures) == 10
    assert (tmp_path / "eda" / "tables" / "restaurants.csv").is_file()

    report = result.report_path.read_text(encoding="utf-8")
    assert report.startswith("# Exploratory Data Analysis")
    for heading in (
        "## Headline findings",
        "## Delivery performance",
        "## Demand and seasonality",
        "## Restaurants and cuisines",
        "## Delivery geography",
        "## Operations",
        "## Customer satisfaction",
        "## Method and definitions",
    ):
        assert heading in report
    assert "Beta Wok has the highest late rate (100.0%)" in report
    assert "../figures/demand_by_hour.png" in report

    metrics = json.loads(result.metrics_path.read_text(encoding="utf-8"))
    assert metrics["dataset"]["orders"] == 8
    assert metrics["performance"]["lateness"]["late_pct"] == 50.0
    assert metrics["temporal"]["peak_hour"] == 12

    summary = result.summary()
    assert summary["delivered"] == 6
    assert summary["restaurants_ranked"] == 2
    assert summary["figures"] == 10
