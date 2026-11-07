"""Order-lifecycle simulation.

The model places orders in time, assigns a customer, restaurant and rider,
simulates preparation and last-mile delivery, records money and finally a
satisfaction rating. Every relationship it encodes is documented in
docs/DATA_GENERATION.md so that Phase 3 findings can be read for what they are:
a recovery of the modelled process, not a discovery about a real market.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from fooddelivery.generation.dimensions import CUISINE_PROFILES

ORDER_COLUMNS = [
    "order_id",
    "customer_id",
    "restaurant_id",
    "rider_id",
    "zone_id",
    "delivery_latitude",
    "delivery_longitude",
    "order_placed_at",
    "order_accepted_at",
    "prep_completed_at",
    "picked_up_at",
    "delivered_at",
    "cancelled_at",
    "order_status",
    "cancellation_reason",
    "delivery_mode",
    "distance_km",
    "item_count",
    "items_summary",
    "cuisine",
    "subtotal",
    "packaging_charge",
    "delivery_fee",
    "discount",
    "tax",
    "total_amount",
    "payment_method",
    "promo_code",
    "preparation_time_min",
    "rider_assignment_wait_min",
    "pickup_wait_min",
    "last_mile_time_min",
    "total_time_min",
    "promised_eta_min",
    "weather",
    "traffic_density",
    "is_festival",
    "customer_rating",
    "rating_comment",
    "device_platform",
]

_DELIVERED = "Delivered"
_REJECTED = "Rejected"
_CANCELLED_CUSTOMER = "Cancelled by Customer"
_NO_RIDER = "No Rider Found"
_FAILED = "Failed"

_PEAK_HOURS = ((12, 14), (19, 22))
_NORMAL_HOURS = ((8, 11), (15, 18))

_RATING_COMMENTS: dict[int, list[str]] = {
    5: ["Delivered hot and on time", "Great food, quick delivery", "Perfect packaging"],
    4: ["Good food, slightly late", "Tasty but packaging could be better", "Reliable as usual"],
    3: ["Average experience", "Food was fine, delivery was slow", "Okay, not great"],
    2: ["Arrived cold", "Long wait, food was soggy", "Missing add-ons"],
    1: ["Very late and cold food", "Order was incomplete", "Poor experience overall"],
}


def haversine_km(
    lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray
) -> np.ndarray:
    """Great-circle distance between two arrays of coordinates, in kilometres."""
    radius = 6371.0088
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    distance = 2.0 * radius * np.arcsin(np.sqrt(a))
    return np.asarray(distance, dtype=float)


def _hour_multiplier(hour: np.ndarray) -> np.ndarray:
    """Return the kitchen-load label for each order hour."""
    peak = np.zeros(hour.shape, dtype=bool)
    for start, end in _PEAK_HOURS:
        peak |= (hour >= start) & (hour <= end)
    normal = np.zeros(hour.shape, dtype=bool)
    for start, end in _NORMAL_HOURS:
        normal |= (hour >= start) & (hour <= end)
    labels = np.where(peak, "peak", np.where(normal, "normal", "off_peak"))
    return labels


def _sample_order_times(
    calendar: pd.DataFrame, cfg: dict[str, Any], rng: np.random.Generator, n: int
) -> tuple[pd.Series, np.ndarray]:
    """Draw order timestamps from the demand curves in the configuration."""
    demand = cfg["demand"]
    dow_multiplier = (
        calendar["day_of_week"].map(demand["day_of_week"]).astype(float).to_numpy()
    )
    month_multiplier = calendar["month"].map(demand["month"]).astype(float).to_numpy()
    weights = dow_multiplier * month_multiplier
    weights *= np.where(
        calendar["is_festival"].to_numpy(dtype=bool), float(demand["festival_boost"]), 1.0
    )
    weights *= np.where(
        calendar["is_payday_window"].to_numpy(dtype=bool), float(demand["payday_boost"]), 1.0
    )
    date_index = rng.choice(len(calendar), size=n, p=weights / weights.sum())

    weekend = calendar["is_weekend"].to_numpy(dtype=bool)[date_index]
    weekday_hours = np.asarray(demand["hour_weekday"], dtype=float)
    weekend_hours = np.asarray(demand["hour_weekend"], dtype=float)
    cum_weekday = np.cumsum(weekday_hours / weekday_hours.sum())
    cum_weekend = np.cumsum(weekend_hours / weekend_hours.sum())

    draw = rng.random(n)
    hour = np.where(
        weekend,
        np.searchsorted(cum_weekend, draw, side="right"),
        np.searchsorted(cum_weekday, draw, side="right"),
    )
    hour = np.clip(hour, 0, 23)
    minute = rng.integers(0, 60, n)
    second = rng.integers(0, 60, n)

    base_dates = pd.to_datetime(calendar["calendar_date"].to_numpy()[date_index])
    placed_at = (
        base_dates
        + pd.to_timedelta(hour, unit="h")
        + pd.to_timedelta(minute, unit="m")
        + pd.to_timedelta(second, unit="s")
    )
    return pd.Series(placed_at), date_index


def _sample_customers(
    customers: pd.DataFrame, n: int, rng: np.random.Generator
) -> pd.DataFrame:
    """Sample customers with a skewed activity distribution (repeat ordering)."""
    activity = rng.lognormal(mean=0.0, sigma=0.55, size=len(customers))
    weights = activity / activity.sum()
    index = rng.choice(len(customers), size=n, p=weights)
    return customers.iloc[index].reset_index(drop=True)


def _assign_restaurants(
    restaurants: pd.DataFrame,
    customers: pd.DataFrame,
    zones: pd.DataFrame,
    cfg: dict[str, Any],
    rng: np.random.Generator,
) -> pd.Series:
    """Assign a restaurant per order with distance-decayed dispatch.

    Real platforms rank restaurants by proximity as much as by popularity, which
    is why most deliveries are short. A pure popularity draw produces 9 km
    average trips and unrealistic last-mile times.
    """
    operations = cfg["operations"]
    decay = float(operations.get("dispatch_distance_decay_km", 4.0))
    same_zone_bonus = float(operations.get("same_zone_preference", 1.5))

    popularity = (
        restaurants["kitchen_capacity_per_hour"].to_numpy(dtype=float)
        * restaurants["quality_score"].to_numpy(dtype=float)
        * rng.lognormal(mean=0.0, sigma=0.45, size=len(restaurants))
    )
    zone_lookup = zones.set_index("zone_id")
    customer_cities = customers["city"].to_numpy()
    customer_zones = customers["home_zone_id"].to_numpy()
    assigned = np.empty(len(customers), dtype=object)

    for city, group in restaurants.groupby("city", sort=True):
        rows = np.flatnonzero(customer_cities == city)
        if rows.size == 0:
            continue
        restaurant_zones = group["zone_id"].to_numpy()
        zone_match = (customer_zones[rows][:, None] == restaurant_zones[None, :]).astype(float)

        restaurant_lat = pd.Series(restaurant_zones).map(zone_lookup["latitude"]).to_numpy(float)
        restaurant_lon = pd.Series(restaurant_zones).map(zone_lookup["longitude"]).to_numpy(float)
        customer_lat = (
            pd.Series(customer_zones[rows]).map(zone_lookup["latitude"]).to_numpy(float)
        )
        customer_lon = (
            pd.Series(customer_zones[rows]).map(zone_lookup["longitude"]).to_numpy(float)
        )
        zone_distance = haversine_km(
            customer_lat[:, None],
            customer_lon[:, None],
            restaurant_lat[None, :],
            restaurant_lon[None, :],
        )

        weights = (
            popularity[group.index.to_numpy()][None, :]
            * np.exp(-zone_distance / decay)
            * (1.0 + same_zone_bonus * zone_match)
        )
        cumulative = np.cumsum(weights, axis=1)
        draw = rng.random(rows.size) * cumulative[:, -1]
        pick = np.clip((draw[:, None] > cumulative).sum(axis=1), 0, weights.shape[1] - 1)
        assigned[rows] = group["restaurant_id"].to_numpy()[pick]

    return pd.Series(assigned)


def _assign_riders(
    riders: pd.DataFrame, customers: pd.DataFrame, rng: np.random.Generator
) -> pd.Series:
    """Assign a rider from the customer's city, weighted towards active riders."""
    city_of_rider = riders["city"].to_numpy()
    rider_ids = riders["rider_id"].to_numpy()
    active = riders["is_active"].to_numpy(dtype=bool)
    assigned = np.empty(len(customers), dtype=object)

    for city in sorted(riders["city"].unique()):
        rows = np.flatnonzero(customers["city"].to_numpy() == city)
        if rows.size == 0:
            continue
        pool = np.flatnonzero(city_of_rider == city)
        if pool.size == 0:  # pragma: no cover - defensive
            assigned[rows] = rider_ids[0]
            continue
        weights = np.where(active[pool], 1.0, 0.15)
        pick = rng.choice(pool, size=rows.size, p=weights / weights.sum())
        assigned[rows] = rider_ids[pick]

    return pd.Series(assigned)


def _sample_traffic(hour: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Sample traffic density, heavier during commute and meal peaks."""
    peak = (((hour >= 8) & (hour <= 11)) | ((hour >= 18) & (hour <= 22))).astype(bool)
    options = np.array(["Low", "Medium", "High", "Jam"])
    peak_probs = np.array([0.10, 0.30, 0.40, 0.20])
    off_probs = np.array([0.35, 0.45, 0.16, 0.04])
    draw = rng.random(hour.size)
    index = np.where(
        peak,
        np.searchsorted(np.cumsum(peak_probs), draw, side="right"),
        np.searchsorted(np.cumsum(off_probs), draw, side="right"),
    )
    return np.asarray(options[np.clip(index, 0, len(options) - 1)])


def _sample_weather(month: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Sample weather with a monsoon season and a winter fog season."""
    options = np.array(["Clear", "Cloudy", "Light Rain", "Heavy Rain", "Fog"])
    monsoon = np.isin(month, [6, 7, 8, 9])
    winter = np.isin(month, [12, 1])
    weather = np.empty(month.size, dtype=object)

    groups = [
        (monsoon, np.array([0.35, 0.30, 0.25, 0.10, 0.00])),
        (winter, np.array([0.55, 0.20, 0.00, 0.00, 0.25])),
        (~monsoon & ~winter, np.array([0.65, 0.25, 0.10, 0.00, 0.00])),
    ]
    for mask, probs in groups:
        if not mask.any():
            continue
        draw = rng.random(int(mask.sum()))
        index = np.searchsorted(np.cumsum(probs), draw, side="right")
        weather[mask] = options[np.clip(index, 0, len(options) - 1)]
    return weather


def _sample_status(cfg: dict[str, Any], rng: np.random.Generator, n: int) -> np.ndarray:
    """Sample the final order outcome from the configured failure rates."""
    rates = cfg["cancellation"]
    thresholds = np.cumsum(
        [
            float(rates["rejected_by_restaurant"]),
            float(rates["cancelled_by_customer"]),
            float(rates["no_rider_found"]),
            float(rates["failed"]),
        ]
    )
    draw = rng.random(n)
    return np.select(
        [draw < thresholds[0], draw < thresholds[1], draw < thresholds[2], draw < thresholds[3]],
        [_REJECTED, _CANCELLED_CUSTOMER, _NO_RIDER, _FAILED],
        default=_DELIVERED,
    )


def _cancellation_reason(status: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Assign a plausible reason to each non-delivered order."""
    mapping = {
        _REJECTED: ["Restaurant at capacity", "Item out of stock", "Restaurant closed early"],
        _CANCELLED_CUSTOMER: [
            "Changed mind",
            "Incorrect address",
            "Longer than expected wait",
            "Found alternative",
        ],
        _NO_RIDER: ["No rider available in zone"],
        _FAILED: ["Payment failure", "Address unreachable"],
    }
    reasons = np.empty(status.shape, dtype=object)
    for state, options in mapping.items():
        mask = status == state
        if mask.any():
            reasons[mask] = rng.choice(options, size=int(mask.sum()))
    reasons[status == _DELIVERED] = None
    return reasons


def build_orders(
    dims: dict[str, pd.DataFrame], cfg: dict[str, Any], rng: np.random.Generator
) -> pd.DataFrame:
    """Generate the order fact table in canonical (clean) form."""
    n = int(cfg["target_orders"])
    calendar = dims["calendar"]
    customers = dims["customers"]
    restaurants = dims["restaurants"]
    zones = dims["zones"]

    placed_at, date_index = _sample_order_times(calendar, cfg, rng, n)
    hour = placed_at.dt.hour.to_numpy()
    if date_index.size == 0:  # pragma: no cover - defensive
        raise ValueError("No orders were sampled; check the date range configuration")

    customer_rows = _sample_customers(customers, n, rng)
    restaurant_ids = _assign_restaurants(restaurants, customer_rows, zones, cfg, rng)
    rider_ids = _assign_riders(dims["riders"], customer_rows, rng)

    restaurant_lookup = restaurants.set_index("restaurant_id")
    zone_lookup = zones.set_index("zone_id")

    cuisine = restaurant_ids.map(restaurant_lookup["cuisine_primary"])
    restaurant_lat = restaurant_ids.map(restaurant_lookup["latitude"]).to_numpy(dtype=float)
    restaurant_lon = restaurant_ids.map(restaurant_lookup["longitude"]).to_numpy(dtype=float)
    base_prep = restaurant_ids.map(
        restaurant_lookup["avg_prep_baseline_min"]
    ).to_numpy(dtype=float)
    quality = restaurant_ids.map(restaurant_lookup["quality_score"]).to_numpy(dtype=float)

    zone_lat = customer_rows["home_zone_id"].map(zone_lookup["latitude"]).to_numpy(dtype=float)
    zone_lon = customer_rows["home_zone_id"].map(zone_lookup["longitude"]).to_numpy(dtype=float)
    delivery_lat = zone_lat + rng.normal(0, 0.007, n)
    delivery_lon = zone_lon + rng.normal(0, 0.007, n)

    operations = cfg["operations"]
    distance = (
        haversine_km(restaurant_lat, restaurant_lon, delivery_lat, delivery_lon)
        * float(operations["road_factor"])
    )
    distance = np.round(np.clip(distance, 0.4, 22.0), 2)

    traffic = _sample_traffic(hour, rng)
    weather = _sample_weather(placed_at.dt.month.to_numpy(), rng)
    status = _sample_status(cfg, rng, n)

    load_label = _hour_multiplier(hour)
    load_multiplier = np.array(
        [float(operations["load_multiplier"][label]) for label in load_label], dtype=float
    )

    items = rng.choice(
        [1, 2, 3, 4, 5, 6],
        size=n,
        p=np.asarray(cfg["financials"]["item_count_weights"], dtype=float),
    )
    price_index = customer_rows["city"].map(
        {city: float(values["price_index"]) for city, values in cfg["cities"].items()}
    ).to_numpy(dtype=float)
    base_price = cuisine.map(
        {name: float(profile["base_price"]) for name, profile in CUISINE_PROFILES.items()}
    ).to_numpy(dtype=float)

    subtotal = np.round(
        np.clip(items * base_price * price_index * rng.lognormal(0.0, 0.10, n), 49.0, 4000.0), 2
    )
    packaging = np.round(
        float(cfg["financials"]["packaging_base"])
        + float(cfg["financials"]["packaging_per_item"]) * items,
        2,
    )
    fee_choices = np.asarray(cfg["financials"]["delivery_fee_choices"], dtype=float)
    fee_weights = np.asarray(cfg["financials"]["delivery_fee_weights"], dtype=float)
    delivery_fee = rng.choice(fee_choices, size=n, p=fee_weights / fee_weights.sum())
    subscriber = customer_rows["is_subscriber"].to_numpy(dtype=bool)
    waived = subscriber & (rng.random(n) < float(cfg["financials"]["subscriber_free_delivery_rate"]))
    delivery_fee = np.where(waived, 0.0, delivery_fee)

    promo_mask = rng.random(n) < 0.35
    promo_codes = list(cfg["financials"]["promo_codes"])
    discount = np.where(
        promo_mask,
        np.round(
            np.clip(subtotal * float(cfg["financials"]["discount_rate_if_promo"])
                     * rng.uniform(0.6, 1.3, n), 0.0, subtotal * 0.5),
            2,
        ),
        0.0,
    )
    tax = np.round(subtotal * float(cfg["financials"]["tax_rate"]), 2)
    total = np.round(subtotal + packaging + delivery_fee + tax - discount, 2)

    payment_mix = cfg["financials"]["payment_mix"]
    payment_methods = list(payment_mix)
    payment_probs = np.array([float(payment_mix[key]) for key in payment_methods], dtype=float)
    payment_method = rng.choice(payment_methods, size=n, p=payment_probs / payment_probs.sum())
    device_mix = cfg["financials"]["device_mix"]
    devices = list(device_mix)
    device_probs = np.array([float(device_mix[key]) for key in devices], dtype=float)
    device = rng.choice(devices, size=n, p=device_probs / device_probs.sum())

    prep_time = np.clip(
        base_prep * load_multiplier * (1.0 + 0.055 * (items - 1)) * rng.lognormal(0.0, 0.17, n),
        4.0,
        75.0,
    )
    traffic_multiplier = np.array(
        [float(operations["traffic_multiplier"][value]) for value in traffic], dtype=float
    )
    weather_multiplier = np.array(
        [float(operations["weather_multiplier"][value]) for value in weather], dtype=float
    )
    assignment_wait = np.clip(
        0.4 + rng.exponential(2.2, n) * np.where(load_label == "peak", 1.5, 1.0), 0.2, 14.0
    )
    pickup_wait = np.clip(rng.normal(1.6, 1.1, n), 0.0, 9.0)
    last_mile = np.clip(
        distance
        * float(operations["base_speed_min_per_km"])
        * traffic_multiplier
        * weather_multiplier
        + 1.4
        + rng.normal(0.0, 1.1, n),
        1.5,
        90.0,
    )
    total_time = assignment_wait + prep_time + pickup_wait + last_mile

    raw_eta = (
        base_prep * 1.05
        + 2.0
        + 1.5
        + distance * float(operations["base_speed_min_per_km"]) * 1.05
        + float(operations["promised_eta_buffer_min"])
    ) * float(operations.get("promised_eta_safety_factor", 1.0))
    promised_eta = np.clip(np.round(raw_eta), 10, 90).astype(int)

    delivered_mask = status == _DELIVERED
    rating_config = cfg["rating"]
    late_minutes = np.maximum(0.0, total_time - promised_eta)
    latent = (
        float(rating_config["base"])
        - late_minutes * float(rating_config["late_penalty_per_min"])
        - total_time * float(rating_config["duration_penalty_per_min"])
        - prep_time * float(rating_config["prep_penalty_per_min"])
        + (quality - 4.05) * 0.5
        + rng.normal(0.0, float(rating_config["noise_sd"]), n)
    )
    rating = np.clip(np.round(latent * 2.0) / 2.0, 1.0, 5.0)
    rating = np.where(delivered_mask, rating, np.nan)
    missing_rating = (rng.random(n) < float(rating_config["missing_rate"])) & delivered_mask
    rating = np.where(missing_rating, np.nan, rating)

    comments = np.full(n, None, dtype=object)
    commented = (~np.isnan(rating)) & (rng.random(n) < 0.22)
    for bucket in sorted(_RATING_COMMENTS):
        mask = commented & (np.nan_to_num(rating, nan=0.0) >= bucket - 0.5) & (
            np.nan_to_num(rating, nan=0.0) < bucket + 0.5
        )
        if mask.any():
            comments[mask] = rng.choice(_RATING_COMMENTS[bucket], size=int(mask.sum()))
    comments[comments == ""] = None

    accepted_at = placed_at + pd.to_timedelta(assignment_wait, unit="m")
    prep_completed_at = accepted_at + pd.to_timedelta(prep_time, unit="m")
    picked_up_at = prep_completed_at + pd.to_timedelta(pickup_wait, unit="m")
    delivered_at = picked_up_at + pd.to_timedelta(last_mile, unit="m")

    no_rider_mask = status == _NO_RIDER
    cancelled_mask = ~delivered_mask
    cancel_draw = rng.random(n)
    cancel_delay = np.select(
        [
            status == _REJECTED,
            status == _CANCELLED_CUSTOMER,
            no_rider_mask,
            status == _FAILED,
        ],
        [1.0 + 5.0 * cancel_draw, 0.5 + 7.5 * cancel_draw, 6.0 + 12.0 * cancel_draw,
         10.0 + 35.0 * cancel_draw],
        default=0.0,
    )
    cancelled_at = placed_at + pd.to_timedelta(cancel_delay, unit="m")

    frame = pd.DataFrame(
        {
            "customer_id": customer_rows["customer_id"].to_numpy(),
            "restaurant_id": restaurant_ids.to_numpy(),
            "rider_id": rider_ids.to_numpy(),
            "zone_id": customer_rows["home_zone_id"].to_numpy(),
            "delivery_latitude": np.round(delivery_lat, 6),
            "delivery_longitude": np.round(delivery_lon, 6),
            "order_placed_at": placed_at.to_numpy(),
            "order_accepted_at": accepted_at.where(~no_rider_mask, pd.NaT).to_numpy(),
            "prep_completed_at": prep_completed_at.where(delivered_mask, pd.NaT).to_numpy(),
            "picked_up_at": picked_up_at.where(delivered_mask, pd.NaT).to_numpy(),
            "delivered_at": delivered_at.where(delivered_mask, pd.NaT).to_numpy(),
            "cancelled_at": cancelled_at.where(cancelled_mask, pd.NaT).to_numpy(),
            "order_status": status,
            "cancellation_reason": _cancellation_reason(status, rng),
            "delivery_mode": rng.choice(
                ["Platform Rider", "Restaurant Rider"], size=n, p=[0.96, 0.04]
            ),
            "distance_km": distance,
            "item_count": items.astype(int),
            "cuisine": cuisine.to_numpy(),
            "subtotal": subtotal,
            "packaging_charge": packaging,
            "delivery_fee": delivery_fee.astype(float),
            "discount": discount,
            "tax": tax,
            "total_amount": total,
            "payment_method": payment_method,
            "promo_code": _optional_codes(promo_mask, rng.choice(promo_codes, size=n)),
            "preparation_time_min": np.round(prep_time, 2),
            "rider_assignment_wait_min": np.round(assignment_wait, 2),
            "pickup_wait_min": np.round(pickup_wait, 2),
            "last_mile_time_min": np.round(last_mile, 2),
            "total_time_min": np.round(total_time, 2),
            "promised_eta_min": promised_eta,
            "weather": weather,
            "traffic_density": traffic,
            "is_festival": calendar["is_festival"].to_numpy(dtype=bool)[date_index],
            "customer_rating": rating,
            "rating_comment": comments,
            "device_platform": device,
        }
    )

    # Non-delivered orders have no delivery timings or durations.
    for column in (
        "preparation_time_min",
        "pickup_wait_min",
        "last_mile_time_min",
        "total_time_min",
    ):
        frame.loc[cancelled_mask, column] = np.nan
    frame.loc[no_rider_mask, "rider_assignment_wait_min"] = np.nan
    frame.loc[cancelled_mask, "customer_rating"] = np.nan
    frame.loc[cancelled_mask, "rating_comment"] = None

    # Orders that never reached a rider keep no rider reference. Some customers
    # cancel before a rider is assigned; that missingness is legitimate.
    cancel_dropout = rng.random(n) < 0.5
    rider_missing = no_rider_mask | ((status == _CANCELLED_CUSTOMER) & cancel_dropout)
    frame.loc[rider_missing, "rider_id"] = None

    frame["items_summary"] = _build_items_summary(
        frame["cuisine"].to_numpy(), frame["item_count"].to_numpy(), rng
    )

    frame = frame.sort_values("order_placed_at", kind="stable").reset_index(drop=True)
    year = frame["order_placed_at"].dt.year.to_numpy()
    frame.insert(
        0,
        "order_id",
        [f"ORD-{int(y)}-{index:06d}" for index, y in enumerate(year, start=1)],
    )

    return frame[ORDER_COLUMNS]


def _build_items_summary(
    cuisines: np.ndarray, item_counts: np.ndarray, rng: np.random.Generator
) -> list[str]:
    """Compose a human-readable item list per order (e.g. '1 x Dal Makhani')."""
    summaries: list[str] = []
    for cuisine, count in zip(cuisines, item_counts, strict=True):
        pool = CUISINE_PROFILES[str(cuisine)]["items"]
        picks = rng.choice(pool, size=int(min(count, len(pool))), replace=False)
        summaries.append(", ".join(f"1 x {name}" for name in picks))
    return summaries


def _optional_codes(mask: np.ndarray, codes: np.ndarray) -> np.ndarray:
    """Return promo codes where the mask is true and ``None`` elsewhere.

    Built explicitly as an object array: ``np.where`` cannot mix strings and
    ``None`` without upcasting to a type that loses the null.
    """
    values = np.array(codes, dtype=object)
    values[~np.asarray(mask, dtype=bool)] = None
    return values
