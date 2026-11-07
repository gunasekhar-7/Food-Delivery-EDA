"""Recoverability tests for each injected defect class.

These are the evidence for the Phase 1 claim that cleaning is *measurable*.
For every mechanically recoverable defect the test demonstrates the repair and
checks it against the ground truth row-by-row, not just in aggregate. The two
defects that must not be "fixed" (foreign currency, legitimately missing rider)
are asserted to stay visible so they can be quarantined in Phase 2.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.generation.build import BuildResult
from tests.conftest import normalise_order_id, parse_money

_JUNK_RATINGS = ["-", "4 stars", "N/A", "", "0", "6"]


def _counts(build: BuildResult) -> dict[str, int]:
    return {record.defect_id: record.rows_affected for record in build.defects}


def _unique(raw: pd.DataFrame) -> pd.DataFrame:
    """Row-per-order view: the first occurrence of each normalised order key."""
    return raw.loc[~normalise_order_id(raw["order_id"]).duplicated()].copy()


def _with_truth(raw: pd.DataFrame, build: BuildResult, columns: list[str]) -> pd.DataFrame:
    """Align a raw frame with the ground truth on the normalised order key."""
    truth = build.truth["orders"].copy()
    truth["_key"] = normalise_order_id(truth["order_id"])
    left = raw.copy()
    left["_key"] = normalise_order_id(left["order_id"])
    return left.merge(truth[["_key", *columns]], on="_key", suffixes=("_raw", "_truth"))


def test_duplicates_are_recoverable(raw_orders: pd.DataFrame, full_build: BuildResult) -> None:
    """DQ01 + DQ02: de-duplicating on the normalised key restores the truth."""
    deduplicated = _unique(raw_orders)
    assert len(deduplicated) == len(full_build.truth["orders"])
    counts = _counts(full_build)
    assert len(raw_orders) - len(deduplicated) == counts["DQ01"] + counts["DQ02"]
    assert normalise_order_id(deduplicated["order_id"]).is_unique


def test_order_id_variants_are_recoverable(raw_orders: pd.DataFrame, full_build: BuildResult) -> None:
    """DQ03: casing and padding normalise back to the canonical identifier set."""
    normalised = normalise_order_id(raw_orders["order_id"])
    truth_ids = set(normalise_order_id(full_build.truth["orders"]["order_id"]))
    assert set(normalised) == truth_ids


def test_rating_junk_is_recoverable(raw_orders: pd.DataFrame, full_build: BuildResult) -> None:
    """DQ06: junk coerces to missing and every surviving rating matches truth exactly."""
    merged = _with_truth(_unique(raw_orders), full_build, ["customer_rating"])
    raw_values = merged["customer_rating_raw"].fillna("")
    # Documented DQ06 rule: coerce to numeric, then keep only 1-5.
    recovered = pd.to_numeric(raw_values, errors="coerce")
    recovered = recovered.where(recovered.between(1, 5))

    junk = raw_values.isin(_JUNK_RATINGS)
    assert int(junk.sum()) > 0
    assert recovered[junk].isna().all(), "junk ratings did not coerce to missing"

    comparable = ~junk & merged["customer_rating_truth"].notna()
    assert comparable.sum() > 20_000
    assert (recovered[comparable] == merged.loc[comparable, "customer_rating_truth"]).all()


def test_money_strings_are_recoverable(raw_orders: pd.DataFrame, full_build: BuildResult) -> None:
    """DQ07: currency-formatted amounts parse back to the exact ground-truth value."""
    merged = _with_truth(_unique(raw_orders), full_build, ["subtotal"]).copy()
    merged["parsed"] = parse_money(merged["subtotal_raw"])
    usd = merged["subtotal_raw"].astype(str).str.startswith("$")

    assert merged.loc[~usd, "parsed"].notna().all(), "some rupee amounts failed to parse"
    delta = (
        merged.loc[~usd, "parsed"].abs() - merged.loc[~usd, "subtotal_truth"].abs()
    ).abs()
    assert float(delta.max()) < 0.01

    counts = _counts(full_build)
    raw_subtotal = raw_orders["subtotal"].astype(str)
    assert int(raw_subtotal.str.startswith("₹").sum()) == counts["DQ07"]
    assert int(raw_subtotal.str.startswith("$").sum()) == counts["DQ12"]
    assert int(usd.sum()) > 0, "USD rows were lost during de-duplication"


def test_timestamp_formats_are_all_parseable(raw_orders: pd.DataFrame) -> None:
    """DQ04: every timestamp belongs to one of four known, parseable formats."""
    placed = raw_orders["order_placed_at"].dropna().astype(str)
    iso = placed.str.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
    iso_t = placed.str.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
    epoch = placed.str.fullmatch(r"\d{10}")
    legacy = placed.str.contains("/", regex=False) & placed.str.contains("AM|PM", regex=True)

    assert iso.any() and iso_t.any() and epoch.any() and legacy.any()
    assert bool((iso | iso_t | epoch | legacy).all()), "unclassified timestamp format present"

    assert pd.to_datetime(placed[iso], format="%Y-%m-%d %H:%M:%S").notna().all()
    assert pd.to_datetime(placed[iso_t], format="%Y-%m-%dT%H:%M:%S").notna().all()
    assert pd.to_datetime(placed[epoch].astype("int64"), unit="s").notna().all()
    assert pd.to_datetime(placed[legacy], format="%m/%d/%Y %I:%M %p").notna().all()


def test_causality_violations_are_detectable(raw_orders: pd.DataFrame, full_build: BuildResult) -> None:
    """DQ05: swapped pickup/delivery timestamps are detectable and absent from truth."""
    deduplicated = _unique(raw_orders)
    deduplicated["picked_up_at"] = pd.to_datetime(deduplicated["picked_up_at"], errors="coerce")
    deduplicated["delivered_at"] = pd.to_datetime(deduplicated["delivered_at"], errors="coerce")

    both = deduplicated.dropna(subset=["picked_up_at", "delivered_at"])
    violations = int((both["delivered_at"] < both["picked_up_at"]).sum())
    assert violations == _counts(full_build)["DQ05"]

    truth = full_build.truth["orders"].dropna(subset=["picked_up_at", "delivered_at"])
    assert int((truth["delivered_at"] < truth["picked_up_at"]).sum()) == 0


def test_distance_formats_are_recoverable(raw_orders: pd.DataFrame) -> None:
    """DQ09: bucket and unit formats parse; blanks stay missing instead of becoming zero."""
    distances = raw_orders["distance_km"].astype(str)
    buckets = distances[distances.str.startswith("<")]
    suffixed = distances[distances.str.contains("km", regex=False) & ~distances.str.startswith("<")]

    assert len(buckets) > 0 and len(suffixed) > 0
    parsed = suffixed.str.replace("km", "", regex=False).str.strip().astype(float)
    assert parsed.notna().all()
    # "0km" is a real artefact of rounding a sub-kilometre trip, not a failure.
    assert (parsed >= 0).all()
    # Blank cells were injected; on load they become missing, never zero.
    assert int(raw_orders["distance_km"].isna().sum()) > 0, "blank distances were not injected"


def test_missing_rider_is_legitimate_not_a_defect(full_build: BuildResult) -> None:
    """DQ11: null riders on non-delivered orders are correct missingness."""
    orders = full_build.truth["orders"]
    non_delivered = orders["order_status"].ne("Delivered")
    missing = non_delivered & orders["rider_id"].isna()

    assert int(missing.sum()) == _counts(full_build)["DQ11"]
    assert not bool(orders.loc[orders["order_status"].eq("Delivered"), "rider_id"].isna().any())

    dq11 = next(record for record in full_build.defects if record.defect_id == "DQ11")
    assert dq11.recoverable is False
