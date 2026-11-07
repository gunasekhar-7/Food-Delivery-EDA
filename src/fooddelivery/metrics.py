"""Single definitions of the quality measurements used across the platform.

Profiling *reports* these numbers; validation *enforces* them. Both layers call
the functions here, so a metric cannot mean one thing in a report and something
else in the gate that is supposed to police it.

Every function is tolerant of raw (text) and cleaned (typed) input: raw amounts
arrive as ``₹1,234.50``, cleaned ones as floats, and both must parse.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from fooddelivery.validation.schema import foreign_keys

MONEY_COLUMNS: tuple[str, ...] = (
    "subtotal",
    "packaging_charge",
    "delivery_fee",
    "discount",
    "tax",
    "total_amount",
)

MONEY_COMPONENTS: tuple[str, ...] = (
    "subtotal",
    "packaging_charge",
    "delivery_fee",
    "tax",
    "discount",
)

MIN_VALID_RATING = 1.0
MAX_VALID_RATING = 5.0


@dataclass(frozen=True)
class OrphanDetail:
    """One foreign-key relationship and how many child keys are unresolvable."""

    child: str
    column: str
    parent: str
    parent_column: str
    count: int
    examples: tuple[str, ...]
    table_missing: bool = False


def parse_money(series: pd.Series) -> pd.Series:
    """Parse ``₹1,234.50``, ``$-12.00`` and ``1234.5`` into floats."""
    text = series.astype("string").str.strip()
    for symbol in ("₹", "$", ","):
        text = text.str.replace(symbol, "", regex=False)
    text = text.str.replace(r"\s+", "", regex=True)
    return pd.to_numeric(text, errors="coerce")


def as_datetime(series: pd.Series) -> pd.Series:
    """Parse ISO, ISO-T and US-legacy strings, leaving datetimes untouched."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    return pd.to_datetime(
        series.astype("string").str.strip(), errors="coerce", format="mixed"
    )


def duplicate_rows(frame: pd.DataFrame) -> int:
    """Number of byte-identical duplicate rows (all occurrences after the first)."""
    return int(frame.duplicated().sum())


def duplicate_order_ids(orders: pd.DataFrame) -> int:
    """Number of repeated order identifiers (all occurrences after the first)."""
    return int(orders["order_id"].duplicated().sum())


def invalid_rating_mask(orders: pd.DataFrame) -> pd.Series:
    """Rows whose rating is present but non-numeric or outside 1-5.

    A blank rating is *absent*, not invalid: non-response is behavioural and is
    handled by the missing-value policy, not by this check.
    """
    raw = orders["customer_rating"].astype("string").str.strip().fillna("")
    present = raw.ne("")
    # Cast to numpy float: on a nullable Float64, between() yields pd.NA and the
    # resulting mask cannot be cast to bool.
    numeric = pd.to_numeric(raw, errors="coerce").astype("float64")
    return (present & ~numeric.between(MIN_VALID_RATING, MAX_VALID_RATING)).astype(bool)


def unparseable_amounts(orders: pd.DataFrame, columns: tuple[str, ...] = MONEY_COLUMNS) -> int:
    """Amount cells that carry content but parse to no number."""
    total = 0
    for column in columns:
        text = orders[column].astype("string").str.strip()
        total += int((parse_money(text).isna() & text.fillna("").ne("")).sum())
    return total


def foreign_currency_mask(orders: pd.DataFrame) -> pd.Series:
    """Rows whose amounts are denominated in USD rather than INR."""
    return orders["subtotal"].astype("string").str.strip().str.startswith("$", na=False)


def amount_tie_out_delta(orders: pd.DataFrame) -> pd.Series:
    """Absolute difference between ``total_amount`` and its components.

    Returns an empty series when the amount columns are not all present.
    """
    required = (*MONEY_COMPONENTS, "total_amount")
    if any(column not in orders.columns for column in required):
        return pd.Series(dtype="float64")

    values = {column: parse_money(orders[column]) for column in required}
    expected = (
        values["subtotal"]
        + values["packaging_charge"]
        + values["delivery_fee"]
        + values["tax"]
        - values["discount"]
    )
    return (values["total_amount"] - expected).abs()


def tie_out_failures(orders: pd.DataFrame, tolerance: float = 0.01) -> int:
    """Rows where ``total_amount`` does not equal its components."""
    delta = amount_tie_out_delta(orders)
    if delta.empty:
        return 0
    return int((delta > tolerance).sum())


def orphan_details(tables: dict[str, pd.DataFrame]) -> list[OrphanDetail]:
    """Resolve every declared foreign key and report unresolvable child keys."""
    details: list[OrphanDetail] = []
    for relation in foreign_keys():
        child, column = relation["child"], relation["column"]
        parent, parent_column = relation["parent"], relation["parent_column"]
        if child not in tables or parent not in tables:
            details.append(
                OrphanDetail(child, column, parent, parent_column, 0, (), table_missing=True)
            )
            continue

        values = tables[child][column].dropna()
        known = set(tables[parent][parent_column].dropna())
        mask = ~values.isin(known)
        examples = tuple(sorted({str(value) for value in values[mask]})[:3])
        details.append(
            OrphanDetail(
                child=child,
                column=column,
                parent=parent,
                parent_column=parent_column,
                count=int(mask.sum()),
                examples=examples,
            )
        )
    return details


def orphan_keys_total(tables: dict[str, pd.DataFrame]) -> int:
    """Total number of child keys that do not resolve to a parent row."""
    return sum(detail.count for detail in orphan_details(tables) if not detail.table_missing)


def delivery_before_pickup(orders: pd.DataFrame) -> int:
    """Deliveries whose timestamp precedes the pickup timestamp."""
    pickup = as_datetime(orders["picked_up_at"])
    delivered = as_datetime(orders["delivered_at"])
    both = pickup.notna() & delivered.notna()
    return int((delivered[both] < pickup[both]).sum())


def duration_outliers(orders: pd.DataFrame, bounds: dict[str, dict[str, float]]) -> int:
    """Duration values outside their configured physical bounds."""
    total = 0
    for column, limits in bounds.items():
        if column not in orders.columns:
            continue
        values = pd.to_numeric(orders[column], errors="coerce")
        total += int((values < float(limits["min"])).sum())
        total += int((values > float(limits["max"])).sum())
    return total


def required_cell_counts(
    tables: dict[str, pd.DataFrame], contract: dict[str, Any]
) -> tuple[int, int]:
    """Count cells and nulls across columns the contract declares non-nullable."""
    cells = 0
    nulls = 0
    for table, spec in contract["tables"].items():
        if table not in tables:
            continue
        frame = tables[table]
        for column, column_spec in spec["columns"].items():
            if column not in frame.columns or column_spec.get("nullable", True):
                continue
            cells += len(frame)
            nulls += int(frame[column].isna().sum())
    return cells, nulls
