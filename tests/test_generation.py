"""Tests for the dataset generator: volume, contract, rules, determinism."""

from __future__ import annotations

import pandas as pd
import pytest

from fooddelivery.generation.build import TABLE_ORDER, BuildResult
from fooddelivery.io_utils import sha256_file
from fooddelivery.validation.rules import collect_rule_violations
from fooddelivery.validation.schema import assert_valid, column_order, validate_required_columns


def test_volume_meets_phase1_floors(full_build: BuildResult) -> None:
    truth = full_build.truth
    orders = truth["orders"]

    assert len(orders) >= 40_000
    assert orders["restaurant_id"].nunique() >= 50
    assert orders["zone_id"].nunique() >= 10
    assert truth["zones"]["city"].nunique() >= 3
    assert len(truth["riders"]) >= 150
    assert len(truth["customers"]) >= 8_000

    span_days = (orders["order_placed_at"].max() - orders["order_placed_at"].min()).days
    assert span_days >= 500, f"expected at least 18 months of history, got {span_days} days"


def test_delivered_share_is_operationally_realistic(full_build: BuildResult) -> None:
    share = full_build.truth["orders"]["order_status"].eq("Delivered").mean()
    assert 0.85 <= share <= 0.92, f"delivered share out of band: {share:.3f}"


def test_status_vocabulary_is_canonical(full_build: BuildResult) -> None:
    allowed = {
        "Delivered",
        "Cancelled by Customer",
        "Cancelled by Restaurant",
        "Rejected",
        "No Rider Found",
        "Failed",
    }
    assert set(full_build.truth["orders"]["order_status"].unique()) <= allowed


@pytest.mark.parametrize("table", TABLE_ORDER)
def test_ground_truth_satisfies_schema(full_build: BuildResult, table: str) -> None:
    assert_valid(full_build.truth[table], table)


@pytest.mark.parametrize("table", TABLE_ORDER)
def test_ground_truth_column_order_matches_contract(full_build: BuildResult, table: str) -> None:
    assert list(full_build.truth[table].columns) == column_order(table)


@pytest.mark.parametrize("table", TABLE_ORDER)
def test_raw_files_keep_every_canonical_column(full_build: BuildResult, table: str) -> None:
    raw = pd.read_csv(full_build.raw_dir / f"{table}.csv", dtype=str, nrows=5)
    assert validate_required_columns(raw, table) == []


def test_business_rules_pass_on_ground_truth(full_build: BuildResult) -> None:
    violations = {name: problems for name, problems in collect_rule_violations(full_build.truth).items() if problems}
    assert violations == {}, violations


def test_defect_row_counts_are_consistent(full_build: BuildResult) -> None:
    counts = {record.defect_id: record.rows_affected for record in full_build.defects}
    expected_rows = len(full_build.truth["orders"]) + counts["DQ01"] + counts["DQ02"]
    assert len(full_build.tables["orders"]) == expected_rows


def test_every_defect_class_is_recorded_with_volume(full_build: BuildResult) -> None:
    expected = {f"DQ{index:02d}" for index in range(1, 13)}
    recorded = {record.defect_id for record in full_build.defects}
    assert recorded == expected
    for record in full_build.defects:
        assert record.rows_affected > 0, f"{record.defect_id} injected nothing"
        assert record.strategy, f"{record.defect_id} has no documented strategy"


def test_manifest_digests_match_files_on_disk(full_build: BuildResult) -> None:
    manifest = pd.read_json(full_build.raw_dir / "MANIFEST.json", typ="series")
    for table in TABLE_ORDER:
        path = full_build.raw_dir / f"{table}.csv"
        assert sha256_file(path) == manifest["tables"][table]["sha256"]


def test_generation_is_deterministic(small_builds: list[BuildResult]) -> None:
    first, second = small_builds
    for table in TABLE_ORDER:
        assert sha256_file(first.raw_dir / f"{table}.csv") == sha256_file(
            second.raw_dir / f"{table}.csv"
        ), f"{table} is not reproducible for a fixed seed"


def test_raw_data_is_actually_dirty(full_build: BuildResult) -> None:
    raw = pd.read_csv(full_build.raw_dir / "orders.csv", dtype=str, keep_default_na=False)
    truth = full_build.truth["orders"]

    assert len(raw) > len(truth), "duplicates were not injected"
    placed = raw["order_placed_at"]
    assert placed.str.contains("/").any(), "legacy timestamps missing"
    assert placed.str.fullmatch(r"\d{10}").any(), "epoch timestamps missing"
    assert raw["subtotal"].str.contains("₹", regex=False).any(), "currency strings missing"
    assert raw["subtotal"].str.startswith("$").any(), "foreign-currency rows missing"
    assert raw["customer_rating"].isin(["4 stars", "-", "N/A"]).any(), "junk ratings missing"
    assert raw["distance_km"].str.contains("km", regex=False).any(), "distance strings missing"
