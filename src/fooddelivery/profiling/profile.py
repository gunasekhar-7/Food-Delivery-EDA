"""Data profiling and issue detection.

The profiler describes a snapshot; it never repairs one. Every measurement comes
from :mod:`fooddelivery.metrics`, the same module the validation rules use, so
the before/after report and the gate cannot disagree about what a metric means.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from fooddelivery.config import load_cleaning_config, load_schema
from fooddelivery.metrics import (
    MONEY_COLUMNS,
    delivery_before_pickup,
    duplicate_order_ids,
    duplicate_rows,
    duration_outliers,
    foreign_currency_mask,
    invalid_rating_mask,
    orphan_keys_total,
    parse_money,
    required_cell_counts,
    tie_out_failures,
    unparseable_amounts,
)


@dataclass(frozen=True)
class IssueFinding:
    """One detected data-quality issue."""

    issue_id: str
    dimension: str
    table: str
    column: str
    description: str
    affected: int
    total: int
    severity: str

    @property
    def share_pct(self) -> float:
        return round(100.0 * self.affected / self.total, 3) if self.total else 0.0

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["share_pct"] = self.share_pct
        return payload


def _severity(affected: int, total: int) -> str:
    share = affected / total if total else 0.0
    if share >= 0.05:
        return "high"
    if share >= 0.005:
        return "medium"
    return "low"


def _numeric(frame: pd.DataFrame, column: str) -> pd.Series:
    if column not in frame.columns:
        return pd.Series(dtype=float)
    return pd.to_numeric(frame[column], errors="coerce")


def profile_columns(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Per-column descriptive profile of every table."""
    rows: list[dict[str, Any]] = []
    for table, frame in tables.items():
        for column in frame.columns:
            series = frame[column]
            present = series.dropna()
            non_null = int(present.shape[0])
            numeric = pd.to_numeric(present, errors="coerce")
            numeric_share = float(numeric.notna().mean()) if non_null else 0.0
            top = present.astype(str).value_counts().head(1)
            rows.append(
                {
                    "table": table,
                    "column": column,
                    "dtype": str(series.dtype),
                    "rows": int(len(series)),
                    "non_null": non_null,
                    "null_pct": round(100.0 * (1 - non_null / max(len(series), 1)), 2),
                    "distinct": int(present.nunique()),
                    "numeric_share_pct": round(100.0 * numeric_share, 2),
                    "min": (
                        float(numeric.min())
                        if numeric_share > 0.9 and not numeric.empty
                        else None
                    ),
                    "max": (
                        float(numeric.max())
                        if numeric_share > 0.9 and not numeric.empty
                        else None
                    ),
                    "top_value": str(top.index[0])[:60] if not top.empty else "",
                    "top_share_pct": (
                        round(100.0 * float(top.iloc[0]) / max(non_null, 1), 2)
                        if non_null
                        else 0.0
                    ),
                }
            )
    return pd.DataFrame(rows)


def detect_issues(tables: dict[str, pd.DataFrame]) -> list[IssueFinding]:
    """Detect the issues Phase 2 is responsible for."""
    contract = load_schema()
    cleaning = load_cleaning_config()
    orders = tables["orders"]
    total = len(orders)
    findings: list[IssueFinding] = []

    def add(
        issue_id: str,
        dimension: str,
        table: str,
        column: str,
        description: str,
        affected: int,
        base: int,
    ) -> None:
        if affected > 0:
            findings.append(
                IssueFinding(
                    issue_id=issue_id,
                    dimension=dimension,
                    table=table,
                    column=column,
                    description=description,
                    affected=int(affected),
                    total=int(base),
                    severity=_severity(int(affected), int(base)),
                )
            )

    add(
        "Q01",
        "uniqueness",
        "orders",
        "all",
        "Byte-identical duplicate rows in the export",
        duplicate_rows(orders),
        total,
    )
    add(
        "Q02",
        "uniqueness",
        "orders",
        "order_id",
        "Duplicate order identifiers (before key normalisation)",
        duplicate_order_ids(orders),
        total,
    )

    placed = orders["order_placed_at"].astype("string").str.strip()
    mixed = int(placed.str.contains("/", regex=False, na=False).sum())
    add(
        "Q03",
        "consistency",
        "orders",
        "order_placed_at",
        "US-legacy timestamp format mixed with ISO",
        mixed,
        total,
    )
    non_iso = int(
        (~placed.str.match(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}$", na=False)).sum()
    )
    add(
        "Q04",
        "validity",
        "orders",
        "order_placed_at",
        "Timestamps not in ISO or ISO-T form",
        non_iso,
        total,
    )

    raw_rating = orders["customer_rating"].astype("string").str.strip().fillna("")
    present = raw_rating.ne("")
    add(
        "Q05",
        "validity",
        "orders",
        "customer_rating",
        "Non-numeric or out-of-range ratings",
        int(invalid_rating_mask(orders).sum()),
        total,
    )
    add(
        "Q06",
        "completeness",
        "orders",
        "customer_rating",
        "Missing ratings (non-response, not an error)",
        int((~present).sum()),
        total,
    )

    money_symbols = 0
    money_negative = 0
    for column in MONEY_COLUMNS:
        text = orders[column].astype("string").str.strip()
        values = parse_money(text)
        money_symbols += int(text.str.contains("₹", regex=False, na=False).sum())
        money_negative += int((values < 0).sum())
    add(
        "Q07",
        "validity",
        "orders",
        "amounts",
        "Amounts stored as currency strings",
        money_symbols,
        total * len(MONEY_COLUMNS),
    )
    add(
        "Q08",
        "validity",
        "orders",
        "amounts",
        "Negative amounts (refund events)",
        money_negative,
        total,
    )
    add(
        "Q09",
        "validity",
        "orders",
        "amounts",
        "Amounts that cannot be parsed",
        unparseable_amounts(orders),
        total,
    )
    add(
        "Q10",
        "consistency",
        "orders",
        "amounts",
        "Foreign-currency (USD) rows inside INR columns",
        int(foreign_currency_mask(orders).sum()),
        total,
    )

    distance_text = orders["distance_km"].astype("string").str.strip()
    distance_numeric = pd.to_numeric(distance_text, errors="coerce")
    add(
        "Q11",
        "validity",
        "orders",
        "distance_km",
        "Distance stored as text (buckets/units)",
        int((distance_numeric.isna() & distance_text.fillna("").ne("")).sum()),
        total,
    )
    add(
        "Q12",
        "completeness",
        "orders",
        "distance_km",
        "Missing distance",
        int(distance_text.fillna("").eq("").sum()),
        total,
    )

    add(
        "Q13",
        "validity",
        "orders",
        "durations",
        "Durations outside physical bounds",
        duration_outliers(orders, cleaning["bounds"]),
        total,
    )

    status_domain = set(contract["tables"]["orders"]["columns"]["order_status"]["domain"])
    add(
        "Q14",
        "consistency",
        "orders",
        "order_status",
        "Status values outside the contract domain",
        int((~orders["order_status"].isin(status_domain)).sum()),
        total,
    )
    for table in ("zones", "restaurants"):
        cities = tables[table]["city"].astype("string")
        canonical = _majority_spellings(cities)
        add(
            "Q15",
            "consistency",
            table,
            "city",
            "City rows whose spelling is not the majority spelling",
            int((~cities.isin(canonical)).sum()),
            len(cities),
        )

    names = tables["restaurants"]["restaurant_name"].astype("string")
    canonical_names = names.str.strip().str.replace(r"\s+", " ", regex=True).str.title()
    add(
        "Q16",
        "consistency",
        "restaurants",
        "restaurant_name",
        "Restaurant names with padding, case drift or doubled spaces",
        int((names.fillna("") != canonical_names.fillna("")).sum()),
        len(names),
    )

    add(
        "Q17",
        "consistency",
        "orders",
        "foreign keys",
        "Foreign keys that do not resolve",
        orphan_keys_total(tables),
        total,
    )
    add(
        "Q18",
        "consistency",
        "orders",
        "timestamps",
        "Deliveries recorded before pickup",
        delivery_before_pickup(orders),
        total,
    )
    add(
        "Q19",
        "consistency",
        "orders",
        "amounts",
        "Rows where total does not equal its components",
        tie_out_failures(orders),
        total,
    )

    cells, nulls = required_cell_counts(tables, contract)
    add(
        "Q20",
        "completeness",
        "all",
        "required columns",
        "Nulls in non-nullable contract columns",
        nulls,
        cells,
    )

    findings.sort(key=lambda finding: (-finding.affected, finding.issue_id))
    return findings


def _majority_spellings(values: pd.Series) -> set[str]:
    """Return the most frequent spelling of each case/padding variant key."""
    cleaned = values.dropna().astype(str)
    if cleaned.empty:
        return set()
    frame = pd.DataFrame({"raw": cleaned})
    frame["key"] = frame["raw"].str.strip().str.replace(r"\s+", " ", regex=True).str.lower()
    counts = frame.groupby(["key", "raw"]).size().reset_index(name="n")
    counts = counts.sort_values(["key", "n", "raw"], ascending=[True, False, True])
    return set(counts.drop_duplicates("key")["raw"])


def quality_metrics(tables: dict[str, pd.DataFrame]) -> dict[str, float]:
    """The measurements used for the before/after comparison."""
    orders = tables["orders"]
    contract = load_schema()
    cleaning = load_cleaning_config()
    total = len(orders)

    cells, nulls = required_cell_counts(tables, contract)
    city_variants = 0
    for table in ("zones", "restaurants"):
        cities = tables[table]["city"].astype("string").str.strip()
        lowered = cities.str.lower().str.replace(r"\s+", " ", regex=True)
        city_variants += int(max(0, cities.nunique() - lowered.nunique()))

    return {
        "orders_rows": float(total),
        "duplicate_rows": float(duplicate_rows(orders)),
        "duplicate_order_ids": float(duplicate_order_ids(orders)),
        "required_null_pct": round(100.0 * nulls / max(cells, 1), 3),
        "invalid_ratings": float(invalid_rating_mask(orders).sum()),
        "distance_not_numeric": float(
            (
                pd.to_numeric(orders["distance_km"], errors="coerce").isna()
                & orders["distance_km"].astype("string").str.strip().fillna("").ne("")
            ).sum()
        ),
        "distance_missing": float(orders["distance_km"].isna().sum()),
        "duration_outliers": float(duration_outliers(orders, cleaning["bounds"])),
        "status_variant_values": float(max(0, orders["order_status"].nunique() - 6)),
        "city_variant_values": float(city_variants),
        "foreign_currency_rows": float(foreign_currency_mask(orders).sum()),
        "fk_orphans": float(orphan_keys_total(tables)),
        "tie_out_failures": float(tie_out_failures(orders)),
        "delivery_before_pickup": float(delivery_before_pickup(orders)),
    }


def scorecard(metrics: dict[str, float]) -> dict[str, float]:
    """Summarise the metrics into four 0-100 quality dimensions.

    Weights are equal by design: the score is a deliberately simple heuristic
    that makes regressions visible, not a model of business impact. The
    per-issue table and the recovery figures are the substantive evidence.
    """
    rows = max(metrics["orders_rows"], 1.0)
    completeness = 100.0 - metrics["required_null_pct"]
    uniqueness = 100.0 * max(0.0, 1.0 - metrics["duplicate_rows"] / rows)
    validity_penalty = (
        metrics["invalid_ratings"]
        + metrics["distance_not_numeric"]
        + metrics["duration_outliers"]
        + metrics["tie_out_failures"]
    ) / rows
    validity = 100.0 * max(0.0, 1.0 - min(1.0, validity_penalty))
    consistency_penalty = (
        metrics["status_variant_values"]
        + metrics["city_variant_values"]
        + metrics["fk_orphans"]
        + metrics["delivery_before_pickup"]
        + metrics["duplicate_order_ids"]
    ) / rows
    consistency = 100.0 * max(0.0, 1.0 - min(1.0, consistency_penalty))
    overall = round(float(np.mean([completeness, uniqueness, validity, consistency])), 2)
    return {
        "completeness": round(completeness, 2),
        "uniqueness": round(uniqueness, 2),
        "validity": round(validity, 2),
        "consistency": round(consistency, 2),
        "overall": overall,
    }
