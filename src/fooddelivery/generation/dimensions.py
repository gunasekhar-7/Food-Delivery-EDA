"""Simulated dimension tables: zones, restaurants, riders, customers, calendar.

Dimensions are generated first and then treated as fixed reference data by the
order model, which is how a real warehouse is structured: facts reference
stable entities, not the other way round.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

# Cuisine supply profiles. ``base_price`` is per line item in INR and
# ``prep_min`` is an uncongested kitchen baseline; both are assumptions used by
# the simulation (see docs/DATA_GENERATION.md).
CUISINE_PROFILES: dict[str, dict[str, Any]] = {
    "North Indian": {
        "base_price": 240.0,
        "prep_min": 18.0,
        "items": [
            "Paneer Butter Masala",
            "Dal Makhani",
            "Butter Chicken",
            "Garlic Naan",
            "Jeera Rice",
            "Chole Bhature",
            "Rajma Chawal",
        ],
    },
    "Biryani": {
        "base_price": 270.0,
        "prep_min": 22.0,
        "items": [
            "Hyderabad Chicken Biryani",
            "Veg Dum Biryani",
            "Mutton Biryani",
            "Egg Biryani",
            "Mirchi Ka Salan",
        ],
    },
    "Pizza": {
        "base_price": 310.0,
        "prep_min": 16.0,
        "items": [
            "Margherita Pizza",
            "Farmhouse Pizza",
            "Peri Peri Chicken Pizza",
            "Garlic Breadsticks",
            "Pasta Alfredo",
        ],
    },
    "Burger": {
        "base_price": 175.0,
        "prep_min": 12.0,
        "items": [
            "Classic Veg Burger",
            "Crispy Chicken Burger",
            "Cheese Burst Burger",
            "Peri Peri Fries",
            "Chicken Wings",
        ],
    },
    "Chinese": {
        "base_price": 215.0,
        "prep_min": 15.0,
        "items": [
            "Veg Hakka Noodles",
            "Chicken Manchurian",
            "Chilli Paneer",
            "Veg Fried Rice",
            "Spring Rolls",
        ],
    },
    "Rolls & Wraps": {
        "base_price": 130.0,
        "prep_min": 9.0,
        "items": ["Chicken Tikka Roll", "Paneer Kathi Roll", "Egg Roll", "Veg Frankie"],
    },
    "South Indian": {
        "base_price": 140.0,
        "prep_min": 11.0,
        "items": [
            "Masala Dosa",
            "Idli Sambar",
            "Rava Dosa",
            "Ghee Podi Idli",
            "Filter Coffee",
        ],
    },
    "Desserts": {
        "base_price": 150.0,
        "prep_min": 7.0,
        "items": ["Chocolate Brownie", "Gulab Jamun", "Cheesecake Slice", "Kulfi", "Rasmalai"],
    },
    "Healthy Bowls": {
        "base_price": 245.0,
        "prep_min": 10.0,
        "items": [
            "Quinoa Buddha Bowl",
            "Grilled Chicken Salad",
            "Paneer Protein Bowl",
            "Oats Upma",
        ],
    },
}

_NAME_PREFIXES = [
    "Spice",
    "Tandoor",
    "Urban",
    "Coastal",
    "Royal",
    "Daily",
    "Fresh",
    "Grand",
    "Blue",
    "Saffron",
    "Copper",
    "Green",
    "Little",
    "Nawabi",
    "Bombay",
    "Rustic",
    "Smoke",
    "Golden",
    "Tiny",
    "Coriander",
]
_NAME_SUFFIXES = [
    "Kitchen",
    "House",
    "Express",
    "Dhaba",
    "Bistro",
    "Table",
    "Corner",
    "Cafe",
    "Grill",
    "Kitchen Co.",
]

# (date, holiday name, is_festival) - public reference dates, not company data.
_PUBLIC_HOLIDAYS: list[tuple[str, str, bool]] = [
    ("2024-01-26", "Republic Day", False),
    ("2024-03-25", "Holi", True),
    ("2024-04-11", "Eid al-Fitr", True),
    ("2024-08-15", "Independence Day", False),
    ("2024-10-02", "Gandhi Jayanti", False),
    ("2024-10-31", "Diwali", True),
    ("2024-11-01", "Diwali (Govardhan Puja)", True),
    ("2024-12-25", "Christmas", True),
    ("2025-01-01", "New Year's Day", True),
    ("2025-01-26", "Republic Day", False),
    ("2025-03-14", "Holi", True),
    ("2025-03-31", "Eid al-Fitr", True),
    ("2025-06-07", "Bakrid", False),
]


def build_calendar(cfg: dict[str, Any]) -> pd.DataFrame:
    """Build the date dimension covering the configured analysis window."""
    start = pd.Timestamp(cfg["date_range"]["start"])
    end = pd.Timestamp(cfg["date_range"]["end"])
    dates = pd.date_range(start, end, freq="D")

    holiday_map = {
        pd.Timestamp(day): (name, festival) for day, name, festival in _PUBLIC_HOLIDAYS
    }
    holidays = [holiday_map.get(day) for day in dates]

    frame = pd.DataFrame({"calendar_date": dates})
    frame["day_of_week"] = frame["calendar_date"].dt.day_name()
    frame["is_weekend"] = frame["calendar_date"].dt.dayofweek >= 5
    frame["is_holiday"] = [item is not None for item in holidays]
    frame["holiday_name"] = [item[0] if item else None for item in holidays]
    frame["is_festival"] = [bool(item[1]) if item else False for item in holidays]
    frame["festival_name"] = [item[0] if item and item[1] else None for item in holidays]
    day_of_month = frame["calendar_date"].dt.day
    frame["is_payday_window"] = (day_of_month >= 28) | (day_of_month <= 3)
    frame["month"] = frame["calendar_date"].dt.month
    frame["quarter"] = frame["calendar_date"].dt.quarter
    frame["year"] = frame["calendar_date"].dt.year

    return frame[
        [
            "calendar_date",
            "day_of_week",
            "is_weekend",
            "is_holiday",
            "holiday_name",
            "is_festival",
            "festival_name",
            "is_payday_window",
            "month",
            "quarter",
            "year",
        ]
    ]


def build_zones(cfg: dict[str, Any]) -> pd.DataFrame:
    """Build the zone dimension from the configured zone master."""
    zones = pd.DataFrame(cfg["zones"])
    return zones[
        [
            "zone_id",
            "zone_name",
            "city",
            "zone_type",
            "latitude",
            "longitude",
            "demand_weight",
            "rider_supply_index",
        ]
    ]


def build_restaurants(
    cfg: dict[str, Any], zones: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    """Build the restaurant dimension, distributed across zones by demand."""
    n = int(cfg["dimensions"]["restaurants"])
    demand = zones["demand_weight"].to_numpy(dtype=float)
    zone_pick = rng.choice(len(zones), size=n, p=demand / demand.sum())
    zone_rows = zones.iloc[zone_pick].reset_index(drop=True)

    cuisines: list[str] = []
    for city in zone_rows["city"]:
        mix = cfg["cuisine_mix"][city]
        names = list(mix)
        probs = np.array([float(mix[name]) for name in names], dtype=float)
        cuisines.append(str(rng.choice(names, p=probs / probs.sum())))

    used: set[str] = set()
    restaurant_names: list[str] = []
    while len(restaurant_names) < n:
        candidate = f"{rng.choice(_NAME_PREFIXES)} {rng.choice(_NAME_SUFFIXES)}"
        if candidate not in used:
            used.add(candidate)
            restaurant_names.append(candidate)

    base_prep = np.array([CUISINE_PROFILES[c]["prep_min"] for c in cuisines], dtype=float)

    frame = pd.DataFrame(
        {
            "restaurant_id": [f"R{index:03d}" for index in range(1, n + 1)],
            "restaurant_name": restaurant_names,
            "cuisine_primary": cuisines,
            "zone_id": zone_rows["zone_id"].to_numpy(),
            "city": zone_rows["city"].to_numpy(),
            "latitude": np.round(
                zone_rows["latitude"].to_numpy(dtype=float) + rng.normal(0, 0.006, n), 6
            ),
            "longitude": np.round(
                zone_rows["longitude"].to_numpy(dtype=float) + rng.normal(0, 0.006, n), 6
            ),
            "kitchen_capacity_per_hour": rng.integers(8, 46, n),
            "avg_prep_baseline_min": np.round(
                np.clip(base_prep + rng.normal(0, 2.2, n), 5.0, 40.0), 1
            ),
            "quality_score": np.round(np.clip(rng.normal(4.05, 0.32, n), 2.8, 4.9), 2),
            "commission_rate": np.round(rng.uniform(0.15, 0.28, n), 3),
            "onboarded_on": pd.Timestamp("2023-01-01")
            + pd.to_timedelta(rng.integers(0, 400, n), unit="D"),
            "is_active": rng.random(n) > 0.04,
        }
    )
    return frame


def build_riders(cfg: dict[str, Any], rng: np.random.Generator) -> pd.DataFrame:
    """Build the rider dimension."""
    n = int(cfg["dimensions"]["riders"])
    cities = list(cfg["cities"])
    city_weights = np.array([float(cfg["cities"][c]["weight"]) for c in cities], dtype=float)
    vehicles = ["Bike", "Scooter", "Electric Scooter", "Bicycle"]
    vehicle_weights = np.array([0.48, 0.31, 0.13, 0.08], dtype=float)

    return pd.DataFrame(
        {
            "rider_id": [f"RD{index:03d}" for index in range(1, n + 1)],
            "city": rng.choice(cities, size=n, p=city_weights / city_weights.sum()),
            "vehicle_type": rng.choice(vehicles, size=n, p=vehicle_weights),
            "joined_on": pd.Timestamp("2022-06-01")
            + pd.to_timedelta(rng.integers(0, 950, n), unit="D"),
            "avg_rating": np.round(np.clip(rng.normal(4.42, 0.24, n), 3.5, 4.95), 2),
            "is_active": rng.random(n) > 0.08,
        }
    )


def build_customers(
    cfg: dict[str, Any], zones: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    """Build the customer dimension with home zones weighted by demand."""
    n = int(cfg["dimensions"]["customers"])
    demand = zones["demand_weight"].to_numpy(dtype=float)
    zone_pick = rng.choice(len(zones), size=n, p=demand / demand.sum())
    zone_rows = zones.iloc[zone_pick].reset_index(drop=True)

    tiers = ["new", "returning", "loyal"]
    tier_weights = np.array([0.35, 0.45, 0.20], dtype=float)

    return pd.DataFrame(
        {
            "customer_id": [f"C{index:05d}" for index in range(1, n + 1)],
            "signup_date": pd.Timestamp("2023-01-01")
            + pd.to_timedelta(rng.integers(0, 880, n), unit="D"),
            "home_zone_id": zone_rows["zone_id"].to_numpy(),
            "city": zone_rows["city"].to_numpy(),
            "customer_tier": rng.choice(tiers, size=n, p=tier_weights),
            "is_subscriber": rng.random(n) < 0.22,
        }
    )


def build_dimensions(cfg: dict[str, Any], rngs: dict[str, np.random.Generator]) -> dict[str, pd.DataFrame]:
    """Build all dimension tables in dependency order."""
    zones = build_zones(cfg)
    calendar = build_calendar(cfg)
    restaurants = build_restaurants(cfg, zones, rngs["restaurants"])
    riders = build_riders(cfg, rngs["riders"])
    customers = build_customers(cfg, zones, rngs["customers"])
    return {
        "zones": zones,
        "calendar": calendar,
        "restaurants": restaurants,
        "riders": riders,
        "customers": customers,
    }
