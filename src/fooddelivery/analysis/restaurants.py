"""Restaurant scorecards: volume, lateness and satisfaction per kitchen."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fooddelivery.analysis.prep import MIN_ORDERS_FOR_RANKING, scorecard

_RESTAURANT_COLUMNS = [
    "rank",
    "restaurant_id",
    "restaurant_name",
    "cuisine_primary",
    "orders",
    "delivered",
    "late_pct",
    "median_total_min",
    "median_prep_min",
    "median_last_mile_min",
    "aov",
    "mean_rating",
    "rating_coverage_pct",
    "quality_score",
]


def restaurant_scorecard(
    analysis: pd.DataFrame, min_orders: int = MIN_ORDERS_FOR_RANKING
) -> pd.DataFrame:
    """Rank restaurants by lateness, keeping only those with enough volume."""
    table = scorecard(analysis, "restaurant_id", min_orders)
    if table.empty:
        return pd.DataFrame(columns=_RESTAURANT_COLUMNS)

    metadata = analysis.drop_duplicates("restaurant_id").set_index("restaurant_id")[
        ["restaurant_name", "cuisine_primary", "quality_score"]
    ]
    table = table.merge(metadata, left_on="restaurant_id", right_index=True, how="left")
    table.insert(0, "rank", np.arange(1, len(table) + 1))
    return table[_RESTAURANT_COLUMNS].reset_index(drop=True)


def cuisine_comparison(
    analysis: pd.DataFrame, min_orders: int = MIN_ORDERS_FOR_RANKING
) -> pd.DataFrame:
    """Compare cuisines on volume, lateness and satisfaction."""
    table = scorecard(analysis, "cuisine_primary", min_orders)
    if table.empty:
        return table
    return table.reset_index(drop=True)
