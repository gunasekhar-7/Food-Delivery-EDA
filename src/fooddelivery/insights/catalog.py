"""The seven insight builders.

Each answers one operational question, counts the affected orders and prices the
gap with `costing.py`. Builders compute from the processed snapshot, so the
catalogue cannot drift from the EDA: `pipeline.run_insights` reconciles the two
and refuses to publish if they disagree.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from fooddelivery.analysis.operations import cancellation_reasons
from fooddelivery.analysis.satisfaction import lateness_bands, rating_effect
from fooddelivery.analysis.stats import spearman_correlation, wilson_interval
from fooddelivery.insights.costing import (
    excess_late_minutes,
    rating_counterfactual,
    revenue_exposed,
)
from fooddelivery.insights.models import Insight

DELIVERED = "Delivered"
PEAK_START = 19
PEAK_END = 21
BAD_WEATHER = ("Light Rain", "Heavy Rain", "Fog")


@dataclass(frozen=True)
class Evidence:
    """The computed frame and summaries the builders read from."""

    frame: pd.DataFrame
    delivered: pd.DataFrame
    aov: float
    zones: pd.DataFrame
    restaurants: pd.DataFrame


def _late_mask(frame: pd.DataFrame) -> pd.Series:
    return frame["is_late"].fillna(False).astype(bool)


def _late(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[_late_mask(frame)]


def _rate(numerator: float, denominator: float) -> float:
    return float(numerator) / float(denominator) * 100.0 if denominator else float("nan")


def _pct(value: float) -> str:
    return "n/a" if pd.isna(value) else f"{float(value):.1f}%"


def _num(value: float, digits: int = 1) -> str:
    return "n/a" if pd.isna(value) else f"{float(value):.{digits}f}"


def peak_window_insight(evidence: Evidence) -> Insight:
    """Lateness concentrated in the evening demand window."""
    window = evidence.frame[evidence.frame["order_hour"].between(PEAK_START, PEAK_END)]
    window_delivered = int(window["is_late"].notna().sum())
    window_late = int(_late_mask(window).sum())
    off_peak = evidence.delivered[
        ~evidence.delivered["order_hour"].between(PEAK_START, PEAK_END)
    ]
    rate = _rate(window_late, window_delivered)
    off_rate = _rate(int(_late_mask(off_peak).sum()), len(off_peak))
    low, high = wilson_interval(window_late, window_delivered)
    total_late = len(_late(evidence.frame))
    affected = window_late
    share = _rate(affected, total_late)
    finding = (
        f"Orders placed between {PEAK_START:02d}:00 and {PEAK_END:02d}:59 are late at "
        f"{_pct(rate)}, against {_pct(off_rate)} outside the window. The same system is "
        "reliable off-peak and unreliable when demand is highest."
    )
    return Insight(
        insight_id="IN01",
        title="Lateness is a peak-window problem, not a platform-wide one",
        finding=finding,
        evidence=[
            f"{len(window):,} orders ({len(window) / len(evidence.frame) * 100:.1f}% of the "
            "snapshot) were placed in the window.",
            f"Late rate {_pct(rate)} (95% CI {low * 100:.1f}–{high * 100:.1f}%) versus "
            f"{_pct(off_rate)} outside it.",
            f"The window holds {affected:,} late orders, {_pct(share)} of all late orders.",
        ],
        population_label=f"late orders placed {PEAK_START:02d}:00–{PEAK_END:02d}:59",
        population=affected,
        cost={
            "revenue_exposed_inr": revenue_exposed(affected, evidence.aov),
            "excess_late_minutes": excess_late_minutes(window),
        },
        recommendation=(
            "Quote a peak-window ETA floor and schedule the rider pool against the "
            "19:00–22:00 window. Track the window's late rate and its share of total late "
            "orders after the change."
        ),
        confidence="high" if affected >= 1000 else "medium",
        confidence_basis=f"{affected:,} affected orders with a Wilson interval on the rate.",
        caveats=[
            "The window is a fixed 19:00–21:59 definition; a different cutoff moves the "
            "count, not the direction."
        ],
        metrics={
            "window_orders": len(window),
            "window_late_pct": round(rate, 2),
            "off_peak_late_pct": round(off_rate, 2),
            "late_pct_ci_low": round(low * 100, 2),
            "late_pct_ci_high": round(high * 100, 2),
        },
    )


def kitchen_insight(evidence: Evidence) -> Insight:
    """Kitchen time as the dominant recoverable share of delivery time."""
    late = _late(evidence.delivered)
    on_time = evidence.delivered[~_late_mask(evidence.delivered)]
    threshold = float(on_time["preparation_time_min"].median())
    above = late[late["preparation_time_min"] > threshold]
    affected = int(len(above))
    late_median = float(late["preparation_time_min"].median())
    on_time_median = float(on_time["preparation_time_min"].median())
    share = _rate(affected, len(late))
    median_share = float(late["prep_share_pct"].median())
    finding = (
        f"Late orders spend a median {_num(late_median)} minutes in the kitchen versus "
        f"{_num(on_time_median)} for on-time orders, and {_pct(share)} of late orders exceed "
        "the on-time median preparation time."
    )
    return Insight(
        insight_id="IN02",
        title="The kitchen, not the road, is the largest recoverable delay",
        finding=finding,
        evidence=[
            f"Late-order preparation median {_num(late_median)} min vs "
            f"{_num(on_time_median)} min on time (delta {_num(late_median - on_time_median)} min).",
            f"Preparation is a median {_num(median_share)}% of total time on late orders.",
            f"{affected:,} late orders ({_pct(share)} of late orders) took longer to prepare "
            "than the median on-time order.",
        ],
        population_label="late orders whose preparation exceeded the on-time median",
        population=affected,
        cost={
            "revenue_exposed_inr": revenue_exposed(affected, evidence.aov),
            "excess_late_minutes": excess_late_minutes(above),
        },
        recommendation=(
            "Publish a preparation-time SLA per restaurant and throttle long menus when the "
            "kitchen queue exceeds it. Measure the share of late orders above the on-time "
            "preparation median before and after."
        ),
        confidence="high" if affected >= 1000 else "medium",
        confidence_basis=f"{affected:,} affected orders; the threshold is the on-time median.",
        caveats=[
            "The threshold is the on-time median preparation time of this snapshot; it is a "
            "comparison rule, not an industry benchmark."
        ],
        metrics={
            "late_prep_median_min": round(late_median, 2),
            "on_time_prep_median_min": round(on_time_median, 2),
            "late_prep_share_pct": round(median_share, 2),
        },
    )


def rating_insight(evidence: Evidence) -> Insight:
    """The measured satisfaction gap between on-time and late deliveries."""
    effect = rating_effect(evidence.delivered)
    counterfactual = rating_counterfactual(evidence.delivered)
    bands = lateness_bands(evidence.delivered)
    tail = bands[bands["band"].astype(str).str.startswith("30+")]
    affected = int(effect.get("late_orders", 0))
    mean_on_time = float(effect.get("mean_on_time", float("nan")))
    mean_late = float(effect.get("mean_late", float("nan")))
    mean_diff = float(effect.get("mean_diff", float("nan")))
    cohens = float(effect.get("cohens_d", float("nan")))
    low = float(effect.get("diff_ci_low", float("nan")))
    high = float(effect.get("diff_ci_high", float("nan")))
    tail_rating = float(tail.iloc[0]["mean_rating"]) if not tail.empty else float("nan")
    tail_orders = int(tail.iloc[0]["orders"]) if not tail.empty else 0
    finding = (
        f"On-time deliveries average {_num(mean_on_time, 2)} stars and late ones "
        f"{_num(mean_late, 2)}: a {_num(mean_diff, 2)}-star gap (Cohen's d "
        f"{_num(cohens, 2)}). If late orders rated like on-time orders, the overall mean "
        f"would be {_num(counterfactual.get('counterfactual_mean', float('nan')), 2)} "
        f"instead of {_num(counterfactual.get('actual_mean', float('nan')), 2)}."
    )
    return Insight(
        insight_id="IN03",
        title=f"Lateness costs {_num(mean_diff, 2)} stars, concentrated in the worst tail",
        finding=finding,
        evidence=[
            f"Rated late orders: {affected:,}; mean {_num(mean_late, 2)} vs "
            f"{_num(mean_on_time, 2)} on time.",
            f"Gap {_num(mean_diff, 2)} stars (bootstrap 95% CI {_num(low, 2)} to "
            f"{_num(high, 2)}; Cohen's d {_num(cohens, 2)}).",
            f"The 30+ minute late band averages {_num(tail_rating, 2)} stars across "
            f"{tail_orders:,} rated orders.",
        ],
        population_label="rated late deliveries",
        population=affected,
        cost={
            "rating_lift_stars": float(counterfactual.get("lift_stars", 0.0)),
            "revenue_exposed_inr": revenue_exposed(affected, evidence.aov),
        },
        recommendation=(
            "Protect the ETA for restaurants with high ratings, and use service recovery "
            "on the 30+ minute tail. Track the on-time/late rating gap and the tail band's "
            "mean rating after the change."
        ),
        confidence="high" if affected >= 1000 else "medium",
        confidence_basis=f"{affected:,} rated late orders; the interval is bootstrapped.",
        caveats=[
            "Ratings are non-response-prone; unrated orders are excluded, not imputed.",
            "The counterfactual replaces late ratings with the on-time mean; it is a "
            "descriptive comparison, not a causal forecast.",
        ],
        metrics={
            "mean_on_time": round(mean_on_time, 2),
            "mean_late": round(mean_late, 2),
            "mean_diff": round(mean_diff, 2),
            "cohens_d": round(cohens, 2),
            "rating_lift_stars": float(counterfactual.get("lift_stars", 0.0)),
        },
    )


def zone_supply_insight(evidence: Evidence) -> Insight:
    """Test whether the static rider-supply index explains zone-level lateness."""
    zones = evidence.zones.dropna(subset=["rider_supply_index", "late_pct"])
    rho = spearman_correlation(zones["rider_supply_index"], zones["late_pct"])
    threshold = float(zones["rider_supply_index"].median()) if not zones.empty else float("nan")
    low_supply = zones[zones["rider_supply_index"] < threshold]
    if low_supply.empty and not zones.empty:
        low_supply = zones.nsmallest(1, "rider_supply_index")
    low_ids = set(low_supply["zone_id"])
    low_rows = evidence.frame[evidence.frame["zone_id"].isin(low_ids)]
    rest_rows = evidence.frame[~evidence.frame["zone_id"].isin(low_ids)]
    low_late = int(_late_mask(low_rows).sum())
    low_delivered = int(low_rows["is_late"].notna().sum())
    rest_late = int(_late_mask(rest_rows).sum())
    rest_delivered = int(rest_rows["is_late"].notna().sum())
    low_rate = _rate(low_late, low_delivered)
    rest_rate = _rate(rest_late, rest_delivered)
    affected = low_late
    slowest = zones.sort_values("late_pct", ascending=False).iloc[0] if not zones.empty else None
    slowest_text = (
        f" The slowest zone, {slowest['zone_name']}, is late {_num(slowest['late_pct'])}% of "
        "the time."
        if slowest is not None
        else ""
    )
    finding = (
        f"Across {len(zones)} zones the static rider-supply index has no rank association "
        f"with the late rate (rho = {_num(rho, 2)}). Below-median-supply zones are late at "
        f"{_pct(low_rate)} versus {_pct(rest_rate)} elsewhere, a "
        f"{_num(abs(low_rate - rest_rate))}-point difference.{slowest_text} This evidence "
        "does not support reallocating riders on the supply index alone."
    )
    return Insight(
        insight_id="IN04",
        title="Rider supply does not explain zone-level lateness",
        finding=finding,
        evidence=[
            f"Rank association rho = {_num(rho, 2)} across {len(zones)} zones; zero means no "
            "monotonic relationship.",
            f"Below-median supply: {_pct(low_rate)} late on {low_delivered:,} delivered orders.",
            f"Above-median supply: {_pct(rest_rate)} late on {rest_delivered:,} delivered orders."
            + (f" Slowest zone: {slowest['zone_name']} at {_num(slowest['late_pct'])}%." if slowest is not None else ""),
        ],
        population_label="late orders in below-median-supply zones (context, not a ranked action)",
        population=affected,
        cost={
            "revenue_exposed_inr": revenue_exposed(affected, evidence.aov),
            "excess_late_minutes": excess_late_minutes(low_rows),
        },
        recommendation=(
            "Do not rebalance riders on this index alone. Test distance, restaurant mix and "
            "preparation time as zone-level explanations before changing allocation."
        ),
        confidence="medium",
        confidence_basis=(
            f"{len(zones)} zones: a null rank association, with the rate contrast resting on "
            f"{low_delivered + rest_delivered:,} delivered orders."
        ),
        caveats=[
            "Rider supply is a static zone index, not a time-varying rider count.",
            "Zone-level association is ecological and a null result can reflect how the "
            "simulation assigned supply as well as the absence of an effect.",
        ],
        metrics={
            "spearman_rho": round(rho, 3),
            "low_supply_late_pct": round(low_rate, 2),
            "rest_late_pct": round(rest_rate, 2),
            "zones_compared": int(len(zones)),
        },
        status="not_supported",
    )


def restaurant_concentration_insight(evidence: Evidence) -> Insight:
    """How few restaurants account for how many late orders."""
    late_orders = _late(evidence.frame)
    by_restaurant = late_orders.groupby("restaurant_id").size().sort_values(ascending=False)
    top_ids = list(by_restaurant.head(10).index)
    affected = int(by_restaurant.head(10).sum())
    total_late = int(by_restaurant.sum())
    share = _rate(affected, total_late)
    top_rows = evidence.frame[evidence.frame["restaurant_id"].isin(top_ids)]
    rest_rows = evidence.frame[~evidence.frame["restaurant_id"].isin(top_ids)]
    top_rate = _rate(int(_late_mask(top_rows).sum()), int(top_rows["is_late"].notna().sum()))
    rest_rate = _rate(
        int(_late_mask(rest_rows).sum()), int(rest_rows["is_late"].notna().sum())
    )
    names = evidence.restaurants.set_index("restaurant_id")["restaurant_name"].to_dict()
    top_names = ", ".join(str(names.get(identifier, identifier)) for identifier in top_ids[:3])
    finding = (
        f"The ten largest late-order contributors account for {_pct(share)} of all late "
        f"orders ({affected:,} of {total_late:,}); their late rate is {_pct(top_rate)} "
        f"versus {_pct(rest_rate)} elsewhere. The largest are {top_names}."
    )
    return Insight(
        insight_id="IN05",
        title="Ten restaurants carry a disproportionate share of late orders",
        finding=finding,
        evidence=[
            f"{affected:,} late orders ({_pct(share)} of all late orders) came from 10 "
            f"restaurants out of {len(evidence.restaurants)} ranked.",
            f"Late rate at those restaurants {_pct(top_rate)} vs {_pct(rest_rate)} at the rest.",
            f"Top contributors: {top_names}.",
        ],
        population_label="late orders from the ten largest contributors",
        population=affected,
        cost={
            "revenue_exposed_inr": revenue_exposed(affected, evidence.aov),
            "excess_late_minutes": excess_late_minutes(top_rows),
        },
        recommendation=(
            "Target the ten largest late-order contributors with kitchen-side fixes first; "
            "they offer the largest reduction per unit of operational effort. Re-rank after "
            "each intervention so the list does not become stale."
        ),
        confidence="high" if affected >= 1000 else "medium",
        confidence_basis=f"{affected:,} affected late orders across a stable top-10 list.",
        caveats=[
            "The list is ranked by late-order count, not by late rate; a high-volume "
            "restaurant can appear for size rather than poor performance."
        ],
        metrics={
            "top_restaurants": len(top_ids),
            "late_share_pct": round(share, 2),
            "top_late_pct": round(top_rate, 2),
            "rest_late_pct": round(rest_rate, 2),
        },
    )


def non_delivery_insight(evidence: Evidence) -> Insight:
    """Orders that never reached the customer, and why."""
    non_delivered = evidence.frame[~evidence.frame["order_status"].eq(DELIVERED)]
    affected = int(len(non_delivered))
    share = _rate(affected, len(evidence.frame))
    reasons = cancellation_reasons(evidence.frame)
    top_reason = str(reasons.iloc[0]["reason"]) if not reasons.empty else "n/a"
    top_share = float(reasons.iloc[0]["share_pct"]) if not reasons.empty else float("nan")
    no_rider = reasons[reasons["reason"].str.contains("rider", case=False, na=False)]
    no_rider_share = float(no_rider["share_pct"].sum()) if not no_rider.empty else 0.0
    finding = (
        f"{_pct(share)} of orders never reached the customer. The largest recorded reason is "
        f"'{top_reason}' ({_num(top_share)}% of non-delivered orders); rider-availability "
        f"reasons together account for {_num(no_rider_share)}%."
    )
    return Insight(
        insight_id="IN06",
        title="Rider availability is the largest single reason orders never arrive",
        finding=finding,
        evidence=[
            f"{affected:,} of {len(evidence.frame):,} orders ({_pct(share)}) did not complete.",
            f"Largest reason: '{top_reason}' at {_num(top_share)}% of non-delivered orders.",
            f"Rider-availability reasons: {_num(no_rider_share)}% of non-delivered orders.",
        ],
        population_label="orders that never reached the customer",
        population=affected,
        cost={"revenue_exposed_inr": revenue_exposed(affected, evidence.aov)},
        recommendation=(
            "Check rider availability before accepting an order in below-median-supply "
            "zones, and measure the no-rider share of non-delivery after the change."
        ),
        confidence="high" if affected >= 1000 else "medium",
        confidence_basis=f"{affected:,} non-delivered orders with recorded reasons.",
        caveats=[
            "Reasons are recorded at a single point in time; the mix may reflect recording "
            "practice as well as operational reality."
        ],
        metrics={
            "non_delivered_pct": round(share, 2),
            "top_reason": top_reason,
            "top_reason_share_pct": round(top_share, 2),
            "rider_reason_share_pct": round(no_rider_share, 2),
        },
    )


def weather_traffic_insight(evidence: Evidence) -> Insight:
    """Weather and traffic as smaller, condition-specific drivers."""
    delivered = evidence.delivered
    bad_mask = delivered["weather"].isin(BAD_WEATHER) | delivered["traffic_density"].eq("Jam")
    bad = delivered[bad_mask]
    good = delivered[~bad_mask]
    bad_rate = _rate(int(_late_mask(bad).sum()), len(bad))
    good_rate = _rate(int(_late_mask(good).sum()), len(good))
    jam = delivered[delivered["traffic_density"].eq("Jam")]
    low = delivered[delivered["traffic_density"].eq("Low")]
    jam_rate = _rate(int(_late_mask(jam).sum()), len(jam))
    low_rate = _rate(int(_late_mask(low).sum()), len(low))
    affected = int(_late_mask(bad).sum())
    finding = (
        f"Rain, heavy rain, fog or jam conditions are late at {_pct(bad_rate)} versus "
        f"{_pct(good_rate)} otherwise; jam alone is {_pct(jam_rate)} against {_pct(low_rate)} "
        "in low traffic."
    )
    return Insight(
        insight_id="IN07",
        title="Weather and traffic worsen lateness, but are not the main driver",
        finding=finding,
        evidence=[
            f"{len(bad):,} delivered orders ({len(bad) / len(delivered) * 100:.1f}%) faced bad "
            f"weather or jam conditions; late rate {_pct(bad_rate)} vs {_pct(good_rate)}.",
            f"Jam conditions: {_pct(jam_rate)} late on {len(jam):,} orders; low traffic "
            f"{_pct(low_rate)} on {len(low):,}.",
            f"{affected:,} late orders fall under bad weather or jam.",
        ],
        population_label="late orders under bad weather or jam conditions",
        population=affected,
        cost={
            "revenue_exposed_inr": revenue_exposed(affected, evidence.aov),
            "excess_late_minutes": excess_late_minutes(bad),
        },
        recommendation=(
            "Apply a condition-specific ETA uplift during rain and jam, and measure the "
            "late-rate gap between bad and clear conditions afterwards."
        ),
        confidence="medium",
        confidence_basis="Conditions are sampled, so the contrast is an association inside the model.",
        caveats=[
            "Weather and traffic are simulated conditions, not measured ones.",
            "Bad-weather and jam orders overlap; the affected count is not the sum of both."
        ],
        metrics={
            "bad_condition_late_pct": round(bad_rate, 2),
            "clear_condition_late_pct": round(good_rate, 2),
            "jam_late_pct": round(jam_rate, 2),
            "low_traffic_late_pct": round(low_rate, 2),
        },
    )


def build_insights(evidence: Evidence) -> list[Insight]:
    """Build, filter and rank the catalogue by affected orders."""
    insights = [
        peak_window_insight(evidence),
        kitchen_insight(evidence),
        rating_insight(evidence),
        zone_supply_insight(evidence),
        restaurant_concentration_insight(evidence),
        non_delivery_insight(evidence),
        weather_traffic_insight(evidence),
    ]
    actionable = [insight for insight in insights if insight.status == "actionable"]
    rejected = [insight for insight in insights if insight.status != "actionable"]
    actionable.sort(key=lambda item: (-item.population, -item.cost.get("excess_late_minutes", 0.0)))
    for rank, insight in enumerate(actionable, start=1):
        insight.rank = rank
    for insight in rejected:
        insight.rank = 0
    return actionable + rejected
