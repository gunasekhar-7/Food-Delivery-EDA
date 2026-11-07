# Data Dictionary

> **Generated file — do not edit by hand.**
> Rendered from `config/schema.yaml` (contract v1.0.0) on 2026-11-07 23:56
> by `python -m fooddelivery.cli docs`.

This dictionary documents every column the platform produces and consumes. The same contract is enforced by the validation layer and asserted in tests, so the table below is a description of the running system, not an aspiration.

**Data classification: SIMULATED.** The rows describe a simulated delivery platform, not any real company. See [DATA_GENERATION.md](DATA_GENERATION.md).

## Contents

- [zones](#zones)
- [restaurants](#restaurants)
- [riders](#riders)
- [customers](#customers)
- [calendar](#calendar)
- [orders](#orders)
- [Derived columns](#derived-columns)
- [Relationships](#relationships)

## zones

**Grain:** one row per delivery zone  
**Primary key:** `zone_id`  
**Columns:** 8

Delivery zones served by the platform, with demand and rider-supply indices.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | string | no | — | Unique zone identifier (Z01..Z12). |
| `zone_name` | string | no | — | Human-readable zone name (city district). |
| `city` | string | no | — | City the zone belongs to. |
| `zone_type` | string | no | one of `residential`, `commercial`, `mixed` | Dominant land use of the zone. |
| `latitude` | float | no | — | Zone centroid latitude (decimal degrees). |
| `longitude` | float | no | — | Zone centroid longitude (decimal degrees). |
| `demand_weight` | float | no | 0.1 – 3.0 | Relative order-demand intensity of the zone. |
| `rider_supply_index` | float | no | 0.1 – 3.0 | Rider availability relative to demand (1.0 = balanced). |

## restaurants

**Grain:** one row per restaurant  
**Primary key:** `restaurant_id`  
**Columns:** 13

Restaurant master data, including kitchen capacity and quality score.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `restaurant_id` | string | no | — | Unique restaurant identifier (R001..R060). |
| `restaurant_name` | string | no | — | Restaurant brand name. |
| `cuisine_primary` | string | no | — | Primary cuisine the restaurant serves. |
| `zone_id` | string | no | — | Zone the restaurant is located in. |
| `city` | string | no | — | City the restaurant operates in. |
| `latitude` | float | no | — | Restaurant latitude (decimal degrees). |
| `longitude` | float | no | — | Restaurant longitude (decimal degrees). |
| `kitchen_capacity_per_hour` | int | no | 5 – 60 | Orders the kitchen can produce per hour. |
| `avg_prep_baseline_min` | float | no | 4 – 45 | Uncongested baseline preparation time in minutes. |
| `quality_score` | float | no | 1.0 – 5.0 | Latent food-quality score used by the rating model. |
| `commission_rate` | float | no | 0.0 – 0.5 | Platform commission rate on the food subtotal. |
| `onboarded_on` | date | no | — | Date the restaurant joined the platform. |
| `is_active` | bool | no | — | Whether the restaurant is currently accepting orders. |

## riders

**Grain:** one row per delivery partner  
**Primary key:** `rider_id`  
**Columns:** 6

Delivery partners, their vehicle type and tenure.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `rider_id` | string | no | — | Unique delivery-partner identifier (RD001..RD200). |
| `city` | string | no | — | City the rider operates in. |
| `vehicle_type` | string | no | one of `Bike`, `Scooter`, `Electric Scooter`, `Bicycle` | Vehicle used for deliveries. |
| `joined_on` | date | no | — | Date the rider joined the platform. |
| `avg_rating` | float | no | 1.0 – 5.0 | Rolling average rider rating. |
| `is_active` | bool | no | — | Whether the rider is currently active. |

## customers

**Grain:** one row per customer account  
**Primary key:** `customer_id`  
**Columns:** 6

Customer accounts, home zone and loyalty tier.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `customer_id` | string | no | — | Unique customer identifier (C00001..C09000). |
| `signup_date` | date | no | — | Date the customer created the account. |
| `home_zone_id` | string | no | — | Zone of the customer's default delivery address. |
| `city` | string | no | — | City of the customer's default address. |
| `customer_tier` | string | no | one of `new`, `returning`, `loyal` | Loyalty segment based on order history. |
| `is_subscriber` | bool | no | — | Whether the customer holds a delivery subscription. |

## calendar

**Grain:** one row per calendar date  
**Primary key:** `calendar_date`  
**Columns:** 11

Date dimension with weekend, holiday, festival and payday flags.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `calendar_date` | date | no | — | Calendar date. |
| `day_of_week` | string | no | — | Weekday name (Monday..Sunday). |
| `is_weekend` | bool | no | — | Saturday or Sunday. |
| `is_holiday` | bool | no | — | Public holiday flag. |
| `holiday_name` | string | yes | — | Public holiday name when applicable. |
| `is_festival` | bool | no | — | High-intensity festival flag (demand uplift). |
| `festival_name` | string | yes | — | Festival name when applicable. |
| `is_payday_window` | bool | no | — | Day 28-31 or 1-3 of the month (salary-credit window). |
| `month` | int | no | 1 – 12 | Month number. |
| `quarter` | int | no | 1 – 4 | Calendar quarter. |
| `year` | int | no | 2024 – 2025 | Calendar year. |

## orders

**Grain:** one row per order  
**Primary key:** `order_id`  
**Columns:** 40

Order fact table. One row per placed order regardless of outcome. Cancelled, rejected and failed orders retain financial fields (the customer was charged and refunded off-platform) but have no delivery timings and no rating.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order_id` | string | no | — | Unique order identifier (ORD-YYYY-NNNNNN). |
| `customer_id` | string | no | — | Customer who placed the order (FK customers). |
| `restaurant_id` | string | no | — | Restaurant fulfilling the order (FK restaurants). |
| `rider_id` | string | yes | — | Assigned delivery partner (FK riders); null when never assigned. |
| `zone_id` | string | no | — | Delivery zone of the order (FK zones). |
| `delivery_latitude` | float | no | — | Delivery address latitude. |
| `delivery_longitude` | float | no | — | Delivery address longitude. |
| `order_placed_at` | datetime | no | — | Timestamp the order was placed (local IST, naive). |
| `order_accepted_at` | datetime | yes | — | Timestamp the restaurant accepted the order. |
| `prep_completed_at` | datetime | yes | — | Timestamp the kitchen finished preparation. |
| `picked_up_at` | datetime | yes | — | Timestamp the rider collected the order. |
| `delivered_at` | datetime | yes | — | Timestamp the order reached the customer. |
| `cancelled_at` | datetime | yes | — | Timestamp the order was cancelled, rejected or failed. |
| `order_status` | string | no | one of `Delivered`, `Cancelled by Customer`, `Cancelled by Restaurant`, `Rejected`, `No Rider Found`, `Failed` | Final outcome of the order. |
| `cancellation_reason` | string | yes | — | Reason recorded for non-delivered orders. |
| `delivery_mode` | string | no | one of `Platform Rider`, `Restaurant Rider` | Who performed the delivery. |
| `distance_km` | float | no | 0.3 – 25.0 | Road distance from restaurant to customer in km. |
| `item_count` | int | no | 1 – 6 | Number of line items in the order. |
| `items_summary` | string | no | — | Flattened item list, e.g. '1 x Paneer Butter Masala, 2 x Naan'. |
| `cuisine` | string | no | — | Cuisine of the restaurant for this order. |
| `subtotal` | float | no | ≥ 0.0 | Food value before charges and discounts (INR). |
| `packaging_charge` | float | no | ≥ 0.0 | Packaging charge (INR). |
| `delivery_fee` | float | no | ≥ 0.0 | Delivery fee charged to the customer (INR). |
| `discount` | float | no | ≥ 0.0 | Promotional discount applied (INR). |
| `tax` | float | no | ≥ 0.0 | Taxes collected on the order (INR). |
| `total_amount` | float | no | ≥ 0.0 | Amount payable = subtotal + packaging + delivery fee + tax - discount (INR). |
| `payment_method` | string | no | one of `UPI`, `Credit Card`, `Debit Card`, `Wallet`, `Cash on Delivery` | Payment instrument used. |
| `promo_code` | string | yes | — | Promo code applied, if any. |
| `preparation_time_min` | float | yes | 0.0 – 120.0 | Restaurant preparation duration (accept to prep complete). |
| `rider_assignment_wait_min` | float | yes | 0.0 – 30.0 | Time from order placement to rider assignment. |
| `pickup_wait_min` | float | yes | 0.0 – 30.0 | Rider wait at the restaurant after preparation. |
| `last_mile_time_min` | float | yes | 0.0 – 120.0 | Pickup to delivery duration. |
| `total_time_min` | float | yes | 0.0 – 180.0 | Placement to delivery duration. |
| `promised_eta_min` | int | no | 10 – 90 | ETA shown to the customer at checkout. |
| `weather` | string | no | one of `Clear`, `Cloudy`, `Light Rain`, `Heavy Rain`, `Fog` | Weather condition during delivery. |
| `traffic_density` | string | no | one of `Low`, `Medium`, `High`, `Jam` | Traffic density during delivery. |
| `is_festival` | bool | no | — | Whether the order fell on a festival day. |
| `customer_rating` | float | yes | 1.0 – 5.0 | Customer rating of the delivered order (1-5, 0.5 steps). |
| `rating_comment` | string | yes | — | Optional free-text customer comment. |
| `device_platform` | string | no | one of `Android`, `iOS`, `Web` | Customer app/platform used to order. |

## Derived columns

Analysis-ready columns computed by the cleaning pipeline from contract columns alone. Documented here so notebooks, tests and the dashboard share one definition of lateness, calendar fields and revenue.

| Column | Type | Nullable | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order_date` | date | no | — | Calendar date of order_placed_at (midnight-normalised). |
| `order_hour` | int | no | 0 – 23 | Hour of day the order was placed (0-23, IST). |
| `order_day_of_week` | string | no | — | Weekday name of order_placed_at. |
| `order_month` | int | no | 1 – 12 | Month number of order_placed_at. |
| `order_year` | int | no | — | Year of order_placed_at. |
| `is_weekend` | bool | no | — | Saturday or Sunday. |
| `is_late` | bool | yes | — | Delivered after promised_eta_min; null for non-delivered orders. |
| `late_by_min` | float | yes | ≥ 0.0 | Minutes beyond the promised ETA; null for non-delivered orders. |
| `prep_share_pct` | float | yes | — | preparation_time_min as a percentage of total_time_min. |
| `last_mile_share_pct` | float | yes | — | last_mile_time_min as a percentage of total_time_min. |
| `net_food_revenue` | float | yes | — | subtotal - discount for delivered orders (INR); null otherwise. |
| `has_rating` | bool | no | — | Whether customer_rating is present after validation. |
| `rating_invalid` | bool | no | — | Whether the raw rating was non-numeric or outside 1-5. |
| `rider_assigned` | bool | no | — | Whether rider_id is present. |
| `distance_imputed` | bool | no | — | Whether distance_km was estimated from coordinates. |
| `currency_quarantined` | bool | no | — | Whether the row was quarantined for being denominated in USD. |
| `is_refund` | bool | no | — | Whether any amount carried a negative (refund) sign in the source. |
| `time_order_violation` | bool | no | — | Whether the row needed a timestamp causality repair. |
| `timestamp_minute_precision` | bool | no | — | Whether order_placed_at came from a format without seconds. |
| `distance_approximate` | bool | no | — | Whether distance_km was rounded by the source format (bucket or whole km). |
| `duration_outlier` | bool | no | — | Whether a duration fell outside its physical bounds. |
| `duration_inconsistent` | bool | no | — | Whether stage durations did not sum to total_time_min. |

## Relationships

| Child table | Column | Parent table | Parent column |
| --- | --- | --- | --- |
| orders | `customer_id` | customers | `customer_id` |
| orders | `restaurant_id` | restaurants | `restaurant_id` |
| orders | `rider_id` | riders | `rider_id` |
| orders | `zone_id` | zones | `zone_id` |
| restaurants | `zone_id` | zones | `zone_id` |
| customers | `home_zone_id` | zones | `zone_id` |

## Units and conventions

- **Money** is in Indian rupees (INR), rounded to two decimals.
- **Timestamps** are naive local time (IST, UTC+05:30). No timezone information is stored, which is a documented limitation of the source export.
- **Durations** are in minutes and are stored both as timestamps and as derived durations, so the two can be cross-checked.
- **`distance_km`** is road distance (straight-line distance scaled by a 1.30 routing factor).
- **`total_amount`** must equal `subtotal + packaging_charge + delivery_fee + tax - discount`.

## Raw-data caveat

The files in `data/raw/` intentionally violate this contract: duplicates, mixed timestamp formats, string-formatted money, junk ratings and drifting categorical vocabularies are all present by design. The defect catalogue in [DATA_GENERATION.md](DATA_GENERATION.md) lists each class, its injected volume and whether it is recoverable.
