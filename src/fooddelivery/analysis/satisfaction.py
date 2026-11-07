"""Customer satisfaction: ratings versus lateness, with uncertainty.

Only delivered orders carry a rating. The comparison here is between delivered
orders that arrived on time and those that did not, so it is not confounded by
the outcome itself. Non-response is reported separately rather than imputed.
"""

from __future__ import annotations

import pandas as pd

from fooddelivery.analysis.stats import bootstrap_diff_ci, cohens_d

BAND_LABELS = ("On time", "1-10 min late", "11-20 min late", "21-30 min late", "30+ min late")
BAND_EDGES = (-0.01, 0.0, 10.0, 20.0, 30.0, float("inf"))
LOW_RATING = 2.0

_BAND_COLUMNS = ["band", "orders", "mean_rating", "low_rating_pct", "median_late_min"]


def lateness_bands(delivered_frame: pd.DataFrame) -> pd.DataFrame:
    """Mean rating and low-rating share for each lateness band."""
    if delivered_frame.empty:
        return pd.DataFrame(columns=_BAND_COLUMNS)
    work = delivered_frame.dropna(subset=["customer_rating", "late_by_min"]).assign(
        band=pd.cut(
            delivered_frame["late_by_min"],
            bins=BAND_EDGES,
            labels=BAND_LABELS,
            ordered=True,
            include_lowest=True,
        )
    )
    if work.empty:
        return pd.DataFrame(columns=_BAND_COLUMNS)
    table = (
        work.groupby("band", observed=True)
        .agg(
            orders=("order_id", "size"),
            mean_rating=("customer_rating", "mean"),
            low_rating_pct=(
                "customer_rating",
                lambda values: float((values <= LOW_RATING).mean() * 100),
            ),
            median_late_min=("late_by_min", "median"),
        )
        .reset_index()
    )
    table["mean_rating"] = table["mean_rating"].round(2)
    table["low_rating_pct"] = table["low_rating_pct"].round(2)
    table["median_late_min"] = table["median_late_min"].round(2)
    return table.reset_index(drop=True)[_BAND_COLUMNS]


def rating_effect(delivered_frame: pd.DataFrame) -> dict[str, float]:
    """Mean-rating gap between on-time and late deliveries, with a bootstrap CI."""
    measured = delivered_frame.dropna(subset=["customer_rating", "is_late"])
    if measured.empty:
        return {"rated_orders": 0.0}
    late_mask = measured["is_late"].astype(bool)
    on_time = pd.to_numeric(measured.loc[~late_mask, "customer_rating"], errors="coerce").astype(
        "float64"
    )
    late = pd.to_numeric(measured.loc[late_mask, "customer_rating"], errors="coerce").astype(
        "float64"
    )
    if on_time.empty or late.empty:
        return {"rated_orders": float(len(measured))}
    low, high = bootstrap_diff_ci(on_time, late)
    return {
        "rated_orders": float(len(measured)),
        "on_time_orders": float(len(on_time)),
        "late_orders": float(len(late)),
        "mean_on_time": round(float(on_time.mean()), 2),
        "mean_late": round(float(late.mean()), 2),
        "mean_diff": round(float(on_time.mean() - late.mean()), 2),
        "diff_ci_low": round(low, 2),
        "diff_ci_high": round(high, 2),
        "cohens_d": round(cohens_d(on_time, late), 2),
    }


def rating_coverage(delivered_frame: pd.DataFrame) -> dict[str, float]:
    """How many delivered orders were rated, and how they scored."""
    total = int(len(delivered_frame))
    ratings = pd.to_numeric(delivered_frame["customer_rating"], errors="coerce").dropna()
    if total == 0 or ratings.empty:
        return {"delivered_orders": float(total), "rated_orders": float(ratings.size)}
    return {
        "delivered_orders": float(total),
        "rated_orders": float(ratings.size),
        "coverage_pct": round(float(ratings.size) / total * 100, 2),
        "mean_rating": round(float(ratings.mean()), 2),
        "low_rating_pct": round(float((ratings <= LOW_RATING).mean() * 100), 2),
        "unrated_pct": round((1 - float(ratings.size) / total) * 100, 2),
    }
