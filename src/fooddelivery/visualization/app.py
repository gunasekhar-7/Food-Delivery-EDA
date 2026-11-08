"""Streamlit dashboard for the food-delivery operations snapshot.

Run with `python -m fooddelivery.cli dashboard`, or
`streamlit run src/fooddelivery/visualization/app.py`.

The dashboard recomputes KPIs and rankings from `data/processed/` and reads the
published EDA and insight artefacts when they exist. It never re-cleans data or
re-runs a model.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from fooddelivery.analysis.prep import MIN_ORDERS_FOR_RANKING
from fooddelivery.visualization import charts
from fooddelivery.visualization.data import (
    EDA_ENV,
    INSIGHTS_ENV,
    PROCESSED_ENV,
    DashboardData,
    Kpis,
    dashboard_kpis,
    filter_orders,
    format_inr,
    format_minutes,
    format_pct,
    hourly_profile,
    insight_rows,
    load_dashboard_data,
    outcome_mix,
    reconciliation_summary,
    restaurant_table,
    zone_table,
)

st.set_page_config(page_title="Food Delivery Operations", page_icon="🛵", layout="wide")


@st.cache_data(show_spinner=False)
def _load(processed: str | None, eda: str | None, insights: str | None) -> DashboardData:
    """Load once per session; filters are applied without re-reading the snapshot."""
    return load_dashboard_data(
        processed_dir=Path(processed) if processed else None,
        eda_metrics_path=Path(eda) if eda else None,
        insights_path=Path(insights) if insights else None,
    )


def _date_bounds(frame: pd.DataFrame) -> tuple[date | None, date | None]:
    dates = pd.to_datetime(frame["order_date"]).dropna()
    if dates.empty:
        return None, None
    return dates.min().date(), dates.max().date()


def _render_kpis(kpis: Kpis) -> None:
    columns = st.columns(5)
    columns[0].metric("Orders", f"{kpis.orders:,}", help="Every placed order after filters")
    columns[1].metric(
        "Delivered",
        f"{kpis.delivered:,}",
        format_pct(kpis.delivered_pct),
        help="Delivered orders as a share of all placed orders",
    )
    columns[2].metric(
        "Late",
        format_pct(kpis.late_pct),
        f"{kpis.late_orders:,} orders",
        delta_color="inverse",
        help="Delivered orders whose total time exceeded the promised ETA",
    )
    columns[3].metric(
        "Median delivery",
        format_minutes(kpis.median_total_min),
        help="Median end-to-end time on delivered orders",
    )
    columns[4].metric(
        "AOV",
        format_inr(kpis.aov),
        f"{kpis.mean_rating:.2f}★ mean rating" if pd.notna(kpis.mean_rating) else None,
        help="Mean customer-paid amount on delivered orders",
    )
    st.caption(
        f"Rating coverage {format_pct(kpis.rating_coverage_pct)} · "
        f"{format_pct(kpis.non_delivered_pct)} of orders never completed"
    )


def _render_insight(item: dict[str, Any]) -> None:
    st.subheader(f"{item.get('rank', 0)}. {item.get('title', '')}")
    st.markdown(f"**Finding.** {item.get('finding', '')}")

    st.markdown("**Evidence**")
    for evidence in item.get("evidence", []):
        st.markdown(f"- {evidence}")

    population = item.get("population", {})
    cost = item.get("cost", {})
    columns = st.columns(3)
    columns[0].metric(
        "Affected orders",
        f"{int(population.get('orders', 0)):,}",
        help=population.get("label"),
    )
    columns[1].metric(
        "Revenue exposed",
        format_inr(cost.get("revenue_exposed_inr")),
        help="Affected orders × delivered AOV; an upper bound, not a loss forecast",
    )
    columns[2].metric("Confidence", str(item.get("confidence", "")).title())

    extras = []
    if "excess_late_minutes" in cost:
        extras.append(f"{cost['excess_late_minutes']:,.0f} excess late minutes")
    if "rating_lift_stars" in cost:
        extras.append(f"{cost['rating_lift_stars']:+.2f} stars of rating lift available")
    if extras:
        st.caption(" · ".join(extras))

    st.markdown(f"**Recommendation.** {item.get('recommendation', '')}")
    with st.expander("Caveats and confidence basis"):
        st.markdown(f"**Basis.** {item.get('confidence_basis', '')}")
        for caveat in item.get("caveats", []):
            st.markdown(f"- {caveat}")


def _render_rejected(item: dict[str, Any]) -> None:
    with st.expander(f"✗ {item.get('title', '')}"):
        st.markdown(f"**Finding.** {item.get('finding', '')}")
        st.markdown("**Evidence**")
        for evidence in item.get("evidence", []):
            st.markdown(f"- {evidence}")
        st.markdown(f"**What it means.** {item.get('recommendation', '')}")
        st.markdown(f"**Confidence.** {str(item.get('confidence', '')).title()}")


def _sidebar(data: DashboardData) -> tuple[date, date, list[str], list[str], int]:
    st.sidebar.header("Filters")
    min_date, max_date = _date_bounds(data.frame)
    if min_date is None or max_date is None:
        st.error("The snapshot has no order dates.")
        st.stop()
    assert min_date is not None and max_date is not None

    selected = st.sidebar.date_input(
        "Order date",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    if isinstance(selected, tuple):
        if len(selected) == 2:
            start, end = selected[0], selected[1]
        elif len(selected) == 1:
            start = end = selected[0]
        else:
            start, end = min_date, max_date
    else:
        start = end = selected

    city_options = sorted(str(city) for city in data.frame["city"].dropna().unique())
    cities = st.sidebar.multiselect("City", city_options)

    scope = filter_orders(data.frame, start=start, end=end, cities=cities)
    zone_names = (
        scope.drop_duplicates("zone_id").set_index("zone_id")["zone_name"].to_dict()
    )
    zone_ids = st.sidebar.multiselect(
        "Zone",
        sorted(zone_names),
        format_func=lambda zone_id: str(zone_names.get(zone_id, zone_id)),
    )

    min_orders = st.sidebar.slider(
        "Minimum orders for rankings",
        min_value=10,
        max_value=1000,
        value=MIN_ORDERS_FOR_RANKING,
        step=10,
        help="Restaurants and zones below this placed-order count are excluded.",
    )

    st.sidebar.divider()
    st.sidebar.caption("Published artefacts")
    st.sidebar.write(f"EDA metrics: {'loaded' if data.eda else 'missing'}")
    st.sidebar.write(f"Insights: {'loaded' if data.insights else 'missing'}")
    st.sidebar.caption("The dataset is simulated; see the README disclosure.")
    return start, end, cities, zone_ids, min_orders


def main() -> None:
    data = _load(
        os.environ.get(PROCESSED_ENV),
        os.environ.get(EDA_ENV),
        os.environ.get(INSIGHTS_ENV),
    )
    if data.frame.empty:
        st.error("The processed snapshot is empty. Run `python -m fooddelivery.cli clean`.")
        st.stop()

    st.title("Food Delivery Operations")
    st.caption(
        f"Simulated dataset · {len(data.frame):,} orders · metrics recomputed from "
        "the validated snapshot, not copied from the report"
    )

    start, end, cities, zone_ids, min_orders = _sidebar(data)
    filtered = filter_orders(
        data.frame, start=start, end=end, cities=cities, zone_ids=zone_ids
    )
    if filtered.empty:
        st.warning("No orders match the current filters. Widen the date range or clear a filter.")

    overview, rankings, insights_tab, method = st.tabs(
        ["Overview", "Restaurants & zones", "Insights", "Method"]
    )

    with overview:
        _render_kpis(dashboard_kpis(filtered))
        if not filtered.empty:
            profile = hourly_profile(filtered)
            left, right = st.columns(2)
            with left:
                st.altair_chart(charts.demand_by_hour_chart(profile), width="stretch")
            with right:
                st.altair_chart(charts.lateness_by_hour_chart(profile), width="stretch")

            left, right = st.columns(2)
            with left:
                st.altair_chart(
                    charts.outcome_chart(outcome_mix(filtered)), width="stretch"
                )
            with right:
                stage_chart = charts.stage_mix_chart(data.eda)
                if stage_chart is None:
                    st.info(
                        "Stage mix is unavailable. Run `python -m fooddelivery.cli eda` "
                        "to publish `reports/eda/eda_metrics.json`."
                    )
                else:
                    st.altair_chart(stage_chart, width="stretch")

            with st.expander("Hourly table"):
                st.dataframe(
                    profile,
                    hide_index=True,
                    column_config={
                        "order_hour": st.column_config.NumberColumn("Hour", format="%d"),
                        "late_pct": st.column_config.NumberColumn("Late %", format="%.1f"),
                    },
                )

    with rankings:
        st.subheader("Restaurants & zones")
        st.caption(
            f"Rankings include only units with at least {min_orders} placed orders, "
            "so a handful of deliveries cannot top the table."
        )
        zones = zone_table(filtered, min_orders)
        restaurants = restaurant_table(filtered, min_orders)

        if zones.empty:
            st.info("No zone clears the volume guard under the current filters.")
        else:
            st.altair_chart(charts.zone_chart(zones), width="stretch")
            st.dataframe(
                zones[
                    [
                        "rank",
                        "zone_name",
                        "city",
                        "orders",
                        "delivered",
                        "late_pct",
                        "median_total_min",
                        "aov",
                        "mean_rating",
                        "rider_supply_index",
                    ]
                ],
                hide_index=True,
                column_config={
                    "rank": st.column_config.NumberColumn("Rank", width="small"),
                    "late_pct": st.column_config.NumberColumn("Late %", format="%.1f"),
                    "median_total_min": st.column_config.NumberColumn(
                        "Median min", format="%.1f"
                    ),
                    "aov": st.column_config.NumberColumn("AOV (₹)", format="%.0f"),
                    "mean_rating": st.column_config.NumberColumn("Rating", format="%.2f"),
                },
            )

        if restaurants.empty:
            st.info("No restaurant clears the volume guard under the current filters.")
        else:
            st.altair_chart(charts.restaurant_chart(restaurants), width="stretch")
            st.dataframe(
                restaurants[
                    [
                        "rank",
                        "restaurant_name",
                        "cuisine_primary",
                        "orders",
                        "delivered",
                        "late_pct",
                        "median_prep_min",
                        "median_last_mile_min",
                        "aov",
                        "mean_rating",
                    ]
                ],
                hide_index=True,
                column_config={
                    "rank": st.column_config.NumberColumn("Rank", width="small"),
                    "late_pct": st.column_config.NumberColumn("Late %", format="%.1f"),
                    "median_prep_min": st.column_config.NumberColumn(
                        "Prep min", format="%.1f"
                    ),
                    "median_last_mile_min": st.column_config.NumberColumn(
                        "Last mile min", format="%.1f"
                    ),
                    "aov": st.column_config.NumberColumn("AOV (₹)", format="%.0f"),
                    "mean_rating": st.column_config.NumberColumn("Rating", format="%.2f"),
                },
            )

    with insights_tab:
        payload = data.insights
        if payload is None:
            st.info(
                "No insight catalogue found. Run `python -m fooddelivery.cli insights` "
                "to publish `reports/business_insights/insights.json`."
            )
        else:
            summary = reconciliation_summary(payload)
            if summary.all_match:
                st.success(
                    f"{summary.matched}/{summary.checks} insight metrics reconcile with the EDA."
                )
            else:
                st.error(
                    f"Only {summary.matched}/{summary.checks} insight metrics reconcile "
                    "with the EDA. Re-run `eda` and `insights`."
                )

            all_insights = payload.get("insights", [])
            actionable = [
                item for item in all_insights if item.get("status") == "actionable"
            ]
            rows = insight_rows(payload)
            ranked_rows = rows[rows["status"] == "actionable"]
            st.dataframe(
                ranked_rows[
                    ["rank", "title", "affected_orders", "revenue_exposed_inr", "confidence"]
                ],
                hide_index=True,
                column_config={
                    "rank": st.column_config.NumberColumn("Rank", width="small"),
                    "title": st.column_config.TextColumn("Insight", width="large"),
                    "affected_orders": st.column_config.NumberColumn(
                        "Affected orders", format="%d"
                    ),
                    "revenue_exposed_inr": st.column_config.NumberColumn(
                        "Revenue exposed (₹)", format="%.0f"
                    ),
                },
            )

            if actionable:
                labels = {
                    item["insight_id"]: f"{item['rank']}. {item['title']}"
                    for item in actionable
                }
                selected_id = st.selectbox(
                    "Inspect an insight",
                    options=list(labels),
                    format_func=lambda insight_id: labels[insight_id],
                )
                selected = next(
                    item for item in actionable if item["insight_id"] == selected_id
                )
                st.divider()
                _render_insight(selected)

            rejected = [
                item for item in all_insights if item.get("status") != "actionable"
            ]
            if rejected:
                st.divider()
                st.subheader("Hypotheses that did not hold")
                st.caption(
                    "Published because a negative result prevents a costly reallocation. "
                    "These are not ranked and carry no revenue-exposure figure."
                )
                for item in rejected:
                    _render_rejected(item)

    with method:
        st.subheader("Definitions and provenance")
        st.markdown(
            "- **Orders** count every placed order, including cancellations and "
            "failures.\n"
            "- **Delivered** orders are the denominator for lateness, timing, AOV and "
            "ratings: a cancelled order has no arrival.\n"
            "- **Late** means total time exceeded the promised ETA, defined once in the "
            "cleaning layer and reused everywhere.\n"
            "- **AOV** is the mean customer-paid amount on delivered orders.\n"
            "- **Revenue exposed** is affected orders × delivered AOV. It is an upper "
            "bound, not a loss forecast, and exposures are not additive across insights.\n"
            "- Rankings exclude units below the volume guard; the current threshold is "
            f"{min_orders} placed orders."
        )

        st.markdown("### Reconciliation")
        if data.insights is None:
            st.info("No insight catalogue is loaded, so there is nothing to reconcile.")
        else:
            summary = reconciliation_summary(data.insights)
            if summary.all_match:
                st.success(
                    f"{summary.matched}/{summary.checks} insight metrics match the "
                    "published EDA snapshot."
                )
            else:
                st.error(
                    f"{summary.matched}/{summary.checks} checks match; re-run `eda` "
                    "then `insights`."
                )

        st.markdown("### Regenerate")
        st.code(
            "python -m fooddelivery.cli clean\n"
            "python -m fooddelivery.cli eda\n"
            "python -m fooddelivery.cli insights\n"
            "python -m fooddelivery.cli dashboard",
            language="bash",
        )
        st.write("Processed snapshot", data.processed_dir.as_posix())
        st.write(
            "EDA metrics",
            data.eda_path.as_posix() if data.eda else f"missing ({data.eda_path.as_posix()})",
        )
        st.write(
            "Insights",
            (
                data.insights_path.as_posix()
                if data.insights
                else f"missing ({data.insights_path.as_posix()})"
            ),
        )
        st.caption(
            "The dataset is simulated. Findings are recoveries of a modelled process, "
            "not claims about a real market."
        )


main()
