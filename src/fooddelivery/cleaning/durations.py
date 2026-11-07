"""Duration recomputation and physical bounds.

Durations exist twice in the source: as timestamps and as recorded minute
values. Recomputing from timestamps and falling back to the recorded value
gives a cross-check, and the bounds make an impossible 999-minute preparation
visible instead of letting it dominate an average.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord

_DERIVED_FROM_TIMESTAMPS: dict[str, tuple[str, str]] = {
    "preparation_time_min": ("prep_completed_at", "order_accepted_at"),
    "rider_assignment_wait_min": ("order_accepted_at", "order_placed_at"),
    "pickup_wait_min": ("picked_up_at", "prep_completed_at"),
    "last_mile_time_min": ("delivered_at", "picked_up_at"),
    "total_time_min": ("delivered_at", "order_placed_at"),
}

DURATION_COLUMNS: tuple[str, ...] = tuple(_DERIVED_FROM_TIMESTAMPS)


def _minutes_between(later: pd.Series, earlier: pd.Series) -> pd.Series:
    return (later - earlier).dt.total_seconds() / 60.0


def recompute_durations(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Recompute durations from timestamps, falling back to the recorded value."""
    frame = orders.copy()
    recomputed = 0
    disagreements = 0

    for column, (later, earlier) in _DERIVED_FROM_TIMESTAMPS.items():
        if column not in frame.columns:
            continue
        derived = _minutes_between(frame[later], frame[earlier])
        recorded = pd.to_numeric(frame[column], errors="coerce")
        overlap = derived.notna() & recorded.notna()
        disagreements += int((overlap & ((derived - recorded).abs() > 0.5)).sum())
        recomputed += int(derived.notna().sum())
        frame[column] = derived.where(derived.notna(), recorded).round(2)

    record = CleaningRecord(
        step_id="C10",
        issue="Durations are stored separately from the timestamps they derive from",
        table="orders",
        columns=", ".join(_DERIVED_FROM_TIMESTAMPS),
        rows_affected=recomputed,
        rows_modified=recomputed,
        rows_removed=0,
        strategy=(
            "Recompute each duration from its timestamps; fall back to the recorded "
            "value only where a timestamp is missing; log values that disagree by >0.5 min."
        ),
        justification=(
            "Timestamps are the stronger evidence. Keeping the fallback preserves "
            "orders whose timestamps were cleared for causality violations."
        ),
        before_metric=f"{recomputed:,} durations recomputed, {disagreements:,} disagreed with the recording",
        after_metric="Durations consistent with timestamps where both exist",
    )
    return frame, [record]


def apply_duration_bounds(
    orders: pd.DataFrame, bounds: dict[str, dict[str, float]]
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Set physically impossible durations to missing and flag the rows."""
    frame = orders.copy()
    outlier = pd.Series(False, index=frame.index)
    detail: list[str] = []

    for column, limits in bounds.items():
        if column not in frame.columns:
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        low, high = float(limits["min"]), float(limits["max"])
        invalid = values.notna() & ((values < low) | (values > high))
        if bool(invalid.any()):
            detail.append(f"{column}: {int(invalid.sum())}")
        outlier |= invalid
        frame.loc[invalid, column] = np.nan

    frame["duration_outlier"] = outlier
    affected = int(outlier.sum())
    record = CleaningRecord(
        step_id="C11",
        issue="Impossible durations (999-minute preparation, sub-minute last mile)",
        table="orders",
        columns=", ".join(bounds),
        rows_affected=affected,
        rows_modified=affected,
        rows_removed=0,
        strategy="Apply physical bounds from config/cleaning.yaml; out-of-range values become missing.",
        justification=(
            "Clipping to the bound would fabricate a plausible value. Missing plus a "
            "flag keeps the record honest and lets analysis exclude it."
        ),
        before_metric=", ".join(detail) if detail else "0 out-of-range values",
        after_metric=f"0 out-of-range; {affected} rows flagged duration_outlier",
    )
    return frame, [record]


def check_duration_consistency(
    orders: pd.DataFrame, tolerance: float = 1.0
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Flag orders whose stages do not add up to the reported total."""
    frame = orders.copy()
    stages = [
        "rider_assignment_wait_min",
        "preparation_time_min",
        "pickup_wait_min",
        "last_mile_time_min",
    ]
    available = [column for column in stages if column in frame.columns]
    total = pd.to_numeric(frame["total_time_min"], errors="coerce")
    component_sum = sum(pd.to_numeric(frame[column], errors="coerce") for column in available)
    inconsistent = total.notna() & component_sum.notna() & ((total - component_sum).abs() > tolerance)

    frame["duration_inconsistent"] = inconsistent
    affected = int(inconsistent.sum())
    record = CleaningRecord(
        step_id="C12",
        issue="Stage durations do not sum to the reported end-to-end duration",
        table="orders",
        columns="total_time_min, " + ", ".join(available),
        rows_affected=affected,
        rows_modified=0,
        rows_removed=0,
        strategy=(
            f"Flag rows where the stage sum differs from total_time_min by more than "
            f"{tolerance} min; keep the values for root-cause review."
        ),
        justification=(
            "A mismatch means one of the two sources is wrong. Silently rescaling "
            "would hide a pipeline defect."
        ),
        before_metric=f"{affected:,} inconsistent rows",
        after_metric=f"{affected:,} flagged duration_inconsistent",
    )
    return frame, [record]


def duration_summary(orders: pd.DataFrame) -> dict[str, Any]:
    """Describe duration coverage after cleaning."""
    return {
        column: {
            "non_null": int(pd.to_numeric(orders[column], errors="coerce").notna().sum()),
            "median": float(pd.to_numeric(orders[column], errors="coerce").median()),
        }
        for column in DURATION_COLUMNS
        if column in orders.columns
    }
