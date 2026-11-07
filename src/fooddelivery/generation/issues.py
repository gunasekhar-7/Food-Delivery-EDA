"""Deliberate data-quality defect injection.

The raw dataset must look like something a platform actually exports: mixed
timestamp formats, duplicate rows, junk ratings, money as strings, drifting
categorical vocabularies and impossible durations. Every defect is applied with
a recorded, exact row count so Phase 2 can *measure* cleaning effectiveness
instead of asserting it.

Each defect is recorded with:
    defect_id, name, description, rows_affected, columns, strategy, recoverable

``recoverable`` distinguishes mechanically fixable defects from the two that
must be quarantined or preserved (mixed currency, legitimately missing rider).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

_MONEY_COLUMNS = (
    "subtotal",
    "packaging_charge",
    "delivery_fee",
    "discount",
    "tax",
    "total_amount",
)

_STATUS_VARIANTS: dict[str, list[str]] = {
    "Delivered": ["DELIVERED", "delivered", "Completed"],
    "Rejected": ["REJECTED", "rejected "],
    "Cancelled by Customer": ["CANCELLED BY CUSTOMER", "cancelled by customer"],
    "Cancelled by Restaurant": ["cancelled by restaurant"],
    "No Rider Found": ["NO RIDER FOUND", "no rider found "],
    "Failed": ["FAILED"],
}


@dataclass(frozen=True)
class DefectRecord:
    """Audit record for one injected defect class."""

    defect_id: str
    name: str
    description: str
    rows_affected: int
    columns: str
    strategy: str
    recoverable: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _record(
    defect_id: str,
    name: str,
    description: str,
    rows_affected: int,
    columns: str,
    strategy: str,
    recoverable: bool = True,
) -> DefectRecord:
    return DefectRecord(
        defect_id=defect_id,
        name=name,
        description=description,
        rows_affected=int(rows_affected),
        columns=columns,
        strategy=strategy,
        recoverable=recoverable,
    )


def _format_timestamp(series: pd.Series, code: str) -> list[str]:
    """Render timestamps in one of the four source-system formats."""
    if code == "legacy_us":
        return [str(value) for value in series.dt.strftime("%m/%d/%Y %I:%M %p")]
    if code == "iso":
        return [str(value) for value in series.dt.strftime("%Y-%m-%d %H:%M:%S")]
    if code == "iso_t":
        return [str(value) for value in series.dt.strftime("%Y-%m-%dT%H:%M:%S")]
    if code == "epoch":
        epoch = (series - pd.Timestamp("1970-01-01")).dt.total_seconds().astype("int64")
        return [str(value) for value in epoch]
    raise ValueError(f"Unknown timestamp format code: {code}")


def _apply_timestamp_formats(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Mix ISO, US-legacy, epoch and 'T'-separated timestamp formats."""
    settings = cfg["quality_injection"]
    rate = float(settings["timestamp_mixed_format_rate"])
    mix = settings["timestamp_format_mix"]
    codes = list(mix)
    probs = np.array([float(mix[code]) for code in codes], dtype=float)

    series = frame["order_placed_at"]
    mask = rng.random(len(frame)) < rate
    positions = np.flatnonzero(mask)
    if positions.size == 0:  # pragma: no cover - defensive
        return frame, 0

    chosen = rng.choice(codes, size=positions.size, p=probs / probs.sum())
    as_object = series.astype(object)
    for code in codes:
        subset = positions[chosen == code]
        if subset.size == 0:
            continue
        as_object.iloc[subset] = _format_timestamp(series.iloc[subset], code)
    frame["order_placed_at"] = as_object
    return frame, int(positions.size)


def _apply_order_id_variants(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Introduce casing, padding and separator drift in the order key."""
    rate = float(cfg["quality_injection"]["order_id_variant_rate"])
    mask = rng.random(len(frame)) < rate
    ids = frame["order_id"].astype(object)
    styles = rng.choice(["upper", "space", "nohyphen"], size=int(mask.sum()), p=[0.4, 0.4, 0.2])

    subset_index = frame.index[mask]
    for style in ("upper", "space", "nohyphen"):
        chosen = subset_index[styles == style]
        if len(chosen) == 0:
            continue
        if style == "upper":
            ids.loc[chosen] = ids.loc[chosen].str.upper()
        elif style == "space":
            ids.loc[chosen] = " " + ids.loc[chosen].astype(str) + " "
        else:
            ids.loc[chosen] = ids.loc[chosen].str.replace("-", "", regex=False)
    frame["order_id"] = ids
    return frame, int(mask.sum())


def _apply_causality_violations(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Swap pickup and delivery timestamps so delivery precedes pickup."""
    rate = float(cfg["quality_injection"]["causality_violation_rate"])
    eligible = np.flatnonzero(
        frame["order_status"].eq("Delivered") & frame["picked_up_at"].notna()
    )
    if eligible.size == 0:  # pragma: no cover - defensive
        return frame, 0
    count = max(1, int(round(rate * len(frame))))
    chosen = rng.choice(eligible, size=min(count, eligible.size), replace=False)
    pickup = frame.iloc[chosen]["picked_up_at"].copy()
    frame.iloc[chosen, frame.columns.get_loc("picked_up_at")] = frame.iloc[chosen][
        "delivered_at"
    ].to_numpy()
    frame.iloc[chosen, frame.columns.get_loc("delivered_at")] = pickup.to_numpy()
    return frame, int(len(chosen))


def _apply_duplicates(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int, int]:
    """Append exact duplicate rows and near-duplicates with a conflicting total."""
    settings = cfg["quality_injection"]
    exact_count = int(round(float(settings["exact_duplicate_rate"]) * len(frame)))
    near_count = int(round(float(settings["near_duplicate_rate"]) * len(frame)))

    exact_positions = rng.choice(len(frame), size=exact_count, replace=False)
    exact = frame.iloc[exact_positions].copy()

    near_positions = rng.choice(
        np.setdiff1d(np.arange(len(frame)), exact_positions), size=near_count, replace=False
    )
    near = frame.iloc[near_positions].copy()
    if "total_amount" in near.columns:
        near["total_amount"] = (
            pd.to_numeric(near["total_amount"], errors="coerce").fillna(0.0) * 0.97
        ).round(2)

    combined = pd.concat([frame, exact, near], ignore_index=True)
    return combined, int(len(exact)), int(len(near))


def _apply_rating_junk(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Replace valid ratings with non-numeric and out-of-range values."""
    rate = float(cfg["quality_injection"]["rating_invalid_rate"])
    eligible = np.flatnonzero(frame["customer_rating"].notna())
    if eligible.size == 0:  # pragma: no cover - defensive
        return frame, 0
    count = max(1, int(round(rate * len(frame))))
    chosen = rng.choice(eligible, size=min(count, eligible.size), replace=False)
    junk = ["-", "4 stars", "N/A", "", "0", "6"]
    values = rng.choice(junk, size=len(chosen))
    ratings = frame["customer_rating"].astype(object)
    ratings.loc[frame.index[chosen]] = values
    frame["customer_rating"] = ratings
    return frame, int(len(chosen))


def _apply_money_formats(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int, np.ndarray]:
    """Serialise money as currency strings, including negative (refund) values."""
    rate = float(cfg["quality_injection"]["monetary_format_rate"])
    mask = rng.random(len(frame)) < rate
    positions = np.flatnonzero(mask)
    if positions.size == 0:  # pragma: no cover - defensive
        return frame, 0, mask

    sign_flip = rng.random(positions.size) < 0.03
    for column in _MONEY_COLUMNS:
        values = frame[column].to_numpy(dtype=float)
        rendered = [
            f"₹{abs(value) * (-1 if flip else 1):,.2f}"
            for value, flip in zip(values[positions], sign_flip, strict=True)
        ]
        as_object = frame[column].astype(object)
        as_object.iloc[positions] = rendered
        frame[column] = as_object
    return frame, int(positions.size), mask


def _apply_currency_mismatch(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator, excluded: np.ndarray
) -> tuple[pd.DataFrame, int]:
    """Flag a small foreign-currency slice that must be quarantined, not converted."""
    settings = cfg["quality_injection"]
    rate = float(settings["currency_mismatch_rate"])
    divisor = float(settings["foreign_currency_divisor"])
    eligible = np.flatnonzero(~excluded)
    count = max(1, int(round(rate * len(frame))))
    if count >= eligible.size:  # pragma: no cover - defensive
        count = eligible.size
    chosen = rng.choice(eligible, size=count, replace=False)

    for column in _MONEY_COLUMNS:
        values = pd.to_numeric(frame[column], errors="coerce").fillna(0.0).to_numpy()
        rendered = [f"${value / divisor:,.2f}" for value in values[chosen]]
        as_object = frame[column].astype(object)
        as_object.iloc[chosen] = rendered
        frame[column] = as_object
    return frame, int(len(chosen))


def _apply_categorical_casing(
    orders: pd.DataFrame,
    restaurants: pd.DataFrame,
    zones: pd.DataFrame,
    cfg: dict[str, Any],
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int, int, int]:
    """Drift the vocabulary of status, city and restaurant name."""
    rate = float(cfg["quality_injection"]["categorical_casing_rate"])

    status_mask = rng.random(len(orders)) < rate
    status_values = orders["order_status"].astype(object)
    for canonical, variants in _STATUS_VARIANTS.items():
        rows = np.flatnonzero(status_mask & orders["order_status"].eq(canonical).to_numpy())
        if rows.size == 0:
            continue
        status_values.iloc[rows] = rng.choice(variants, size=rows.size)
    orders["order_status"] = status_values

    restaurant_mask = rng.random(len(restaurants)) < rate
    names = restaurants["restaurant_name"].astype(object)
    styles = rng.choice(["lower", "upper", "padded"], size=int(restaurant_mask.sum()))
    for style in ("lower", "upper", "padded"):
        rows = restaurants.index[restaurant_mask][styles == style]
        if len(rows) == 0:
            continue
        if style == "lower":
            names.loc[rows] = names.loc[rows].str.lower()
        elif style == "upper":
            names.loc[rows] = names.loc[rows].str.upper()
        else:
            names.loc[rows] = " " + names.loc[rows].astype(str) + "  "
    restaurants["restaurant_name"] = names

    zone_mask = rng.random(len(zones)) < rate
    cities = zones["city"].astype(object)
    city_style = rng.choice(["lower", "spaced", "padded"], size=int(zone_mask.sum()))
    for style in ("lower", "spaced", "padded"):
        rows = zones.index[zone_mask][city_style == style]
        if len(rows) == 0:
            continue
        if style == "lower":
            cities.loc[rows] = cities.loc[rows].str.lower()
        elif style == "spaced":
            cities.loc[rows] = cities.loc[rows].str.replace(" ", "  ", regex=False)
        else:
            cities.loc[rows] = " " + cities.loc[rows].astype(str) + " "
    zones["city"] = cities

    return (
        orders,
        restaurants,
        zones,
        int(status_mask.sum()),
        int(restaurant_mask.sum()),
        int(zone_mask.sum()),
    )


def _apply_distance_formats(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Render distances as buckets ('<1km'), rounded strings or blanks."""
    rate = float(cfg["quality_injection"]["distance_unstructured_rate"])
    mask = rng.random(len(frame)) < rate
    positions = np.flatnonzero(mask)
    if positions.size == 0:  # pragma: no cover - defensive
        return frame, 0

    distances = frame["distance_km"].to_numpy(dtype=float)
    styles = rng.choice(["bucket", "rounded_km", "decimal_space", "blank"], size=positions.size)
    rendered: list[str] = []
    for position, style in zip(positions, styles, strict=True):
        value = distances[position]
        if style == "bucket":
            rendered.append("<1km" if value < 1 else f"{int(round(value))}km")
        elif style == "rounded_km":
            rendered.append(f"{int(round(value))}km")
        elif style == "decimal_space":
            rendered.append(f"{value:.1f} km")
        else:
            rendered.append("")

    as_object = frame["distance_km"].astype(object)
    as_object.iloc[positions] = rendered
    frame["distance_km"] = as_object
    return frame, int(positions.size)


def _apply_duration_outliers(
    frame: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator
) -> tuple[pd.DataFrame, int]:
    """Inject impossible preparation and delivery durations."""
    rate = float(cfg["quality_injection"]["duration_outlier_rate"])
    eligible = np.flatnonzero(
        frame["order_status"].eq("Delivered") & frame["preparation_time_min"].notna()
    )
    if eligible.size == 0:  # pragma: no cover - defensive
        return frame, 0
    count = max(1, int(round(rate * len(frame))))
    chosen = rng.choice(eligible, size=min(count, eligible.size), replace=False)
    half = len(chosen) // 2
    frame.loc[frame.index[chosen[:half]], "preparation_time_min"] = 999.0
    frame.loc[frame.index[chosen[half:]], "last_mile_time_min"] = 0.2
    frame.loc[frame.index[chosen[half:]], "total_time_min"] = 1.5
    return frame, int(len(chosen))


def inject_defects(
    dims: dict[str, pd.DataFrame],
    orders: pd.DataFrame,
    cfg: dict[str, Any],
    rng: np.random.Generator,
) -> tuple[dict[str, pd.DataFrame], list[DefectRecord]]:
    """Apply every configured defect and return the dirty tables plus the audit log."""
    # DQ11 is a property of the true data, not of the duplicated export, so it
    # must be measured before duplication inflates the count.
    cancelled_without_rider = int(
        (orders["order_status"].ne("Delivered") & orders["rider_id"].isna()).sum()
    )

    orders = orders.copy()
    restaurants = dims["restaurants"].copy()
    zones = dims["zones"].copy()
    records: list[DefectRecord] = []

    orders, id_rows = _apply_order_id_variants(orders, cfg, rng)
    records.append(
        _record(
            "DQ03",
            "Order ID format variants",
            "Order identifiers arrive lower-cased, space-padded or without separators.",
            id_rows,
            "order_id",
            "Normalise to upper-case, strip, restore the ORD-YYYY-NNNNNN pattern.",
        )
    )

    orders, ts_rows = _apply_timestamp_formats(orders, cfg, rng)
    records.append(
        _record(
            "DQ04",
            "Mixed timestamp formats",
            "order_placed_at mixes US-legacy, ISO, ISO-T and epoch-second formats.",
            ts_rows,
            "order_placed_at",
            "Parse each known format with an explicit parser map; no silent coercion.",
        )
    )

    orders, causality_rows = _apply_causality_violations(orders, cfg, rng)
    records.append(
        _record(
            "DQ05",
            "Timestamp causality violations",
            "Pickup and delivery timestamps are swapped, so delivery precedes pickup.",
            causality_rows,
            "picked_up_at, delivered_at",
            "Flag physically impossible intervals and null the derived durations.",
        )
    )

    orders, exact_rows, near_rows = _apply_duplicates(orders, cfg, rng)
    records.append(
        _record(
            "DQ01",
            "Exact duplicate rows",
            "The export repeated some rows byte-for-byte (at-least-once delivery).",
            exact_rows,
            "*",
            "Drop exact duplicates after key normalisation; keep the earliest record.",
        )
    )
    records.append(
        _record(
            "DQ02",
            "Near-duplicate rows with conflicting values",
            "Duplicate order IDs reappear with a slightly different total amount.",
            near_rows,
            "order_id, total_amount",
            "Keep one row per normalised order_id and log conflicting fields for audit.",
        )
    )

    orders, rating_rows = _apply_rating_junk(orders, cfg, rng)
    records.append(
        _record(
            "DQ06",
            "Invalid rating values",
            "Ratings contain free text ('4 stars'), placeholders ('-', 'N/A', '') and out-of-range values (0, 6).",
            rating_rows,
            "customer_rating",
            "Coerce to numeric, keep 1-5, set the rest to missing.",
        )
    )

    orders, money_rows, money_mask = _apply_money_formats(orders, cfg, rng)
    records.append(
        _record(
            "DQ07",
            "Monetary format inconsistency",
            "Amounts are serialised as '₹1,234.50' strings, with a small share of negative values.",
            money_rows,
            ", ".join(_MONEY_COLUMNS),
            "Strip currency symbols and thousands separators; treat negatives as refunds.",
        )
    )

    orders, currency_rows = _apply_currency_mismatch(orders, cfg, rng, money_mask)
    records.append(
        _record(
            "DQ12",
            "Foreign currency slice",
            "A small share of orders is recorded in USD, mixed into the same amount columns.",
            currency_rows,
            ", ".join(_MONEY_COLUMNS),
            "Quarantine: no FX assumption is invented; rows are excluded from revenue KPIs until confirmed.",
            recoverable=False,
        )
    )

    orders, restaurants, zones, status_rows, name_rows, city_rows = _apply_categorical_casing(
        orders, restaurants, zones, cfg, rng
    )
    records.append(
        _record(
            "DQ08",
            "Categorical vocabulary drift",
            "Status, restaurant name and city values vary in case, padding and wording ('Completed' vs 'Delivered').",
            status_rows + name_rows + city_rows,
            "order_status, restaurant_name, city",
            "Canonical mapping table per column, documented in the cleaning log.",
        )
    )

    orders, distance_rows = _apply_distance_formats(orders, cfg, rng)
    records.append(
        _record(
            "DQ09",
            "Unstructured distance values",
            "Distance is stored as '<1km', '4km', '3.5 km' or blank.",
            distance_rows,
            "distance_km",
            "Parse buckets and units into a numeric kilometre value; blank -> missing.",
        )
    )

    orders, duration_rows = _apply_duration_outliers(orders, cfg, rng)
    records.append(
        _record(
            "DQ10",
            "Impossible durations",
            "Preparation time of 999 minutes and sub-minute delivery durations.",
            duration_rows,
            "preparation_time_min, last_mile_time_min, total_time_min",
            "Apply physical bounds and cross-field checks; null the impossible values.",
        )
    )

    records.append(
        _record(
            "DQ11",
            "Legitimately missing rider",
            "Non-delivered orders that were never assigned a rider carry a null rider_id.",
            cancelled_without_rider,
            "rider_id",
            "Preserve: this is correct missingness, not a data error.",
            recoverable=False,
        )
    )

    tables = {
        "orders": orders,
        "restaurants": restaurants,
        "zones": zones,
        "riders": dims["riders"].copy(),
        "customers": dims["customers"].copy(),
        "calendar": dims["calendar"].copy(),
    }
    return tables, records
