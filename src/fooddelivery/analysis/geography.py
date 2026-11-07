"""Geography: zones, cities and land-use types.

Delivery geography comes from the order's zone (where the customer is), not the
restaurant's zone, because lateness is experienced at the delivery address.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fooddelivery.analysis.prep import MIN_ORDERS_FOR_RANKING, scorecard

_ZONE_COLUMNS = [
    "rank",
    "zone_id",
    "zone_name",
    "city",
    "zone_type",
    "rider_supply_index",
    "demand_weight",
    "orders",
    "delivered",
    "late_pct",
    "median_total_min",
    "median_last_mile_min",
    "median_distance_km",
    "aov",
    "mean_rating",
]


def zone_scorecard(
    analysis: pd.DataFrame, min_orders: int = MIN_ORDERS_FOR_RANKING
) -> pd.DataFrame:
    """Rank delivery zones by lateness, with their supply and demand context."""
    table = scorecard(analysis, "zone_id", min_orders)
    if table.empty:
        return pd.DataFrame(columns=_ZONE_COLUMNS)

    metadata = analysis.drop_duplicates("zone_id").set_index("zone_id")[
        ["zone_name", "city", "zone_type", "rider_supply_index", "demand_weight"]
    ]
    table = table.merge(metadata, left_on="zone_id", right_index=True, how="left")
    table.insert(0, "rank", np.arange(1, len(table) + 1))
    return table[_ZONE_COLUMNS].reset_index(drop=True)


def city_summary(analysis: pd.DataFrame, min_orders: int = 0) -> pd.DataFrame:
    """Compare the cities on volume, lateness and basket size."""
    return scorecard(analysis, "city", min_orders).reset_index(drop=True)


def zone_type_summary(analysis: pd.DataFrame, min_orders: int = 0) -> pd.DataFrame:
    """Compare residential, commercial and mixed zones."""
    return scorecard(analysis, "zone_type", min_orders).reset_index(drop=True)
