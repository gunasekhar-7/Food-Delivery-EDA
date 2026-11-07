"""Derived analysis columns.

These columns are computed once, here, instead of in each notebook. The rule is
that a derived column must be reproducible from the contract columns alone, so
two analysts cannot disagree about what "late" means.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord


def add_derived_fields(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Add time dimensions, lateness and revenue shares."""
    frame = orders.copy()
    placed = frame["order_placed_at"]

    frame["order_date"] = placed.dt.normalize()
    frame["order_hour"] = placed.dt.hour.astype("Int64")
    frame["order_day_of_week"] = placed.dt.day_name()
    frame["order_month"] = placed.dt.month.astype("Int64")
    frame["order_year"] = placed.dt.year.astype("Int64")
    frame["is_weekend"] = placed.dt.dayofweek.ge(5)

    delivered = frame["order_status"].eq("Delivered")
    total = pd.to_numeric(frame["total_time_min"], errors="coerce")
    promised = pd.to_numeric(frame["promised_eta_min"], errors="coerce")

    frame["late_by_min"] = np.where(delivered, np.maximum(0.0, total - promised), np.nan)
    frame["is_late"] = pd.Series(pd.NA, index=frame.index, dtype="boolean")
    measurable = delivered & total.notna() & promised.notna()
    frame.loc[measurable, "is_late"] = (total[measurable] > promised[measurable]).astype("boolean")

    safe_total = total.where(total.gt(0))
    frame["prep_share_pct"] = (
        pd.to_numeric(frame["preparation_time_min"], errors="coerce") / safe_total * 100
    ).round(2)
    frame["last_mile_share_pct"] = (
        pd.to_numeric(frame["last_mile_time_min"], errors="coerce") / safe_total * 100
    ).round(2)

    subtotal = pd.to_numeric(frame["subtotal"], errors="coerce")
    discount = pd.to_numeric(frame["discount"], errors="coerce")
    frame["net_food_revenue"] = np.where(delivered, subtotal - discount, np.nan)

    record = CleaningRecord(
        step_id="C18",
        issue="Time dimensions and lateness are needed by every downstream analysis",
        table="orders",
        columns="order_date, order_hour, is_late, late_by_min, prep_share_pct, net_food_revenue",
        rows_affected=int(len(frame)),
        rows_modified=int(len(frame)),
        rows_removed=0,
        strategy=(
            "Derive calendar fields from order_placed_at; define lateness as "
            "total_time_min > promised_eta_min for delivered orders only; compute stage "
            "shares against total_time_min and net food revenue as subtotal - discount."
        ),
        justification=(
            "One definition, computed once. Lateness is left undefined rather than "
            "False for non-delivered orders, because 'not late' would be a claim about "
            "an order that never arrived."
        ),
        before_metric="Derived fields absent",
        after_metric=(
            f"{int(frame['is_late'].notna().sum()):,} delivered orders with a lateness "
            f"verdict; {int(frame['is_late'].fillna(False).sum()):,} late"
        ),
    )
    return frame, [record]
