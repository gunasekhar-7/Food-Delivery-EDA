"""Schema contract enforcement.

Implements the custom validation approach (no Pandera dependency) driven
entirely by ``config/schema.yaml``. The same contract is used by tests, by the
CLI verifier and by the Phase 2 staging layer, so there is exactly one
definition of what a valid table looks like.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from fooddelivery.config import load_schema

_DTYPE_FAMILIES = {"string", "int", "float", "datetime", "date", "bool"}


class SchemaContractError(ValueError):
    """Raised when a dataframe does not satisfy the canonical contract."""


def schema() -> dict[str, Any]:
    """Return the parsed schema contract."""
    return load_schema()


def table_names() -> list[str]:
    """Return the names of all tables in the contract."""
    return list(schema()["tables"])


def column_order(table: str) -> list[str]:
    """Return the canonical column order for a table."""
    try:
        return list(schema()["tables"][table]["columns"])
    except KeyError as exc:
        raise SchemaContractError(f"Unknown table in schema contract: {table!r}") from exc


def _dtype_family(series: pd.Series) -> str:
    """Map a pandas dtype to one of the contract's dtype families."""
    if pd.api.types.is_bool_dtype(series):
        return "bool"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_integer_dtype(series):
        return "int"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        return "string"
    if pd.api.types.is_numeric_dtype(series):
        return "float"
    return "unknown"


def _check_column(series: pd.Series, spec: dict[str, Any], table: str, column: str) -> list[str]:
    """Validate one column and return human-readable problems."""
    problems: list[str] = []
    expected = str(spec.get("dtype", "string"))
    if expected not in _DTYPE_FAMILIES:
        raise SchemaContractError(f"{table}.{column}: unknown dtype family {expected!r}")

    actual = _dtype_family(series)
    if expected == "date":
        if actual not in {"date", "datetime", "string"}:
            problems.append(f"{table}.{column}: expected date, found {actual}")
    elif expected == "string":
        if actual not in {"string", "date", "datetime"}:
            problems.append(f"{table}.{column}: expected string, found {actual}")
    elif expected != actual:
        problems.append(f"{table}.{column}: expected {expected}, found {actual}")

    if spec.get("nullable", True) is False and series.isna().any():
        problems.append(f"{table}.{column}: {int(series.isna().sum())} nulls in non-nullable column")

    domain = spec.get("domain")
    if domain:
        invalid = series.dropna()
        invalid = invalid[~invalid.isin(domain)]
        if not invalid.empty:
            problems.append(
                f"{table}.{column}: {len(invalid)} values outside the allowed domain {domain}"
            )

    if spec.get("min") is not None or spec.get("max") is not None:
        numeric = pd.to_numeric(series, errors="coerce").dropna()
        if not numeric.empty:
            lower, upper = spec.get("min"), spec.get("max")
            if lower is not None and (numeric < float(lower)).any():
                problems.append(f"{table}.{column}: values below the minimum {lower}")
            if upper is not None and (numeric > float(upper)).any():
                problems.append(f"{table}.{column}: values above the maximum {upper}")

    return problems


def validate_dataframe(
    frame: pd.DataFrame, table: str, contract: dict[str, Any] | None = None
) -> list[str]:
    """Validate a dataframe against the contract and return the list of problems."""
    contract = contract or schema()
    if table not in contract["tables"]:
        raise SchemaContractError(f"Unknown table in schema contract: {table!r}")
    spec = contract["tables"][table]
    columns = spec["columns"]

    problems: list[str] = []
    missing = [name for name in columns if name not in frame.columns]
    if missing:
        problems.append(f"{table}: missing required columns {missing}")

    for column, column_spec in columns.items():
        if column in frame.columns:
            problems.extend(_check_column(frame[column], column_spec, table, column))
    return problems


def assert_valid(frame: pd.DataFrame, table: str, contract: dict[str, Any] | None = None) -> None:
    """Raise ``SchemaContractError`` when the dataframe violates the contract."""
    problems = validate_dataframe(frame, table, contract)
    if problems:
        detail = "\n".join(f"  - {problem}" for problem in problems)
        raise SchemaContractError(f"Schema contract violation for '{table}':\n{detail}")


def validate_required_columns(frame: pd.DataFrame, table: str) -> list[str]:
    """Structural check used on raw files: all canonical columns present."""
    problems: list[str] = []
    expected = column_order(table)
    missing = [name for name in expected if name not in frame.columns]
    if missing:
        problems.append(f"{table}: missing columns {missing}")
    extra = [name for name in frame.columns if name not in expected]
    if extra:
        problems.append(f"{table}: unexpected extra columns {extra}")
    return problems


def foreign_keys() -> list[dict[str, str]]:
    """Return the declared foreign-key relationships."""
    return list(schema()["foreign_keys"])


def validate_quarantine(
    frame: pd.DataFrame, contract: dict[str, Any] | None = None
) -> list[str]:
    """Validate the quarantine output against its own contract.

    Quarantined rows are outside the canonical tables, so nothing else checks
    them. They still have to be complete, traceable and labelled with a reason
    from the allowed set - otherwise the exclusion cannot be audited.
    """
    contract = contract or schema()
    spec = contract.get("quarantine")
    if not spec:
        return []

    table = str(spec.get("table", "quarantine"))
    problems: list[str] = []

    missing = [column for column in spec.get("required_columns", []) if column not in frame.columns]
    if missing:
        problems.append(f"{table}: missing required columns {missing}")

    reason = spec.get("quarantine_reason_column", "quarantine_reason")
    if reason in frame.columns:
        allowed = set(spec.get("allowed_reasons", []))
        unknown = frame.loc[~frame[reason].isin(allowed), reason]
        if len(unknown):
            problems.append(
                f"{table}: {len(unknown)} rows with a reason outside {sorted(allowed)}"
            )

    for column in spec.get("non_null_columns", []):
        if column in frame.columns and bool(frame[column].isna().any()):
            problems.append(
                f"{table}.{column}: {int(frame[column].isna().sum())} nulls in a required column"
            )
    return problems
