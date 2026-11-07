# EDA Methodology

Phase 3 answers six operational questions from the validated snapshot:

1. **Performance** — where does delivery time go, and how often is the ETA missed?
2. **Time** — when is demand concentrated?
3. **Restaurants** — which kitchens are slow once volume is accounted for?
4. **Geography** — which delivery zones are structurally slow?
5. **Operations** — what happens to the orders that never arrive, and what do weather
   and traffic do to the ones that do?
6. **Satisfaction** — how much rating does lateness cost, and how certain is that?

Every number is produced by a function in `src/fooddelivery/analysis/`. The notebook
orchestrates; it does not compute.

## 1. Inputs

`data/processed/` only — the six tables Phase 2 validated. The fact table is joined once
in `analysis/prep.py` to restaurants, zones, customers, riders and the calendar. No
analysis module re-reads raw data or re-derives a cleaning decision.

## 2. Populations and definitions

| Concept | Definition | Why |
| --- | --- | --- |
| Volume | All placed orders | A cancelled order still consumed kitchen or rider capacity |
| Lateness | `total_time_min > promised_eta_min` on delivered orders | Defined once in the cleaning layer; reused, never recomputed |
| `late_by_min` | Positive overrun; zero when on time | A negative "late by" is not meaningful |
| AOV | Mean `total_amount` over delivered orders | Non-delivered orders are refunded off-platform |
| Stage share | Stage mean ÷ mean `total_time_min` | Stages do not always sum to the total (unmeasured gaps) |
| Low rating | Rating ≤ 2 | A fixed, stated threshold rather than a moving "poor" label |
| Weekend | Saturday or Sunday from `order_placed_at` | Calendar-consistent, not a locale assumption |

Cancelled, rejected, no-rider and failed orders are **kept** in volume counts but
**excluded** from timing, lateness, AOV and satisfaction. They have no arrival, so any
timing aggregate over them would be a fabricated zero.

## 3. Volume guard

Restaurant and zone rankings require at least 100 placed orders (`--min-orders`). Without
it, a restaurant with three orders and one late delivery would top a lateness table at
33%. The guard counts every placed order, not only delivered ones, so a unit with high
cancellation is not silently dropped from the ranking.

## 4. Uncertainty

Descriptive numbers alone invite over-reading, so each comparison carries an interval:

- **Shares** (late rate, coverage): Wilson score interval at 95%, which behaves correctly
  at small counts and near 0% or 100%, unlike the normal approximation.
- **Mean differences** (on-time vs late rating): percentile bootstrap, 1,000 draws with a
  fixed seed (42), so the report is identical on every run.
- **Effect size**: Cohen's d with pooled variance. A rating gap of 0.4 stars is easier to
  judge with d = 0.76 beside it than alone.

No p-values are reported. The snapshot is a census of a simulated population, not a
sample from a real one; a significance test would add false authority.

## 5. Outputs

| Artefact | Path |
| --- | --- |
| Report (headlines, tables, figures, method, limitations) | `reports/eda/eda_report.md` |
| Machine-readable metrics | `reports/eda/eda_metrics.json` |
| 16 analysis tables | `reports/eda/tables/*.csv` |
| 10 figures | `reports/figures/*.png` |

Figures are rendered with the Agg canvas directly (no `pyplot`), at a fixed DPI, with
no timestamps embedded, so re-running the pipeline reproduces the same files.

## 6. What this phase does not claim

- The dataset is simulated. Findings are recoveries of a modelled process.
- Weather and traffic are sampled conditions; their effects are associations inside the
  model, not causal estimates.
- Boundary months can be partial, so first-versus-last month is descriptive.
- Ratings are non-response-prone; unrated orders are not imputed.
- Rider supply is a static zone index, not a time-varying count.

Phase 4 turns these measurements into a small set of ranked, decision-relevant insights;
the EDA deliberately stops at evidence.
