"""Negative tests for the domain rules.

A rule that never fires is indistinguishable from a rule that cannot fire. Each
test breaks the ground truth in exactly one way and asserts that the matching
rule catches it.
"""

from __future__ import annotations

import pandas as pd
import pytest

from fooddelivery.generation.build import BuildResult
from fooddelivery.validation.rules import (
    assert_rules_pass,
    check_amount_tie_out,
    check_referential_integrity,
    check_status_consistency,
    check_time_ordering,
)


def _clone(build: BuildResult) -> dict[str, pd.DataFrame]:
    """Deep-enough copy so a mutation cannot leak into other tests."""
    return {name: frame.copy() for name, frame in build.truth.items()}


def test_orphan_foreign_key_is_detected(full_build: BuildResult) -> None:
    tables = _clone(full_build)
    orders = tables["orders"]
    orders.loc[orders.index[0], "customer_id"] = "C99999"

    problems = check_referential_integrity(tables)
    assert any("orphan keys" in problem for problem in problems), problems


def test_delivery_before_pickup_is_detected(full_build: BuildResult) -> None:
    tables = _clone(full_build)
    orders = tables["orders"]
    row = orders.index[orders["delivered_at"].notna()][0]
    orders.loc[row, "delivered_at"] = orders.loc[row, "picked_up_at"] - pd.Timedelta(minutes=5)

    problems = check_time_ordering(orders)
    assert any("delivered_at precedes picked_up_at" in problem for problem in problems), problems


def test_financial_tie_out_mismatch_is_detected(full_build: BuildResult) -> None:
    tables = _clone(full_build)
    tables["orders"].loc[tables["orders"].index[0], "total_amount"] += 5.0

    problems = check_amount_tie_out(tables["orders"])
    assert any("does not tie out" in problem for problem in problems), problems


def test_rating_on_cancelled_order_is_detected(full_build: BuildResult) -> None:
    tables = _clone(full_build)
    orders = tables["orders"]
    row = orders.index[orders["order_status"].ne("Delivered")][0]
    orders.loc[row, "customer_rating"] = 4.0

    problems = check_status_consistency(orders)
    assert any("non-delivered orders carry a customer rating" in problem for problem in problems)


def test_assert_rules_pass_raises_on_broken_data(full_build: BuildResult) -> None:
    tables = _clone(full_build)
    tables["orders"].loc[tables["orders"].index[0], "total_amount"] += 5.0

    with pytest.raises(AssertionError, match="Business rule violations"):
        assert_rules_pass(tables)
