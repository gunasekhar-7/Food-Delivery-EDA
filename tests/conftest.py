"""Shared pytest fixtures.

The full dataset is generated once per session because it is deterministic:
every test asserts against the same bytes, which is the point of the seed.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from fooddelivery.generation.build import BuildResult, build_dataset


@pytest.fixture(scope="session")
def full_build(tmp_path_factory: pytest.TempPathFactory) -> BuildResult:
    """Generate the production-sized dataset once."""
    raw = tmp_path_factory.mktemp("raw_full")
    reference = tmp_path_factory.mktemp("reference_full")
    return build_dataset(
        raw_dir=raw,
        reference_dir=reference,
        write_sample=False,
        target_orders=45000,
    )


@pytest.fixture(scope="session")
def small_builds(tmp_path_factory: pytest.TempPathFactory) -> list[BuildResult]:
    """Generate the same small dataset twice to prove determinism."""
    results: list[BuildResult] = []
    for index in range(2):
        raw = tmp_path_factory.mktemp(f"raw_small_{index}")
        reference = tmp_path_factory.mktemp(f"reference_small_{index}")
        results.append(
            build_dataset(
                seed=7,
                raw_dir=raw,
                reference_dir=reference,
                write_sample=False,
                target_orders=2500,
            )
        )
    return results


@pytest.fixture(scope="session")
def raw_orders(full_build: BuildResult) -> pd.DataFrame:
    """Raw orders file, read as strings so dirty values survive unchanged."""
    return pd.read_csv(
        full_build.raw_dir / "orders.csv",
        dtype=str,
        keep_default_na=False,
        na_values=[""],
        encoding="utf-8",
    )


def normalise_order_id(series: pd.Series) -> pd.Series:
    """Canonicalise order identifiers the way the cleaning layer must."""
    return (
        series.astype(str)
        .str.strip()
        .str.upper()
        .str.replace("-", "", regex=False)
    )


def parse_money(series: pd.Series) -> pd.Series:
    """Parse '₹1,234.50' / '$12.00' / '1234.5' into floats."""
    cleaned = (
        series.astype(str)
        .str.replace("₹", "", regex=False)
        .str.replace("$", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.strip()
    )
    return pd.to_numeric(cleaned, errors="coerce")


def write_minimal_csv(path: Path, rows: list[str], header: str) -> Path:
    """Write a small CSV fixture for negative tests."""
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path
