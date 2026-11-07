# Before / After Quality Comparison

**Generated:** 2026-11-07T19:09:57Z

## Scorecard

| Dimension | Before | After | Delta |
| --- | --- | --- | --- |
| Completeness | 99.67 | 100.00 | +0.33 |
| Uniqueness | 99.72 | 100.00 | +0.28 |
| Validity | 68.97 | 100.00 | +31.03 |
| Consistency | 97.62 | 100.00 | +2.38 |
| Overall | 91.49 | 100.00 | +8.51 |

## Measurements

| Metric | Before | After |
| --- | --- | --- |
| orders rows | 45,900.00 | 44,323.00 |
| duplicate rows | 130.00 | 0.00 |
| duplicate order ids | 900.00 | 0.00 |
| required null pct | 0.33 | 0.00 |
| invalid ratings | 1,343.00 | 0.00 |
| distance not numeric | 12,099.00 | 0.00 |
| distance missing | 4,014.00 | 0.00 |
| duration outliers | 345.00 | 0.00 |
| status variant values | 9.00 | 0.00 |
| city variant values | 0.00 | 0.00 |
| foreign currency rows | 688.00 | 0.00 |
| fk orphans | 0.00 | 0.00 |
| tie out failures | 454.00 | 0.00 |
| delivery before pickup | 185.00 | 0.00 |

## Recovery against ground truth

The Phase 1 generator recorded the true value of every order. Comparing the cleaned table to that ground truth is the only way to claim cleaning *worked* rather than merely *ran*.

| Measure | Value |
| --- | --- |
| truth rows | 45,000.00 |
| cleaned rows | 44,323.00 |
| rows compared | 44,323.00 |
| columns compared | 39.00 |
| rows with a lossy source defect | 22,998.00 |
| lossy row share pct | 51.89 |
| strict row match pct | 62.60 |
| adjusted row match pct | 99.73 |
| mean column match pct | 97.89 |

### Per-column match rate

`Excluding documented rows` removes only rows that carry an explicit flag explaining the divergence. Some of those flags mark a *lossy* source defect - a timestamp format without seconds, a distance rounded to whole kilometres, a junk rating - where the true value no longer exists in the file and no cleaner can recover it without inventing one.

| Column | Compared | Matched | Match % | Matched excl. flagged | Match % excl. flagged |
| --- | --- | --- | --- | --- | --- |
| customer_id | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| restaurant_id | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| rider_id | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| zone_id | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| delivery_latitude | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| delivery_longitude | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| order_placed_at | 44,323 | 34,285 | 77.35 | 21,325 | 100.00 |
| order_accepted_at | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| prep_completed_at | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| picked_up_at | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| delivered_at | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| cancelled_at | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| order_status | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| cancellation_reason | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| delivery_mode | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| distance_km | 44,323 | 37,271 | 84.09 | 21,325 | 100.00 |
| item_count | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| items_summary | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| cuisine | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| subtotal | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| packaging_charge | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| delivery_fee | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| discount | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| tax | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| total_amount | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| payment_method | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| promo_code | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| preparation_time_min | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| rider_assignment_wait_min | 44,323 | 35,026 | 79.02 | 21,325 | 100.00 |
| pickup_wait_min | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| last_mile_time_min | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| total_time_min | 44,323 | 35,708 | 80.56 | 21,325 | 100.00 |
| promised_eta_min | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| weather | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| traffic_density | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| is_festival | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| customer_rating | 44,323 | 42,767 | 96.49 | 21,205 | 99.44 |
| rating_comment | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |
| device_platform | 44,323 | 44,323 | 100.00 | 21,325 | 100.00 |

## Reading this report

- A 100% match on a column means the cleaned value is identical to the truth.
- `customer_rating` cannot reach 100%: junk ratings are unrecoverable by definition, which is why they are flagged rather than guessed.
- `distance_km` is below 100% by design: blanks are *estimated* from coordinates and rounded source values stay rounded. Both are flagged.
- `order_placed_at` is exact to the minute on rows exported in the legacy format, because that format has no seconds field. Recovering the seconds would mean inventing them.
- The adjusted figures therefore measure what cleaning can actually achieve; the strict figures include information the source threw away.
- The scorecard is computed with the same functions on both snapshots, so the delta is a like-for-like comparison.
