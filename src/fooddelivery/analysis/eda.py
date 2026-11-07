"""Phase 3 orchestrator: run the six dimensions and publish the evidence.

One call loads the validated snapshot, computes every table, renders every
figure, writes the machine-readable metrics and assembles the Markdown report.
The notebook and the CLI both call this function, so the narrative, the figures
and the published numbers cannot diverge.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from fooddelivery.analysis.figures import (
    plot_demand_by_hour,
    plot_demand_by_weekday,
    plot_lateness_by_hour,
    plot_lateness_distribution,
    plot_monthly_trend,
    plot_outcomes,
    plot_restaurant_lateness,
    plot_satisfaction_bands,
    plot_stage_breakdown,
    plot_zone_lateness,
)
from fooddelivery.analysis.geography import city_summary, zone_scorecard, zone_type_summary
from fooddelivery.analysis.operations import (
    cancellation_reasons,
    outcome_mix,
    traffic_impact,
    weather_impact,
)
from fooddelivery.analysis.performance import eta_bias, lateness_summary, stage_summary
from fooddelivery.analysis.prep import (
    MIN_ORDERS_FOR_RANKING,
    AnalysisError,
    analysis_frame,
    delivered,
)
from fooddelivery.analysis.restaurants import cuisine_comparison, restaurant_scorecard
from fooddelivery.analysis.satisfaction import lateness_bands, rating_coverage, rating_effect
from fooddelivery.analysis.temporal import (
    demand_by_hour,
    demand_by_weekday,
    growth_summary,
    monthly_trend,
)
from fooddelivery.config import Settings, load_settings
from fooddelivery.ingestion.loaders import read_processed_tables
from fooddelivery.io_utils import utc_now, write_csv, write_json
from fooddelivery.reporting import render_eda_report


@dataclass
class EdaResult:
    """Everything one EDA run produced."""

    metrics: dict[str, Any]
    tables: dict[str, pd.DataFrame]
    figures: dict[str, Path]
    report_path: Path
    metrics_path: Path
    tables_dir: Path
    min_orders: int

    @property
    def outputs(self) -> dict[str, str]:
        """Manifest-ready map of every written artefact."""
        outputs = {
            "report": self.report_path.as_posix(),
            "metrics": self.metrics_path.as_posix(),
            "tables_dir": self.tables_dir.as_posix(),
        }
        outputs.update({f"figure_{name}": path.as_posix() for name, path in self.figures.items()})
        return outputs

    def summary(self) -> dict[str, Any]:
        """Compact CLI summary."""
        return {
            "report": self.report_path.as_posix(),
            "metrics": self.metrics_path.as_posix(),
            "tables": len(self.tables),
            "figures": len(self.figures),
            "orders": self.metrics["dataset"]["orders"],
            "delivered": self.metrics["dataset"]["delivered"],
            "late_pct": self.metrics["performance"]["lateness"]["late_pct"],
            "restaurants_ranked": len(self.tables["restaurants"]),
            "zones_ranked": len(self.tables["zones"]),
        }


def _relative(path: Path, base: Path) -> str:
    """Path relative to the report location, for portable Markdown links."""
    return Path(os.path.relpath(path, base)).as_posix()


def _figure_links(figures: dict[str, Path], base: Path, names: tuple[str, ...]) -> list[str]:
    return [_relative(figures[name], base) for name in names if name in figures]


def run_eda(
    processed_dir: Path | None = None,
    figures_dir: Path | None = None,
    reports_dir: Path | None = None,
    settings: Settings | None = None,
    min_orders: int = MIN_ORDERS_FOR_RANKING,
) -> EdaResult:
    """Run the full exploratory analysis and write its artefacts."""
    settings = settings or load_settings()
    reports_dir = Path(reports_dir) if reports_dir is not None else settings.path("eda")
    figures_dir = Path(figures_dir) if figures_dir is not None else settings.path("figures")
    generated_at = utc_now()

    tables = read_processed_tables(settings, processed_dir)
    frame = analysis_frame(tables)
    if frame.empty:
        raise AnalysisError("The cleaned orders table is empty; run `clean` before `eda`.")
    delivered_frame = delivered(frame)

    stages = stage_summary(delivered_frame)
    lateness = lateness_summary(delivered_frame)
    eta = eta_bias(delivered_frame)
    hours = demand_by_hour(frame)
    weekdays = demand_by_weekday(frame)
    monthly = monthly_trend(frame)
    growth = growth_summary(monthly)
    restaurants_table = restaurant_scorecard(frame, min_orders)
    cuisines = cuisine_comparison(frame, min_orders)
    zones_table = zone_scorecard(frame, min_orders)
    cities = city_summary(frame)
    zone_types = zone_type_summary(frame)
    outcomes = outcome_mix(frame)
    reasons = cancellation_reasons(frame)
    weather = weather_impact(frame)
    traffic = traffic_impact(frame)
    bands = lateness_bands(delivered_frame)
    effect = rating_effect(delivered_frame)
    coverage = rating_coverage(delivered_frame)

    peak = hours.loc[hours["orders"].idxmax()] if not hours.empty else None
    weekend_share = round(float(frame["is_weekend"].mean() * 100), 2)
    delivered_share = round(float(outcomes.loc[outcomes["order_status"].eq("Delivered"), "share_pct"].sum()), 2)
    dataset = {
        "orders": int(len(frame)),
        "delivered": int(len(delivered_frame)),
        "delivered_pct": delivered_share,
        "period_start": str(frame["order_date"].min().date()),
        "period_end": str(frame["order_date"].max().date()),
        "restaurants": int(frame["restaurant_id"].nunique()),
        "zones": int(frame["zone_id"].nunique()),
        "customers": int(frame["customer_id"].nunique()),
        "riders_assigned": int(frame["rider_id"].nunique()),
        "ranking_min_orders": int(min_orders),
    }
    metrics: dict[str, Any] = {
        "generated_at": generated_at,
        "input": {
            "processed_dir": (
                Path(processed_dir) if processed_dir is not None else settings.path("processed")
            ).as_posix(),
            "min_orders": int(min_orders),
        },
        "dataset": dataset,
        "performance": {
            "lateness": lateness,
            "eta_bias": eta,
            "stages": stages.to_dict(orient="records"),
        },
        "temporal": {
            "growth": growth,
            "peak_hour": int(peak["order_hour"]) if peak is not None else None,
            "peak_hour_orders": int(peak["orders"]) if peak is not None else None,
            "weekend_share_pct": weekend_share,
        },
        "restaurants": {
            "ranked": int(len(restaurants_table)),
            "top_late": (
                restaurants_table.iloc[0][["restaurant_name", "late_pct"]].to_dict()
                if not restaurants_table.empty
                else None
            ),
        },
        "geography": {
            "ranked": int(len(zones_table)),
            "slowest_zone": (
                zones_table.iloc[0][["zone_name", "late_pct"]].to_dict()
                if not zones_table.empty
                else None
            ),
        },
        "operations": {
            "outcomes": outcomes.set_index("order_status")["share_pct"].to_dict(),
            "non_delivered_pct": round(100.0 - delivered_share, 2),
            "top_reason": str(reasons.iloc[0]["reason"]) if not reasons.empty else None,
            "top_reason_share_pct": (
                float(reasons.iloc[0]["share_pct"]) if not reasons.empty else None
            ),
        },
        "satisfaction": {
            "coverage": coverage,
            "effect": effect,
            "bands": bands.to_dict(orient="records"),
        },
    }

    headline = _headlines(
        dataset, lateness, eta, stages, growth, weekend_share, peak, effect, coverage,
        outcomes, reasons, restaurants_table, zones_table, min_orders,
    )

    report_base = Path(reports_dir)
    figure_paths: dict[str, Path | None] = {
        "demand_by_hour": plot_demand_by_hour(hours, figures_dir / "demand_by_hour.png"),
        "demand_by_weekday": plot_demand_by_weekday(
            weekdays, figures_dir / "demand_by_weekday.png"
        ),
        "monthly_trend": plot_monthly_trend(monthly, figures_dir / "monthly_trend.png"),
        "stage_breakdown": plot_stage_breakdown(stages, figures_dir / "stage_breakdown.png"),
        "lateness_distribution": plot_lateness_distribution(
            delivered_frame, figures_dir / "lateness_distribution.png"
        ),
        "lateness_by_hour": plot_lateness_by_hour(hours, figures_dir / "lateness_by_hour.png"),
        "restaurant_lateness": plot_restaurant_lateness(
            restaurants_table, figures_dir / "restaurant_lateness.png"
        ),
        "zone_lateness": plot_zone_lateness(zones_table, figures_dir / "zone_lateness.png"),
        "satisfaction_bands": plot_satisfaction_bands(bands, figures_dir / "satisfaction_bands.png"),
        "outcomes": plot_outcomes(outcomes, figures_dir / "outcomes.png"),
    }
    figures = {name: path for name, path in figure_paths.items() if path is not None}

    table_frames = {
        "delivery_stages": stages,
        "eta_accuracy": pd.DataFrame([eta]),
        "demand_by_hour": hours,
        "demand_by_weekday": weekdays,
        "monthly_trend": monthly,
        "restaurants": restaurants_table,
        "cuisines": cuisines,
        "zones": zones_table,
        "cities": cities,
        "zone_types": zone_types,
        "outcomes": outcomes,
        "cancellation_reasons": reasons,
        "weather": weather,
        "traffic": traffic,
        "satisfaction_bands": bands,
        "rating_effect": pd.DataFrame([effect]),
    }
    tables_dir = report_base / "tables"
    outputs: dict[str, str] = {}
    for name, table in table_frames.items():
        record = write_csv(table, tables_dir / f"{name}.csv")
        outputs[f"table_{name}"] = str(record["path"])

    sections = _sections(
        lateness, eta, stages, hours, weekdays, monthly, growth, restaurants_table, cuisines,
        zones_table, cities, zone_types, outcomes, reasons, weather, traffic, bands, effect,
        coverage, figures, report_base, min_orders,
    )

    report_path = report_base / "eda_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        render_eda_report(sections, headline, dataset, generated_at=generated_at),
        encoding="utf-8",
    )
    metrics_path = write_json(metrics, report_base / "eda_metrics.json")
    outputs.update(
        {
            "report": report_path.as_posix(),
            "metrics": metrics_path.as_posix(),
            "tables_dir": tables_dir.as_posix(),
            **{f"figure_{name}": path.as_posix() for name, path in figures.items()},
        }
    )

    return EdaResult(
        metrics=metrics,
        tables=table_frames,
        figures=figures,
        report_path=report_path,
        metrics_path=metrics_path,
        tables_dir=tables_dir,
        min_orders=min_orders,
    )


def _headlines(
    dataset: dict[str, Any],
    lateness: dict[str, float],
    eta: dict[str, float],
    stages: pd.DataFrame,
    growth: dict[str, Any],
    weekend_share: float,
    peak: pd.Series | None,
    effect: dict[str, float],
    coverage: dict[str, float],
    outcomes: pd.DataFrame,
    reasons: pd.DataFrame,
    restaurants_table: pd.DataFrame,
    zones_table: pd.DataFrame,
    min_orders: int,
) -> list[str]:
    """Build the report's headline list from computed values only."""
    headline: list[str] = []
    if lateness["delivered_orders"]:
        headline.append(
            f"{lateness['late_pct']:.1f}% of delivered orders missed the promised ETA "
            f"({int(lateness['late_orders']):,} of {int(lateness['delivered_orders']):,}; "
            f"95% CI {lateness['late_pct_ci_low']:.1f}–{lateness['late_pct_ci_high']:.1f}%). "
            f"The median late order arrived {lateness['median_late_min']:.1f} minutes after the ETA."
        )
    if not stages.empty:
        prep = stages.loc[stages["stage"].eq("Preparation")].iloc[0]
        last_mile = stages.loc[stages["stage"].eq("Last mile")].iloc[0]
        headline.append(
            f"Kitchen preparation accounts for {prep['share_of_total_pct']:.1f}% of mean total "
            f"delivery time and the last mile for {last_mile['share_of_total_pct']:.1f}%."
        )
    if peak is not None:
        headline.append(
            f"Demand peaks at {int(peak['order_hour']):02d}:00 with {int(peak['orders']):,} orders "
            f"({peak['share_pct']:.1f}% of the period); {weekend_share:.1f}% of orders fall on a weekend."
        )
    if growth.get("months", 0) >= 2:
        headline.append(
            f"Monthly volume moved {growth['orders_change_pct']:+.1f}% between "
            f"{growth['first_month']} and {growth['last_month']} "
            "(boundary months may be partial)."
        )
    if effect.get("mean_diff") is not None:
        headline.append(
            f"On-time deliveries average {effect['mean_on_time']:.2f} stars versus "
            f"{effect['mean_late']:.2f} for late ones: a {effect['mean_diff']:+.2f} gap "
            f"(Cohen's d {effect['cohens_d']:.2f}; bootstrap 95% CI "
            f"{effect['diff_ci_low']:+.2f} to {effect['diff_ci_high']:+.2f})."
        )
    if not outcomes.empty:
        non_delivered = 100.0 - float(
            outcomes.loc[outcomes["order_status"].eq("Delivered"), "share_pct"].sum()
        )
        reason_text = ""
        if not reasons.empty:
            reason_text = (
                f" The most common recorded reason is '{reasons.iloc[0]['reason']}' "
                f"({reasons.iloc[0]['share_pct']:.1f}% of non-delivered orders)."
            )
        headline.append(f"{non_delivered:.1f}% of orders did not complete.{reason_text}")
    if "coverage_pct" in coverage:
        headline.append(
            f"{coverage['coverage_pct']:.1f}% of delivered orders were rated; "
            f"{coverage['unrated_pct']:.1f}% carry no rating and remain missing rather than imputed."
        )
    if not restaurants_table.empty:
        worst = restaurants_table.iloc[0]
        headline.append(
            f"{worst['restaurant_name']} has the highest late rate ({worst['late_pct']:.1f}%) "
            f"among the {len(restaurants_table)} restaurants with at least {min_orders} orders."
        )
    if not zones_table.empty:
        slowest = zones_table.iloc[0]
        headline.append(
            f"{slowest['zone_name']} is the slowest delivery zone ({slowest['late_pct']:.1f}% late)."
        )
    if dataset["delivered_pct"]:
        headline.append(
            f"The snapshot covers {dataset['orders']:,} orders from {dataset['period_start']} "
            f"to {dataset['period_end']} across {dataset['zones']} zones and "
            f"{dataset['restaurants']} restaurants."
        )
    return headline


def _sections(
    lateness: dict[str, float],
    eta: dict[str, float],
    stages: pd.DataFrame,
    hours: pd.DataFrame,
    weekdays: pd.DataFrame,
    monthly: pd.DataFrame,
    growth: dict[str, Any],
    restaurants_table: pd.DataFrame,
    cuisines: pd.DataFrame,
    zones_table: pd.DataFrame,
    cities: pd.DataFrame,
    zone_types: pd.DataFrame,
    outcomes: pd.DataFrame,
    reasons: pd.DataFrame,
    weather: pd.DataFrame,
    traffic: pd.DataFrame,
    bands: pd.DataFrame,
    effect: dict[str, float],
    coverage: dict[str, float],
    figures: dict[str, Path],
    base: Path,
    min_orders: int,
) -> list[dict[str, Any]]:
    """Assemble the report sections in reading order."""
    performance_body = [
        f"Of {int(lateness['delivered_orders']):,} delivered orders, "
        f"{int(lateness['late_orders']):,} arrived after the quoted ETA. "
        f"The median late order was {lateness['median_late_min']:.1f} minutes over and the "
        f"90th percentile {lateness['p90_late_min']:.1f} minutes over.",
    ]
    if eta.get("orders"):
        performance_body.append(
            f"Actual total time differs from the quote by a median of "
            f"{eta['median_delta_min']:+.1f} minutes; {eta['within_5_min_pct']:.1f}% of deliveries "
            "land within five minutes of it."
        )
    demand_body = [
        f"Volume peaks at {int(hours.loc[hours['orders'].idxmax(), 'order_hour']):02d}:00."
        if not hours.empty
        else "No orders were placed in the period."
    ]
    if growth.get("months", 0) >= 2:
        demand_body.append(
            f"The snapshot spans {growth['months']} months; volume moved "
            f"{growth['orders_change_pct']:+.1f}% between the first and last month present."
        )
    restaurant_body = [
        (
            f"{len(restaurants_table)} restaurants meet the ≥{min_orders}-order volume guard. "
            "Rows are ordered by late rate, so a small but reliable sample cannot be hidden "
            "by a high-volume average."
        )
        if not restaurants_table.empty
        else f"No restaurant reached the ≥{min_orders}-order volume guard in this snapshot."
    ]
    geography_body = [
        (
            f"{len(zones_table)} delivery zones meet the ≥{min_orders}-order volume guard. "
            "Lateness is attributed to the customer's zone, not the restaurant's."
        )
        if not zones_table.empty
        else f"No zone reached the ≥{min_orders}-order volume guard in this snapshot."
    ]
    operations_body = [
        f"{100.0 - float(outcomes.loc[outcomes['order_status'].eq('Delivered'), 'share_pct'].sum()):.1f}% "
        "of orders never reached the customer. Cancelled and rejected orders keep their "
        "financial fields in the snapshot because the charge and refund happen off-platform."
    ]
    satisfaction_body = [
        (
            f"{coverage['coverage_pct']:.1f}% of delivered orders carry a rating. "
            f"Mean rating is {coverage['mean_rating']:.2f}; "
            f"{coverage['low_rating_pct']:.1f}% score 2 stars or fewer."
        )
        if "coverage_pct" in coverage
        else "No delivered order carries a rating in this snapshot."
    ]
    if effect.get("mean_diff") is not None:
        satisfaction_body.append(
            f"On-time mean {effect['mean_on_time']:.2f} vs late mean {effect['mean_late']:.2f}, "
            f"a {effect['mean_diff']:+.2f} gap with a bootstrap 95% CI of "
            f"{effect['diff_ci_low']:+.2f} to {effect['diff_ci_high']:+.2f}."
        )
    return [
        {
            "title": "Delivery performance",
            "body": performance_body,
            "tables": [("Delivery stages", stages), ("ETA accuracy", pd.DataFrame([eta]))],
            "figures": _figure_links(
                figures, base, ("stage_breakdown", "lateness_distribution")
            ),
        },
        {
            "title": "Demand and seasonality",
            "body": demand_body,
            "tables": [
                ("Busiest hours", hours.sort_values("orders", ascending=False).head(8)),
                ("Weekday profile", weekdays),
                ("Monthly trend", monthly),
            ],
            "figures": _figure_links(
                figures, base,
                ("demand_by_hour", "demand_by_weekday", "monthly_trend", "lateness_by_hour"),
            ),
        },
        {
            "title": "Restaurants and cuisines",
            "body": restaurant_body,
            "tables": [
                ("Restaurants by late rate (top 15)", restaurants_table.head(15)),
                ("Cuisine comparison", cuisines),
            ],
            "figures": _figure_links(figures, base, ("restaurant_lateness",)),
        },
        {
            "title": "Delivery geography",
            "body": geography_body,
            "tables": [
                ("Zones by late rate", zones_table),
                ("Cities", cities),
                ("Zone types", zone_types),
            ],
            "figures": _figure_links(figures, base, ("zone_lateness",)),
        },
        {
            "title": "Operations",
            "body": operations_body,
            "tables": [
                ("Order outcomes", outcomes),
                ("Cancellation and failure reasons", reasons),
                ("Weather", weather),
                ("Traffic", traffic),
            ],
            "figures": _figure_links(figures, base, ("outcomes",)),
        },
        {
            "title": "Customer satisfaction",
            "body": satisfaction_body,
            "tables": [
                ("Rating by lateness band", bands),
                ("On-time vs late rating gap", pd.DataFrame([effect])),
            ],
            "figures": _figure_links(figures, base, ("satisfaction_bands",)),
        },
    ]
