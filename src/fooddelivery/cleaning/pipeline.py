"""Cleaning pipeline orchestration.

The pipeline is a fixed, numbered sequence of pure steps. It records every
transformation, measures the same quality metrics on the raw and cleaned
snapshots, compares the result to the Phase 1 ground truth and validates the
outcome against the contract before writing anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from fooddelivery.cleaning.categories import (
    canonicalise_dimension_labels,
    canonicalise_order_categories,
)
from fooddelivery.cleaning.dedupe import drop_conflicting_duplicates, drop_exact_duplicates
from fooddelivery.cleaning.distance import impute_distances_geometrically, parse_distances
from fooddelivery.cleaning.dtypes import enforce_dtypes
from fooddelivery.cleaning.durations import (
    apply_duration_bounds,
    check_duration_consistency,
    recompute_durations,
)
from fooddelivery.cleaning.features import add_derived_fields
from fooddelivery.cleaning.identifiers import normalise_order_ids
from fooddelivery.cleaning.missing import (
    apply_rating_policy,
    apply_reason_policy,
    apply_rider_policy,
)
from fooddelivery.cleaning.money import clean_monetary_fields
from fooddelivery.cleaning.quarantine import split_quarantine
from fooddelivery.cleaning.records import (
    CleaningRecord,
    records_to_frame,
    write_cleaning_log,
)
from fooddelivery.cleaning.timestamps import fix_temporal_causality, normalise_timestamps
from fooddelivery.config import (
    Settings,
    load_cleaning_config,
    load_schema,
    load_settings,
)
from fooddelivery.faults import FailureInjection
from fooddelivery.ingestion.loaders import read_raw_tables
from fooddelivery.io_utils import (
    format_datetime,
    sha256_file,
    utc_now,
    write_csv,
    write_json,
    write_parquet,
)
from fooddelivery.profiling.profile import quality_metrics, scorecard
from fooddelivery.reporting import (
    render_before_after,
    render_cleaning_log,
    render_validation_report,
)
from fooddelivery.validation.rules import collect_rule_violations
from fooddelivery.validation.schema import (
    column_order,
    validate_dataframe,
    validate_quarantine,
)

TABLE_ORDER = ("orders", "restaurants", "riders", "customers", "zones", "calendar")

DATETIME_COLUMNS: dict[str, list[str]] = {
    "orders": [
        "order_placed_at",
        "order_accepted_at",
        "prep_completed_at",
        "picked_up_at",
        "delivered_at",
        "cancelled_at",
    ],
    "restaurants": ["onboarded_on"],
    "riders": ["joined_on"],
    "customers": ["signup_date"],
    "calendar": ["calendar_date"],
    "zones": [],
}

RECOVERY_COLUMNS = (
    "column",
    "compared",
    "matched",
    "match_pct",
    "matched_excluding_flagged",
    "match_pct_excluding_flagged",
)

# Rows whose cleaned value cannot equal the truth because the source format
# destroyed information. Reported explicitly, never silently excluded.
FLAG_COLUMNS = (
    "currency_quarantined",
    "time_order_violation",
    "rating_invalid",
    "distance_imputed",
    "distance_approximate",
    "timestamp_minute_precision",
)


@dataclass
class CleaningResult:
    """Everything one cleaning run produced."""

    tables: dict[str, pd.DataFrame]
    quarantined: pd.DataFrame
    records: list[CleaningRecord]
    before: dict[str, float]
    after: dict[str, float]
    before_score: dict[str, float]
    after_score: dict[str, float]
    recovery: pd.DataFrame
    recovery_headline: dict[str, float]
    contract_problems: dict[str, list[str]]
    rule_violations: dict[str, list[str]]
    derived_checks: dict[str, Any]
    inputs: dict[str, str] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    generated_at: str = ""

    @property
    def ok(self) -> bool:
        """Whether the cleaned snapshot satisfies the contract and every rule."""
        return not any(self.contract_problems.values()) and not any(self.rule_violations.values())

    def summary(self) -> dict[str, Any]:
        """Compact payload for the CLI and the JSON run record."""
        return {
            "ok": self.ok,
            "generated_at": self.generated_at,
            "orders": {
                "before": int(self.before["orders_rows"]),
                "after": int(self.after["orders_rows"]),
                "quarantined": int(len(self.quarantined)),
                "removed": int(self.before["orders_rows"] - self.after["orders_rows"]),
            },
            "score_before": self.before_score,
            "score_after": self.after_score,
            "recovery": self.recovery_headline,
            "contract_ok": not any(self.contract_problems.values()),
            "rules_ok": not any(self.rule_violations.values()),
            "contract_problems": {k: v for k, v in self.contract_problems.items() if v},
            "rule_violations": {k: v for k, v in self.rule_violations.items() if v},
            "steps": len(self.records),
            "input_sha256": self.inputs,
            "outputs": self.outputs,
        }


def _serialise(frame: pd.DataFrame, table: str) -> pd.DataFrame:
    """Render datetimes as fixed-width strings so CSV output is deterministic."""
    out = frame.copy()
    for column in DATETIME_COLUMNS.get(table, []):
        if column in out.columns:
            out[column] = format_datetime(out[column])
    if table == "orders" and "order_date" in out.columns:
        out["order_date"] = out["order_date"].dt.strftime("%Y-%m-%d").fillna("")
    return out


def _column_match(left: pd.Series, right: pd.Series) -> pd.Series:
    """Compare two aligned columns, tolerating a rounding cent on floats."""
    right = right.reindex(left.index)
    if pd.api.types.is_datetime64_any_dtype(left) and pd.api.types.is_datetime64_any_dtype(right):
        return (left.eq(right)) | (left.isna() & right.isna())
    if pd.api.types.is_bool_dtype(left) or pd.api.types.is_bool_dtype(right):
        return (left.astype("string").fillna("") == right.astype("string").fillna("")).astype(bool)
    left_num = pd.to_numeric(left, errors="coerce")
    right_num = pd.to_numeric(right, errors="coerce")
    if left_num.notna().mean() > 0.9 and right_num.notna().mean() > 0.9:
        return pd.Series(
            np.isclose(
                left_num.astype(float),
                right_num.astype(float),
                atol=0.05,
                equal_nan=True,
            ),
            index=left.index,
        )
    return (left.astype("string").fillna("") == right.astype("string").fillna("")).astype(bool)


def measure_recovery(
    processed: pd.DataFrame, truth: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Compare the cleaned order table to the Phase 1 ground truth."""
    columns = column_order("orders")
    available = [column for column in columns if column in processed.columns]
    truth_indexed = truth.set_index("order_id")
    clean_indexed = processed.set_index("order_id")
    common = truth_indexed.index.intersection(clean_indexed.index)

    empty = pd.DataFrame(columns=list(RECOVERY_COLUMNS))
    if len(common) == 0:
        return empty, {
            "truth_rows": float(len(truth_indexed)),
            "cleaned_rows": float(len(clean_indexed)),
            "rows_compared": 0.0,
            "columns_compared": 0.0,
            "strict_row_match_pct": 0.0,
            "adjusted_row_match_pct": 0.0,
            "mean_column_match_pct": 0.0,
        }

    flags_available = [column for column in FLAG_COLUMNS if column in clean_indexed.columns]
    if flags_available:
        flagged = (
            clean_indexed.loc[common, flags_available]
            .fillna(False)
            .astype(bool)
            .any(axis=1)
        )
    else:  # pragma: no cover - defensive
        flagged = pd.Series(False, index=common)

    flagged = flagged.reindex(common).fillna(False).astype(bool)
    rows: list[dict[str, Any]] = []
    strict = pd.Series(True, index=common, dtype=bool)
    adjusted = pd.Series(True, index=common, dtype=bool)
    for column in available:
        if column not in truth_indexed.columns:
            continue
        match = _column_match(truth_indexed.loc[common, column], clean_indexed.loc[common, column])
        match = pd.Series(match, index=common).fillna(False).astype(bool)
        strict &= match
        adjusted &= match | flagged
        comparable = ~flagged
        rows.append(
            {
                "column": column,
                "compared": int(len(common)),
                "matched": int(match.sum()),
                "match_pct": round(100.0 * float(match.mean()), 3),
                "matched_excluding_flagged": int(match[comparable].sum()),
                "match_pct_excluding_flagged": (
                    round(100.0 * float(match[comparable].mean()), 3)
                    if bool(comparable.any())
                    else 100.0
                ),
            }
        )

    frame = pd.DataFrame(rows, columns=list(RECOVERY_COLUMNS))
    headline = {
        "truth_rows": float(len(truth_indexed)),
        "cleaned_rows": float(len(clean_indexed)),
        "rows_compared": float(len(common)),
        "columns_compared": float(len(frame)),
        "rows_with_a_lossy_source_defect": float(flagged.sum()),
        "lossy_row_share_pct": round(100.0 * float(flagged.mean()), 3),
        "strict_row_match_pct": round(100.0 * float(strict.mean()), 3),
        "adjusted_row_match_pct": round(100.0 * float(adjusted.mean()), 3),
        "mean_column_match_pct": round(float(frame["match_pct"].mean()), 3) if not frame.empty else 0.0,
    }
    return frame, headline


def clean_tables(
    raw: dict[str, pd.DataFrame],
    cleaning_config: dict[str, Any],
    contract: dict[str, Any],
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, list[CleaningRecord]]:
    """Run every numbered cleaning step and return the cleaned tables."""
    records: list[CleaningRecord] = []
    assumptions = cleaning_config["assumptions"]
    tolerance = float(cleaning_config["consistency"]["duration_sum_tolerance_min"])

    orders = raw["orders"]
    orders, step = normalise_order_ids(orders)
    records += step
    orders, step = drop_exact_duplicates(orders)
    records += step
    orders, step = drop_conflicting_duplicates(orders)
    records += step
    orders, step = normalise_timestamps(orders)
    records += step
    orders, step = fix_temporal_causality(
        orders,
        tolerance_min=tolerance,
        last_mile_bounds=cleaning_config["bounds"]["last_mile_time_min"],
    )
    records += step
    orders, step = clean_monetary_fields(orders)
    records += step

    orders, quarantined, step = split_quarantine(
        orders,
        orders["currency_quarantined"],
        reason="foreign_currency",
        issue="A slice of orders is denominated in USD inside the same amount columns",
        strategy=(
            "Move flagged rows to a quarantine file and exclude them from the clean "
            "table, so every remaining amount is INR and the contract stays valid."
        ),
        justification=(
            "Converting would require an invented FX rate, and keeping the rows with "
            "blank amounts would break the non-null contract on monetary columns. "
            "Quarantining preserves them for review without corrupting revenue."
        ),
    )
    records += step

    orders, step = parse_distances(orders, sub_km_value=float(assumptions["sub_km_distance_km"]))
    records += step
    orders, step = impute_distances_geometrically(
        orders, raw["restaurants"], routing_factor=float(assumptions["routing_factor"])
    )
    records += step
    orders, step = recompute_durations(orders)
    records += step
    orders, step = apply_duration_bounds(orders, cleaning_config["bounds"])
    records += step
    orders, step = check_duration_consistency(orders, tolerance=tolerance)
    records += step
    orders, step = canonicalise_order_categories(orders, contract)
    records += step

    labels, step = canonicalise_dimension_labels(
        raw["restaurants"], raw["zones"], raw["customers"], orders
    )
    records += step
    orders = labels.pop("orders")

    orders, step = apply_rating_policy(orders, cleaning_config)
    records += step
    orders, step = apply_rider_policy(orders)
    records += step
    orders, step = apply_reason_policy(orders)
    records += step
    orders, step = add_derived_fields(orders)
    records += step
    orders, step = enforce_dtypes(orders)
    records += step

    tables: dict[str, pd.DataFrame] = {
        "orders": orders,
        "restaurants": labels["restaurants"],
        "riders": raw["riders"].copy(),
        "customers": labels["customers"],
        "zones": labels["zones"],
        "calendar": raw["calendar"].copy(),
    }
    return tables, quarantined, records


def _derived_checks(orders: pd.DataFrame) -> dict[str, Any]:
    """Sanity metrics that only make sense on the cleaned table."""
    delivered = orders["order_status"].eq("Delivered")
    flags = [column for column in FLAG_COLUMNS if column in orders.columns]
    any_flag = orders[flags].fillna(False).astype(bool).any(axis=1) if flags else pd.Series(False, index=orders.index)
    return {
        "rows": int(len(orders)),
        "delivered_orders": int(delivered.sum()),
        "delivered_share_pct": round(100.0 * float(delivered.mean()), 2),
        "late_share_pct": round(100.0 * float(orders.loc[delivered, "is_late"].mean()), 2),
        "median_total_time_min": round(float(orders["total_time_min"].median()), 2),
        "mean_customer_rating": round(float(orders["customer_rating"].mean()), 3),
        "rows_with_a_documented_flag": int(any_flag.sum()),
        "flagged_by_type": {column: int(orders[column].fillna(False).astype(bool).sum()) for column in flags},
    }


def _read_truth(settings: Settings) -> pd.DataFrame | None:
    """Read the Phase 1 ground truth when it is available."""
    path = settings.reference_path("orders_truth")
    if not path.is_file():
        return None
    return pd.read_csv(path, parse_dates=list(DATETIME_COLUMNS["orders"]), encoding="utf-8")


def run_cleaning(
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    write_outputs: bool = True,
    fail_at: str | None = None,
) -> CleaningResult:
    """Clean the raw snapshot, validate it and write the Phase 2 artefacts."""
    settings = settings or load_settings()
    injection = FailureInjection(fail_at)
    injection.validate()
    cleaning_config = load_cleaning_config()
    contract = load_schema()

    raw_base = Path(raw_dir) if raw_dir is not None else settings.path("raw")
    processed_base = Path(processed_dir) if processed_dir is not None else settings.path("processed")
    reports_base = Path(reports_dir) if reports_dir is not None else settings.path("reports")

    raw = read_raw_tables(settings, raw_base)
    injection.check("after_load")
    inputs = {
        table: sha256_file(raw_base / settings.files[table])
        for table in TABLE_ORDER
        if (raw_base / settings.files[table]).is_file()
    }
    before = quality_metrics(raw)
    before_score = scorecard(before)

    tables, quarantined, records = clean_tables(raw, cleaning_config, contract)
    injection.check("after_clean")

    after = quality_metrics(tables)
    after_score = scorecard(after)
    contract_problems = {
        table: validate_dataframe(tables[table], table, contract) for table in TABLE_ORDER
    }
    contract_problems["orders_quarantined"] = validate_quarantine(quarantined, contract)
    rule_violations = collect_rule_violations(tables, tolerance=0.01)

    truth = _read_truth(settings)
    if truth is not None:
        recovery, recovery_headline = measure_recovery(tables["orders"], truth)
    else:  # pragma: no cover - only when ground truth is absent
        recovery = pd.DataFrame(columns=list(RECOVERY_COLUMNS))
        recovery_headline = {}

    generated_at = utc_now()
    result = CleaningResult(
        tables=tables,
        quarantined=quarantined,
        records=records,
        before=before,
        after=after,
        before_score=before_score,
        after_score=after_score,
        recovery=recovery,
        recovery_headline=recovery_headline,
        contract_problems=contract_problems,
        rule_violations=rule_violations,
        derived_checks=_derived_checks(tables["orders"]),
        inputs=inputs,
        generated_at=generated_at,
    )
    if not write_outputs:
        return result

    injection.check("before_write")
    outputs: dict[str, Any] = {}
    for index, table in enumerate(TABLE_ORDER):
        path = processed_base / settings.files[table]
        outputs[table] = write_csv(_serialise(tables[table], table), path)["path"]
        outputs[f"{table}_parquet"] = write_parquet(
            tables[table], processed_base / f"{table}.parquet"
        )["path"]
        if index == 0:
            injection.check("after_first_table")

    quarantine_path = processed_base / "orders_quarantined.csv"
    outputs["orders_quarantined"] = write_csv(
        _serialise(quarantined, "orders"), quarantine_path
    )["path"]
    outputs["orders_quarantined_parquet"] = write_parquet(
        quarantined, processed_base / "orders_quarantined.parquet"
    )["path"]
    injection.check("after_tables")

    cleaning_dir = reports_base / "cleaning_log"
    cleaning_dir.mkdir(parents=True, exist_ok=True)
    outputs["cleaning_log_csv"] = write_cleaning_log(records, cleaning_dir / "cleaning_log.csv").as_posix()
    log_markdown = cleaning_dir / "cleaning_log.md"
    log_markdown.write_text(render_cleaning_log(records), encoding="utf-8")
    outputs["cleaning_log_md"] = log_markdown.as_posix()

    quality_dir = reports_base / "quality"
    quality_dir.mkdir(parents=True, exist_ok=True)
    comparison = quality_dir / "before_after_quality.md"
    comparison.write_text(
        render_before_after(
            before,
            after,
            before_score,
            after_score,
            recovery,
            recovery_headline,
            generated_at=generated_at,
        ),
        encoding="utf-8",
    )
    outputs["before_after"] = comparison.as_posix()

    validation = quality_dir / "data_validation_report.md"
    validation.write_text(
        render_validation_report(
            contract_problems, rule_violations, result.derived_checks, generated_at=generated_at
        ),
        encoding="utf-8",
    )
    outputs["validation_report"] = validation.as_posix()

    summary_path = quality_dir / "phase2_summary.json"
    write_json(
        {
            "generated_at": generated_at,
            "summary": result.summary(),
            "before_metrics": before,
            "after_metrics": after,
            "derived_checks": result.derived_checks,
            "recovery": recovery.to_dict(orient="records"),
            "steps": records_to_frame(records).to_dict(orient="records"),
        },
        summary_path,
    )
    outputs["summary"] = summary_path.as_posix()
    result.outputs = outputs
    return result
