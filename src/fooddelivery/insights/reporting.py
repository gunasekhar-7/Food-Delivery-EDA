"""Markdown renderer for the ranked insights."""

from __future__ import annotations

from typing import Any

from fooddelivery.insights.models import Insight
from fooddelivery.reporting import markdown_table

COST_LABELS = {
    "revenue_exposed_inr": "Revenue exposed (₹)",
    "excess_late_minutes": "Excess late minutes",
    "rating_lift_stars": "Rating lift available (stars)",
}

COST_DEFINITIONS = [
    "**Revenue exposed** = affected orders × delivered AOV. It is an upper bound on what "
    "is at stake if every affected order were lost, not a loss estimate.",
    "**Excess late minutes** = the summed overrun (`late_by_min`) of the affected late "
    "orders. It measures delay, not cost.",
    "**Rating lift available** = the counterfactual mean rating if late orders had rated "
    "like on-time orders, minus the actual mean. It is a descriptive comparison.",
    "**Not included:** refunds, churn probability, customer lifetime value and rider "
    "cost. Those would be assumptions about a simulated business and could not be audited.",
]


def _cost_value(key: str, value: float) -> str:
    if key == "revenue_exposed_inr":
        return f"₹{value:,.0f}"
    if key == "excess_late_minutes":
        return f"{value:,.0f} min"
    if key == "rating_lift_stars":
        return f"{value:+.2f} stars"
    return f"{value:,.2f}"


def render_insights_report(
    insights: list[Insight], metrics: dict[str, Any], generated_at: str = ""
) -> str:
    """Render the ranked catalogue with evidence, population, cost and recommendation."""
    dataset = metrics["dataset"]
    ranked = [insight for insight in insights if insight.status == "actionable"]
    rejected = [insight for insight in insights if insight.status != "actionable"]
    lines = [
        "# Business Insights",
        "",
        f"**Generated:** {generated_at}  ",
        f"**Input:** `data/processed/` and `{metrics['input']['eda_metrics']}`  ",
        f"**Snapshot:** {dataset['orders']:,} orders, {dataset['delivered']:,} delivered",
        "",
        "## Executive summary",
        "",
        f"{len(ranked)} ranked insights"
        + (
            f" and {len(rejected)} tested hypothesis that did not hold. Ranked insights are "
            "ordered by the number of affected orders; revenue exposed is an upper bound, "
            "not a loss forecast. The definitions follow the table."
            if rejected
            else ". Ranked by the number of affected orders; revenue exposed is an upper "
            "bound, not a loss forecast. The definitions follow the table."
        ),
        "",
    ]
    lines += markdown_table(
        ["Rank", "Insight", "Affected orders", "Revenue exposed (₹)", "Confidence"],
        [
            [
                insight.rank,
                insight.title,
                f"{insight.population:,}",
                f"{insight.cost.get('revenue_exposed_inr', 0.0):,.0f}",
                insight.confidence.title(),
            ]
            for insight in ranked
        ],
    )
    lines += ["", "## How to read the cost numbers", ""]
    lines += [f"- {item}" for item in COST_DEFINITIONS]

    for insight in ranked:
        lines += [
            "",
            f"## {insight.rank}. {insight.title}",
            "",
            f"**Finding.** {insight.finding}",
            "",
            "**Evidence.**",
        ]
        lines += [f"- {item}" for item in insight.evidence]
        lines += [
            "",
            f"**Affected population.** {insight.population:,} orders — "
            f"{insight.population_label}.",
            "",
            "**Cost.**",
            "",
        ]
        lines += markdown_table(
            ["Measure", "Value"],
            [
                [COST_LABELS[key], _cost_value(key, value)]
                for key, value in insight.cost.items()
                if key in COST_LABELS
            ],
        )
        lines += [
            "",
            f"**Recommendation.** {insight.recommendation}",
            "",
            f"**Confidence.** {insight.confidence.title()} — {insight.confidence_basis}",
            "",
            "**Caveats.**",
        ]
        lines += [f"- {item}" for item in insight.caveats]

    if rejected:
        lines += [
            "",
            "## Hypotheses that did not hold",
            "",
            "A negative result is published because it prevents a costly reallocation. "
            "These are not ranked and carry no revenue-exposure figure.",
            "",
        ]
        for insight in rejected:
            lines += [
                f"### {insight.title}",
                "",
                f"**Finding.** {insight.finding}",
                "",
                "**Evidence.**",
            ]
            lines += [f"- {item}" for item in insight.evidence]
            lines += [
                "",
                f"**What it means.** {insight.recommendation}",
                "",
                f"**Confidence.** {insight.confidence.title()} — {insight.confidence_basis}",
                "",
                "**Caveats.**",
            ]
            lines += [f"- {item}" for item in insight.caveats]

    lines += [
        "",
        "## Reconciliation with the EDA",
        "",
        "Insight metrics are recomputed from the processed snapshot and must match the "
        "published EDA metrics. A mismatch aborts the run rather than publishing two "
        "versions of the same number.",
        "",
    ]
    lines += markdown_table(
        ["Metric", "EDA", "Insights", "Match"],
        [
            [check["metric"], check["eda"], check["insights"], "yes" if check["match"] else "no"]
            for check in metrics["reconciliation"]
        ],
    )
    lines += [
        "",
        "## Method and limitations",
        "",
        "- Every insight is computed by a function in `src/fooddelivery/insights/catalog.py`; "
        "the report only formats the records.",
        "- Rankings are ordered by affected orders, with excess late minutes breaking ties. "
        "The rule is stated so a reader can re-rank if their priority differs.",
        "- Confidence is a sample-size heuristic with its basis stated per insight, not a "
        "statistical significance claim.",
        "- The dataset is simulated. These are recoveries of a modelled process, and the "
        "weather, traffic and rider-supply variables are sampled conditions.",
        "- Recommendations name the metric they should move. No effect size is promised, "
        "because that would require an intervention this project has not run.",
        "",
    ]
    return "\n".join(lines).rstrip() + "\n"
