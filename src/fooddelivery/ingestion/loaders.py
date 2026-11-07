"""Dataset readers.

Raw orders are read as strings on purpose: the cleaning layer must prove it can
parse every field, and letting pandas guess dtypes would hide or silently cast
exactly the defects Phase 2 is meant to handle. Dimensions are read with
inference because they are reference data, not the subject of the analysis.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from fooddelivery.config import Settings, load_settings

DATE_COLUMNS: dict[str, list[str]] = {
    "restaurants": ["onboarded_on"],
    "riders": ["joined_on"],
    "customers": ["signup_date"],
    "calendar": ["calendar_date"],
}

DIMENSION_TABLES: tuple[str, ...] = ("restaurants", "riders", "customers", "zones", "calendar")


def read_orders(path: Path) -> pd.DataFrame:
    """Read the order fact table with every value as a string."""
    if not path.is_file():
        raise FileNotFoundError(f"Raw orders file is missing: {path}")
    return pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        na_values=[""],
        encoding="utf-8",
    )


def read_dimension(table: str, path: Path) -> pd.DataFrame:
    """Read a dimension table, parsing its declared date columns."""
    if not path.is_file():
        raise FileNotFoundError(f"Raw dimension file is missing: {path}")
    return pd.read_csv(
        path,
        encoding="utf-8",
        parse_dates=DATE_COLUMNS.get(table),
    )


def read_raw_tables(
    settings: Settings | None = None, raw_dir: Path | None = None
) -> dict[str, pd.DataFrame]:
    """Read the full raw snapshot into a table mapping."""
    settings = settings or load_settings()
    base = Path(raw_dir) if raw_dir is not None else settings.path("raw")
    tables: dict[str, pd.DataFrame] = {"orders": read_orders(base / settings.files["orders"])}
    for table in DIMENSION_TABLES:
        tables[table] = read_dimension(table, base / settings.files[table])
    return tables


def read_processed_tables(
    settings: Settings | None = None, processed_dir: Path | None = None
) -> dict[str, pd.DataFrame]:
    """Read the cleaned snapshot (used by Phase 3 onward).

    Parquet is preferred when present: it preserves the dtypes the cleaning
    layer enforced, so a downstream analysis never depends on CSV inference.
    The CSV is kept as the human-inspectable interchange copy.
    """
    settings = settings or load_settings()
    base = Path(processed_dir) if processed_dir is not None else settings.path("processed")
    tables: dict[str, pd.DataFrame] = {}
    for table in settings.tables:
        parquet = base / f"{table}.parquet"
        csv_path = base / settings.files[table]
        if parquet.is_file():
            tables[table] = pd.read_parquet(parquet)
        elif csv_path.is_file():
            tables[table] = pd.read_csv(
                csv_path,
                encoding="utf-8",
                parse_dates=(
                    ["order_placed_at"] if table == "orders" else DATE_COLUMNS.get(table)
                ),
            )
        else:
            raise FileNotFoundError(
                f"Processed table is missing: {parquet} or {csv_path}. Run `clean` first."
            )
    return tables
