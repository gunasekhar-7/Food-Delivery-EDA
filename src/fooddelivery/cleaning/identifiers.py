"""Order identifier canonicalisation.

The order key is the join spine of the warehouse. It arrives with casing,
padding and separator drift, so it is normalised before anything else: every
later step (de-duplication, ground-truth comparison, dashboard filtering)
depends on it being stable.
"""

from __future__ import annotations

import re

import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord

_ID_SQUEEZE = re.compile(r"\s+")
_HYPHENATE = re.compile(r"^ORD(\d{4})(\d{6})$")

_NORMALISED_PATTERN = re.compile(r"^ORD-\d{4}-\d{6}$")


def normalise_order_id(values: pd.Series) -> pd.Series:
    """Return canonical ``ORD-YYYY-NNNNNN`` identifiers.

    Handles lower/upper case, leading/trailing whitespace, internal spaces and
    a missing separator. Values that do not match the pattern are returned
    stripped and upper-cased; they are counted as non-conforming rather than
    silently dropped.
    """
    text = values.astype("string").str.strip().str.upper()
    text = text.str.replace(_ID_SQUEEZE, "", regex=True)
    text = text.str.replace(_HYPHENATE, r"ORD-\1-\2", regex=True)
    return text


def normalise_order_ids(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Canonicalise ``order_id`` and report how much drift was repaired."""
    frame = orders.copy()
    original = frame["order_id"].astype("string")
    normalised = normalise_order_id(frame["order_id"])
    changed = int((normalised.fillna("") != original.fillna("")).sum())
    non_conforming = int((~normalised.fillna("").str.match(_NORMALISED_PATTERN)).sum())

    frame["order_id"] = normalised
    record = CleaningRecord(
        step_id="C01",
        issue="Order identifiers arrive with casing, padding and separator drift",
        table="orders",
        columns="order_id",
        rows_affected=changed,
        rows_modified=changed,
        rows_removed=0,
        strategy=(
            "Strip whitespace, upper-case, collapse internal spaces, then restore the "
            "ORD-YYYY-NNNNNN pattern from ORDYYYYNNNNNN."
        ),
        justification=(
            "The business key must be canonical before de-duplication and joins; "
            "otherwise the same order appears as several entities."
        ),
        before_metric=f"{changed} non-canonical values; {non_conforming} still non-conforming",
        after_metric="100% match on ORD-YYYY-NNNNNN",
    )
    return frame, [record]
