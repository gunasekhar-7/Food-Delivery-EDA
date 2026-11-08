"""Markdown report renderers.

Reports are generated from the same objects the pipeline acts on, so a number
in a report and a number in the log cannot disagree.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord


def _cell(value: object) -> str:
    """Escape a value for a Markdown table cell."""
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def _table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(_cell(value) for value in row) + " |")
    return lines


def render_raw_profile(
    profile: pd.DataFrame,
    issues: Sequence[Any],
    score: Mapping[str, float],
    metrics: Mapping[str, float],
    generated_at: str = "",
) -> str:
    """Render the raw-data profiling report."""
    lines = [
        "# Raw Data Profiling Report",
        "",
        f"**Generated:** {generated_at}  ",
        "**Source:** `data/raw/` (the immutable snapshot; never edited by this report)",
        "",
        "## Quality scorecard",
        "",
    ]
    lines += _table(
        ["Dimension", "Score (0-100)"],
        [[name.title(), f"{value:.2f}"] for name, value in score.items()],
    )
    lines += [
        "",
        "Scores are derived from the measured issues below: completeness from nulls in "
        "non-nullable columns, uniqueness from duplicate rows, validity from unparseable "
        "or out-of-bounds values, consistency from vocabulary and referential integrity.",
        "",
        "## Headline measurements",
        "",
    ]
    lines += _table(
        ["Metric", "Value"],
        [[name.replace("_", " "), f"{value:,.2f}" if isinstance(value, float) else value] for name, value in metrics.items()],
    )

    lines += ["", "## Detected issues", ""]
    if issues:
        lines += _table(
            ["ID", "Dimension", "Table", "Column", "Issue", "Affected", "Share %", "Severity"],
            [
                [
                    issue.issue_id,
                    issue.dimension,
                    issue.table,
                    issue.column,
                    issue.description,
                    f"{issue.affected:,}",
                    f"{issue.share_pct:.2f}",
                    issue.severity,
                ]
                for issue in issues
            ],
        )
    else:
        lines.append("No issues detected.")

    lines += [
        "",
        "## Column profile",
        "",
        "Full machine-readable profile: `reports/quality/raw_profile.csv`.",
        "",
    ]
    for table, subset in profile.groupby("table", sort=True):
        lines += [f"### {table}", ""]
        lines += _table(
            ["Column", "Dtype", "Non-null", "Null %", "Distinct", "Numeric %", "Top value"],
            [
                [
                    row["column"],
                    row["dtype"],
                    f"{row['non_null']:,}",
                    f"{row['null_pct']:.2f}",
                    f"{row['distinct']:,}",
                    f"{row['numeric_share_pct']:.1f}",
                    row["top_value"],
                ]
                for _, row in subset.iterrows()
            ],
        )
        lines.append("")

    lines += [
        "## Interpretation",
        "",
        "- A high **validity** score does not mean the data is usable: mixed timestamp "
        "formats and currency strings are still parseable, but they break every "
        "arithmetic operation until normalised.",
        "- Missing ratings are counted under completeness but are **not** a defect: "
        "non-response is behavioural and is preserved by design.",
        "- Every issue above maps to a numbered cleaning step in the cleaning log.",
        "",
    ]
    return "\n".join(lines)


def render_cleaning_log(records: Sequence[CleaningRecord]) -> str:
    """Render the cleaning log as a human-readable document."""
    total_modified = sum(record.rows_modified for record in records)
    total_removed = sum(record.rows_removed for record in records)
    lines = [
        "# Data Cleaning Log",
        "",
        "Every transformation applied to the raw snapshot, in execution order. "
        "The machine-readable version is `reports/cleaning_log/cleaning_log.csv`.",
        "",
        f"**Steps:** {len(records)} · **Rows modified:** {total_modified:,} · "
        f"**Rows removed:** {total_removed:,}",
        "",
    ]
    lines += _table(
        ["Step", "Issue", "Table", "Columns", "Affected", "Modified", "Removed", "Strategy"],
        [
            [
                record.step_id,
                record.issue,
                record.table,
                record.columns,
                f"{record.rows_affected:,}",
                f"{record.rows_modified:,}",
                f"{record.rows_removed:,}",
                record.strategy,
            ]
            for record in records
        ],
    )
    lines += ["", "## Justifications and evidence", ""]
    for record in records:
        lines += [
            f"### {record.step_id} — {record.issue}",
            "",
            f"**Strategy:** {record.strategy}",
            "",
            f"**Why:** {record.justification}",
            "",
            f"**Before:** {record.before_metric}  ",
            f"**After:** {record.after_metric}",
            "",
        ]
    return "\n".join(lines)


def render_before_after(
    before: Mapping[str, float],
    after: Mapping[str, float],
    before_score: Mapping[str, float],
    after_score: Mapping[str, float],
    recovery: pd.DataFrame,
    headline: Mapping[str, float],
    generated_at: str = "",
) -> str:
    """Render the before/after quality comparison and ground-truth recovery."""
    lines = [
        "# Before / After Quality Comparison",
        "",
        f"**Generated:** {generated_at}",
        "",
        "## Scorecard",
        "",
    ]
    lines += _table(
        ["Dimension", "Before", "After", "Delta"],
        [
            [name.title(), f"{before_score[name]:.2f}", f"{after_score[name]:.2f}", f"{after_score[name] - before_score[name]:+.2f}"]
            for name in before_score
        ],
    )
    lines += ["", "## Measurements", ""]
    rows = []
    for metric, before_value in before.items():
        after_value = after.get(metric, float("nan"))
        rows.append([metric.replace("_", " "), f"{before_value:,.2f}", f"{after_value:,.2f}"])
    lines += _table(["Metric", "Before", "After"], rows)

    lines += [
        "",
        "## Recovery against ground truth",
        "",
        "The Phase 1 generator recorded the true value of every order. Comparing the "
        "cleaned table to that ground truth is the only way to claim cleaning "
        "*worked* rather than merely *ran*.",
        "",
    ]
    lines += _table(
        ["Measure", "Value"],
        [[name.replace("_", " "), f"{value:,.2f}"] for name, value in headline.items()],
    )
    lines += [
        "",
        "### Per-column match rate",
        "",
        "`Excluding documented rows` removes only rows that carry an explicit flag "
        "explaining the divergence. Some of those flags mark a *lossy* source defect - "
        "a timestamp format without seconds, a distance rounded to whole kilometres, a "
        "junk rating - where the true value no longer exists in the file and no cleaner "
        "can recover it without inventing one.",
        "",
    ]
    lines += _table(
        ["Column", "Compared", "Matched", "Match %", "Matched excl. flagged", "Match % excl. flagged"],
        [
            [
                row["column"],
                f"{int(row['compared']):,}",
                f"{int(row['matched']):,}",
                f"{row['match_pct']:.2f}",
                f"{int(row['matched_excluding_flagged']):,}",
                f"{row['match_pct_excluding_flagged']:.2f}",
            ]
            for _, row in recovery.iterrows()
        ],
    )
    lines += [
        "",
        "## Reading this report",
        "",
        "- A 100% match on a column means the cleaned value is identical to the truth.",
        "- `customer_rating` cannot reach 100%: junk ratings are unrecoverable by "
        "definition, which is why they are flagged rather than guessed.",
        "- `distance_km` is below 100% by design: blanks are *estimated* from "
        "coordinates and rounded source values stay rounded. Both are flagged.",
        "- `order_placed_at` is exact to the minute on rows exported in the legacy "
        "format, because that format has no seconds field. Recovering the seconds "
        "would mean inventing them.",
        "- The adjusted figures therefore measure what cleaning can actually achieve; "
        "the strict figures include information the source threw away.",
        "- The scorecard is computed with the same functions on both snapshots, so the "
        "delta is a like-for-like comparison.",
        "",
    ]
    return "\n".join(lines)


def render_validation_report(
    contract_problems: Mapping[str, list[str]],
    rule_violations: Mapping[str, list[str]],
    derived_checks: Mapping[str, Any],
    generated_at: str = "",
) -> str:
    """Render the post-cleaning validation report."""
    contract_ok = all(not problems for problems in contract_problems.values())
    rules_ok = all(not problems for problems in rule_violations.values())
    lines = [
        "# Data Validation Report",
        "",
        f"**Generated:** {generated_at}  ",
        f"**Schema contract:** {'PASS' if contract_ok else 'FAIL'}  ",
        f"**Domain rules:** {'PASS' if rules_ok else 'FAIL'}",
        "",
        "## Schema contract",
        "",
    ]
    lines += _table(
        ["Table", "Result", "Problems"],
        [
            [table, "PASS" if not problems else "FAIL", "; ".join(problems) if problems else "—"]
            for table, problems in contract_problems.items()
        ],
    )
    lines += ["", "## Domain rules", ""]
    lines += _table(
        ["Rule", "Result", "Detail"],
        [
            [rule, "PASS" if not problems else "FAIL", "; ".join(problems) if problems else "—"]
            for rule, problems in rule_violations.items()
        ],
    )
    lines += ["", "## Derived-column checks", ""]
    lines += _table(
        ["Check", "Value"],
        [[name.replace("_", " "), value] for name, value in derived_checks.items()],
    )
    lines += [
        "",
        "## What is enforced",
        "",
        "- The contract checks column presence, dtype family, nullability, domains and "
        "numeric bounds for every canonical column.",
        "- Domain rules check what a schema cannot express: referential integrity, "
        "temporal causality, financial tie-out and status/timing consistency.",
        "",
    ]
    return "\n".join(lines)


def _eda_table(table: pd.DataFrame) -> list[str]:
    """Render an analysis table, formatting floats and missing values."""

    def cell(value: object) -> str:
        if isinstance(value, float):
            if pd.isna(value):
                return "—"
            return f"{value:,.0f}" if value.is_integer() else f"{value:,.2f}"
        return _cell(value)

    headers = [str(column).replace("_", " ").title() for column in table.columns]
    rows = [[cell(value) for value in row] for row in table.itertuples(index=False, name=None)]
    return _table(headers, rows)


def render_eda_report(
    sections: Sequence[Mapping[str, Any]],
    headline: Sequence[str],
    dataset: Mapping[str, Any],
    generated_at: str = "",
) -> str:
    """Render the Phase 3 exploratory report from computed tables only."""
    lines = [
        "# Exploratory Data Analysis",
        "",
        f"**Generated:** {generated_at}  ",
        "**Input:** `data/processed/` (the validated snapshot from Phase 2)",
        "",
        "## Dataset",
        "",
    ]
    lines += _table(
        ["Property", "Value"],
        [[str(name).replace("_", " ").title(), value] for name, value in dataset.items()],
    )
    lines += ["", "## Headline findings", ""]
    lines += [f"- {item}" for item in headline] if headline else ["No findings were computed."]

    for section in sections:
        lines += ["", f"## {section['title']}", ""]
        for paragraph in section.get("body", []):
            lines += [str(paragraph), ""]
        for caption, table in section.get("tables", []):
            lines += [f"**{caption}**", ""]
            lines += _eda_table(table)
            lines.append("")
        for figure in section.get("figures", []):
            lines += [f"![{section['title']}]({figure})", ""]

    lines += [
        "## Method and definitions",
        "",
        "- **Population.** Volume counts every placed order, including orders that were "
        "cancelled after they consumed capacity. Timing and lateness metrics use delivered "
        "orders only: a cancelled order has no arrival to be late for.",
        "- **Lateness.** `total_time_min > promised_eta_min`, computed once by the cleaning "
        "layer and reused here. `late_by_min` is the positive overrun; on-time orders are "
        "zero, never negative.",
        "- **AOV.** Mean `total_amount` over delivered orders, because non-delivered orders "
        "are refunded off-platform and would understate the basket.",
        "- **Uncertainty.** Shares carry Wilson score intervals; mean differences carry "
        "percentile bootstrap intervals (1,000 draws, fixed seed). Cohen's d is the "
        "pooled-variance standardised difference between the two groups.",
        "- **Volume guard.** Restaurant and zone rankings include only units with at least "
        "the configured minimum number of orders, so a three-order unit cannot top a "
        "lateness table.",
        "",
        "## Limitations",
        "",
        "- The dataset is simulated. These are recoveries of a modelled process, not claims "
        "about a real market.",
        "- Lateness is measured against the quoted ETA, which the generator pads by design; "
        "absolute late rates therefore reflect that modelling assumption.",
        "- Ratings are non-response-prone: a material share of delivered orders is unrated, "
        "and unrated orders need not be a random sample of experience.",
        "- Weather and traffic are sampled conditions, not measured ones. Their effects are "
        "associations inside the model, not causal estimates.",
        "- Boundary months can be partial, so first-versus-last-month comparisons are "
        "descriptive rather than growth rates.",
        "- Rider supply is a static zone index, not a time-varying rider count.",
        "",
    ]
    return "\n".join(lines).rstrip() + "\n"


# Public alias so other report modules can render tables without importing a private
# helper (the insights report reuses the same escaping and formatting rules).
markdown_table = _table
