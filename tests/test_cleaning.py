"""Tests for the cleaning layer.

Each test states one guarantee the pipeline makes: what the defect looks like,
what the repair produces, and what is flagged rather than invented. The
end-to-end test runs the real pipeline on a generated build so the guarantees
are checked together, against the ground truth.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fooddelivery.cleaning.categories import (
    canonicalise_to_domain,
    is_delivered,
    title_case_names,
)
from fooddelivery.cleaning.dedupe import drop_conflicting_duplicates, drop_exact_duplicates
from fooddelivery.cleaning.distance import impute_distances_geometrically, parse_distance_values
from fooddelivery.cleaning.dtypes import enforce_dtypes
from fooddelivery.cleaning.durations import (
    apply_duration_bounds,
    check_duration_consistency,
    recompute_durations,
)
from fooddelivery.cleaning.features import add_derived_fields
from fooddelivery.cleaning.identifiers import normalise_order_id
from fooddelivery.cleaning.missing import apply_rating_policy, apply_rider_policy
from fooddelivery.cleaning.money import clean_monetary_fields
from fooddelivery.cleaning.pipeline import measure_recovery, run_cleaning
from fooddelivery.cleaning.quarantine import split_quarantine
from fooddelivery.cleaning.records import write_cleaning_log
from fooddelivery.cleaning.timestamps import fix_temporal_causality, normalise_timestamps
from fooddelivery.config import Settings, load_cleaning_config, load_settings
from fooddelivery.generation.build import BuildResult


def _money_frame(subtotals: list[str]) -> pd.DataFrame:
    """Minimal frame carrying every monetary column."""
    return pd.DataFrame(
        {
            "subtotal": subtotals,
            "packaging_charge": ["10.00"] * len(subtotals),
            "delivery_fee": ["25.00"] * len(subtotals),
            "discount": ["0.00"] * len(subtotals),
            "tax": ["5.00"] * len(subtotals),
            "total_amount": ["40.00"] * len(subtotals),
        }
    )


def test_normalise_order_id_handles_every_variant() -> None:
    values = pd.Series([" ord-2024-000001 ", "ORD2024000002", "Ord-2024-000003"])
    assert list(normalise_order_id(values)) == [
        "ORD-2024-000001",
        "ORD-2024-000002",
        "ORD-2024-000003",
    ]


def test_exact_duplicates_are_removed_and_counted() -> None:
    frame = pd.DataFrame({"order_id": ["A", "A", "B"], "total_amount": [1.0, 1.0, 2.0]})
    result, records = drop_exact_duplicates(frame)
    assert len(result) == 2
    assert records[0].rows_removed == 1
    assert records[0].step_id == "C02"


def test_conflicting_duplicates_keep_the_first_occurrence() -> None:
    frame = pd.DataFrame({"order_id": ["A", "A"], "total_amount": [100.0, 97.0]})
    result, records = drop_conflicting_duplicates(frame)
    assert len(result) == 1
    assert float(result["total_amount"].iloc[0]) == 100.0
    assert "1 value conflicts logged" in records[0].after_metric


def test_conflicting_duplicates_handle_triplicates_and_currency_strings() -> None:
    frame = pd.DataFrame(
        {
            "order_id": ["A", "A", "A", "B", "B"],
            "total_amount": ["₹1,234.50", "₹1,234.50", "₹999.00", "₹500.00", "₹500.00"],
        }
    )
    result, records = drop_conflicting_duplicates(frame)
    assert list(result["order_id"]) == ["A", "B"]
    assert "1 value conflicts logged" in records[0].after_metric


def test_duration_consistency_handles_missing_stage_columns() -> None:
    frame = pd.DataFrame({"total_time_min": [20.0, 30.0]})
    checked, records = check_duration_consistency(frame)
    assert list(checked["duration_inconsistent"]) == [False, False]
    assert records[0].rows_affected == 0


def test_timestamp_formats_parse_and_flag_minute_precision() -> None:
    frame = pd.DataFrame(
        {
            "order_placed_at": [
                "2024-03-01 10:00:00",
                "2024-03-01T10:00:00",
                "03/01/2024 10:00 AM",
                "1709287200",
                "",
            ]
        }
    )
    parsed, records = normalise_timestamps(frame)
    assert parsed["order_placed_at"].iloc[0] == pd.Timestamp("2024-03-01 10:00:00")
    assert parsed["order_placed_at"].iloc[1] == pd.Timestamp("2024-03-01 10:00:00")
    assert parsed["order_placed_at"].iloc[2] == pd.Timestamp("2024-03-01 10:00:00")
    assert parsed["order_placed_at"].iloc[3] == pd.Timestamp("2024-03-01 10:00:00")
    assert pd.isna(parsed["order_placed_at"].iloc[4])
    # Only the legacy format lacks seconds; the others must not be flagged.
    assert list(parsed["timestamp_minute_precision"]) == [False, False, True, False, False]
    assert "0 unparseable" in records[0].after_metric


def test_causality_repair_swaps_back_and_flags() -> None:
    frame = pd.DataFrame(
        {
            "picked_up_at": pd.to_datetime(["2024-03-01 10:20:00"]),
            "delivered_at": pd.to_datetime(["2024-03-01 10:10:00"]),
            "cancelled_at": pd.to_datetime([None]),
            "order_status": ["Delivered"],
            "last_mile_time_min": [10.0],
        }
    )
    repaired, records = fix_temporal_causality(frame, last_mile_bounds={"min": 0.5, "max": 180.0})
    assert repaired["picked_up_at"].iloc[0] == pd.Timestamp("2024-03-01 10:10:00")
    assert repaired["delivered_at"].iloc[0] == pd.Timestamp("2024-03-01 10:20:00")
    assert bool(repaired["time_order_violation"].iloc[0]) is True
    assert "1 repaired" in records[0].after_metric


def test_completed_is_treated_as_delivered() -> None:
    assert list(is_delivered(pd.Series(["Completed", "delivered", "DELIVERED", "Rejected"]))) == [
        True,
        True,
        True,
        False,
    ]


def test_money_parsing_preserves_refunds_and_marks_foreign_currency() -> None:
    frame = _money_frame(["₹1,234.50", "$-12.00", "₹-50.00"])
    cleaned, _ = clean_monetary_fields(frame)
    assert list(cleaned["subtotal"]) == [1234.5, 12.0, 50.0]
    assert list(cleaned["is_refund"]) == [False, False, True]
    assert list(cleaned["currency_quarantined"]) == [False, True, False]


def test_quarantine_moves_rows_and_records_the_reason() -> None:
    frame = pd.DataFrame({"order_id": ["A", "B"], "subtotal": [1.0, 2.0]})
    mask = pd.Series([False, True])
    kept, quarantined, records = split_quarantine(
        frame,
        mask,
        reason="foreign_currency",
        issue="USD slice",
        strategy="Move to quarantine.",
        justification="No FX rate may be invented.",
    )
    assert list(kept["order_id"]) == ["A"]
    assert list(quarantined["order_id"]) == ["B"]
    assert quarantined["quarantine_reason"].iloc[0] == "foreign_currency"
    assert records[0].rows_removed == 1


def test_distance_parsing_handles_buckets_units_and_blanks() -> None:
    values = pd.Series(["<1km", "4km", "3.5 km", "2.25", "0km", None])
    parsed, counts, approximate = parse_distance_values(values, sub_km_value=0.5)
    assert list(parsed.round(2))[:5] == [0.5, 4.0, 3.5, 2.25, 0.5]
    assert pd.isna(parsed.iloc[5])
    assert counts["missing"] == 1
    assert list(approximate) == [True, True, True, False, True, False]


def test_geometric_imputation_fills_blanks_from_coordinates() -> None:
    restaurants = pd.DataFrame(
        {"restaurant_id": ["R1"], "latitude": [12.9716], "longitude": [77.5946]}
    )
    orders = pd.DataFrame(
        {
            "restaurant_id": ["R1"],
            "delivery_latitude": [12.9816],
            "delivery_longitude": [77.6046],
            "distance_km": [np.nan],
        }
    )
    filled, records = impute_distances_geometrically(orders, restaurants, routing_factor=1.30)
    assert filled["distance_km"].notna().all()
    assert 0.3 <= float(filled["distance_km"].iloc[0]) <= 25.0
    assert bool(filled["distance_imputed"].iloc[0]) is True
    assert records[0].rows_modified == 1


def test_rating_policy_keeps_valid_values_and_flags_junk() -> None:
    frame = pd.DataFrame({"customer_rating": ["4.5", "4 stars", "-", "0", "6", "", "N/A"]})
    cleaned, records = apply_rating_policy(frame, load_cleaning_config())
    assert cleaned["customer_rating"].iloc[0] == 4.5
    assert cleaned["customer_rating"].iloc[1:].isna().all()
    # A blank is genuine non-response, not an invalid value.
    assert list(cleaned["rating_invalid"]) == [False, True, True, True, True, False, True]
    assert records[0].rows_modified == 5


def test_rider_policy_preserves_missingness() -> None:
    frame = pd.DataFrame({"rider_id": [None, "RD001"]})
    cleaned, records = apply_rider_policy(frame)
    assert cleaned["rider_id"].isna().sum() == 1
    assert list(cleaned["rider_assigned"]) == [False, True]
    assert records[0].rows_modified == 0


def test_duration_bounds_null_impossible_values() -> None:
    frame = pd.DataFrame({"preparation_time_min": [999.0, 20.0]})
    cleaned, _ = apply_duration_bounds(frame, load_cleaning_config()["bounds"])
    assert pd.isna(cleaned["preparation_time_min"].iloc[0])
    assert cleaned["preparation_time_min"].iloc[1] == 20.0
    assert list(cleaned["duration_outlier"]) == [True, False]


def test_durations_are_recomputed_from_timestamps() -> None:
    frame = pd.DataFrame(
        {
            "order_accepted_at": pd.to_datetime(["2024-03-01 10:00:00"]),
            "prep_completed_at": pd.to_datetime(["2024-03-01 10:15:30"]),
            "preparation_time_min": ["999"],
        }
    )
    cleaned, _ = recompute_durations(frame)
    assert cleaned["preparation_time_min"].iloc[0] == pytest.approx(15.5, abs=0.01)


def test_lateness_is_undefined_for_non_delivered_orders() -> None:
    frame = pd.DataFrame(
        {
            "order_placed_at": pd.to_datetime(["2024-03-01 10:00:00", "2024-03-01 11:00:00"]),
            "order_status": ["Delivered", "Cancelled by Customer"],
            "total_time_min": [40.0, np.nan],
            "promised_eta_min": [30, 25],
            "preparation_time_min": [10.0, np.nan],
            "last_mile_time_min": [20.0, np.nan],
            "subtotal": [400.0, 300.0],
            "discount": [50.0, 0.0],
        }
    )
    derived, _ = add_derived_fields(frame)
    assert bool(derived["is_late"].iloc[0]) is True
    assert derived["late_by_min"].iloc[0] == pytest.approx(10.0)
    assert pd.isna(derived["is_late"].iloc[1])
    assert derived["net_food_revenue"].iloc[0] == 350.0
    assert pd.isna(derived["net_food_revenue"].iloc[1])
    assert derived["order_day_of_week"].iloc[0] == "Friday"


def test_enum_canonicalisation_maps_synonyms_and_counts_unresolved() -> None:
    values = pd.Series(["DELIVERED", "Completed", "Rejected ", "unknown state"])
    cleaned, unresolved = canonicalise_to_domain(
        values, ["Delivered", "Rejected", "Failed"]
    )
    assert list(cleaned) == ["Delivered", "Delivered", "Rejected", "unknown state"]
    assert unresolved == 1


def test_title_case_names_restores_padding_and_case() -> None:
    values = pd.Series(["  spice   route ", "SPICE ROUTE", "Spice Route"])
    assert list(title_case_names(values)) == ["Spice Route", "Spice Route", "Spice Route"]


def test_dtype_enforcement_casts_and_counts_failures() -> None:
    frame = pd.DataFrame(
        {
            "order_id": ["ORD-2024-000001"],
            "item_count": ["3"],
            "promised_eta_min": ["28"],
            "is_festival": ["True"],
            "distance_km": ["2.5"],
            "is_late": [None],
            "order_date": ["2024-03-01"],
        }
    )
    typed, records = enforce_dtypes(frame)
    assert str(typed["item_count"].dtype) == "Int64"
    assert bool(typed["is_festival"].iloc[0]) is True
    assert typed["distance_km"].dtype == "float64"
    assert str(typed["is_late"].dtype) == "boolean"
    assert "0 failed coercions" in records[0].after_metric


def test_measure_recovery_separates_flagged_rows() -> None:
    truth = pd.DataFrame(
        {
            "order_id": ["A", "B"],
            "total_amount": [100.0, 200.0],
            "order_placed_at": pd.to_datetime(["2024-03-01 10:00:00", "2024-03-01 11:00:00"]),
        }
    )
    processed = pd.DataFrame(
        {
            "order_id": ["A", "B"],
            "total_amount": [100.0, 999.0],
            "order_placed_at": pd.to_datetime(["2024-03-01 10:00:00", "2024-03-01 11:00:00"]),
            "distance_approximate": [False, True],
        }
    )
    recovery, headline = measure_recovery(processed, truth)
    assert headline["strict_row_match_pct"] == pytest.approx(50.0)
    assert headline["adjusted_row_match_pct"] == pytest.approx(100.0)
    row = recovery.set_index("column").loc["total_amount"]
    assert row["matched"] == 1
    assert row["matched_excluding_flagged"] == 1


def test_cleaning_log_is_written_as_csv(tmp_path: Path) -> None:
    frame = pd.DataFrame({"order_id": ["A", "A"]})
    _, records = drop_exact_duplicates(frame)
    path = write_cleaning_log(records, tmp_path / "log.csv")
    written = pd.read_csv(path)
    assert list(written["step_id"]) == ["C02"]
    assert int(written["rows_removed"].iloc[0]) == 1


def _local_settings(build: BuildResult) -> Settings:
    """Point the reference path at the temporary build's ground truth."""
    settings = load_settings()
    return replace(
        settings,
        paths={**settings.paths, "reference": build.reference_dir},
    )


def test_pipeline_produces_a_valid_snapshot(small_builds: list[BuildResult]) -> None:
    build = small_builds[0]
    result = run_cleaning(raw_dir=build.raw_dir, settings=_local_settings(build), write_outputs=False)

    assert result.ok, (result.contract_problems, result.rule_violations)
    assert result.after_score["overall"] == pytest.approx(100.0)
    assert result.after_score["overall"] > result.before_score["overall"]

    step_ids = [record.step_id for record in result.records]
    assert step_ids == [f"C{index:02d}" for index in range(1, 20)]

    truth_rows = len(build.truth["orders"])
    assert len(result.tables["orders"]) + len(result.quarantined) == truth_rows
    assert result.tables["orders"]["order_id"].is_unique
    assert result.quarantined["quarantine_reason"].eq("foreign_currency").all()


def test_pipeline_recovers_the_generated_truth(small_builds: list[BuildResult]) -> None:
    build = small_builds[0]
    result = run_cleaning(raw_dir=build.raw_dir, settings=_local_settings(build), write_outputs=False)

    headline = result.recovery_headline
    assert headline["rows_compared"] > 0
    assert headline["adjusted_row_match_pct"] >= 99.0
    assert headline["adjusted_row_match_pct"] >= headline["strict_row_match_pct"]

    # Every divergence that remains must be explained by a documented, lossy
    # source defect; otherwise the pipeline is silently losing information.
    assert headline["rows_with_a_lossy_source_defect"] > 0
    assert result.tables["orders"]["currency_quarantined"].eq(False).all()
