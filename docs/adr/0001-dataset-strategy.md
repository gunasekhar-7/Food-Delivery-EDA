# ADR-0001 — Dataset strategy

**Status:** accepted · **Date:** 2026-11-07 · **Deciders:** project owner, analytics lead (agent)

---

## Context

The project needs order-level food-delivery data covering six analytical dimensions:
business performance, time patterns, restaurant performance, geography, delivery
operations, and customer experience. That requires nine field families in one grain:
order identity and status, event timestamps, restaurant identity, zone and coordinates,
prep/pickup/last-mile durations, money, rating, rider assignment, and calendar context.

Public candidates were evaluated at column level rather than by reputation.

## Options considered

| Option | What it is | Strengths | Fatal / material gaps |
| --- | --- | --- | --- |
| A. Food Delivery Order History (Kaggle, MIT, 21,321 × 29) | Restaurant order history for a mock chain | Restaurant, zone, city, status, pricing, ratings | **Only six "imaginary" restaurants**; 99% delivered / 1% rejected; 7,411 distinct subzones for six restaurants; no pickup/delivery event timestamps, so prep vs last mile cannot be separated |
| B. Zomato Delivery Operations (45,593 × 20) | Real delivery operations export | Real `Time_Ordered` / `Time_Order_picked` / `Time_taken`, coordinates, weather, traffic, festival, vehicle | No order value, no customer rating, no restaurant identity (coordinates only), no cancellations |
| C. Swiggy/Zomato Order Information | Rider-level order timeline | True event timeline incl. cancellation, first/last-mile distance | No money, no ratings, no restaurant/zone names; AGPL licence |
| D. Operations & Customer Analytics (15,000 × 30) | Synthetic, complete on paper | Prep time, delivery time, ratings, order value, cancellations | Explicitly pre-cleaned (`*_cleaned.csv`) — removes the Phase 2 premise; no restaurant/zone entity; synthetic |
| E. Orders & ETA Logistics (50,000) | Synthetic ML dataset | Lifecycle, tier, cuisine, cost breakdown, lateness flag | Engineered for ML targets; no entity detail; almost no messy-data work |
| **F. Documented simulation (chosen)** | Purpose-built generator, calibrated, seeded | Full coverage of all nine field families; exact defect ground truth; deterministic and testable; reproducible offline | Synthetic — findings recover a modelled process, not a real market |

## Decision

Adopt **Option F**, with a real-data benchmark scheduled for Phase 3:

1. Build a seeded simulation of a delivery platform: 45,000 orders over 18 months, 60
   restaurants, 12 zones across 3 cities, 200 riders, 9,000 customers.
2. Inject 12 documented defect classes with an exact audit count per class.
3. Write the ground truth alongside the dirty export so cleaning is measurable.
4. In Phase 3, benchmark the delay structure against the real Zomato operations
   dataset (Option B) through a source adapter, without forking the pipeline
   *(implemented in `src/fooddelivery/benchmark.py` via `python -m fooddelivery.cli benchmark`,
   evaluating 38,964 public rows in `reports/benchmark/zomato_benchmark.md`)*.

## Rationale

- **Coverage.** Only a full-fidelity source supports all six dimensions; every public
  option silently drops at least one, and the "complete" ones are synthetic anyway.
- **Measurable cleaning.** Ground truth plus per-class counts turns Phase 2 from "the
  notebook ran" into "recovery of 10 defect classes was verified row-by-row".
- **Determinism.** Byte-identical rebuilds make CI, reproducibility and the Phase 6 audit
  meaningful rather than aspirational.
- **No external dependency.** The project reproduces with no Kaggle account, so a reviewer
  can run it immediately.

## Consequences

**Positive:** full analytical surface; auditable quality work; fast, offline, deterministic
builds; a schema contract that later real sources can be mapped onto.

**Negative, accepted and disclosed:**

- The dataset is simulated. Absolute levels are assumptions, not measurements.
- The generator encodes causal relationships, so Phase 3 findings are recoveries of the
  modelled structure. This is stated in the README, the data dictionary and
  `DATA_GENERATION.md`, and will be stated in any resume material.
- Assessment of *real* platform behaviour must wait for the Phase 3 benchmark.

## Revisit triggers

1. A public dataset appears with event timestamps, revenue, named restaurants and ratings
   in one grain — switch the primary source via an adapter and re-run.
2. The Phase 3 benchmark shows the simulated delay structure diverges materially from the
   real dataset — recalibrate `config/generation.yaml` and document the change.
3. An interviewer or reviewer requires real-data findings — promote Option B to primary and
   re-scope Phases 3–4 accordingly (revenue and satisfaction dimensions would be dropped).
