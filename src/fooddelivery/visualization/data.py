"""Data loading and pure transformations for the Streamlit dashboard.

The dashboard is a presentation layer: it loads `data/processed/`, joins it with
the same `analysis_frame` the EDA uses, and reads the published EDA and insight
artefacts when they exist. Everything here is importable without Streamlit so the
transformations can be tested directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from fooddelivery.analysis.geography import zone_scorecard
from fooddelivery.analysis.prep import analysis_frame, delivered
from fooddelivery.analysis.restaurants import restaurant_scorecard
from fooddelivery.config import Settings, load_settings
from fooddelivery.ingestion.loaders import read_processed_tables
from fooddelivery.io_utils import read_json

PROCESSED_ENV = "FOODDELIVERY_DASHBOARD_PROCESSED"
EDA_ENV = "FOODDELIVERY_DASHBOARD_EDA"
INSIGHTS_ENV = "FOODDELIVERY_DASHBOARD_INSIGHTS"


@dataclass
class DashboardData:
    """The snapshot and the optional published artefacts behind the dashboard."""

    frame: pd.DataFrame
    eda: dict[str, Any] | None
    insights: dict[str, Any] | None
    processed_dir: Path
    eda_path: Path
    insights_path: Path


@dataclass(frozen=True)
class Kpis:
    """Headline metrics for the currently filtered population."""

    orders: int
    delivered: int
    delivered_pct: float
    late_orders: int
    late_pct: float
    median_total_min: float
    aov: float
    mean_rating: float
    rating_coverage_pct: float
    non_delivered_pct: float


@dataclass(frozen=True)
class ReconciliationSummary:
    """How many insight metrics agree with the published EDA metrics."""

    checks: int
    matched: int

    @property
    def all_match(self) -> bool:
        return self.checks > 0 and self.matched == self.checks


def _pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return float("nan")
    return round(numerator / denominator * 100, 2)


def load_dashboard_data(
    processed_dir: Path | None = None,
    eda_metrics_path: Path | None = None,
    insights_path: Path | None = None,
    settings: Settings | None = None,
) -> DashboardData:
    """Load the joined snapshot and whichever artefacts have been published."""
    settings = settings or load_settings()
    processed = Path(processed_dir) if processed_dir is not None else settings.path("processed")
    eda_file = (
        Path(eda_metrics_path)
        if eda_metrics_path is not None
        else settings.path("eda") / "eda_metrics.json"
    )
    insights_file = (
        Path(insights_path)
        if insights_path is not None
        else settings.path("insights") / "insights.json"
    )
    frame = analysis_frame(read_processed_tables(settings, processed))
    return DashboardData(
        frame=frame,
        eda=read_json(eda_file) if eda_file.is_file() else None,
        insights=read_json(insights_file) if insights_file.is_file() else None,
        processed_dir=processed,
        eda_path=eda_file,
        insights_path=insights_file,
    )


def filter_orders(
    frame: pd.DataFrame,
    start: date | pd.Timestamp | None = None,
    end: date | pd.Timestamp | None = None,
    cities: Sequence[str] | None = None,
    zone_ids: Sequence[str] | None = None,
    restaurant_ids: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Return the orders matching every supplied filter."""
    if frame.empty:
        return frame.copy()

    mask = pd.Series(True, index=frame.index)
    dates = pd.to_datetime(frame["order_date"])
    if start is not None:
        mask &= dates >= pd.Timestamp(start)
    if end is not None:
        mask &= dates <= pd.Timestamp(end)
    if cities:
        mask &= frame["city"].isin(list(cities))
    if zone_ids:
        mask &= frame["zone_id"].isin(list(zone_ids))
    if restaurant_ids:
        mask &= frame["restaurant_id"].isin(list(restaurant_ids))
    return frame[mask].copy()


def dashboard_kpis(frame: pd.DataFrame) -> Kpis:
    """Compute the headline metrics, using delivered orders for timing and money."""
    delivered_frame = delivered(frame)
    delivered_count = int(len(delivered_frame))
    total = int(len(frame))

    late_orders = int(delivered_frame["is_late"].fillna(False).astype(bool).sum())
    ratings = pd.to_numeric(delivered_frame["customer_rating"], errors="coerce")
    amounts = pd.to_numeric(delivered_frame["total_amount"], errors="coerce")
    median_total = (
        float(delivered_frame["total_time_min"].median()) if delivered_count else float("nan")
    )
    return Kpis(
        orders=total,
        delivered=delivered_count,
        delivered_pct=_pct(delivered_count, total),
        late_orders=late_orders,
        late_pct=_pct(late_orders, delivered_count),
        median_total_min=median_total,
        aov=float(amounts.mean()) if delivered_count else float("nan"),
        mean_rating=float(ratings.mean()) if ratings.notna().any() else float("nan"),
        rating_coverage_pct=_pct(int(ratings.notna().sum()), delivered_count),
        non_delivered_pct=_pct(total - delivered_count, total),
    )


def hourly_profile(frame: pd.DataFrame) -> pd.DataFrame:
    """Orders, delivered orders and lateness for every hour of the day."""
    delivered_frame = delivered(frame)
    late_mask = delivered_frame["is_late"].fillna(False).astype(bool)
    hours = pd.DataFrame({"order_hour": list(range(24))})
    volume = frame.groupby("order_hour", observed=True).size()
    delivered_counts = delivered_frame.groupby("order_hour", observed=True).size()
    late_counts = delivered_frame[late_mask].groupby("order_hour", observed=True).size()
    aov = delivered_frame.groupby("order_hour", observed=True)["total_amount"].mean()

    hours["orders"] = hours["order_hour"].map(volume).fillna(0).astype(int)
    hours["delivered"] = hours["order_hour"].map(delivered_counts).fillna(0).astype(int)
    hours["late_orders"] = hours["order_hour"].map(late_counts).fillna(0).astype(int)
    hours["aov"] = hours["order_hour"].map(aov)
    hours["late_pct"] = (
        hours["late_orders"] / hours["delivered"].replace(0, float("nan")) * 100
    ).round(2)
    return hours


def outcome_mix(frame: pd.DataFrame) -> pd.DataFrame:
    """Order status counts and shares, largest first."""
    columns = ["order_status", "orders", "share_pct"]
    if frame.empty:
        return pd.DataFrame(columns=columns)
    counts = frame["order_status"].value_counts(dropna=False)
    table = counts.rename_axis("order_status").reset_index(name="orders")
    table["orders"] = table["orders"].astype(int)
    table["share_pct"] = (table["orders"] / len(frame) * 100).round(2)
    return table.sort_values("orders", ascending=False).reset_index(drop=True)[columns]


def zone_table(frame: pd.DataFrame, min_orders: int) -> pd.DataFrame:
    """Zone scorecard with the configured volume guard."""
    return zone_scorecard(frame, min_orders)


def restaurant_table(frame: pd.DataFrame, min_orders: int) -> pd.DataFrame:
    """Restaurant scorecard with the configured volume guard."""
    return restaurant_scorecard(frame, min_orders)


def insight_rows(payload: dict[str, Any] | None) -> pd.DataFrame:
    """Flatten the published catalogue into the table the dashboard renders."""
    columns = [
        "rank",
        "id",
        "status",
        "title",
        "affected_orders",
        "revenue_exposed_inr",
        "confidence",
    ]
    if not payload:
        return pd.DataFrame(columns=columns)

    rows: list[dict[str, Any]] = []
    for item in payload.get("insights", []):
        cost = item.get("cost", {})
        rows.append(
            {
                "rank": int(item.get("rank", 0)),
                "id": item.get("insight_id", ""),
                "status": item.get("status", "actionable"),
                "title": item.get("title", ""),
                "affected_orders": int(item.get("population", {}).get("orders", 0)),
                "revenue_exposed_inr": (
                    float(cost["revenue_exposed_inr"])
                    if "revenue_exposed_inr" in cost
                    else float("nan")
                ),
                "confidence": item.get("confidence", ""),
            }
        )
    return pd.DataFrame(rows, columns=columns)


def reconciliation_summary(payload: dict[str, Any] | None) -> ReconciliationSummary:
    """Count the checks that agree between the insight run and the EDA."""
    checks = (payload or {}).get("reconciliation", [])
    matched = sum(1 for check in checks if check.get("match"))
    return ReconciliationSummary(checks=len(checks), matched=matched)


def format_inr(value: float | None) -> str:
    """Format a rupee amount for display, tolerating missing values."""
    if value is None or pd.isna(value):
        return "—"
    return f"₹{float(value):,.0f}"


def format_pct(value: float | None, digits: int = 1) -> str:
    """Format a percentage for display, tolerating missing values."""
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):.{digits}f}%"


def format_minutes(value: float | None, digits: int = 1) -> str:
    """Format a minute value for display, tolerating missing values."""
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):.{digits}f} min"
