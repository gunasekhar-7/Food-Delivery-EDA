"""Demand shape: hour of day, day of week and month.

Volume counts every placed order, because a cancelled order still consumed
kitchen or rider capacity. Lateness is only defined on delivered orders and is
therefore computed on that subset even when the row set is the full fact table.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from fooddelivery.analysis.prep import DELIVERED

WEEKDAY_ORDER = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def _demand(frame: pd.DataFrame, key: str) -> pd.DataFrame:
    """Aggregate volume, delivered volume, lateness and AOV by a single key."""
    is_delivered = frame["order_status"].eq(DELIVERED)
    work = frame.assign(
        _delivered=is_delivered,
        _late=frame["is_late"].fillna(False).astype(bool),
        _amount=pd.to_numeric(frame["total_amount"], errors="coerce").where(is_delivered),
    )
    table = (
        work.groupby(key, dropna=False, observed=True)
        .agg(
            orders=("order_id", "size"),
            delivered=("_delivered", "sum"),
            late=("_late", "sum"),
            aov=("_amount", "mean"),
        )
        .reset_index()
    )
    table["late_pct"] = (table["late"] / table["delivered"].replace(0, np.nan) * 100).round(2)
    table["share_pct"] = (table["orders"] / len(frame) * 100).round(2) if len(frame) else np.nan
    table["aov"] = table["aov"].round(2)
    return table.drop(columns="late")[[key, "orders", "share_pct", "delivered", "late_pct", "aov"]]


def demand_by_hour(analysis: pd.DataFrame) -> pd.DataFrame:
    """Orders, lateness and AOV for each hour of the day."""
    table = _demand(analysis, "order_hour")
    return table.sort_values("order_hour").reset_index(drop=True)


def demand_by_weekday(analysis: pd.DataFrame) -> pd.DataFrame:
    """Orders, lateness and AOV for each weekday, Monday first."""
    table = _demand(analysis, "order_day_of_week")
    table["_order"] = pd.Categorical(
        table["order_day_of_week"], categories=WEEKDAY_ORDER, ordered=True
    )
    table = table.sort_values("_order").drop(columns="_order")
    return table.reset_index(drop=True)


def monthly_trend(analysis: pd.DataFrame) -> pd.DataFrame:
    """Orders, lateness and AOV by calendar month."""
    work = analysis.assign(
        month_start=analysis["order_date"].dt.to_period("M").dt.to_timestamp()
    )
    table = _demand(work, "month_start")
    return table.sort_values("month_start").reset_index(drop=True)


def growth_summary(monthly: pd.DataFrame) -> dict[str, Any]:
    """First-versus-last month comparison.

    Boundary months can be partial if the snapshot does not start or end on a
    month boundary; the report says so rather than presenting the change as a
    clean like-for-like growth rate.
    """
    if len(monthly) < 2:
        return {"months": int(len(monthly))}
    first = monthly.iloc[0]
    last = monthly.iloc[-1]
    first_orders = float(first["orders"])
    last_orders = float(last["orders"])
    return {
        "months": int(len(monthly)),
        "first_month": pd.Timestamp(first["month_start"]).strftime("%Y-%m"),
        "last_month": pd.Timestamp(last["month_start"]).strftime("%Y-%m"),
        "orders_first": int(first_orders),
        "orders_last": int(last_orders),
        "orders_change_pct": (
            round((last_orders - first_orders) / first_orders * 100, 2)
            if first_orders
            else float("nan")
        ),
        "late_pct_first": float(first["late_pct"]),
        "late_pct_last": float(last["late_pct"]),
    }
