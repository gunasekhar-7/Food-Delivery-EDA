"""The schema contract must reject bad data loudly, not coerce silently."""

from __future__ import annotations

import pandas as pd
import pytest

from fooddelivery.config import load_cleaning_config
from fooddelivery.validation.schema import (
    SchemaContractError,
    assert_valid,
    column_order,
    schema,
    validate_dataframe,
    validate_required_columns,
)


def _valid_zones() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "zone_id": ["Z01"],
            "zone_name": ["Saket"],
            "city": ["Delhi NCR"],
            "zone_type": ["mixed"],
            "latitude": [28.5245],
            "longitude": [77.2066],
            "demand_weight": [1.3],
            "rider_supply_index": [0.95],
        }
    )


def test_contract_covers_all_tables() -> None:
    contract = schema()
    assert set(contract["tables"]) == {
        "orders",
        "restaurants",
        "riders",
        "customers",
        "zones",
        "calendar",
    }
    assert len(contract["tables"]["orders"]["columns"]) >= 35


def test_valid_frame_passes() -> None:
    assert validate_dataframe(_valid_zones(), "zones") == []
    assert_valid(_valid_zones(), "zones")


def test_missing_column_is_rejected() -> None:
    frame = _valid_zones().drop(columns=["rider_supply_index"])
    problems = validate_dataframe(frame, "zones")
    assert any("missing required columns" in problem for problem in problems)
    with pytest.raises(SchemaContractError, match="missing required columns"):
        assert_valid(frame, "zones")


def test_wrong_dtype_is_rejected() -> None:
    frame = _valid_zones()
    frame["latitude"] = frame["latitude"].astype(str)
    problems = validate_dataframe(frame, "zones")
    assert any("expected float" in problem for problem in problems)


def test_null_in_non_nullable_column_is_rejected() -> None:
    frame = _valid_zones()
    frame.loc[0, "city"] = None
    problems = validate_dataframe(frame, "zones")
    assert any("non-nullable" in problem for problem in problems)


def test_domain_violation_is_rejected() -> None:
    frame = _valid_zones()
    frame.loc[0, "zone_type"] = "industrial"
    problems = validate_dataframe(frame, "zones")
    assert any("domain" in problem for problem in problems)


def test_range_violation_is_rejected() -> None:
    frame = _valid_zones()
    frame.loc[0, "demand_weight"] = 99.0
    problems = validate_dataframe(frame, "zones")
    assert any("maximum" in problem for problem in problems)


def test_unknown_table_raises() -> None:
    with pytest.raises(SchemaContractError, match="Unknown table"):
        validate_dataframe(_valid_zones(), "not_a_table")
    with pytest.raises(SchemaContractError, match="Unknown table"):
        column_order("not_a_table")


def test_structural_check_flags_extra_columns() -> None:
    frame = _valid_zones()
    frame["surprise"] = 1
    problems = validate_required_columns(frame, "zones")
    assert any("unexpected extra columns" in problem for problem in problems)


def test_cleaning_bounds_fit_within_schema_bounds() -> None:
    order_columns = schema()["tables"]["orders"]["columns"]
    for column, limits in load_cleaning_config()["bounds"].items():
        spec = order_columns[column]
        if "min" in spec:
            assert float(limits["min"]) >= float(spec["min"]), column
        if "max" in spec:
            assert float(limits["max"]) <= float(spec["max"]), column
