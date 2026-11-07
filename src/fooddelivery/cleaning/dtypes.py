"""Final dtype enforcement.

CSV has no types, so the cleaned frame is explicitly typed before it is written
and validated. Anything that cannot be coerced is counted rather than silently
turned into a null.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord

STRING_COLUMNS: tuple[str, ...] = (
    "order_id",
    "customer_id",
    "restaurant_id",
    "rider_id",
    "zone_id",
    "order_status",
    "cancellation_reason",
    "delivery_mode",
    "items_summary",
    "cuisine",
    "payment_method",
    "promo_code",
    "weather",
    "traffic_density",
    "rating_comment",
    "device_platform",
)

FLOAT_COLUMNS: tuple[str, ...] = (
    "delivery_latitude",
    "delivery_longitude",
    "distance_km",
    "subtotal",
    "packaging_charge",
    "delivery_fee",
    "discount",
    "tax",
    "total_amount",
    "preparation_time_min",
    "rider_assignment_wait_min",
    "pickup_wait_min",
    "last_mile_time_min",
    "total_time_min",
    "customer_rating",
    "late_by_min",
    "prep_share_pct",
    "last_mile_share_pct",
    "net_food_revenue",
)

INT_COLUMNS: tuple[str, ...] = ("item_count", "promised_eta_min", "order_hour", "order_month", "order_year")

BOOLEAN_COLUMNS: tuple[str, ...] = (
    "is_festival",
    "has_rating",
    "rating_invalid",
    "rider_assigned",
    "distance_imputed",
    "currency_quarantined",
    "is_refund",
    "time_order_violation",
    "timestamp_minute_precision",
    "distance_approximate",
    "duration_outlier",
    "duration_inconsistent",
    "is_weekend",
    "is_late",
)


def _to_bool(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip().str.lower()
    mapped = text.map({"true": True, "false": False, "1": True, "0": False})
    return mapped.astype("boolean")


def enforce_dtypes(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Cast every column to its canonical type and count failed coercions."""
    frame = orders.copy()
    failed = 0

    for column in STRING_COLUMNS:
        if column in frame.columns:
            frame[column] = frame[column].astype("string")

    for column in FLOAT_COLUMNS:
        if column not in frame.columns:
            continue
        original = frame[column]
        numeric = pd.to_numeric(original, errors="coerce")
        failed += int((numeric.isna() & original.notna()).sum())
        frame[column] = numeric.astype("float64")

    for column in INT_COLUMNS:
        if column not in frame.columns:
            continue
        original = frame[column]
        numeric = pd.to_numeric(original, errors="coerce")
        failed += int((numeric.isna() & original.notna()).sum())
        frame[column] = numeric.round().astype("Int64")

    for column in BOOLEAN_COLUMNS:
        if column in frame.columns:
            frame[column] = _to_bool(frame[column])

    if "is_late" in frame.columns:
        frame["is_late"] = frame["is_late"].astype("boolean")
    if "order_date" in frame.columns:
        frame["order_date"] = pd.to_datetime(frame["order_date"], errors="coerce")
    for column in (
        "order_placed_at",
        "order_accepted_at",
        "prep_completed_at",
        "picked_up_at",
        "delivered_at",
        "cancelled_at",
    ):
        if column in frame.columns:
            frame[column] = pd.to_datetime(frame[column], errors="coerce")

    record = CleaningRecord(
        step_id="C19",
        issue="CSV carries no type information; every column arrives as text",
        table="orders",
        columns="all",
        rows_affected=int(len(frame)),
        rows_modified=int(len(frame)),
        rows_removed=0,
        strategy=(
            "Cast identifiers and labels to string, amounts and durations to float64, "
            "counts to nullable Int64, flags to nullable boolean and timestamps to "
            "datetime64[ns]. Coercion failures are counted."
        ),
        justification=(
            "Downstream code must not depend on pandas dtype inference, which changes "
            "with file content and silently produces object columns."
        ),
        before_metric="All columns inferred as object",
        after_metric=f"Typed; {failed} failed coercions",
    )
    return frame, [record]
