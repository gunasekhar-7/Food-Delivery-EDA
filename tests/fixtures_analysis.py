"""Hand-checkable analysis fixtures shared by the Phase 3 and Phase 4 tests.

Every number in these frames can be derived on paper, which is what makes the
analysis tests meaningful instead of self-fulfilling snapshots.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TIMESTAMPS = pd.to_datetime(
    [
        "2024-01-01 12:00:00",
        "2024-01-01 12:30:00",
        "2024-01-01 13:00:00",
        "2024-01-01 19:00:00",
        "2024-01-02 19:30:00",
        "2024-01-02 20:00:00",
        "2024-02-01 12:00:00",
        "2024-02-01 13:00:00",
    ]
)


def orders() -> pd.DataFrame:
    """Eight orders: six delivered (three late), one cancelled, one rejected."""
    return pd.DataFrame(
        {
            "order_id": [f"ORD-2024-{index:06d}" for index in range(1, 9)],
            "customer_id": ["C1", "C1", "C2", "C2", "C3", "C3", "C4", "C4"],
            "restaurant_id": ["R1", "R1", "R1", "R2", "R2", "R2", "R2", "R2"],
            "rider_id": ["RD1", "RD1", "RD1", "RD2", "RD2", "RD2", None, None],
            "zone_id": ["Z1", "Z1", "Z2", "Z2", "Z1", "Z2", "Z1", "Z2"],
            "order_status": ["Delivered"] * 6
            + ["Cancelled by Customer", "Rejected"],
            "cancellation_reason": [None] * 6
            + ["Customer changed mind", "Restaurant too busy"],
            "order_placed_at": TIMESTAMPS,
            "order_date": TIMESTAMPS.normalize(),
            "order_hour": TIMESTAMPS.hour,
            "order_day_of_week": TIMESTAMPS.day_name(),
            "is_weekend": TIMESTAMPS.dayofweek >= 5,
            "is_late": pd.array(
                [False, False, False, True, True, True, None, None], dtype="boolean"
            ),
            "late_by_min": [0.0, 0.0, 0.0, 12.0, 20.0, 35.0, np.nan, np.nan],
            "total_time_min": [30.0, 40.0, 25.0, 47.0, 55.0, 70.0, np.nan, np.nan],
            "preparation_time_min": [10.0, 12.0, 8.0, 15.0, 20.0, 25.0, np.nan, np.nan],
            "prep_share_pct": [33.33, 30.0, 32.0, 31.91, 36.36, 35.71, np.nan, np.nan],
            "rider_assignment_wait_min": [2.0, 2.0, 2.0, 3.0, 3.0, 3.0, np.nan, np.nan],
            "pickup_wait_min": [3.0, 3.0, 3.0, 4.0, 4.0, 4.0, np.nan, np.nan],
            "last_mile_time_min": [15.0, 23.0, 12.0, 25.0, 28.0, 38.0, np.nan, np.nan],
            "promised_eta_min": [35, 45, 30, 35, 35, 35, 30, 30],
            "customer_rating": [5.0, 4.5, 4.0, 3.0, 2.0, 4.0, np.nan, np.nan],
            "total_amount": [500.0, 600.0, 300.0, 450.0, 700.0, 900.0, 200.0, 150.0],
            "distance_km": [1.0, 2.0, 1.5, 3.0, 4.0, 5.0, 2.0, 3.0],
            "weather": ["Clear"] * 4 + ["Light Rain"] * 4,
            "traffic_density": ["Low", "Low", "High", "Jam", "High", "Jam", "Low", "High"],
            "delivery_mode": ["Platform Rider"] * 6 + ["Restaurant Rider"] * 2,
            "cuisine": ["North Indian"] * 3 + ["Chinese"] * 5,
            "is_festival": [False] * 8,
            "is_refund": [False] * 6 + [True, True],
        }
    )


def tables() -> dict[str, pd.DataFrame]:
    """The fact table plus every dimension `analysis_frame` joins."""
    return {
        "orders": orders(),
        "restaurants": pd.DataFrame(
            {
                "restaurant_id": ["R1", "R2"],
                "restaurant_name": ["Alpha Kitchen", "Beta Wok"],
                "cuisine_primary": ["North Indian", "Chinese"],
                "quality_score": [4.2, 3.8],
                "kitchen_capacity_per_hour": [20, 30],
                "zone_id": ["Z1", "Z2"],
            }
        ),
        "zones": pd.DataFrame(
            {
                "zone_id": ["Z1", "Z2"],
                "zone_name": ["Downtown", "Suburb"],
                "zone_type": ["commercial", "residential"],
                "city": ["Pune", "Pune"],
                "rider_supply_index": [1.0, 0.8],
                "demand_weight": [1.5, 1.1],
            }
        ),
        "customers": pd.DataFrame(
            {
                "customer_id": ["C1", "C2", "C3", "C4"],
                "customer_tier": ["loyal", "new", "returning", "new"],
                "is_subscriber": [True, False, False, True],
            }
        ),
        "riders": pd.DataFrame(
            {
                "rider_id": ["RD1", "RD2"],
                "vehicle_type": ["Bike", "Scooter"],
                "avg_rating": [4.8, 4.4],
            }
        ),
        "calendar": pd.DataFrame(
            {
                "calendar_date": pd.to_datetime(["2024-01-01", "2024-01-02"]),
                "is_holiday": [True, False],
                "holiday_name": ["New Year", None],
                "is_payday_window": [True, True],
                "is_festival": [False, False],
                "festival_name": [None, None],
            }
        ),
    }
