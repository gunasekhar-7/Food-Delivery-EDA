"""Missing-value policy.

Filling every hole is not cleaning; it is inventing data. This module applies a
policy that distinguishes three cases:

* **Structurally missing** - a rider was never assigned, so there is no rider.
  Preserve and flag.
* **Missing not at random** - a customer chose not to rate a bad order.
  Imputing a mean rating would inflate satisfaction and remove the very signal
  the analysis is looking for. Preserve and flag.
* **Recoverable from other columns** - distance can be reconstructed from
  coordinates. Impute, flag, and keep the method in the log.

The policy itself lives in ``config/cleaning.yaml`` so it is reviewable without
reading code.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord


def apply_rating_policy(
    orders: pd.DataFrame, config: dict[str, Any]
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Coerce ratings, keep 1-5, and never impute the missing ones."""
    frame = orders.copy()
    assumptions = config["assumptions"]
    low = float(assumptions["min_valid_rating"])
    high = float(assumptions["max_valid_rating"])

    raw = frame["customer_rating"]
    present = raw.astype("string").str.strip().fillna("").ne("")
    numeric = pd.to_numeric(raw, errors="coerce")
    valid = numeric.between(low, high)
    invalid = present & ~valid

    frame["customer_rating"] = numeric.where(valid)
    frame["has_rating"] = frame["customer_rating"].notna()
    frame["rating_invalid"] = invalid

    record = CleaningRecord(
        step_id="C15",
        issue="Ratings contain placeholders ('4 stars', '-', 'N/A') and out-of-range values (0, 6)",
        table="orders",
        columns="customer_rating",
        rows_affected=int(invalid.sum()),
        rows_modified=int(invalid.sum()),
        rows_removed=0,
        strategy=(
            "Coerce to numeric, keep values in [1, 5], set everything else to missing "
            "and flag it. No imputation."
        ),
        justification=(
            "Rating non-response is behavioural, not random: unhappy customers are less "
            "likely to rate. Imputing a mean would bias satisfaction upwards and erase "
            "the lateness signal Phase 3 measures."
        ),
        before_metric=f"{int(invalid.sum()):,} invalid ratings, {int(present.sum()):,} present",
        after_metric=f"{int(frame['customer_rating'].notna().sum()):,} valid ratings, {int(invalid.sum()):,} flagged invalid",
    )
    return frame, [record]


def apply_rider_policy(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Preserve missing riders and expose assignment as a flag."""
    frame = orders.copy()
    frame["rider_assigned"] = frame["rider_id"].notna()
    affected = int((~frame["rider_assigned"]).sum())

    record = CleaningRecord(
        step_id="C16",
        issue="rider_id is null for orders that were never assigned a rider",
        table="orders",
        columns="rider_id",
        rows_affected=affected,
        rows_modified=0,
        rows_removed=0,
        strategy="Preserve the null and expose rider_assigned for filtering.",
        justification=(
            "This is correct missingness, not an error. Imputing a rider would "
            "attribute undelivered orders to a partner who never touched them."
        ),
        before_metric=f"{affected:,} orders without a rider",
        after_metric=f"{affected:,} orders flagged rider_assigned=False",
    )
    return frame, [record]


def apply_reason_policy(
    orders: pd.DataFrame, filler: str = "Unspecified"
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Give non-delivered orders without a reason an explicit placeholder."""
    frame = orders.copy()
    non_delivered = frame["order_status"].ne("Delivered")
    missing = non_delivered & frame["cancellation_reason"].isna()
    frame.loc[missing, "cancellation_reason"] = filler
    affected = int(missing.sum())

    record = CleaningRecord(
        step_id="C17",
        issue="Non-delivered orders without a recorded cancellation reason",
        table="orders",
        columns="cancellation_reason",
        rows_affected=affected,
        rows_modified=affected,
        rows_removed=0,
        strategy=f"Fill with the explicit constant '{filler}' so the bucket is visible.",
        justification=(
            "A dedicated 'Unspecified' category keeps the reason breakdown additive; "
            "leaving nulls would silently drop these orders from that view."
        ),
        before_metric=f"{affected:,} non-delivered orders with no reason",
        after_metric=f"0 nulls; {affected:,} labelled '{filler}'",
    )
    return frame, [record]


def impute_by_group_median(
    frame: pd.DataFrame, column: str, group_column: str, fallback: float | None = None
) -> tuple[pd.DataFrame, int]:
    """Generic group-median imputer, used only where a geometric estimate is impossible.

    Kept small and tested on its own so the distance pipeline can fall back when
    coordinates are missing, without duplicating imputation logic.
    """
    out = frame.copy()
    missing = out[column].isna()
    if not bool(missing.any()):
        return out, 0

    grouped = out.groupby(group_column, dropna=True)[column].transform("median")
    out.loc[missing, column] = grouped[missing]
    still_missing = out[column].isna()
    if fallback is not None and bool(still_missing.any()):
        out.loc[still_missing, column] = fallback
    imputed = int(missing.sum() - out[column].isna().sum())
    return out, imputed


def missingness_summary(orders: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Null rate per column, for the before/after report."""
    return {
        column: {
            "nulls": int(orders[column].isna().sum()),
            "null_pct": round(float(orders[column].isna().mean()) * 100, 2),
        }
        for column in orders.columns
        if bool(orders[column].isna().any())
    }


def constant_series(value: object, index: pd.Index) -> pd.Series:
    """Helper for creating a typed constant column."""
    return pd.Series(np.full(len(index), value), index=index)
