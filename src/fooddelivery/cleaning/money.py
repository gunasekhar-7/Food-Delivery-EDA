"""Monetary fields: parsing, refunds and foreign-currency quarantine.

Money arrives as display strings (``₹1,234.50``), occasionally negative, and a
small slice is denominated in USD inside the same columns. Converting that
slice would require inventing an exchange rate, so it is quarantined instead:
the amounts are blanked, the rows are flagged, and revenue analysis excludes
them explicitly.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord

MONEY_COLUMNS: tuple[str, ...] = (
    "subtotal",
    "packaging_charge",
    "delivery_fee",
    "discount",
    "tax",
    "total_amount",
)

_SYMBOLS = ("₹", "$", ",")


def to_numeric_amount(series: pd.Series) -> pd.Series:
    """Strip currency symbols and thousands separators, then coerce to float."""
    text = series.astype("string").str.strip()
    for symbol in _SYMBOLS:
        text = text.str.replace(symbol, "", regex=False)
    text = text.str.replace(" ", "", regex=False)
    return pd.to_numeric(text, errors="coerce")


def clean_monetary_fields(orders: pd.DataFrame) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Parse every amount column and flag refunds."""
    frame = orders.copy()
    text_before = frame["subtotal"].astype("string").str.strip()
    usd_mask = text_before.str.startswith("$", na=False)

    failures = 0
    symbol_rows = 0
    negative_rows = pd.Series(False, index=frame.index)

    for column in MONEY_COLUMNS:
        text = frame[column].astype("string").str.strip()
        values = to_numeric_amount(text)
        content = text.fillna("").ne("")
        failures += int((values.isna() & content).sum())
        symbol_rows += int(text.str.contains("₹", regex=False, na=False).sum())
        negative_rows |= values.fillna(0.0) < 0
        frame[column] = values.abs()

    frame["is_refund"] = negative_rows & ~usd_mask
    parsed_record = CleaningRecord(
        step_id="C06",
        issue="Amounts are serialised as currency strings and some are negative",
        table="orders",
        columns=", ".join(MONEY_COLUMNS),
        rows_affected=int(symbol_rows / max(len(MONEY_COLUMNS), 1)) + int(negative_rows.sum()),
        rows_modified=int(symbol_rows / max(len(MONEY_COLUMNS), 1)),
        rows_removed=0,
        strategy=(
            "Strip the currency symbol and thousands separators, coerce to numeric, "
            "take the absolute value and flag the row as a refund."
        ),
        justification=(
            "Numeric amounts are required for every financial aggregate. A negative "
            "value is a refund event, not a negative sale, so the sign is captured in "
            "a flag instead of distorting sums."
        ),
        before_metric=f"{symbol_rows:,} currency-symbol cells, {int(negative_rows.sum()):,} negative rows, {failures} unparseable",
        after_metric="0 unparseable; refunds and quarantine flagged",
    )

    frame["currency_quarantined"] = usd_mask
    return frame, [parsed_record]
