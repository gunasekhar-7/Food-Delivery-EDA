# Business Insights

**Generated:** 2026-11-12T08:21:16Z  
**Input:** `data/processed/` and `C:/Projects/data science/Food Delivery EDA/reports/eda/eda_metrics.json`  
**Snapshot:** 44,323 orders, 40,304 delivered

## Executive summary

6 ranked insights and 1 tested hypothesis that did not hold. Ranked insights are ordered by the number of affected orders; revenue exposed is an upper bound, not a loss forecast. The definitions follow the table.

| Rank | Insight | Affected orders | Revenue exposed (₹) | Confidence |
| --- | --- | --- | --- | --- |
| 1 | Lateness costs 0.38 stars, concentrated in the worst tail | 10,676 | 5,091,491 | High |
| 2 | The kitchen, not the road, is the largest recoverable delay | 9,825 | 4,685,641 | High |
| 3 | Lateness is a peak-window problem, not a platform-wide one | 5,548 | 2,645,897 | High |
| 4 | Weather and traffic worsen lateness, but are not the main driver | 5,240 | 2,499,008 | Medium |
| 5 | Ten restaurants carry a disproportionate share of late orders | 4,740 | 2,260,553 | High |
| 6 | Rider availability is the largest single reason orders never arrive | 4,019 | 1,916,701 | High |

## How to read the cost numbers

- **Revenue exposed** = affected orders × delivered AOV. It is an upper bound on what is at stake if every affected order were lost, not a loss estimate.
- **Excess late minutes** = the summed overrun (`late_by_min`) of the affected late orders. It measures delay, not cost.
- **Rating lift available** = the counterfactual mean rating if late orders had rated like on-time orders, minus the actual mean. It is a descriptive comparison.
- **Not included:** refunds, churn probability, customer lifetime value and rider cost. Those would be assumptions about a simulated business and could not be audited.

## 1. Lateness costs 0.38 stars, concentrated in the worst tail

**Finding.** On-time deliveries average 4.37 stars and late ones 4.00: a 0.38-star gap (Cohen's d 0.76). If late orders rated like on-time orders, the overall mean would be 4.37 instead of 4.25.

**Evidence.**
- Rated late orders: 10,676; mean 4.00 vs 4.37 on time.
- Gap 0.38 stars (bootstrap 95% CI 0.36 to 0.39; Cohen's d 0.76).
- The 30+ minute late band averages 2.16 stars across 57 rated orders.

**Affected population.** 10,676 orders — rated late deliveries.

**Cost.**

| Measure | Value |
| --- | --- |
| Rating lift available (stars) | +0.12 stars |
| Revenue exposed (₹) | ₹5,091,491 |

**Recommendation.** Protect the ETA for restaurants with high ratings, and use service recovery on the 30+ minute tail. Track the on-time/late rating gap and the tail band's mean rating after the change.

**Confidence.** High — 10,676 rated late orders; the interval is bootstrapped.

**Caveats.**
- Ratings are non-response-prone; unrated orders are excluded, not imputed.
- The counterfactual replaces late ratings with the on-time mean; it is a descriptive comparison, not a causal forecast.

## 2. The kitchen, not the road, is the largest recoverable delay

**Finding.** Late orders spend a median 22.4 minutes in the kitchen versus 15.7 for on-time orders, and 77.7% of late orders exceed the on-time median preparation time.

**Evidence.**
- Late-order preparation median 22.4 min vs 15.7 min on time (delta 6.7 min).
- Preparation is a median 55.7% of total time on late orders.
- 9,825 late orders (77.7% of late orders) took longer to prepare than the median on-time order.

**Affected population.** 9,825 orders — late orders whose preparation exceeded the on-time median.

**Cost.**

| Measure | Value |
| --- | --- |
| Revenue exposed (₹) | ₹4,685,641 |
| Excess late minutes | 57,887 min |

**Recommendation.** Publish a preparation-time SLA per restaurant and throttle long menus when the kitchen queue exceeds it. Measure the share of late orders above the on-time preparation median before and after.

**Confidence.** High — 9,825 affected orders; the threshold is the on-time median.

**Caveats.**
- The threshold is the on-time median preparation time of this snapshot; it is a comparison rule, not an industry benchmark.

## 3. Lateness is a peak-window problem, not a platform-wide one

**Finding.** Orders placed between 19:00 and 21:59 are late at 52.3%, against 23.9% outside the window. The same system is reliable off-peak and unreliable when demand is highest.

**Evidence.**
- 11,654 orders (26.3% of the snapshot) were placed in the window.
- Late rate 52.3% (95% CI 51.4–53.3%) versus 23.9% outside it.
- The window holds 5,548 late orders, 43.9% of all late orders.

**Affected population.** 5,548 orders — late orders placed 19:00–21:59.

**Cost.**

| Measure | Value |
| --- | --- |
| Revenue exposed (₹) | ₹2,645,897 |
| Excess late minutes | 32,919 min |

**Recommendation.** Quote a peak-window ETA floor and schedule the rider pool against the 19:00–22:00 window. Track the window's late rate and its share of total late orders after the change.

**Confidence.** High — 5,548 affected orders with a Wilson interval on the rate.

**Caveats.**
- The window is a fixed 19:00–21:59 definition; a different cutoff moves the count, not the direction.

## 4. Weather and traffic worsen lateness, but are not the main driver

**Finding.** Rain, heavy rain, fog or jam conditions are late at 43.9% versus 26.1% otherwise; jam alone is 55.3% against 18.3% in low traffic.

**Evidence.**
- 11,936 delivered orders (29.6%) faced bad weather or jam conditions; late rate 43.9% vs 26.1%.
- Jam conditions: 55.3% late on 5,083 orders; low traffic 18.3% on 8,662.
- 5,240 late orders fall under bad weather or jam.

**Affected population.** 5,240 orders — late orders under bad weather or jam conditions.

**Cost.**

| Measure | Value |
| --- | --- |
| Revenue exposed (₹) | ₹2,499,008 |
| Excess late minutes | 35,028 min |

**Recommendation.** Apply a condition-specific ETA uplift during rain and jam, and measure the late-rate gap between bad and clear conditions afterwards.

**Confidence.** Medium — Conditions are sampled, so the contrast is an association inside the model.

**Caveats.**
- Weather and traffic are simulated conditions, not measured ones.
- Bad-weather and jam orders overlap; the affected count is not the sum of both.

## 5. Ten restaurants carry a disproportionate share of late orders

**Finding.** The ten largest late-order contributors account for 37.5% of all late orders (4,740 of 12,650); their late rate is 34.6% versus 29.7% elsewhere. The largest are Daily Express, Bombay Kitchen Co., Blue Kitchen.

**Evidence.**
- 4,740 late orders (37.5% of all late orders) came from 10 restaurants out of 60 ranked.
- Late rate at those restaurants 34.6% vs 29.7% at the rest.
- Top contributors: Daily Express, Bombay Kitchen Co., Blue Kitchen.

**Affected population.** 4,740 orders — late orders from the ten largest contributors.

**Cost.**

| Measure | Value |
| --- | --- |
| Revenue exposed (₹) | ₹2,260,553 |
| Excess late minutes | 29,894 min |

**Recommendation.** Target the ten largest late-order contributors with kitchen-side fixes first; they offer the largest reduction per unit of operational effort. Re-rank after each intervention so the list does not become stale.

**Confidence.** High — 4,740 affected late orders across a stable top-10 list.

**Caveats.**
- The list is ranked by late-order count, not by late rate; a high-volume restaurant can appear for size rather than poor performance.

## 6. Rider availability is the largest single reason orders never arrive

**Finding.** 9.1% of orders never reached the customer. The largest recorded reason is 'No rider available in zone' (18.3% of non-delivered orders); rider-availability reasons together account for 18.3%.

**Evidence.**
- 4,019 of 44,323 orders (9.1%) did not complete.
- Largest reason: 'No rider available in zone' at 18.3% of non-delivered orders.
- Rider-availability reasons: 18.3% of non-delivered orders.

**Affected population.** 4,019 orders — orders that never reached the customer.

**Cost.**

| Measure | Value |
| --- | --- |
| Revenue exposed (₹) | ₹1,916,701 |

**Recommendation.** Check rider availability before accepting an order in below-median-supply zones, and measure the no-rider share of non-delivery after the change.

**Confidence.** High — 4,019 non-delivered orders with recorded reasons.

**Caveats.**
- Reasons are recorded at a single point in time; the mix may reflect recording practice as well as operational reality.

## Hypotheses that did not hold

A negative result is published because it prevents a costly reallocation. These are not ranked and carry no revenue-exposure figure.

### Rider supply does not explain zone-level lateness

**Finding.** Across 12 zones the static rider-supply index has no rank association with the late rate (rho = 0.01). Below-median-supply zones are late at 31.2% versus 31.5% elsewhere, a 0.2-point difference. The slowest zone, Andheri West, is late 35.8% of the time. This evidence does not support reallocating riders on the supply index alone.

**Evidence.**
- Rank association rho = 0.01 across 12 zones; zero means no monotonic relationship.
- Below-median supply: 31.2% late on 18,304 delivered orders.
- Above-median supply: 31.5% late on 22,000 delivered orders. Slowest zone: Andheri West at 35.8%.

**What it means.** Do not rebalance riders on this index alone. Test distance, restaurant mix and preparation time as zone-level explanations before changing allocation.

**Confidence.** Medium — 12 zones: a null rank association, with the rate contrast resting on 40,304 delivered orders.

**Caveats.**
- Rider supply is a static zone index, not a time-varying rider count.
- Zone-level association is ecological and a null result can reflect how the simulation assigned supply as well as the absence of an effect.

## Reconciliation with the EDA

Insight metrics are recomputed from the processed snapshot and must match the published EDA metrics. A mismatch aborts the run rather than publishing two versions of the same number.

| Metric | EDA | Insights | Match |
| --- | --- | --- | --- |
| orders | 44323 | 44323 | yes |
| delivered_orders | 40304 | 40304 | yes |
| late_pct | 31.39 | 31.39 | yes |
| mean_on_time | 4.37 | 4.37 | yes |
| mean_late | 4.0 | 4.0 | yes |
| mean_diff | 0.38 | 0.38 | yes |

## Method and limitations

- Every insight is computed by a function in `src/fooddelivery/insights/catalog.py`; the report only formats the records.
- Rankings are ordered by affected orders, with excess late minutes breaking ties. The rule is stated so a reader can re-rank if their priority differs.
- Confidence is a sample-size heuristic with its basis stated per insight, not a statistical significance claim.
- The dataset is simulated. These are recoveries of a modelled process, and the weather, traffic and rider-supply variables are sampled conditions.
- Recommendations name the metric they should move. No effect size is promised, because that would require an intervention this project has not run.
