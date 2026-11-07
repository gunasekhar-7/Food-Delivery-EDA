# Data Generation

**Classification:** simulated data · **Generator:** `src/fooddelivery/generation/` ·
**Parameters:** [`config/generation.yaml`](../config/generation.yaml) · **Seed:** 42

---

## 1. Why the data is simulated

Before building anything, public candidates were evaluated at column level against the
field families the project needs. The finding is recorded in
[`adr/0001-dataset-strategy.md`](adr/0001-dataset-strategy.md), but in short:

- The complete-looking datasets (order history, ETA logistics, operations & customer
  analytics) are **synthetic already**, and the most complete one contains only six
  "imaginary" restaurants with 99% delivered orders — no usable restaurant or
  cancellation analysis.
- The genuinely real datasets (e.g. the 45,593-row Zomato operations export) have real
  timestamps and conditions but **no revenue, no customer satisfaction, no named
  restaurants** and no cancellations.

No public dataset supports all six analytical dimensions simultaneously. Simulating a
complete, documented platform is therefore the honest option — provided the simulation is
declared and its assumptions are inspectable, which is what this document is for.

**What this means for findings:** the model encodes a causal structure. Phase 3 recovers
that structure. A finding such as "lateness reduces ratings" is a *validation that the
pipeline detects the modelled effect*, not a discovery about a real market. Later phases
will benchmark the delay structure against the real Zomato dataset.

## 2. Generative process

Order generation is sequential and reproducible:

1. **Demand timing.** A date is drawn with weights `day_of_week × month × festival_boost ×
   payday_boost`. An hour is drawn from a 24-value weekday or weekend curve, then minutes
   and seconds uniformly. This produces the lunch (12–14) and dinner (19–22) peaks.
2. **Customer.** Drawn with a log-normal activity weight, so a minority of customers order
   repeatedly (realistic repeat behaviour).
3. **Restaurant.** Within the customer's city, restaurants are weighted by
   `capacity × quality × popularity × exp(−zone_distance / 4 km) × (1 + 1.5 × same_zone)`.
   The distance decay is what keeps trips realistic: a median of 1.7 km rather than 9 km.
4. **Rider.** Drawn from the customer's city, weighted 1.0 for active riders and 0.15 for
   inactive ones.
5. **Outcome.** A single uniform draw partitions orders into delivered / rejected /
   cancelled by customer / no rider found / failed, using the configured rates.
6. **Kitchen time.** `base_prep × kitchen_load × (1 + 0.055 × (items − 1)) × log-normal noise`,
   clipped to 4–75 minutes. `kitchen_load` is 1.30 at meal peaks, 1.00 in shoulder hours,
   0.90 off-peak.
7. **Dispatch and last mile.** Assignment wait is exponential (heavier at peak); pickup
   wait is normal around 1.6 min; last mile is
   `distance × 3.6 min/km × traffic × weather + 1.4 min + noise`.
8. **ETA.** A *padded estimate* computed from baseline prep and distance, multiplied by
   1.12 — deliberately not the oracle value, so lateness is a genuine outcome (30.8%).
9. **Rating.** A latent score `4.62 − 0.050 × late_minutes − 0.0045 × total_time −
   0.008 × prep + 0.5 × (quality − 4.05) + noise(σ=0.42)`, rounded to half stars and
   clipped to 1–5. Ratings are missing for ~12% of delivered orders.
10. **Money.** `subtotal = items × cuisine_price × city_price_index × noise`; then
    packaging, delivery fee (waived for many subscribers), promo discount, 5% tax, and
    `total = subtotal + packaging + fee + tax − discount` (exact tie-out).

## 3. Parameter summary

| Block | Key values | Rationale |
| --- | --- | --- |
| Volume | 45,000 orders · 60 restaurants · 200 riders · 9,000 customers | Stable segment statistics without a slow build |
| Period | 2024-01-01 → 2025-06-30 | Two festival seasons, full weekday/weekend coverage |
| Markets | Delhi NCR 40%, Mumbai 34%, Bengaluru 26% · 4 zones each | Multi-city comparison at zone level |
| Demand | meal peaks 1.85–2.05× baseline; Fri–Sun 1.18–1.25× | Typical urban ordering rhythm |
| Operations | 3.6 min/km, road factor 1.30, traffic 0.85–1.55×, weather 1.00–1.35× | Urban two-wheeler speeds with congestion and monsoon effects |
| Outcomes | 2.8% rejected · 4.2% customer-cancelled · 1.6% no rider · 0.4% failed | ~91% completion, which leaves 4,067 non-delivered orders to analyse |
| Rating | base 4.62, late penalty 0.05/min | Skewed-high distribution with a measurable lateness gradient |
| Money | cuisine base ₹130–310/item, 5% tax, 35% promo incidence | AOV lands at ₹476.70 |

### Calibration caveat

These numbers are **assumptions informed by typical published ranges** for Indian
food-delivery operations (trip distance, kitchen time, lateness, basket size). They were
**not fitted to a named dataset**, and this document does not claim they are measured.
If the real Zomato benchmark is used in Phase 3, the delay structure will be compared
against it and any material divergence reported.

## 4. Defect catalogue

Injected by `src/fooddelivery/generation/issues.py`, recorded to
`data/reference/defect_manifest.csv` with exact counts.

| ID | Defect | Rows | Columns | Documented cleaning strategy | Recoverable |
| --- | --- | ---: | --- | --- | --- |
| DQ01 | Exact duplicate rows | 540 | all | Drop exact duplicates after key normalisation; keep earliest | yes |
| DQ02 | Near-duplicates with conflicting total | 360 | `order_id`, `total_amount` | Keep one row per normalised ID, log conflicting fields | yes |
| DQ03 | Order-ID case / padding / separator drift | 872 | `order_id` | Upper-case, strip, restore `ORD-YYYY-NNNNNN` | yes |
| DQ04 | Mixed timestamp formats | 17,098 | `order_placed_at` | Parse each known format explicitly; no silent coercion | yes |
| DQ05 | Causality violations (delivery before pickup) | 180 | `picked_up_at`, `delivered_at` | Flag impossible intervals, null derived durations | yes |
| DQ06 | Junk ratings | 1,607 | `customer_rating` | Coerce numeric, keep 1–5, rest → missing | yes |
| DQ07 | Money as `₹1,234.50`, some negative | 11,352 | 6 amount columns | Strip symbols/separators; negatives → refunds | yes |
| DQ08 | Categorical vocabulary drift | 2,763 | `order_status`, `restaurant_name`, `city` | Canonical mapping per column | yes |
| DQ09 | Unstructured distances | 16,113 | `distance_km` | Parse buckets and units; blank → missing | yes |
| DQ10 | Impossible durations | 230 | prep / last-mile / total | Physical bounds and cross-field checks | yes |
| DQ11 | Legitimately missing rider | 1,708 | `rider_id` | **Preserve** — correct missingness | no |
| DQ12 | Foreign-currency slice | 688 | 6 amount columns | **Quarantine** — no invented FX rate | no |

`recoverable: false` is deliberate. DQ11 must not be imputed, and DQ12 must not be
converted at an assumed exchange rate; both are excluded from the relevant KPIs and
reported instead.

## 5. Determinism and regeneration

```bash
python -m fooddelivery.cli generate --seed 42     # byte-identical output for a fixed config
python -m fooddelivery.cli verify                # SHA-256 against MANIFEST.json
```

Determinism comes from `numpy.random.SeedSequence(seed).spawn(5)`: one independent stream
each for restaurants, riders, customers, orders and defects, so adding a draw in one stage
cannot silently shift another. Two runs at any size produce identical files — asserted by
`tests/test_generation.py::test_generation_is_deterministic`.

The audit manifest in `data/raw/MANIFEST.json` records the seed, generator version,
row counts, byte sizes and SHA-256 for every file, plus every defect volume.

## 6. Extending to real data

The pipeline is designed for a second source. Add an adapter in
`src/fooddelivery/ingestion/adapters.py` mapping the source's columns to the canonical
names in `config/schema.yaml`; cleaning, validation, analysis and the dashboard then work
unchanged. This is how the real Zomato dataset will be used as a benchmark in Phase 3
without forking the codebase.
