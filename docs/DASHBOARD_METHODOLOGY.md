# Dashboard Methodology

Phase 5 adds a Streamlit dashboard over `data/processed/` and the published Phase 3
and Phase 4 artefacts. It is a presentation layer: every displayed metric is recomputed
from the snapshot, and the EDA and insight JSON files are read only when they exist.

## 1. Run it

```bash
python -m fooddelivery.cli dashboard
# http://localhost:8501
```

Options: `--port`, `--address`, `--processed-dir`, `--eda-metrics`, `--insights`.
The app can also be started directly with
`streamlit run src/fooddelivery/visualization/app.py`.

## 2. Structure

| Module | Responsibility |
| --- | --- |
| `visualization/data.py` | Load and join the snapshot; filters; KPI, hourly, outcome and insight transforms; formatting |
| `visualization/charts.py` | Altair chart builders, pure functions |
| `visualization/app.py` | Layout, sidebar filters, tabs and insight detail |
| `visualization/launch.py` | Subprocess command and path overrides for the CLI |

## 3. Inputs and missing artefacts

- The processed snapshot is required. An empty snapshot produces an actionable error.
- EDA metrics are optional: without them the stage-mix chart is replaced by a notice.
- The insight catalogue is optional: without it the Insights tab explains how to generate it.

No page crashes because an optional report is absent.

## 4. Filters and denominators

The sidebar filters by date range, city, zone and the ranking volume guard.

- **Orders** count every placed order, including cancellations and failures.
- **Lateness, timing, AOV and ratings** use delivered orders only.
- **Zone and restaurant rankings** apply the same 100-order guard as the EDA.
- Filters are applied to one loaded frame; every chart and table uses that filtered frame.

## 5. Insights view

The Insights tab shows the ranked table and a selector with the finding, evidence,
affected population, cost, recommendation and caveats. The rejected hypothesis is shown
separately with no revenue figure. A badge reports how many insight metrics reconcile
with the published EDA snapshot.

## 6. Reproducibility and tests

- `st.cache_data` caches only the snapshot load, keyed by the three input paths.
- `tests/test_dashboard.py` covers 16 cases: KPI denominators, filters, hourly profile,
  outcome mix, volume guard, insight flattening, reconciliation, formatting, artefact
  loading, chart construction, the launch command and environment, a Streamlit `AppTest`
  render of the real app against temporary fixture Parquet data, and an in-process render
  that exposes the app's lines to `pytest-cov`.
- Both renders run in CI with the rest of `pytest`, before dataset generation, so the
  dashboard cannot silently stop executing; the app is measured at 91% line coverage.

## 7. Path overrides

`FOODDELIVERY_DASHBOARD_PROCESSED`, `FOODDELIVERY_DASHBOARD_EDA` and
`FOODDELIVERY_DASHBOARD_INSIGHTS` point the app at non-default paths. The CLI sets them
for the subprocess; the render test uses them to point the app at a fixture snapshot.

## 8. What it does not claim

- It is not a real-time monitor: there is no streaming source and no refresh beyond the
  snapshot on disk.
- It does not re-clean data or re-run the EDA or insights; it reads what those stages published.
- Filtered KPI values are descriptive subsets, not causal estimates.
