"""Altair chart builders used by the dashboard.

Each function is pure and returns a chart object, so the app only arranges
components and the chart logic can be asserted in tests.
"""

from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd

ACCENT = "#E4572E"
LATE = "#C44536"
ON_TIME = "#2A9D8F"
NEUTRAL = "#264653"
MUTED = "#6B7280"


def _titled(chart: Any, title: str, height: int = 260) -> Any:
    """Apply the shared visual treatment to a chart."""
    return (
        chart.properties(title=title, height=height)
        .configure_view(stroke=None)
        .configure_axis(
            grid=True,
            gridOpacity=0.15,
            domain=False,
            labelColor=MUTED,
            titleColor=MUTED,
        )
    )


def demand_by_hour_chart(profile: pd.DataFrame) -> Any:
    """Orders placed in each hour of the day."""
    chart = (
        alt.Chart(profile)
        .mark_bar(color=ACCENT, size=18)
        .encode(
            x=alt.X("order_hour:O", title="Hour of day", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("orders:Q", title="Orders"),
            tooltip=[
                alt.Tooltip("order_hour:O", title="Hour"),
                alt.Tooltip("orders:Q", title="Orders", format=","),
                alt.Tooltip("late_pct:Q", title="Late rate", format=".1f"),
            ],
        )
    )
    return _titled(chart, "Demand by hour", 260)


def lateness_by_hour_chart(profile: pd.DataFrame) -> Any:
    """Late rate for each hour, on its own scale."""
    data = profile.dropna(subset=["late_pct"])
    chart = (
        alt.Chart(data)
        .mark_line(color=LATE, point=alt.OverlayMarkDef(color=LATE, size=45))
        .encode(
            x=alt.X("order_hour:O", title="Hour of day", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("late_pct:Q", title="Late rate (%)"),
            tooltip=[
                alt.Tooltip("order_hour:O", title="Hour"),
                alt.Tooltip("late_pct:Q", title="Late rate", format=".1f"),
                alt.Tooltip("delivered:Q", title="Delivered", format=","),
            ],
        )
    )
    return _titled(chart, "Late rate by hour", 260)


def outcome_chart(mix: pd.DataFrame) -> Any:
    """Share of orders by status."""
    chart = (
        alt.Chart(mix)
        .mark_bar(color=NEUTRAL)
        .encode(
            y=alt.Y("order_status:N", sort="-x", title=None),
            x=alt.X("share_pct:Q", title="Share of orders (%)"),
            tooltip=[
                alt.Tooltip("order_status:N", title="Status"),
                alt.Tooltip("orders:Q", title="Orders", format=","),
                alt.Tooltip("share_pct:Q", title="Share", format=".1f"),
            ],
        )
    )
    return _titled(chart, "Order outcomes", 210)


def zone_chart(zones: pd.DataFrame, top_n: int = 10) -> Any:
    """Late rate of the slowest zones."""
    chart = (
        alt.Chart(zones.head(top_n))
        .mark_bar(color=LATE)
        .encode(
            y=alt.Y("zone_name:N", sort="-x", title=None),
            x=alt.X("late_pct:Q", title="Late rate (%)"),
            tooltip=[
                alt.Tooltip("zone_name:N", title="Zone"),
                alt.Tooltip("orders:Q", title="Orders", format=","),
                alt.Tooltip("delivered:Q", title="Delivered", format=","),
                alt.Tooltip("late_pct:Q", title="Late rate", format=".1f"),
            ],
        )
    )
    return _titled(chart, f"Slowest zones (top {min(top_n, len(zones))})", 300)


def restaurant_chart(restaurants: pd.DataFrame, top_n: int = 10) -> Any:
    """Late rate of the slowest restaurants above the volume guard."""
    chart = (
        alt.Chart(restaurants.head(top_n))
        .mark_bar(color=LATE)
        .encode(
            y=alt.Y("restaurant_name:N", sort="-x", title=None),
            x=alt.X("late_pct:Q", title="Late rate (%)"),
            tooltip=[
                alt.Tooltip("restaurant_name:N", title="Restaurant"),
                alt.Tooltip("orders:Q", title="Orders", format=","),
                alt.Tooltip("delivered:Q", title="Delivered", format=","),
                alt.Tooltip("late_pct:Q", title="Late rate", format=".1f"),
            ],
        )
    )
    return _titled(chart, f"Slowest restaurants (top {min(top_n, len(restaurants))})", 300)


def stage_mix_chart(eda: dict[str, Any] | None) -> Any | None:
    """Where mean delivery time goes, from the published EDA metrics."""
    if not eda:
        return None
    stages = pd.DataFrame(eda.get("performance", {}).get("stages", []))
    if stages.empty:
        return None
    chart = (
        alt.Chart(stages)
        .mark_bar(color=ON_TIME)
        .encode(
            y=alt.Y("stage:N", sort="-x", title=None),
            x=alt.X("share_of_total_pct:Q", title="Share of mean total time (%)"),
            tooltip=[
                alt.Tooltip("stage:N", title="Stage"),
                alt.Tooltip("mean_min:Q", title="Mean minutes", format=".1f"),
                alt.Tooltip("median_min:Q", title="Median minutes", format=".1f"),
                alt.Tooltip("share_of_total_pct:Q", title="Share", format=".1f"),
            ],
        )
    )
    return _titled(chart, "Where delivery time goes", 240)
