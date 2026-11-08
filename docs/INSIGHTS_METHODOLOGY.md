# Insights Methodology

Phase 4 converts the Phase 3 measurements into six ranked actions and one rejected
hypothesis. Every record is computed by `src/fooddelivery/insights/`; the report renders
the records rather than restating them.

## 1. Inputs and the reconciliation gate

- `data/processed/` — the validated snapshot, read through `read_processed_tables` and
  joined once by `analysis.prep.analysis_frame`.
- `reports/eda/eda_metrics.json` — the published EDA headline metrics.

`insights` recomputes six shared metrics and compares them with the EDA:

| Metric | Source |
| --- | --- |
| `orders`, `delivered_orders` | dataset counts |
| `late_pct` | `performance.lateness_summary` |
| `mean_on_time`, `mean_late`, `mean_diff` | `satisfaction.rating_effect` |

Tolerances are 0.01 for counts and rates and 0.02 for ratings. A mismatch raises
`InsightError` naming the failing metrics and the instruction to re-run `eda`; no
artefacts are written. A missing EDA file raises `FileNotFoundError`. This is what stops
two reports from describing two different snapshots.

## 2. The catalogue

| ID | Insight | Status | Affected orders | Evidence type |
| --- | --- | --- | ---: | --- |
| IN03 | Lateness costs 0.38 stars, concentrated in the worst tail | ranked 1 | 10,676 | rating gap, bootstrap CI, Cohen's d |
| IN02 | The kitchen, not the road, is the largest recoverable delay | ranked 2 | 9,825 | preparation medians and share of late orders |
| IN01 | Lateness is a peak-window problem | ranked 3 | 5,548 | rate contrast with a Wilson interval |
| IN07 | Weather and traffic worsen lateness, but are not the main driver | ranked 4 | 5,240 | condition contrast |
| IN05 | Ten restaurants carry a disproportionate share of late orders | ranked 5 | 4,740 | concentration share and rate contrast |
| IN06 | Rider availability is the largest single reason orders never arrive | ranked 6 | 4,019 | outcome mix and reason share |
| IN04 | Rider supply does not explain zone-level lateness | rejected | 5,720 (context) | Spearman rho and rate contrast |

Ranking rule: actionable insights by affected orders, with excess late minutes breaking
ties. Rejected hypotheses carry rank 0, are excluded from the ranked table and carry no
revenue-exposure figure.

## 3. Cost model

Only quantities the snapshot can measure are priced:

- **Revenue exposed** = affected orders × delivered AOV (₹476.91). It is an upper bound
  on what is at stake if every affected order were lost, not a loss estimate.
- **Excess late minutes** = summed `late_by_min` over the affected late orders. It
  measures delay, not cost.
- **Rating lift available** = the counterfactual mean with late ratings replaced by the
  on-time mean, minus the actual mean. It is a descriptive comparison.

Refunds, churn probability, customer lifetime value and rider cost are excluded. They
would be assumptions about a simulated business, and a reader could not audit them.
Populations overlap — a late peak-window order can also be a late kitchen order — so
revenue exposed must never be summed across insights.

## 4. Confidence

Confidence is a stated heuristic, not a significance test. Each record publishes its
level and the basis behind it; this snapshot yields high and medium only. High levels
rest on large affected populations or interval-backed rates; medium levels rest on
smaller populations, zone aggregates or sampled conditions. A low level is reserved for
populations too small to interpret.

No p-values are reported. The snapshot is a census of a simulated population, and a
significance test would imply a sampling claim that does not exist.

## 5. Rejected hypotheses

A hypothesis that fails is published, not deleted. IN04 tested whether the static
rider-supply index explains zone-level lateness; the rank association is 0.01 and the
below/above-median late rates are 31.2% and 31.5%. Publishing the null prevents a costly
rider reallocation based on an index that did not predict the outcome, and it keeps the
catalogue honest about what was tested.

## 6. Outputs

| Artefact | Path |
| --- | --- |
| Report | `reports/business_insights/insights.md` |
| Machine-readable catalogue and reconciliation | `reports/business_insights/insights.json` |
| One row per insight | `reports/business_insights/insights.csv` |
| Notebook | `notebooks/04_insights.ipynb` |

## 7. What this phase does not claim

- The dataset is simulated; the insights recover the modelled process.
- Recommendations name a metric to move; no effect size is promised because no
  intervention was run.
- Revenue exposed is not lost revenue, and the six exposures are not additive.
- The rider-supply null is evidence against reallocating on that static index, not
  against managing supply with better data.
- Ratings are non-response-prone; unrated orders remain excluded.

## 8. Reproduce

```bash
python -m fooddelivery.cli insights
python -m pytest tests/test_insights.py
python -m pytest --nbmake notebooks/04_insights.ipynb --no-cov
```
