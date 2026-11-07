# Data Cleaning Log

Every transformation applied to the raw snapshot, in execution order. The machine-readable version is `reports/cleaning_log/cleaning_log.csv`.

**Steps:** 19 · **Rows modified:** 370,070 · **Rows removed:** 1,577

| Step | Issue | Table | Columns | Affected | Modified | Removed | Strategy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C01 | Order identifiers arrive with casing, padding and separator drift | orders | order_id | 531 | 531 | 0 | Strip whitespace, upper-case, collapse internal spaces, then restore the ORD-YYYY-NNNNNN pattern from ORDYYYYNNNNNN. |
| C02 | The export contains byte-identical duplicate rows | orders | all | 130 | 0 | 130 | Drop exact duplicates, keeping the first occurrence. |
| C03 | Duplicate order keys reappear with conflicting field values | orders | order_id, total_amount | 770 | 0 | 770 | Keep the first occurrence per order_id; count conflicting values in the discarded copies so the conflict is visible, not hidden. |
| C04 | order_placed_at mixes four timestamp formats across the export | orders | order_placed_at, order_accepted_at, prep_completed_at, picked_up_at, delivered_at, cancelled_at | 45,000 | 45,000 | 0 | Parse each known format explicitly in priority order, then epoch seconds. Unparseable non-empty values become missing and are counted, never guessed. |
| C05 | Timestamps violate the order lifecycle (delivery before pickup, completion before acceptance) | orders | picked_up_at, delivered_at, cancelled_at | 180 | 180 | 0 | Swap pickup/delivery back when the inverted interval agrees with the recorded last-mile duration within 1 minute; otherwise clear both. Clear any other inverted later timestamp and delivery timestamps on non-delivered rows. |
| C06 | Amounts are serialised as currency strings and some are negative | orders | subtotal, packaging_charge, delivery_fee, discount, tax, total_amount | 11,495 | 11,145 | 0 | Strip the currency symbol and thousands separators, coerce to numeric, take the absolute value and flag the row as a refund. |
| C07 | A slice of orders is denominated in USD inside the same amount columns | orders | all monetary columns | 677 | 0 | 677 | Move flagged rows to a quarantine file and exclude them from the clean table, so every remaining amount is INR and the contract stays valid. |
| C08 | Distance is stored as buckets, rounded units, free text and blanks | orders | distance_km | 15,791 | 11,905 | 0 | Parse the '<1km' bucket to its midpoint, strip the 'km' suffix from unit values, treat a rounded 0 as sub-kilometre, and leave blanks missing for geometric imputation. |
| C09 | Missing distance values cannot simply be dropped or zero-filled | orders | distance_km, delivery_latitude, delivery_longitude | 3,886 | 3,886 | 0 | Impute from the restaurant and delivery coordinates using the haversine distance scaled by the routing factor (1.30); flag every imputed row. |
| C10 | Durations are stored separately from the timestamps they derive from | orders | preparation_time_min, rider_assignment_wait_min, pickup_wait_min, last_mile_time_min, total_time_min | 204,802 | 204,802 | 0 | Recompute each duration from its timestamps; fall back to the recorded value only where a timestamp is missing; log values that disagree by >0.5 min. |
| C11 | Impossible durations (999-minute preparation, sub-minute last mile) | orders | distance_km, preparation_time_min, rider_assignment_wait_min, pickup_wait_min, last_mile_time_min, total_time_min | 0 | 0 | 0 | Apply physical bounds from config/cleaning.yaml; out-of-range values become missing. |
| C12 | Stage durations do not sum to the reported end-to-end duration | orders | total_time_min, rider_assignment_wait_min, preparation_time_min, pickup_wait_min, last_mile_time_min | 0 | 0 | 0 | Flag rows where the stage sum differs from total_time_min by more than 1.0 min; keep the values for root-cause review. |
| C13 | Enum columns carry case, padding and synonym drift ('completed' vs 'Delivered') | orders | order_status, delivery_mode, payment_method, weather, traffic_density, device_platform | 2,668 | 2,668 | 0 | Map each value onto the contract's declared domain using a case- and whitespace-insensitive lookup; values with no match are kept and counted. |
| C14 | City, restaurant-name and cuisine labels drift in case and padding | zones, restaurants, customers, orders | city, restaurant_name, cuisine | 2 | 2 | 0 | Cities: majority spelling derived from the zone reference table. Names and cuisines: whitespace collapse plus title case. |
| C15 | Ratings contain placeholders ('4 stars', '-', 'N/A') and out-of-range values (0, 6) | orders | customer_rating | 1,305 | 1,305 | 0 | Coerce to numeric, keep values in [1, 5], set everything else to missing and flag it. No imputation. |
| C16 | rider_id is null for orders that were never assigned a rider | orders | rider_id | 1,685 | 0 | 0 | Preserve the null and expose rider_assigned for filtering. |
| C17 | Non-delivered orders without a recorded cancellation reason | orders | cancellation_reason | 0 | 0 | 0 | Fill with the explicit constant 'Unspecified' so the bucket is visible. |
| C18 | Time dimensions and lateness are needed by every downstream analysis | orders | order_date, order_hour, is_late, late_by_min, prep_share_pct, net_food_revenue | 44,323 | 44,323 | 0 | Derive calendar fields from order_placed_at; define lateness as total_time_min > promised_eta_min for delivered orders only; compute stage shares against total_time_min and net food revenue as subtotal - discount. |
| C19 | CSV carries no type information; every column arrives as text | orders | all | 44,323 | 44,323 | 0 | Cast identifiers and labels to string, amounts and durations to float64, counts to nullable Int64, flags to nullable boolean and timestamps to datetime64[ns]. Coercion failures are counted. |

## Justifications and evidence

### C01 — Order identifiers arrive with casing, padding and separator drift

**Strategy:** Strip whitespace, upper-case, collapse internal spaces, then restore the ORD-YYYY-NNNNNN pattern from ORDYYYYNNNNNN.

**Why:** The business key must be canonical before de-duplication and joins; otherwise the same order appears as several entities.

**Before:** 531 non-canonical values; 0 still non-conforming  
**After:** 100% match on ORD-YYYY-NNNNNN

### C02 — The export contains byte-identical duplicate rows

**Strategy:** Drop exact duplicates, keeping the first occurrence.

**Why:** At-least-once delivery in the export job produces exact repeats; every aggregate (orders, revenue, ratings) would otherwise be inflated.

**Before:** 45,900 rows, 130 exact duplicates  
**After:** 45,770 rows, 0 exact duplicates

### C03 — Duplicate order keys reappear with conflicting field values

**Strategy:** Keep the first occurrence per order_id; count conflicting values in the discarded copies so the conflict is visible, not hidden.

**Why:** One row per order is the declared grain. Keeping the first record is the only deterministic rule the source supports.

**Before:** 45,770 rows, 770 duplicate order keys  
**After:** 45,000 rows, 0 duplicate order keys, 582 value conflicts logged

### C04 — order_placed_at mixes four timestamp formats across the export

**Strategy:** Parse each known format explicitly in priority order, then epoch seconds. Unparseable non-empty values become missing and are counted, never guessed.

**Why:** A single generic parser on a mixed column is ambiguous for day/month and silently drops values; explicit formats make the recovery auditable.

**Before:** ISO 31,286, US-legacy 10,373, epoch 1,964, ISO-T 1,377; 0 unparseable  
**After:** 100% datetime64[ns]; 0 unparseable; 10,373 rows flagged timestamp_minute_precision

### C05 — Timestamps violate the order lifecycle (delivery before pickup, completion before acceptance)

**Strategy:** Swap pickup/delivery back when the inverted interval agrees with the recorded last-mile duration within 1 minute; otherwise clear both. Clear any other inverted later timestamp and delivery timestamps on non-delivered rows.

**Why:** A negative duration would corrupt every timing aggregate. Swapping back is only accepted when independent evidence confirms which value is which.

**Before:** 180 swapped pairs, 0 other inversions  
**After:** 180 repaired (179 corroborated by the recorded duration), 0 cleared; 0 inversions

### C06 — Amounts are serialised as currency strings and some are negative

**Strategy:** Strip the currency symbol and thousands separators, coerce to numeric, take the absolute value and flag the row as a refund.

**Why:** Numeric amounts are required for every financial aggregate. A negative value is a refund event, not a negative sale, so the sign is captured in a flag instead of distorting sums.

**Before:** 66,870 currency-symbol cells, 350 negative rows, 0 unparseable  
**After:** 0 unparseable; refunds and quarantine flagged

### C07 — A slice of orders is denominated in USD inside the same amount columns

**Strategy:** Move flagged rows to a quarantine file and exclude them from the clean table, so every remaining amount is INR and the contract stays valid.

**Why:** Converting would require an invented FX rate, and keeping the rows with blank amounts would break the non-null contract on monetary columns. Quarantining preserves them for review without corrupting revenue.

**Before:** 45,000 rows, 677 quarantined  
**After:** 44,323 rows in the clean table; 677 preserved in orders_quarantined.csv

### C08 — Distance is stored as buckets, rounded units, free text and blanks

**Strategy:** Parse the '<1km' bucket to its midpoint, strip the 'km' suffix from unit values, treat a rounded 0 as sub-kilometre, and leave blanks missing for geometric imputation.

**Why:** Distance drives almost every operational conclusion; leaving it as text makes it unusable and treating blanks as zero would flatten those relationships.

**Before:** 1,136 buckets, 10,769 unit strings, 3,886 blanks  
**After:** 40,437 numeric; 3,886 still missing; 11,652 rows flagged distance_approximate

### C09 — Missing distance values cannot simply be dropped or zero-filled

**Strategy:** Impute from the restaurant and delivery coordinates using the haversine distance scaled by the routing factor (1.30); flag every imputed row.

**Why:** A geometric estimate is conditional on the actual trip, unlike a global or zone mean, and the flag lets sensitivity checks exclude imputed rows.

**Before:** 3,886 missing distances  
**After:** 0 missing; 3,886 rows flagged distance_imputed

### C10 — Durations are stored separately from the timestamps they derive from

**Strategy:** Recompute each duration from its timestamps; fall back to the recorded value only where a timestamp is missing; log values that disagree by >0.5 min.

**Why:** Timestamps are the stronger evidence. Keeping the fallback preserves orders whose timestamps were cleared for causality violations.

**Before:** 204,802 durations recomputed, 9,635 disagreed with the recording  
**After:** Durations consistent with timestamps where both exist

### C11 — Impossible durations (999-minute preparation, sub-minute last mile)

**Strategy:** Apply physical bounds from config/cleaning.yaml; out-of-range values become missing.

**Why:** Clipping to the bound would fabricate a plausible value. Missing plus a flag keeps the record honest and lets analysis exclude it.

**Before:** 0 out-of-range values  
**After:** 0 out-of-range; 0 rows flagged duration_outlier

### C12 — Stage durations do not sum to the reported end-to-end duration

**Strategy:** Flag rows where the stage sum differs from total_time_min by more than 1.0 min; keep the values for root-cause review.

**Why:** A mismatch means one of the two sources is wrong. Silently rescaling would hide a pipeline defect.

**Before:** 0 inconsistent rows  
**After:** 0 flagged duration_inconsistent

### C13 — Enum columns carry case, padding and synonym drift ('completed' vs 'Delivered')

**Strategy:** Map each value onto the contract's declared domain using a case- and whitespace-insensitive lookup; values with no match are kept and counted.

**Why:** Analysis groups by these values; 'DELIVERED' and 'Delivered' would become two different outcomes and split every rate computed from them.

**Before:** 15 distinct status values, 2668 drifted cells  
**After:** 5 distinct status values, 0 unresolved

### C14 — City, restaurant-name and cuisine labels drift in case and padding

**Strategy:** Cities: majority spelling derived from the zone reference table. Names and cuisines: whitespace collapse plus title case.

**Why:** Every per-city and per-restaurant comparison groups on these labels; variant spellings split one entity into several.

**Before:** 3 distinct city spellings, 60 restaurant spellings, 2 drifted cells  
**After:** Canonical city vocabulary; one spelling per restaurant

### C15 — Ratings contain placeholders ('4 stars', '-', 'N/A') and out-of-range values (0, 6)

**Strategy:** Coerce to numeric, keep values in [1, 5], set everything else to missing and flag it. No imputation.

**Why:** Rating non-response is behavioural, not random: unhappy customers are less likely to rate. Imputing a mean would bias satisfaction upwards and erase the lateness signal Phase 3 measures.

**Before:** 1,305 invalid ratings, 35,311 present  
**After:** 34,006 valid ratings, 1,305 flagged invalid

### C16 — rider_id is null for orders that were never assigned a rider

**Strategy:** Preserve the null and expose rider_assigned for filtering.

**Why:** This is correct missingness, not an error. Imputing a rider would attribute undelivered orders to a partner who never touched them.

**Before:** 1,685 orders without a rider  
**After:** 1,685 orders flagged rider_assigned=False

### C17 — Non-delivered orders without a recorded cancellation reason

**Strategy:** Fill with the explicit constant 'Unspecified' so the bucket is visible.

**Why:** A dedicated 'Unspecified' category keeps the reason breakdown additive; leaving nulls would silently drop these orders from that view.

**Before:** 0 non-delivered orders with no reason  
**After:** 0 nulls; 0 labelled 'Unspecified'

### C18 — Time dimensions and lateness are needed by every downstream analysis

**Strategy:** Derive calendar fields from order_placed_at; define lateness as total_time_min > promised_eta_min for delivered orders only; compute stage shares against total_time_min and net food revenue as subtotal - discount.

**Why:** One definition, computed once. Lateness is left undefined rather than False for non-delivered orders, because 'not late' would be a claim about an order that never arrived.

**Before:** Derived fields absent  
**After:** 40,304 delivered orders with a lateness verdict; 12,650 late

### C19 — CSV carries no type information; every column arrives as text

**Strategy:** Cast identifiers and labels to string, amounts and durations to float64, counts to nullable Int64, flags to nullable boolean and timestamps to datetime64[ns]. Coercion failures are counted.

**Why:** Downstream code must not depend on pandas dtype inference, which changes with file content and silently produces object columns.

**Before:** All columns inferred as object  
**After:** Typed; 0 failed coercions
