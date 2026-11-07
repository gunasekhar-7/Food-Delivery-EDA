"""Tests for the shared quality measurements.

Profiling and validation both depend on these functions, so the tests here are
the contract that keeps the report and the gate measuring the same thing.
"""

from __future__ import annotations

import pandas as pd
import pytest

from fooddelivery.config import load_schema
from fooddelivery.metrics import (
    amount_tie_out_delta,
    as_datetime,
    delivery_before_pickup,
    duplicate_order_ids,
    duplicate_rows,
    duration_outliers,
    foreign_currency_mask,
    invalid_rating_mask,
    orphan_details,
    orphan_keys_total,
    parse_money,
    required_cell_counts,
    tie_out_failures,
    unparseable_amounts,
)


def _money_row(**overrides: str) -> dict[str, str]:
    row = {
        "subtotal": "400.00",
        "packaging_charge": "20.00",
        "delivery_fee": "25.00",
        "discount": "50.00",
        "tax": "15.00",
        "total_amount": "410.00",
    }
    row.update(overrides)
    return row


def test_parse_money_handles_symbols_separators_and_blanks() -> None:
    parsed = parse_money(pd.Series(["₹1,234.50", "$-12.00", " 500 ", "", None]))
    assert parsed.iloc[0] == pytest.approx(1234.50)
    assert parsed.iloc[1] == pytest.approx(-12.0)
    assert parsed.iloc[2] == pytest.approx(500.0)
    assert pd.isna(parsed.iloc[3])
    assert pd.isna(parsed.iloc[4])


def test_as_datetime_handles_mixed_formats_and_passthrough() -> None:
    mixed = as_datetime(pd.Series(["2024-03-01 10:00:00", "03/01/2024 10:00 AM", "nonsense"]))
    assert mixed.iloc[0] == pd.Timestamp("2024-03-01 10:00:00")
    assert mixed.iloc[1] == pd.Timestamp("2024-03-01 10:00:00")
    assert pd.isna(mixed.iloc[2])

    already = pd.Series(pd.to_datetime(["2024-03-01"]))
    assert as_datetime(already).equals(already)


def test_duplicate_counts_cover_rows_and_keys() -> None:
    frame = pd.DataFrame({"order_id": ["A", "A", "B"], "total": [1.0, 2.0, 3.0]})
    assert duplicate_rows(frame) == 0
    assert duplicate_order_ids(frame) == 1

    repeated = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    assert duplicate_rows(repeated) == 1


def test_invalid_rating_mask_excludes_blank_non_response() -> None:
    frame = pd.DataFrame({"customer_rating": ["4.5", "4 stars", "", "0", None, "6"]})
    assert list(invalid_rating_mask(frame)) == [False, True, False, True, False, True]


def test_money_helpers_report_parse_failures_and_currency() -> None:
    frame = pd.DataFrame([_money_row(subtotal="abc"), _money_row(subtotal="$5.00")])
    assert unparseable_amounts(frame) == 1
    assert list(foreign_currency_mask(frame)) == [False, True]


def test_tie_out_is_exact_for_consistent_rows() -> None:
    consistent = pd.DataFrame([_money_row()])
    assert float(amount_tie_out_delta(consistent).iloc[0]) == pytest.approx(0.0)
    assert tie_out_failures(consistent) == 0

    broken = pd.DataFrame([_money_row(total_amount="500.00")])
    assert tie_out_failures(broken) == 1
    assert tie_out_failures(broken, tolerance=100.0) == 0


def test_tie_out_delta_is_empty_when_columns_are_missing() -> None:
    assert amount_tie_out_delta(pd.DataFrame({"subtotal": [1.0]})).empty


def test_orphan_details_report_counts_examples_and_missing_tables() -> None:
    tables = {
        "orders": pd.DataFrame({"customer_id": ["C1", "C9", None], "restaurant_id": ["R1", "R1", "R1"]}),
        "customers": pd.DataFrame({"customer_id": ["C1"]}),
        "restaurants": pd.DataFrame({"restaurant_id": ["R1"]}),
    }
    details = {f"{detail.child}.{detail.column}": detail for detail in orphan_details(tables)}

    assert details["orders.customer_id"].count == 1
    assert details["orders.customer_id"].examples == ("C9",)
    assert details["orders.restaurant_id"].count == 0
    # zones/riders are absent from the mapping and must be reported, not skipped.
    assert any(detail.table_missing for detail in details.values())
    assert orphan_keys_total(tables) == 1


def test_delivery_before_pickup_detects_swapped_pairs() -> None:
    clean = pd.DataFrame(
        {
            "picked_up_at": ["2024-03-01 10:10:00"],
            "delivered_at": ["2024-03-01 10:30:00"],
        }
    )
    assert delivery_before_pickup(clean) == 0

    swapped = pd.DataFrame(
        {
            "picked_up_at": ["2024-03-01 10:30:00"],
            "delivered_at": ["2024-03-01 10:10:00"],
        }
    )
    assert delivery_before_pickup(swapped) == 1


def test_duration_outliers_respect_bounds() -> None:
    frame = pd.DataFrame({"preparation_time_min": [999.0, 20.0, None]})
    bounds = {"preparation_time_min": {"min": 1.0, "max": 120.0}}
    assert duration_outliers(frame, bounds) == 1


def test_required_cell_counts_only_counts_non_nullable_columns() -> None:
    contract = load_schema()
    tables = {"orders": pd.DataFrame({"order_id": ["A", None]})}
    cells, nulls = required_cell_counts(tables, contract)
    assert cells == 2
    assert nulls == 1
