"""Analysis-ready frames and the single aggregation used by every dimension.

Phase 3 reads ``data/processed/`` and nothing else. The joins happen once, here,
so every dimension works on the same grain, the same lateness definition and the
same financial filters. A metric that appears in two sections is computed by the
same function, not by two similar-looking group-bys.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from fooddelivery.config import Settings
from fooddelivery.ingestion.loaders import read_processed_tables

DELIVERED = "Delivered"
MIN_ORDERS_FOR_RANKING = 100

_REQUIRED_ORDER_COLUMNS = (
    "order_id",
    "customer_id",
    "restaurant_id",
    "zone_id",
    "order_status",
    "order_date",
    "order_hour",
    "order_day_of_week",
    "is_weekend",
    "is_late",
    "late_by_min",
    "total_time_min",
    "preparation_time_min",
    "prep_share_pct",
    "last_mile_time_min",
    "promised_eta_min",
    "customer_rating",
    "total_amount",
    "distance_km",
    "weather",
    "traffic_density",
    "delivery_mode",
)

_SCORECARD_COLUMNS = [
    "orders",
    "delivered",
    "late_pct",
    "median_total_min",
    "median_prep_min",
    "median_last_mile_min",
    "median_distance_km",
    "aov",
    "mean_rating",
    "rating_coverage_pct",
]


class AnalysisError(RuntimeError):
    """Raised when the cleaned snapshot cannot support the analysis."""


def analysis_frame(tables: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Join the cleaned fact table to its dimensions, keeping one row per order."""
    orders = tables["orders"]
    missing = [column for column in _REQUIRED_ORDER_COLUMNS if column not in orders.columns]
    if missing:
        raise AnalysisError(
            "Cleaned orders are missing analysis columns: " + ", ".join(missing)
            + ". Re-run `clean` to rebuild the derived fields."
        )

    frame = orders.copy()
    frame["order_date"] = pd.to_datetime(frame["order_date"]).dt.normalize()

    frame = frame.merge(
        tables["restaurants"][
            [
                "restaurant_id",
                "restaurant_name",
                "cuisine_primary",
                "quality_score",
                "kitchen_capacity_per_hour",
            ]
        ],
        on="restaurant_id",
        how="left",
        validate="many_to_one",
    )
    frame = frame.merge(
        tables["zones"][
            ["zone_id", "zone_name", "zone_type", "city", "rider_supply_index", "demand_weight"]
        ],
        on="zone_id",
        how="left",
        validate="many_to_one",
    )
    frame = frame.merge(
        tables["customers"][["customer_id", "customer_tier", "is_subscriber"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    frame = frame.merge(
        tables["riders"][["rider_id", "vehicle_type", "avg_rating"]].rename(
            columns={"avg_rating": "rider_avg_rating"}
        ),
        on="rider_id",
        how="left",
        validate="many_to_one",
    )

    calendar = tables["calendar"][
        [
            "calendar_date",
            "is_holiday",
            "holiday_name",
            "is_payday_window",
            "is_festival",
            "festival_name",
        ]
    ].rename(columns={"is_festival": "calendar_festival"})
    calendar["calendar_date"] = pd.to_datetime(calendar["calendar_date"]).dt.normalize()
    frame = frame.merge(
        calendar,
        left_on="order_date",
        right_on="calendar_date",
        how="left",
        validate="many_to_one",
    ).drop(columns="calendar_date")
    return frame


def load_analysis_frame(
    settings: Settings | None = None, processed_dir: Path | None = None
) -> pd.DataFrame:
    """Read the cleaned snapshot and join its dimensions."""
    return analysis_frame(read_processed_tables(settings, processed_dir))


def delivered(frame: pd.DataFrame) -> pd.DataFrame:
    """Return only delivered orders, the population every timing metric uses."""
    return frame[frame["order_status"].eq(DELIVERED)]


def scorecard(
    frame: pd.DataFrame,
    keys: str | Sequence[str],
    min_orders: int = 0,
) -> pd.DataFrame:
    """Aggregate volume, lateness, timings and satisfaction by one or more keys.

    ``min_orders`` counts every placed order, not only delivered ones: a
    restaurant with activity but few completions is still included in the
    volume guard, so its lateness figure is never based on a tiny sample.
    """
    key_columns = [keys] if isinstance(keys, str) else list(keys)
    if frame.empty:
        return pd.DataFrame(columns=key_columns + _SCORECARD_COLUMNS)

    measured = frame["is_late"].fillna(False).astype(bool)
    is_delivered = frame["order_status"].eq(DELIVERED)
    rating = pd.to_numeric(frame["customer_rating"], errors="coerce")
    work = frame.assign(
        _delivered=is_delivered,
        _late=measured,
        _rating=rating,
        _aov=pd.to_numeric(frame["total_amount"], errors="coerce").where(is_delivered),
    )
    grouped = work.groupby(key_columns, dropna=False, observed=True)
    table = grouped.agg(
        orders=("order_id", "size"),
        delivered=("_delivered", "sum"),
        late=("_late", "sum"),
        median_total_min=("total_time_min", "median"),
        median_prep_min=("preparation_time_min", "median"),
        median_last_mile_min=("last_mile_time_min", "median"),
        median_distance_km=("distance_km", "median"),
        aov=("_aov", "mean"),
        mean_rating=("_rating", "mean"),
        rated=("_rating", "count"),
    ).reset_index()

    table["late_pct"] = (table["late"] / table["delivered"].replace(0, np.nan) * 100).round(2)
    table["rating_coverage_pct"] = (
        table["rated"] / table["delivered"].replace(0, np.nan) * 100
    ).round(2)
    table = table.drop(columns=["late", "rated"])
    table = table[key_columns + _SCORECARD_COLUMNS]
    if min_orders > 0:
        table = table[table["orders"] >= min_orders]
    return table.sort_values("late_pct", ascending=False, na_position="last").reset_index(drop=True)
