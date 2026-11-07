"""Operations: outcomes, cancellation reasons and the weather/traffic effect."""

from __future__ import annotations

import pandas as pd

from fooddelivery.analysis.prep import DELIVERED, scorecard


def outcome_mix(analysis: pd.DataFrame) -> pd.DataFrame:
    """Share of every final order status."""
    columns = ["order_status", "orders", "share_pct"]
    if analysis.empty:
        return pd.DataFrame(columns=columns)
    table = (
        analysis["order_status"]
        .value_counts(dropna=False)
        .rename_axis("order_status")
        .reset_index(name="orders")
    )
    table["share_pct"] = (table["orders"] / len(analysis) * 100).round(2)
    return table.sort_values("orders", ascending=False).reset_index(drop=True)[columns]


def cancellation_reasons(analysis: pd.DataFrame) -> pd.DataFrame:
    """Recorded reasons for non-delivered orders, including 'Not recorded'."""
    columns = ["reason", "orders", "share_pct"]
    non_delivered = analysis[~analysis["order_status"].eq(DELIVERED)]
    if non_delivered.empty:
        return pd.DataFrame(columns=columns)
    table = (
        non_delivered["cancellation_reason"]
        .fillna("Not recorded")
        .value_counts()
        .rename_axis("reason")
        .reset_index(name="orders")
    )
    table["share_pct"] = (table["orders"] / len(non_delivered) * 100).round(2)
    return table.reset_index(drop=True)[columns]


def weather_impact(analysis: pd.DataFrame) -> pd.DataFrame:
    """Lateness and timings by weather condition."""
    return scorecard(analysis, "weather").reset_index(drop=True)


def traffic_impact(analysis: pd.DataFrame) -> pd.DataFrame:
    """Lateness and timings by traffic density."""
    return scorecard(analysis, "traffic_density").reset_index(drop=True)
