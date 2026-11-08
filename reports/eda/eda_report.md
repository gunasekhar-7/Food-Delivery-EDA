# Exploratory Data Analysis

**Generated:** 2026-11-08T16:16:17Z  
**Input:** `data/processed/` (the validated snapshot from Phase 2)

## Dataset

| Property | Value |
| --- | --- |
| Orders | 44323 |
| Delivered | 40304 |
| Delivered Pct | 90.93 |
| Period Start | 2024-01-01 |
| Period End | 2025-06-30 |
| Restaurants | 60 |
| Zones | 12 |
| Customers | 8629 |
| Riders Assigned | 200 |
| Ranking Min Orders | 100 |

## Headline findings

- 31.4% of delivered orders missed the promised ETA (12,650 of 40,304; 95% CI 30.9–31.8%). The median late order arrived 3.9 minutes after the ETA.
- Kitchen preparation accounts for 49.9% of mean total delivery time and the last mile for 36.4%.
- Demand peaks at 20:00 with 4,200 orders (9.5% of the period); 33.3% of orders fall on a weekend.
- Monthly volume moved -7.1% between 2024-01 and 2025-06 (boundary months may be partial).
- On-time deliveries average 4.37 stars versus 4.00 for late ones: a +0.38 gap (Cohen's d 0.76; bootstrap 95% CI +0.36 to +0.39).
- 9.1% of orders did not complete. The most common recorded reason is 'No rider available in zone' (18.3% of non-delivered orders).
- 84.4% of delivered orders were rated; 15.6% carry no rating and remain missing rather than imputed.
- Grand Dhaba has the highest late rate (39.9%) among the 60 restaurants with at least 100 orders.
- Andheri West is the slowest delivery zone (35.8% late).
- The snapshot covers 44,323 orders from 2024-01-01 to 2025-06-30 across 12 zones and 60 restaurants.

## Delivery performance

Of 40,304 delivered orders, 12,650 arrived after the quoted ETA. The median late order was 3.9 minutes over and the 90th percentile 12.3 minutes over.

Actual total time differs from the quote by a median of -3.1 minutes; 50.6% of deliveries land within five minutes of it.

**Delivery stages**

| Stage | Column | Orders | Mean Min | Median Min | P90 Min | Share Of Total Pct |
| --- | --- | --- | --- | --- | --- | --- |
| Preparation | preparation_time_min | 40304 | 17.87 | 17.27 | 27.42 | 49.87 |
| Rider assignment | rider_assignment_wait_min | 40304 | 3.29 | 2.42 | 7.03 | 9.17 |
| Pickup wait | pickup_wait_min | 40304 | 1.63 | 1.60 | 3.02 | 4.56 |
| Last mile | last_mile_time_min | 40304 | 13.04 | 8.20 | 32.69 | 36.39 |

**ETA accuracy**

| Orders | Mean Delta Min | Median Delta Min | P90 Delta Min | Within 5 Min Pct |
| --- | --- | --- | --- | --- |
| 40,304 | -2.33 | -3.07 | 6.32 | 50.58 |

![Delivery performance](../figures/stage_breakdown.png)

![Delivery performance](../figures/lateness_distribution.png)


## Demand and seasonality

Volume peaks at 20:00.

The snapshot spans 18 months; volume moved -7.1% between the first and last month present.

**Busiest hours**

| Order Hour | Orders | Share Pct | Delivered | Late Pct | Aov |
| --- | --- | --- | --- | --- | --- |
| 20 | 4200 | 9.48 | 3837 | 52.18 | 480.04 |
| 21 | 3855 | 8.70 | 3459 | 51.03 | 479.58 |
| 13 | 3845 | 8.67 | 3492 | 40.09 | 470.90 |
| 19 | 3599 | 8.12 | 3307 | 53.86 | 478.49 |
| 14 | 3218 | 7.26 | 2927 | 41.31 | 476.52 |
| 12 | 3210 | 7.24 | 2899 | 40.74 | 482.44 |
| 22 | 2707 | 6.11 | 2461 | 50.47 | 478.13 |
| 18 | 2626 | 5.92 | 2407 | 15.75 | 472.71 |

**Weekday profile**

| Order Day Of Week | Orders | Share Pct | Delivered | Late Pct | Aov |
| --- | --- | --- | --- | --- | --- |
| Monday | 5500 | 12.41 | 5018 | 30.95 | 474.42 |
| Tuesday | 5218 | 11.77 | 4751 | 31.07 | 477.57 |
| Wednesday | 5623 | 12.69 | 5128 | 32.80 | 480.79 |
| Thursday | 6041 | 13.63 | 5463 | 32.05 | 473.36 |
| Friday | 7170 | 16.18 | 6515 | 31.08 | 471.80 |
| Saturday | 7475 | 16.86 | 6823 | 30.65 | 480.30 |
| Sunday | 7296 | 16.46 | 6606 | 31.37 | 479.77 |

**Monthly trend**

| Month Start | Orders | Share Pct | Delivered | Late Pct | Aov |
| --- | --- | --- | --- | --- | --- |
| 2024-01-01 00:00:00 | 2474 | 5.58 | 2268 | 30.78 | 485.02 |
| 2024-02-01 00:00:00 | 2196 | 4.95 | 1973 | 29.40 | 488.95 |
| 2024-03-01 00:00:00 | 2460 | 5.55 | 2226 | 29.56 | 477.64 |
| 2024-04-01 00:00:00 | 2433 | 5.49 | 2205 | 30.48 | 477.02 |
| 2024-05-01 00:00:00 | 2423 | 5.47 | 2204 | 31.22 | 469.81 |
| 2024-06-01 00:00:00 | 2308 | 5.21 | 2095 | 33.79 | 478.92 |
| 2024-07-01 00:00:00 | 2376 | 5.36 | 2178 | 32.64 | 479.95 |
| 2024-08-01 00:00:00 | 2572 | 5.80 | 2325 | 33.81 | 472.94 |
| 2024-09-01 00:00:00 | 2429 | 5.48 | 2214 | 32.84 | 475.13 |
| 2024-10-01 00:00:00 | 2796 | 6.31 | 2581 | 29.56 | 478.85 |
| 2024-11-01 00:00:00 | 2712 | 6.12 | 2484 | 32.05 | 478.27 |
| 2024-12-01 00:00:00 | 2666 | 6.01 | 2423 | 33.10 | 476.03 |
| 2025-01-01 00:00:00 | 2534 | 5.72 | 2294 | 32.17 | 467.37 |
| 2025-02-01 00:00:00 | 2198 | 4.96 | 1988 | 27.11 | 472.30 |
| 2025-03-01 00:00:00 | 2599 | 5.86 | 2343 | 29.66 | 471.83 |
| 2025-04-01 00:00:00 | 2420 | 5.46 | 2194 | 30.72 | 474.06 |
| 2025-05-01 00:00:00 | 2428 | 5.48 | 2218 | 31.51 | 479.65 |
| 2025-06-01 00:00:00 | 2299 | 5.19 | 2091 | 34.24 | 482.05 |

![Demand and seasonality](../figures/demand_by_hour.png)

![Demand and seasonality](../figures/demand_by_weekday.png)

![Demand and seasonality](../figures/monthly_trend.png)

![Demand and seasonality](../figures/lateness_by_hour.png)


## Restaurants and cuisines

60 restaurants meet the ≥100-order volume guard. Rows are ordered by late rate, so a small but reliable sample cannot be hidden by a high-volume average.

**Restaurants by late rate (top 15)**

| Rank | Restaurant Id | Restaurant Name | Cuisine Primary | Orders | Delivered | Late Pct | Median Total Min | Median Prep Min | Median Last Mile Min | Aov | Mean Rating | Rating Coverage Pct | Quality Score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | R055 | Grand Dhaba | Biryani | 157 | 138 | 39.86 | 41.88 | 25.73 | 7.71 | 585.93 | 3.94 | 80.43 | 3.85 |
| 2 | R032 | Tiny Grill | Biryani | 1132 | 1040 | 39.62 | 39.72 | 27.38 | 6.78 | 607.18 | 4.05 | 86.06 | 4.01 |
| 3 | R014 | Copper Kitchen Co. | North Indian | 330 | 306 | 38.56 | 34.85 | 20.81 | 8.56 | 547.11 | 4.24 | 83.66 | 4.17 |
| 4 | R043 | Fresh Express | Biryani | 1154 | 1046 | 38.05 | 38.79 | 26.27 | 6.83 | 592.50 | 4.02 | 85.09 | 3.90 |
| 5 | R040 | Grand Cafe | Biryani | 365 | 330 | 37.58 | 41.52 | 26.95 | 9.14 | 557.86 | 4.28 | 83.64 | 4.52 |
| 6 | R010 | Little Corner | Biryani | 1506 | 1369 | 37.33 | 39.98 | 25.80 | 8.15 | 620.77 | 4.27 | 84.22 | 4.39 |
| 7 | R022 | Daily Express | North Indian | 2127 | 1933 | 36.11 | 37.82 | 24.58 | 7.17 | 546.85 | 4.17 | 86.08 | 4.16 |
| 8 | R058 | Daily Kitchen Co. | Pizza | 328 | 294 | 35.71 | 32.59 | 19.56 | 6.97 | 678.49 | 4.44 | 84.69 | 4.47 |
| 9 | R033 | Coriander Corner | North Indian | 930 | 844 | 35.19 | 37.80 | 23.87 | 8.93 | 477.72 | 4.27 | 85.07 | 4.35 |
| 10 | R013 | Nawabi Corner | North Indian | 851 | 773 | 35.19 | 35.45 | 23.55 | 6.90 | 495.96 | 4.01 | 83.05 | 3.73 |
| 11 | R028 | Bombay Kitchen Co. | Pizza | 1941 | 1765 | 35.01 | 37.12 | 19.53 | 9.40 | 715.47 | 3.94 | 86.63 | 3.73 |
| 12 | R054 | Coastal Cafe | Pizza | 389 | 355 | 34.93 | 30.60 | 18.43 | 6.40 | 648.30 | 4.14 | 84.79 | 3.80 |
| 13 | R027 | Coastal Bistro | Burger | 458 | 405 | 34.81 | 33.23 | 19.97 | 7.57 | 379.86 | 3.86 | 82.47 | 3.38 |
| 14 | R037 | Golden Kitchen Co. | Pizza | 425 | 398 | 34.67 | 33.41 | 20.13 | 7.69 | 642.50 | 4.07 | 88.19 | 3.74 |
| 15 | R025 | Spice Table | North Indian | 748 | 676 | 34.62 | 38.05 | 20.39 | 12.23 | 493.69 | 4.44 | 84.91 | 4.52 |

**Cuisine comparison**

| Cuisine Primary | Orders | Delivered | Late Pct | Median Total Min | Median Prep Min | Median Last Mile Min | Median Distance Km | Aov | Mean Rating | Rating Coverage Pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Biryani | 4314 | 3923 | 38.24 | 39.77 | 26.38 | 7.45 | 1.52 | 603.11 | 4.13 | 84.76 |
| North Indian | 11445 | 10372 | 34.55 | 35.90 | 21.53 | 8.23 | 1.69 | 514.12 | 4.20 | 85.04 |
| Pizza | 6881 | 6259 | 33.20 | 33.67 | 18.80 | 8.55 | 1.78 | 676.74 | 4.14 | 85.17 |
| Chinese | 4360 | 4005 | 30.64 | 30.87 | 17.23 | 7.78 | 1.57 | 475.85 | 4.31 | 83.75 |
| South Indian | 5314 | 4835 | 29.60 | 27.45 | 12.85 | 8.47 | 1.77 | 320.52 | 4.38 | 83.85 |
| Burger | 4850 | 4394 | 27.61 | 27.35 | 12.50 | 8.65 | 1.87 | 374.73 | 4.23 | 84.64 |
| Rolls & Wraps | 3792 | 3427 | 26.03 | 24.93 | 10.88 | 8 | 1.63 | 300.74 | 4.46 | 82.67 |
| Healthy Bowls | 751 | 697 | 25.39 | 25.32 | 11.98 | 7.77 | 1.54 | 505.66 | 4.14 | 82.21 |
| Desserts | 2616 | 2392 | 22.91 | 22.24 | 8.37 | 8.36 | 1.74 | 335.27 | 4.46 | 83.49 |

![Restaurants and cuisines](../figures/restaurant_lateness.png)


## Delivery geography

12 delivery zones meet the ≥100-order volume guard. Lateness is attributed to the customer's zone, not the restaurant's.

**Zones by late rate**

| Rank | Zone Id | Zone Name | City | Zone Type | Rider Supply Index | Demand Weight | Orders | Delivered | Late Pct | Median Total Min | Median Last Mile Min | Median Distance Km | Aov | Mean Rating |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Z05 | Andheri West | Mumbai | mixed | 1 | 1.35 | 4372 | 3979 | 35.79 | 38.35 | 7.58 | 1.52 | 554.67 | 4.22 |
| 2 | Z08 | Thane West | Mumbai | residential | 0.75 | 0.90 | 2928 | 2661 | 35.74 | 36.37 | 6.70 | 1.25 | 533.81 | 4.16 |
| 3 | Z06 | Powai | Mumbai | residential | 0.90 | 0.95 | 3230 | 2940 | 35.10 | 61.79 | 39.21 | 10.20 | 513.00 | 4.05 |
| 4 | Z02 | Sector 18 Noida | Delhi NCR | commercial | 1.05 | 1.15 | 3900 | 3523 | 32.90 | 31.75 | 7.08 | 1.40 | 481.74 | 4.22 |
| 5 | Z04 | Gurugram Sector 29 | Delhi NCR | commercial | 1.10 | 1.20 | 3696 | 3368 | 31.71 | 31.83 | 7.56 | 1.49 | 453.38 | 4.16 |
| 6 | Z07 | Bandra East | Mumbai | commercial | 0.85 | 1.10 | 3756 | 3416 | 30.83 | 29.28 | 7.30 | 1.41 | 496.82 | 4.24 |
| 7 | Z09 | Koramangala | Bengaluru | commercial | 1.15 | 1.40 | 4490 | 4082 | 30.60 | 33.17 | 9.88 | 2 | 472.36 | 4.31 |
| 8 | Z01 | Saket | Delhi NCR | mixed | 0.95 | 1.30 | 4348 | 3970 | 30.45 | 32.87 | 9.10 | 2.00 | 481.19 | 4.28 |
| 9 | Z12 | Whitefield | Bengaluru | residential | 0.85 | 1 | 3300 | 3018 | 29.79 | 28.18 | 7.97 | 1.65 | 505.00 | 4.30 |
| 10 | Z11 | Indiranagar | Bengaluru | mixed | 1 | 1.20 | 4099 | 3745 | 29.48 | 28.45 | 7.32 | 1.41 | 460.82 | 4.34 |
| 11 | Z10 | HSR Layout | Bengaluru | residential | 1.05 | 1.10 | 3658 | 3303 | 28.04 | 29.07 | 10.63 | 2.18 | 387.00 | 4.32 |
| 12 | Z03 | Indirapuram | Delhi NCR | residential | 0.80 | 0.85 | 2546 | 2299 | 25.05 | 23.38 | 8.13 | 1.69 | 346.96 | 4.45 |

**Cities**

| City | Orders | Delivered | Late Pct | Median Total Min | Median Prep Min | Median Last Mile Min | Median Distance Km | Aov | Mean Rating | Rating Coverage Pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mumbai | 14286 | 12996 | 34.32 | 36.12 | 20.27 | 7.95 | 1.61 | 525.77 | 4.18 | 84.78 |
| Delhi NCR | 14490 | 13160 | 30.49 | 30.82 | 17.47 | 7.95 | 1.63 | 450.77 | 4.26 | 84.49 |
| Bengaluru | 15547 | 14148 | 29.53 | 29.88 | 14.70 | 8.72 | 1.84 | 456.34 | 4.32 | 83.89 |

**Zone types**

| Zone Type | Orders | Delivered | Late Pct | Median Total Min | Median Prep Min | Median Last Mile Min | Median Distance Km | Aov | Mean Rating | Rating Coverage Pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mixed | 12819 | 11694 | 31.96 | 33.37 | 19.07 | 7.97 | 1.65 | 499.67 | 4.28 | 84.49 |
| commercial | 15842 | 14389 | 31.48 | 31.52 | 17.68 | 7.82 | 1.58 | 476.02 | 4.24 | 84.68 |
| residential | 15662 | 14221 | 30.83 | 31.20 | 15.08 | 8.90 | 1.89 | 459.09 | 4.25 | 83.97 |

![Delivery geography](../figures/zone_lateness.png)


## Operations

9.1% of orders never reached the customer. Cancelled and rejected orders keep their financial fields in the snapshot because the charge and refund happen off-platform.

**Order outcomes**

| Order Status | Orders | Share Pct |
| --- | --- | --- |
| Delivered | 40304 | 90.93 |
| Cancelled by Customer | 1870 | 4.22 |
| Rejected | 1243 | 2.80 |
| No Rider Found | 737 | 1.66 |
| Failed | 169 | 0.38 |

**Cancellation and failure reasons**

| Reason | Orders | Share Pct |
| --- | --- | --- |
| No rider available in zone | 737 | 18.34 |
| Found alternative | 507 | 12.62 |
| Longer than expected wait | 462 | 11.50 |
| Incorrect address | 456 | 11.35 |
| Restaurant at capacity | 449 | 11.17 |
| Changed mind | 445 | 11.07 |
| Item out of stock | 407 | 10.13 |
| Restaurant closed early | 387 | 9.63 |
| Payment failure | 90 | 2.24 |
| Address unreachable | 79 | 1.97 |

**Weather**

| Weather | Orders | Delivered | Late Pct | Median Total Min | Median Prep Min | Median Last Mile Min | Median Distance Km | Aov | Mean Rating | Rating Coverage Pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Heavy Rain | 1193 | 1091 | 46.56 | 32.82 | 16.62 | 9.68 | 1.63 | 460.76 | 4.16 | 84.78 |
| Fog | 1881 | 1705 | 39.30 | 32.77 | 16.68 | 9.55 | 1.75 | 477.09 | 4.20 | 84.93 |
| Light Rain | 5528 | 5023 | 37.81 | 32.67 | 17.13 | 9.02 | 1.68 | 477.29 | 4.23 | 84.23 |
| Clear | 24354 | 22165 | 29.52 | 31.75 | 17.35 | 7.95 | 1.70 | 477.86 | 4.26 | 84.54 |
| Cloudy | 11367 | 10320 | 29.36 | 31.73 | 17.33 | 8.05 | 1.69 | 476.35 | 4.26 | 83.95 |

**Traffic**

| Traffic Density | Orders | Delivered | Late Pct | Median Total Min | Median Prep Min | Median Last Mile Min | Median Distance Km | Aov | Mean Rating | Rating Coverage Pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Jam | 5544 | 5083 | 55.34 | 34.83 | 17.57 | 10.98 | 1.69 | 474.66 | 4.11 | 83.83 |
| High | 12778 | 11629 | 39.46 | 33.30 | 17.47 | 9.32 | 1.70 | 475.39 | 4.22 | 84.19 |
| Medium | 16483 | 14930 | 24.53 | 31.12 | 17.17 | 7.65 | 1.69 | 475.74 | 4.30 | 84.72 |
| Low | 9518 | 8662 | 18.31 | 29.95 | 17.03 | 6.75 | 1.69 | 482.27 | 4.31 | 84.33 |

![Operations](../figures/outcomes.png)


## Customer satisfaction

84.4% of delivered orders carry a rating. Mean rating is 4.25; 0.2% score 2 stars or fewer.

On-time mean 4.37 vs late mean 4.00, a +0.38 gap with a bootstrap 95% CI of +0.36 to +0.39.

**Rating by lateness band**

| Band | Orders | Mean Rating | Low Rating Pct | Median Late Min |
| --- | --- | --- | --- | --- |
| On time | 23330 | 4.37 | 0 | 0 |
| 1-10 min late | 9050 | 4.11 | 0 | 3.12 |
| 11-20 min late | 1339 | 3.49 | 0.22 | 13.02 |
| 21-30 min late | 230 | 2.85 | 11.74 | 23.22 |
| 30+ min late | 57 | 2.16 | 56.14 | 34.50 |

**On-time vs late rating gap**

| Rated Orders | On Time Orders | Late Orders | Mean On Time | Mean Late | Mean Diff | Diff Ci Low | Diff Ci High | Cohens D |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 34,006 | 23,330 | 10,676 | 4.37 | 4 | 0.38 | 0.36 | 0.39 | 0.76 |

![Customer satisfaction](../figures/satisfaction_bands.png)

## Method and definitions

- **Population.** Volume counts every placed order, including orders that were cancelled after they consumed capacity. Timing and lateness metrics use delivered orders only: a cancelled order has no arrival to be late for.
- **Lateness.** `total_time_min > promised_eta_min`, computed once by the cleaning layer and reused here. `late_by_min` is the positive overrun; on-time orders are zero, never negative.
- **AOV.** Mean `total_amount` over delivered orders, because non-delivered orders are refunded off-platform and would understate the basket.
- **Uncertainty.** Shares carry Wilson score intervals; mean differences carry percentile bootstrap intervals (1,000 draws, fixed seed). Cohen's d is the pooled-variance standardised difference between the two groups.
- **Volume guard.** Restaurant and zone rankings include only units with at least the configured minimum number of orders, so a three-order unit cannot top a lateness table.

## Limitations

- The dataset is simulated. These are recoveries of a modelled process, not claims about a real market.
- Lateness is measured against the quoted ETA, which the generator pads by design; absolute late rates therefore reflect that modelling assumption.
- Ratings are non-response-prone: a material share of delivered orders is unrated, and unrated orders need not be a random sample of experience.
- Weather and traffic are sampled conditions, not measured ones. Their effects are associations inside the model, not causal estimates.
- Boundary months can be partial, so first-versus-last-month comparisons are descriptive rather than growth rates.
- Rider supply is a static zone index, not a time-varying rider count.
