"""Distance parsing and geometric imputation.

The source stores distance as buckets (``<1km``), rounded units (``4km``) and
free text (``3.5 km``), with blanks. A blank is not zero: a zero-distance
delivery is physically impossible and would silently drag down every
distance-versus-time relationship, so blanks are imputed from coordinates.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord
from fooddelivery.generation.model import haversine_km


def parse_distance_values(
    series: pd.Series, sub_km_value: float = 0.5
) -> tuple[pd.Series, dict[str, int], pd.Series]:
    """Parse mixed distance formats into kilometres.

    Returns the numeric column, a count of how each format was recovered, and a
    mask of values that were rounded by the source format (bucket or whole-km).
    Those rows are usable but cannot equal the true distance.
    """
    text = series.astype("string").str.strip().str.lower()
    values = pd.Series(np.nan, index=series.index, dtype="float64")
    counts = {"bucket": 0, "unit": 0, "plain": 0, "missing": 0}

    bucket = text.str.fullmatch(r"<\s*1\s*km", na=False)
    values.loc[bucket] = sub_km_value
    counts["bucket"] = int(bucket.sum())

    with_unit = text.str.extract(r"^(\d+(?:\.\d+)?)\s*km$")[0]
    unit_values = pd.to_numeric(with_unit, errors="coerce")
    unit_mask = unit_values.notna()
    values.loc[unit_mask] = unit_values[unit_mask]
    counts["unit"] = int(unit_mask.sum())

    plain_values = pd.to_numeric(text, errors="coerce")
    plain_mask = plain_values.notna() & values.isna()
    values.loc[plain_mask] = plain_values[plain_mask]
    counts["plain"] = int(plain_mask.sum())

    # A rounded "0km" means sub-kilometre, not zero.
    zero = values.eq(0)
    values.loc[zero] = sub_km_value
    counts["bucket"] += int(zero.sum())

    counts["missing"] = int(values.isna().sum())
    approximate = bucket | unit_mask
    return values, counts, approximate


def parse_distances(
    orders: pd.DataFrame, sub_km_value: float = 0.5
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Parse the distance column and record the format mix."""
    frame = orders.copy()
    values, counts, approximate = parse_distance_values(
        frame["distance_km"], sub_km_value=sub_km_value
    )
    frame["distance_km"] = values
    frame["distance_approximate"] = approximate

    record = CleaningRecord(
        step_id="C08",
        issue="Distance is stored as buckets, rounded units, free text and blanks",
        table="orders",
        columns="distance_km",
        rows_affected=int(counts["bucket"] + counts["unit"] + counts["missing"]),
        rows_modified=int(counts["bucket"] + counts["unit"]),
        rows_removed=0,
        strategy=(
            "Parse the '<1km' bucket to its midpoint, strip the 'km' suffix from unit "
            "values, treat a rounded 0 as sub-kilometre, and leave blanks missing for "
            "geometric imputation."
        ),
        justification=(
            "Distance drives almost every operational conclusion; leaving it as text "
            "makes it unusable and treating blanks as zero would flatten those "
            "relationships."
        ),
        before_metric=(
            f"{counts['bucket']:,} buckets, {counts['unit']:,} unit strings, "
            f"{counts['missing']:,} blanks"
        ),
        after_metric=(
            f"{int(values.notna().sum()):,} numeric; {counts['missing']:,} still missing; "
            f"{int(approximate.sum()):,} rows flagged distance_approximate"
        ),
    )
    return frame, [record]


def impute_distances_geometrically(
    orders: pd.DataFrame, restaurants: pd.DataFrame, routing_factor: float = 1.30
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Fill missing distances from coordinates, not from a global average."""
    frame = orders.copy()
    missing = frame["distance_km"].isna()
    assignable = missing.copy()
    imputed = 0

    if bool(missing.any()):
        lookup = restaurants.set_index("restaurant_id")[["latitude", "longitude"]]
        restaurant_lat = pd.to_numeric(
            frame["restaurant_id"].map(lookup["latitude"]), errors="coerce"
        ).to_numpy(dtype=float)
        restaurant_lon = pd.to_numeric(
            frame["restaurant_id"].map(lookup["longitude"]), errors="coerce"
        ).to_numpy(dtype=float)
        straight = haversine_km(
            restaurant_lat,
            restaurant_lon,
            pd.to_numeric(frame["delivery_latitude"], errors="coerce").to_numpy(dtype=float),
            pd.to_numeric(frame["delivery_longitude"], errors="coerce").to_numpy(dtype=float),
        )
        estimate = np.round(np.clip(straight * routing_factor, 0.3, 25.0), 2)
        assignable = missing & pd.Series(np.isfinite(estimate), index=frame.index)
        frame.loc[assignable, "distance_km"] = estimate[assignable.to_numpy()]
        imputed = int(assignable.sum())

    frame["distance_imputed"] = assignable
    record = CleaningRecord(
        step_id="C09",
        issue="Missing distance values cannot simply be dropped or zero-filled",
        table="orders",
        columns="distance_km, delivery_latitude, delivery_longitude",
        rows_affected=imputed,
        rows_modified=imputed,
        rows_removed=0,
        strategy=(
            "Impute from the restaurant and delivery coordinates using the haversine "
            "distance scaled by the routing factor (1.30); flag every imputed row."
        ),
        justification=(
            "A geometric estimate is conditional on the actual trip, unlike a global "
            "or zone mean, and the flag lets sensitivity checks exclude imputed rows."
        ),
        before_metric=f"{imputed:,} missing distances",
        after_metric=f"0 missing; {imputed:,} rows flagged distance_imputed",
    )
    return frame, [record]
