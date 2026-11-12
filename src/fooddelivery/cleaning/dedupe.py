"""Duplicate removal.

Two distinct problems are handled separately because they need different rules:

* exact duplicates - the export repeated a row byte-for-byte;
* conflicting duplicates - the same order key appears with different values, so
  one copy must be chosen and the conflict recorded.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.cleaning.money import to_numeric_amount
from fooddelivery.cleaning.records import CleaningRecord


def drop_exact_duplicates(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Remove byte-identical rows, keeping the first occurrence."""
    duplicate_mask = orders.duplicated(keep="first")
    removed = int(duplicate_mask.sum())
    frame = orders.loc[~duplicate_mask].reset_index(drop=True)

    record = CleaningRecord(
        step_id="C02",
        issue="The export contains byte-identical duplicate rows",
        table="orders",
        columns="all",
        rows_affected=removed,
        rows_modified=0,
        rows_removed=removed,
        strategy="Drop exact duplicates, keeping the first occurrence.",
        justification=(
            "At-least-once delivery in the export job produces exact repeats; every "
            "aggregate (orders, revenue, ratings) would otherwise be inflated."
        ),
        before_metric=f"{len(orders):,} rows, {removed:,} exact duplicates",
        after_metric=f"{len(frame):,} rows, 0 exact duplicates",
    )
    return frame, [record]


def drop_conflicting_duplicates(
    orders: pd.DataFrame, columns: tuple[str, ...] = ("total_amount",)
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Keep one row per order key and record any conflicting values.

    The first occurrence wins because export order is the only tie-breaker the
    source provides; choosing by value would invent a business rule.
    """
    duplicated = orders["order_id"].duplicated(keep="first")
    removed = int(duplicated.sum())

    conflicts = 0
    if removed and all(column in orders.columns for column in columns):
        first = orders.loc[~duplicated].set_index("order_id")
        repeats = orders.loc[duplicated].set_index("order_id")
        for column in columns:
            # Map from unique first occurrences so 3+ copies of an order_id align cleanly.
            left = to_numeric_amount(first[column]).round(2).reindex(repeats.index)
            right = to_numeric_amount(repeats[column]).round(2)
            mismatch = left.ne(right) & ~(left.isna() & right.isna())
            conflicts += int(mismatch.sum())

    frame = orders.loc[~duplicated].reset_index(drop=True)
    record = CleaningRecord(
        step_id="C03",
        issue="Duplicate order keys reappear with conflicting field values",
        table="orders",
        columns="order_id, " + ", ".join(columns),
        rows_affected=removed,
        rows_modified=0,
        rows_removed=removed,
        strategy=(
            "Keep the first occurrence per order_id; count conflicting values in the "
            "discarded copies so the conflict is visible, not hidden."
        ),
        justification=(
            "One row per order is the declared grain. Keeping the first record is the "
            "only deterministic rule the source supports."
        ),
        before_metric=f"{len(orders):,} rows, {removed:,} duplicate order keys",
        after_metric=f"{len(frame):,} rows, 0 duplicate order keys, {conflicts} value conflicts logged",
    )
    return frame, [record]
