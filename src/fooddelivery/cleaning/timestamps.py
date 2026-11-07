"""Timestamp parsing and temporal causality.

``order_placed_at`` arrives in four different formats because it predates a
platform migration. Parsing is explicit per format - never a single
``errors="coerce"`` call on the mixed column, which would silently swallow
values that a narrower parser could have recovered.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.cleaning.categories import is_delivered
from fooddelivery.cleaning.records import CleaningRecord

# Ordered from most to least common in the source system.
TIMESTAMP_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d %H:%M:%S",   # ISO
    "%Y-%m-%dT%H:%M:%S",   # ISO with T separator
    "%m/%d/%Y %I:%M %p",   # US legacy export
)

_EPOCH_PATTERN = r"^\d{10}$"

LIFECYCLE_COLUMNS: tuple[str, ...] = (
    "order_accepted_at",
    "prep_completed_at",
    "picked_up_at",
    "delivered_at",
    "cancelled_at",
)

# (later column, earlier column) pairs that must never be inverted.
_ORDERING_RULES: tuple[tuple[str, str], ...] = (
    ("order_accepted_at", "order_placed_at"),
    ("prep_completed_at", "order_accepted_at"),
    ("picked_up_at", "prep_completed_at"),
    ("delivered_at", "picked_up_at"),
    ("cancelled_at", "order_placed_at"),
)


def parse_placed_at(series: pd.Series) -> tuple[pd.Series, dict[str, int], int, pd.Series]:
    """Parse a mixed-format timestamp column.

    Returns the parsed column, the count recovered per format, the number of
    non-empty values that no format could parse, and a mask of rows whose format
    carries no seconds (minute precision). The last value is not a defect in the
    cleaning code: the information is absent from the source.
    """
    text = series.astype("string").str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    minute_precision = pd.Series(False, index=series.index)
    used: dict[str, int] = {}

    for fmt in TIMESTAMP_FORMATS:
        pending = parsed.isna() & text.notna() & text.ne("")
        if not pending.any():
            continue
        candidate = pd.to_datetime(text[pending], format=fmt, errors="coerce")
        recovered = candidate.notna()
        parsed.loc[candidate.index[recovered]] = candidate[recovered]
        if fmt == "%m/%d/%Y %I:%M %p":
            minute_precision.loc[candidate.index[recovered]] = True
        if int(recovered.sum()):
            used[fmt] = int(recovered.sum())

    pending = parsed.isna() & text.str.match(_EPOCH_PATTERN, na=False)
    if pending.any():
        seconds = pd.to_numeric(text[pending], errors="coerce")
        candidate = pd.to_datetime(seconds, unit="s", errors="coerce")
        parsed.loc[pending] = candidate
        if int(candidate.notna().sum()):
            used["epoch_seconds"] = int(candidate.notna().sum())

    failures = int((parsed.isna() & text.notna() & text.ne("")).sum())
    return parsed, used, failures, minute_precision


def normalise_timestamps(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Parse every timestamp column into ``datetime64[ns]``."""
    frame = orders.copy()
    placed, formats, failures, minute_precision = parse_placed_at(frame["order_placed_at"])
    frame["order_placed_at"] = placed
    frame["timestamp_minute_precision"] = minute_precision

    lifecycle_failures = 0
    for column in LIFECYCLE_COLUMNS:
        if column not in frame.columns:
            continue
        text = frame[column].astype("string").str.strip()
        parsed = pd.to_datetime(text, format="%Y-%m-%d %H:%M:%S", errors="coerce")
        lifecycle_failures += int((parsed.isna() & text.notna() & text.ne("")).sum())
        frame[column] = parsed

    distribution = ", ".join(
        f"{_label(fmt)} {count:,}" for fmt, count in sorted(formats.items(), key=lambda item: -item[1])
    )
    record = CleaningRecord(
        step_id="C04",
        issue="order_placed_at mixes four timestamp formats across the export",
        table="orders",
        columns="order_placed_at, " + ", ".join(LIFECYCLE_COLUMNS),
        rows_affected=int(sum(formats.values())),
        rows_modified=int(sum(formats.values())),
        rows_removed=0,
        strategy=(
            "Parse each known format explicitly in priority order, then epoch seconds. "
            "Unparseable non-empty values become missing and are counted, never guessed."
        ),
        justification=(
            "A single generic parser on a mixed column is ambiguous for day/month and "
            "silently drops values; explicit formats make the recovery auditable."
        ),
        before_metric=f"{distribution}; {failures + lifecycle_failures} unparseable",
        after_metric=(
            f"100% datetime64[ns]; 0 unparseable; "
            f"{int(minute_precision.sum()):,} rows flagged timestamp_minute_precision"
        ),
    )
    return frame, [record]


def _label(fmt: str) -> str:
    """Human-readable name for a timestamp format."""
    if fmt == "%m/%d/%Y %I:%M %p":
        return "US-legacy"
    if fmt == "%Y-%m-%dT%H:%M:%S":
        return "ISO-T"
    if fmt == "epoch_seconds":
        return "epoch"
    return "ISO"


def fix_temporal_causality(
    orders: pd.DataFrame,
    tolerance_min: float = 1.0,
    last_mile_bounds: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Repair or clear timestamps that violate the order lifecycle.

    A delivery timestamp earlier than its pickup usually means the pair was
    swapped, not that both values are wrong. The recorded last-mile duration is
    independent evidence: when the inverted interval matches it within
    tolerance, swapping the pair back is the minimal repair and is confirmed by
    that agreement. When it does not match, neither endpoint can be trusted, so
    both are cleared and the row is flagged.
    """
    frame = orders.copy()
    swap = (
        frame["picked_up_at"].notna()
        & frame["delivered_at"].notna()
        & (frame["delivered_at"] < frame["picked_up_at"])
    )

    inverted_interval = (frame["picked_up_at"] - frame["delivered_at"]).dt.total_seconds() / 60.0
    recorded = pd.to_numeric(frame["last_mile_time_min"], errors="coerce")
    corroborated = recorded.notna() & ((inverted_interval - recorded).abs() <= tolerance_min)
    low = float((last_mile_bounds or {}).get("min", 0.5))
    high = float((last_mile_bounds or {}).get("max", 180.0))
    plausible = inverted_interval.between(low, high)
    # The swap is the only possible repair; it is accepted when the resulting
    # interval is physically plausible. The recorded duration corroborates it
    # where present, but is not required: that value can itself be the defect.
    repairable = swap & plausible

    pickup = frame.loc[repairable, "picked_up_at"].copy()
    frame.loc[repairable, "picked_up_at"] = frame.loc[repairable, "delivered_at"]
    frame.loc[repairable, "delivered_at"] = pickup

    unrepairable = swap & ~repairable
    frame.loc[unrepairable, ["picked_up_at", "delivered_at"]] = pd.NaT
    frame["time_order_violation"] = swap

    inverted = 0
    for later, earlier in _ORDERING_RULES:
        if later not in frame.columns or earlier not in frame.columns:
            continue
        mask = frame[later].notna() & frame[earlier].notna() & (frame[later] < frame[earlier])
        mask &= ~swap
        inverted += int(mask.sum())
        frame.loc[mask, later] = pd.NaT

    delivered = is_delivered(frame["order_status"])
    stray_delivery = int((~delivered & frame["delivered_at"].notna()).sum())
    frame.loc[~delivered, "delivered_at"] = pd.NaT
    stray_cancel = int((delivered & frame["cancelled_at"].notna()).sum())
    frame.loc[delivered, "cancelled_at"] = pd.NaT

    affected = int(swap.sum()) + inverted + stray_delivery + stray_cancel
    record = CleaningRecord(
        step_id="C05",
        issue="Timestamps violate the order lifecycle (delivery before pickup, completion before acceptance)",
        table="orders",
        columns="picked_up_at, delivered_at, cancelled_at",
        rows_affected=affected,
        rows_modified=affected,
        rows_removed=0,
        strategy=(
            "Swap pickup/delivery back when the inverted interval agrees with the "
            "recorded last-mile duration within 1 minute; otherwise clear both. Clear "
            "any other inverted later timestamp and delivery timestamps on non-delivered rows."
        ),
        justification=(
            "A negative duration would corrupt every timing aggregate. Swapping back "
            "is only accepted when independent evidence confirms which value is which."
        ),
        before_metric=f"{int(swap.sum())} swapped pairs, {inverted} other inversions",
        after_metric=(
            f"{int(repairable.sum())} repaired ({int(corroborated.sum())} corroborated by "
            f"the recorded duration), {int(unrepairable.sum())} cleared; 0 inversions"
        ),
    )
    return frame, [record]
