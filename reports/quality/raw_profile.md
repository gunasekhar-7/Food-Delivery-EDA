# Raw Data Profiling Report

**Generated:** 2026-11-07T18:26:48Z  
**Source:** `data/raw/` (the immutable snapshot; never edited by this report)

## Quality scorecard

| Dimension | Score (0-100) |
| --- | --- |
| Completeness | 99.67 |
| Uniqueness | 99.72 |
| Validity | 68.97 |
| Consistency | 97.62 |
| Overall | 91.49 |

Scores are derived from the measured issues below: completeness from nulls in non-nullable columns, uniqueness from duplicate rows, validity from unparseable or out-of-bounds values, consistency from vocabulary and referential integrity.

## Headline measurements

| Metric | Value |
| --- | --- |
| orders rows | 45,900.00 |
| duplicate rows | 130.00 |
| duplicate order ids | 900.00 |
| required null pct | 0.33 |
| invalid ratings | 1,343.00 |
| distance not numeric | 12,099.00 |
| distance missing | 4,014.00 |
| duration outliers | 345.00 |
| status variant values | 9.00 |
| city variant values | 0.00 |
| foreign currency rows | 688.00 |
| fk orphans | 0.00 |
| tie out failures | 454.00 |
| delivery before pickup | 185.00 |

## Detected issues

| ID | Dimension | Table | Column | Issue | Affected | Share % | Severity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q07 | validity | orders | amounts | Amounts stored as currency strings | 68,112 | 24.73 | high |
| Q04 | validity | orders | order_placed_at | Timestamps not in ISO or ISO-T form | 12,586 | 27.42 | high |
| Q11 | validity | orders | distance_km | Distance stored as text (buckets/units) | 12,099 | 26.36 | high |
| Q03 | consistency | orders | order_placed_at | US-legacy timestamp format mixed with ISO | 10,573 | 23.04 | high |
| Q06 | completeness | orders | customer_rating | Missing ratings (non-response, not an error) | 9,323 | 20.31 | high |
| Q12 | completeness | orders | distance_km | Missing distance | 4,014 | 8.74 | high |
| Q20 | completeness | all | required columns | Nulls in non-nullable contract columns | 4,014 | 0.33 | low |
| Q14 | consistency | orders | order_status | Status values outside the 6-value contract domain | 2,761 | 6.01 | high |
| Q08 | validity | orders | amounts | Negative amounts (refund events) | 1,792 | 3.90 | medium |
| Q02 | uniqueness | orders | order_id | Duplicate order identifiers (after key normalisation) | 900 | 1.96 | medium |
| Q10 | consistency | orders | amounts | Foreign-currency (USD) rows inside INR columns | 688 | 1.50 | medium |
| Q05 | validity | orders | customer_rating | Non-numeric or out-of-range ratings | 553 | 1.21 | medium |
| Q19 | consistency | orders | amounts | Rows where total does not equal its components | 454 | 0.99 | medium |
| Q13 | validity | orders | durations | Durations outside physical bounds | 345 | 0.75 | medium |
| Q18 | consistency | orders | timestamps | Deliveries recorded before pickup | 185 | 0.40 | low |
| Q01 | uniqueness | orders | all | Byte-identical duplicate rows in the export | 130 | 0.28 | low |
| Q16 | consistency | restaurants | restaurant_name | Restaurant names with padding, case drift or doubled spaces | 2 | 3.33 | medium |

## Column profile

Full machine-readable profile: `reports/quality/raw_profile.csv`.

### calendar

| Column | Dtype | Non-null | Null % | Distinct | Numeric % | Top value |
| --- | --- | --- | --- | --- | --- | --- |
| calendar_date | datetime64[ns] | 547 | 0.00 | 547 | 100.0 | 2025-06-30 |
| day_of_week | object | 547 | 0.00 | 7 | 0.0 | Monday |
| is_weekend | bool | 547 | 0.00 | 2 | 100.0 | False |
| is_holiday | bool | 547 | 0.00 | 2 | 100.0 | False |
| holiday_name | object | 13 | 97.62 | 10 | 0.0 | Republic Day |
| is_festival | bool | 547 | 0.00 | 2 | 100.0 | False |
| festival_name | object | 8 | 98.54 | 6 | 0.0 | Holi |
| is_payday_window | bool | 547 | 0.00 | 2 | 100.0 | False |
| month | int64 | 547 | 0.00 | 12 | 100.0 | 1 |
| quarter | int64 | 547 | 0.00 | 4 | 100.0 | 2 |
| year | int64 | 547 | 0.00 | 2 | 100.0 | 2024 |

### customers

| Column | Dtype | Non-null | Null % | Distinct | Numeric % | Top value |
| --- | --- | --- | --- | --- | --- | --- |
| customer_id | object | 9,000 | 0.00 | 9,000 | 0.0 | C09000 |
| signup_date | datetime64[ns] | 9,000 | 0.00 | 880 | 100.0 | 2023-06-11 |
| home_zone_id | object | 9,000 | 0.00 | 12 | 0.0 | Z05 |
| city | object | 9,000 | 0.00 | 3 | 0.0 | Bengaluru |
| customer_tier | object | 9,000 | 0.00 | 3 | 0.0 | returning |
| is_subscriber | bool | 9,000 | 0.00 | 2 | 100.0 | False |

### orders

| Column | Dtype | Non-null | Null % | Distinct | Numeric % | Top value |
| --- | --- | --- | --- | --- | --- | --- |
| order_id | object | 45,900 | 0.00 | 45,000 | 0.0 | ORD-2024-020837 |
| customer_id | object | 45,900 | 0.00 | 8,642 | 0.0 | C03581 |
| restaurant_id | object | 45,900 | 0.00 | 60 | 0.0 | R022 |
| rider_id | object | 44,156 | 3.80 | 200 | 0.0 | RD074 |
| zone_id | object | 45,900 | 0.00 | 12 | 0.0 | Z09 |
| delivery_latitude | object | 45,900 | 0.00 | 41,251 | 100.0 | 12.977687 |
| delivery_longitude | object | 45,900 | 0.00 | 40,880 | 100.0 | 77.637364 |
| order_placed_at | object | 45,900 | 0.00 | 44,883 | 4.4 | 10/01/2024 01:11 PM |
| order_accepted_at | object | 45,138 | 1.66 | 44,214 | 0.0 | 2024-03-19 22:37:33 |
| prep_completed_at | object | 41,752 | 9.04 | 40,909 | 0.0 | 2024-03-23 20:07:18 |
| picked_up_at | object | 41,752 | 9.04 | 40,913 | 0.0 | 2024-04-07 20:05:11 |
| delivered_at | object | 41,752 | 9.04 | 40,911 | 0.0 | 2024-11-23 09:10:24 |
| cancelled_at | object | 4,148 | 90.96 | 4,067 | 0.0 | 2024-01-29 11:49:41 |
| order_status | object | 45,900 | 0.00 | 15 | 0.0 | Delivered |
| cancellation_reason | object | 4,148 | 90.96 | 10 | 0.0 | No rider available in zone |
| delivery_mode | object | 45,900 | 0.00 | 2 | 0.0 | Platform Rider |
| distance_km | object | 41,886 | 8.75 | 1,813 | 71.1 | 1km |
| item_count | object | 45,900 | 0.00 | 6 | 100.0 | 1 |
| items_summary | object | 45,900 | 0.00 | 3,207 | 0.0 | 1 x Garlic Naan |
| cuisine | object | 45,900 | 0.00 | 9 | 0.0 | North Indian |
| subtotal | object | 45,900 | 0.00 | 37,110 | 73.8 | $3.99 |
| packaging_charge | object | 45,900 | 0.00 | 24 | 73.8 | 7.0 |
| delivery_fee | object | 45,900 | 0.00 | 20 | 73.8 | 0.0 |
| discount | object | 45,900 | 0.00 | 11,420 | 73.8 | 0.0 |
| tax | object | 45,900 | 0.00 | 10,510 | 73.8 | $0.15 |
| total_amount | object | 45,900 | 0.00 | 37,634 | 73.8 | $3.38 |
| payment_method | object | 45,900 | 0.00 | 5 | 0.0 | UPI |
| promo_code | object | 16,147 | 64.82 | 4 | 0.0 | FEAST20 |
| preparation_time_min | object | 41,752 | 9.04 | 3,556 | 100.0 | 999.0 |
| rider_assignment_wait_min | object | 45,138 | 1.66 | 1,323 | 100.0 | 14.0 |
| pickup_wait_min | object | 41,752 | 9.04 | 530 | 100.0 | 0.0 |
| last_mile_time_min | object | 41,752 | 9.04 | 5,275 | 100.0 | 1.5 |
| total_time_min | object | 41,752 | 9.04 | 7,028 | 100.0 | 1.5 |
| promised_eta_min | object | 45,900 | 0.00 | 74 | 100.0 | 32 |
| weather | object | 45,900 | 0.00 | 5 | 0.0 | Clear |
| traffic_density | object | 45,900 | 0.00 | 4 | 0.0 | Medium |
| is_festival | object | 45,900 | 0.00 | 2 | 0.0 | False |
| customer_rating | object | 36,577 | 20.31 | 14 | 97.8 | 4.5 |
| rating_comment | object | 8,168 | 82.20 | 12 | 0.0 | Perfect packaging |
| device_platform | object | 45,900 | 0.00 | 3 | 0.0 | Android |

### restaurants

| Column | Dtype | Non-null | Null % | Distinct | Numeric % | Top value |
| --- | --- | --- | --- | --- | --- | --- |
| restaurant_id | object | 60 | 0.00 | 60 | 0.0 | R001 |
| restaurant_name | object | 60 | 0.00 | 60 | 0.0 | Green Express |
| cuisine_primary | object | 60 | 0.00 | 9 | 0.0 | North Indian |
| zone_id | object | 60 | 0.00 | 12 | 0.0 | Z11 |
| city | object | 60 | 0.00 | 3 | 0.0 | Bengaluru |
| latitude | float64 | 60 | 0.00 | 60 | 100.0 | 12.971189 |
| longitude | float64 | 60 | 0.00 | 60 | 100.0 | 77.643303 |
| kitchen_capacity_per_hour | int64 | 60 | 0.00 | 31 | 100.0 | 11 |
| avg_prep_baseline_min | float64 | 60 | 0.00 | 48 | 100.0 | 15.9 |
| quality_score | float64 | 60 | 0.00 | 45 | 100.0 | 4.18 |
| commission_rate | float64 | 60 | 0.00 | 44 | 100.0 | 0.253 |
| onboarded_on | datetime64[ns] | 60 | 0.00 | 51 | 100.0 | 2023-06-08 |
| is_active | bool | 60 | 0.00 | 2 | 100.0 | True |

### riders

| Column | Dtype | Non-null | Null % | Distinct | Numeric % | Top value |
| --- | --- | --- | --- | --- | --- | --- |
| rider_id | object | 200 | 0.00 | 200 | 0.0 | RD001 |
| city | object | 200 | 0.00 | 3 | 0.0 | Delhi NCR |
| vehicle_type | object | 200 | 0.00 | 4 | 0.0 | Bike |
| joined_on | datetime64[ns] | 200 | 0.00 | 182 | 100.0 | 2024-08-24 |
| avg_rating | float64 | 200 | 0.00 | 77 | 100.0 | 4.52 |
| is_active | bool | 200 | 0.00 | 2 | 100.0 | True |

### zones

| Column | Dtype | Non-null | Null % | Distinct | Numeric % | Top value |
| --- | --- | --- | --- | --- | --- | --- |
| zone_id | object | 12 | 0.00 | 12 | 0.0 | Z01 |
| zone_name | object | 12 | 0.00 | 12 | 0.0 | Saket |
| city | object | 12 | 0.00 | 3 | 0.0 | Delhi NCR |
| zone_type | object | 12 | 0.00 | 3 | 0.0 | residential |
| latitude | float64 | 12 | 0.00 | 12 | 100.0 | 28.5245 |
| longitude | float64 | 12 | 0.00 | 12 | 100.0 | 77.2066 |
| demand_weight | float64 | 12 | 0.00 | 10 | 100.0 | 1.1 |
| rider_supply_index | float64 | 12 | 0.00 | 9 | 100.0 | 1.05 |

## Interpretation

- A high **validity** score does not mean the data is usable: mixed timestamp formats and currency strings are still parseable, but they break every arithmetic operation until normalised.
- Missing ratings are counted under completeness but are **not** a defect: non-response is behavioural and is preserved by design.
- Every issue above maps to a numbered cleaning step in the cleaning log.
