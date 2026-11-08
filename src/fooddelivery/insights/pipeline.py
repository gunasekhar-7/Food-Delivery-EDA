"""Run the insight catalogue and publish it with a reconciliation check.

The EDA and the insights must agree. `run_insights` recomputes the shared
headline metrics from the processed snapshot and compares them with
`reports/eda/eda_metrics.json`; if the snapshot has changed since the EDA ran,
the run aborts with an actionable message instead of publishing two versions of
the same number.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from fooddelivery.analysis.geography import zone_scorecard
from fooddelivery.analysis.performance import lateness_summary
from fooddelivery.analysis.prep import MIN_ORDERS_FOR_RANKING, analysis_frame, delivered
from fooddelivery.analysis.restaurants import restaurant_scorecard
from fooddelivery.analysis.satisfaction import rating_effect
from fooddelivery.config import Settings, load_settings
from fooddelivery.ingestion.loaders import read_processed_tables
from fooddelivery.insights.catalog import Evidence, build_insights
from fooddelivery.insights.models import Insight
from fooddelivery.insights.reporting import render_insights_report
from fooddelivery.io_utils import (
    ensure_dir,
    read_json,
    utc_now,
    write_csv,
    write_json,
)


class InsightError(RuntimeError):
    """Raised when insights cannot be published safely."""


@dataclass
class InsightResult:
    """Everything one Phase 4 run produced."""

    insights: list[Insight]
    metrics: dict[str, Any]
    report_path: Path
    json_path: Path
    csv_path: Path

    @property
    def outputs(self) -> dict[str, str]:
        return {
            "report": self.report_path.as_posix(),
            "json": self.json_path.as_posix(),
            "csv": self.csv_path.as_posix(),
        }

    def summary(self) -> dict[str, Any]:
        ranked = [insight for insight in self.insights if insight.status == "actionable"]
        top = ranked[0] if ranked else None
        return {
            "report": self.report_path.as_posix(),
            "insights": len(self.insights),
            "ranked": len(ranked),
            "rejected": len(self.insights) - len(ranked),
            "top_insight": top.title if top else None,
            "top_affected_orders": top.population if top else 0,
            "reconciliation_checks": len(self.metrics["reconciliation"]),
            "all_reconciled": all(
                check["match"] for check in self.metrics["reconciliation"]
            ),
        }


def _reconcile(
    eda: dict[str, Any], frame: pd.DataFrame, delivered_frame: pd.DataFrame
) -> list[dict[str, Any]]:
    """Compare insight metrics with the published EDA metrics."""
    checks: list[dict[str, Any]] = []

    def check(metric: str, expected: Any, actual: Any, tolerance: float = 0.01) -> None:
        if expected is None:
            return
        try:
            matches = abs(float(expected) - float(actual)) <= tolerance
        except (TypeError, ValueError):
            matches = False
        checks.append(
            {"metric": metric, "eda": expected, "insights": actual, "match": bool(matches)}
        )

    dataset = eda.get("dataset", {})
    check("orders", dataset.get("orders"), len(frame))
    check("delivered_orders", dataset.get("delivered"), len(delivered_frame))

    published = eda.get("performance", {}).get("lateness", {})
    current = lateness_summary(delivered_frame)
    check("late_pct", published.get("late_pct"), current.get("late_pct"), 0.01)

    published_effect = eda.get("satisfaction", {}).get("effect", {})
    current_effect = rating_effect(delivered_frame)
    for key in ("mean_on_time", "mean_late", "mean_diff"):
        check(key, published_effect.get(key), current_effect.get(key), 0.02)

    failed = [entry["metric"] for entry in checks if not entry["match"]]
    if failed:
        raise InsightError(
            "Insights disagree with the published EDA metrics ("
            + ", ".join(failed)
            + "). Re-run `eda` before `insights` so both describe the same snapshot."
        )
    return checks


def run_insights(
    processed_dir: Path | None = None,
    reports_dir: Path | None = None,
    eda_metrics_path: Path | None = None,
    settings: Settings | None = None,
    min_orders: int = MIN_ORDERS_FOR_RANKING,
) -> InsightResult:
    """Build the ranked catalogue, reconcile it with the EDA and write the artefacts."""
    settings = settings or load_settings()
    reports_dir = Path(reports_dir) if reports_dir is not None else settings.path("insights")
    eda_path = (
        Path(eda_metrics_path)
        if eda_metrics_path is not None
        else settings.path("eda") / "eda_metrics.json"
    )
    if not eda_path.is_file():
        raise FileNotFoundError(
            f"EDA metrics are missing: {eda_path}. Run `eda` before `insights`."
        )

    tables = read_processed_tables(settings, processed_dir)
    frame = analysis_frame(tables)
    if frame.empty:
        raise InsightError("The cleaned orders table is empty; run `clean` before `insights`.")
    delivered_frame = delivered(frame)
    aov = round(float(pd.to_numeric(delivered_frame["total_amount"], errors="coerce").mean()), 2)

    evidence = Evidence(
        frame=frame,
        delivered=delivered_frame,
        aov=aov,
        zones=zone_scorecard(frame, min_orders),
        restaurants=restaurant_scorecard(frame, min_orders),
    )
    insights = build_insights(evidence)
    eda = read_json(eda_path)
    reconciliation = _reconcile(eda, frame, delivered_frame)
    generated_at = utc_now()

    metrics: dict[str, Any] = {
        "generated_at": generated_at,
        "input": {
            "processed_dir": (
                Path(processed_dir) if processed_dir is not None else settings.path("processed")
            ).as_posix(),
            "eda_metrics": eda_path.as_posix(),
            "aov_inr": aov,
            "min_orders": int(min_orders),
        },
        "rank_rule": (
            "actionable insights by affected orders (descending), ties broken by excess late "
            "minutes; hypotheses that did not hold are listed separately with rank 0"
        ),
        "cost_model": {
            "revenue_exposed_inr": (
                "affected orders x delivered AOV; an upper bound, not a loss estimate"
            ),
            "excess_late_minutes": "sum of late_by_min over the affected late orders",
            "rating_lift_stars": (
                "counterfactual mean if late orders rated like on-time orders, minus actual"
            ),
            "excluded_costs": ["refunds", "churn", "customer lifetime value", "rider cost"],
        },
        "dataset": {"orders": int(len(frame)), "delivered": int(len(delivered_frame))},
        "insights": [insight.to_dict() for insight in insights],
        "reconciliation": reconciliation,
    }

    ensure_dir(reports_dir)
    csv_record = write_csv(
        pd.DataFrame([insight.to_row() for insight in insights]), reports_dir / "insights.csv"
    )
    json_path = write_json(metrics, reports_dir / "insights.json")
    report_path = reports_dir / "insights.md"
    report_path.write_text(
        render_insights_report(insights, metrics, generated_at=generated_at), encoding="utf-8"
    )
    return InsightResult(
        insights=insights,
        metrics=metrics,
        report_path=report_path,
        json_path=json_path,
        csv_path=Path(str(csv_record["path"])),
    )
