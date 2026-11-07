"""Quarantine handling.

Some records cannot be repaired without inventing information. Those records are
not deleted: they are moved to a quarantine file with a reason, so the primary
table stays contract-valid and the excluded rows remain inspectable.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord

REASON_COLUMN = "quarantine_reason"


def split_quarantine(
    orders: pd.DataFrame,
    mask: pd.Series,
    reason: str,
    issue: str,
    strategy: str,
    justification: str,
    step_id: str = "C07",
) -> tuple[pd.DataFrame, pd.DataFrame, list[CleaningRecord]]:
    """Move flagged rows out of the clean table into a quarantine frame."""
    mask = mask.fillna(False).astype(bool)
    quarantined = orders.loc[mask].copy()
    quarantined[REASON_COLUMN] = reason
    kept = orders.loc[~mask].reset_index(drop=True)

    record = CleaningRecord(
        step_id=step_id,
        issue=issue,
        table="orders",
        columns="all monetary columns",
        rows_affected=int(mask.sum()),
        rows_modified=0,
        rows_removed=int(mask.sum()),
        strategy=strategy,
        justification=justification,
        before_metric=f"{len(orders):,} rows, {int(mask.sum()):,} quarantined",
        after_metric=(
            f"{len(kept):,} rows in the clean table; "
            f"{int(mask.sum()):,} preserved in orders_quarantined.csv"
        ),
    )
    return kept, quarantined, [record]
