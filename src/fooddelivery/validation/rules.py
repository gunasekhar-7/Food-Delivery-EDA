"""Business rules that a schema cannot express.

These checks encode domain invariants: referential integrity, temporal
causality, financial tie-out and status/timing consistency. They run on the
canonical (ground-truth or curated) data, never on raw files.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from fooddelivery.validation.schema import foreign_keys


def _summarise(problems: list[str], limit: int = 5) -> list[str]:
    """Trim long problem lists so reports stay readable."""
    if len(problems) <= limit:
        return problems
    return problems[:limit] + [f"... and {len(problems) - limit} more"]


def check_referential_integrity(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Every foreign key must resolve to a parent row."""
    problems: list[str] = []
    for relation in foreign_keys():
        child, column = relation["child"], relation["column"]
        parent, parent_column = relation["parent"], relation["parent_column"]
        if child not in tables or parent not in tables:
            problems.append(f"{child}.{column}: table missing for FK check")
            continue
        values = tables[child][column].dropna()
        known = set(tables[parent][parent_column].dropna())
        orphans = sorted(set(values) - known)
        if orphans:
            problems.append(
                f"{child}.{column}: {len(values[~values.isin(known)])} orphan keys "
                f"(examples: {orphans[:3]})"
            )
    return _summarise(problems)


def check_time_ordering(orders: pd.DataFrame) -> list[str]:
    """Timestamps must advance monotonically through the order lifecycle."""
    problems: list[str] = []

    def violations(later: str, earlier: str) -> int:
        if later not in orders or earlier not in orders:
            return 0
        both = orders[[later, earlier]].dropna()
        return int((both[later] < both[earlier]).sum())

    for later, earlier in (
        ("order_accepted_at", "order_placed_at"),
        ("prep_completed_at", "order_accepted_at"),
        ("picked_up_at", "prep_completed_at"),
        ("delivered_at", "picked_up_at"),
        ("cancelled_at", "order_placed_at"),
    ):
        count = violations(later, earlier)
        if count:
            problems.append(f"{count} rows where {later} precedes {earlier}")

    delivered = orders["order_status"].eq("Delivered")
    if int((delivered & orders["delivered_at"].isna()).sum()):
        problems.append(
            f"{int((delivered & orders['delivered_at'].isna()).sum())} delivered orders without delivered_at"
        )
    if int((~delivered & orders["delivered_at"].notna()).sum()):
        problems.append(
            f"{int((~delivered & orders['delivered_at'].notna()).sum())} non-delivered orders with delivered_at"
        )
    if int((delivered & orders["cancelled_at"].notna()).sum()):
        problems.append("delivered orders carry a cancelled_at timestamp")
    return _summarise(problems)


def check_amount_tie_out(orders: pd.DataFrame, tolerance: float = 0.01) -> list[str]:
    """total_amount must equal subtotal + packaging + delivery fee + tax - discount."""
    components = ["subtotal", "packaging_charge", "delivery_fee", "tax", "discount"]
    missing = [name for name in components + ["total_amount"] if name not in orders]
    if missing:
        return [f"orders: missing amount columns {missing}"]

    numeric = orders[components + ["total_amount"]].apply(pd.to_numeric, errors="coerce")
    expected = (
        numeric["subtotal"]
        + numeric["packaging_charge"]
        + numeric["delivery_fee"]
        + numeric["tax"]
        - numeric["discount"]
    )
    delta = (numeric["total_amount"] - expected).abs()
    breached = int((delta > tolerance).sum())
    if breached:
        return [f"{breached} orders where total_amount does not tie out (tolerance {tolerance})"]
    return []


def check_status_consistency(orders: pd.DataFrame) -> list[str]:
    """Rated orders must be delivered; cancelled orders must not carry timings."""
    problems: list[str] = []
    delivered = orders["order_status"].eq("Delivered")

    rated_undelivered = int((~delivered & orders["customer_rating"].notna()).sum())
    if rated_undelivered:
        problems.append(f"{rated_undelivered} non-delivered orders carry a customer rating")

    timings = ["preparation_time_min", "last_mile_time_min", "total_time_min"]
    for column in timings:
        if column in orders:
            count = int((~delivered & orders[column].notna()).sum())
            if count:
                problems.append(f"{count} non-delivered orders carry {column}")

    if "promised_eta_min" in orders:
        not_positive = int((pd.to_numeric(orders["promised_eta_min"], errors="coerce") <= 0).sum())
        if not_positive:
            problems.append(f"{not_positive} orders with a non-positive promised ETA")
    return _summarise(problems)


def collect_rule_violations(
    tables: dict[str, pd.DataFrame], tolerance: float = 0.01
) -> dict[str, list[str]]:
    """Run every rule and return violations keyed by rule name."""
    orders = tables["orders"]
    return {
        "referential_integrity": check_referential_integrity(tables),
        "time_ordering": check_time_ordering(orders),
        "amount_tie_out": check_amount_tie_out(orders, tolerance=tolerance),
        "status_consistency": check_status_consistency(orders),
    }


def assert_rules_pass(tables: dict[str, pd.DataFrame]) -> None:
    """Raise ``AssertionError`` with detail when any business rule fails."""
    violations = {name: problems for name, problems in collect_rule_violations(tables).items() if problems}
    if violations:
        detail = "\n".join(f"{name}: {problems}" for name, problems in violations.items())
        raise AssertionError(f"Business rule violations:\n{detail}")


def leak_columns(frame: pd.DataFrame, candidates: list[str]) -> list[str]:
    """Utility: report which of ``candidates`` are present (leakage guard)."""
    return [name for name in candidates if name in frame.columns]


def describe_tables(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Return a compact structural description used in quality reports."""
    return {
        name: {
            "rows": int(len(frame)),
            "columns": int(frame.shape[1]),
            "null_cells": int(frame.isna().sum().sum()),
        }
        for name, frame in tables.items()
    }
