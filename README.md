# Food Delivery Analytics & Operational Intelligence

An end-to-end analytics platform that turns raw, messy food-delivery order data into a
validated warehouse, evidence-based business insights and an interactive dashboard.

**Status: Phase 6 of 6 complete** — project foundation, dataset engineering, a measured
cleaning pipeline (raw → validated warehouse), an evidence-based EDA, a ranked insight
catalogue that reconciles with it, a Streamlit dashboard over the same snapshot, and
hardened operations: staged backfills, failure-injection drills and a documentation audit.

> ### Data disclosure
> The dataset in this repository is **simulated**. It is produced by this project's own
> documented simulation model (`src/fooddelivery/generation/`, `config/generation.yaml`)
> and does not describe any real company, restaurant, courier or customer. This is a
> deliberate, disclosed choice: no public food-delivery dataset contains event-level
> operational timestamps, financials, named restaurants and customer satisfaction
> together. See [`docs/adr/0001-dataset-strategy.md`](docs/adr/0001-dataset-strategy.md)
> for the evaluation that led here and
> [`docs/DATA_GENERATION.md`](docs/DATA_GENERATION.md) for the model itself.
>
> Findings produced from the synthetic tables are recoveries of a modelled process, not
> claims about a real market. To ground the delay model in real data without dropping the
> missing fields, `python -m fooddelivery.cli benchmark` also benchmarks the delay structure
> against the real **38,964-row Zomato Delivery Operations** public dataset (`reports/benchmark/zomato_benchmark.md`).

---

## The business problem

Food-delivery platforms generate enormous transactional and operational data, but
inconsistent formats, duplicate exports, missing records, invalid timestamps and
inaccurate delivery information make that data unreliable for decisions. This project
builds the pipeline that makes the data trustworthy first, and only then answers
operational questions:

- When is demand concentrated, and where is capacity short?
- Which restaurants create delays, and which zones are structurally slow?
- How much of a late order is kitchen time versus last-mile time?
- Do late deliveries actually cost customer satisfaction, and by how much?
- What do cancellations and failures have in common?

## Dataset at a glance

| Property | Value |
| --- | --- |
| Grain | 1 row per order |
| Orders | 45,000 true orders → 45,900 raw rows after 900 injected duplicates |
| Period | 2024-01-01 → 2025-06-30 (18 months, 547 days) |
| Entities | 60 restaurants · 12 zones · 3 cities · 200 riders · 9,000 customers |
| Outcome mix | 90.96% delivered, 4.21% cancelled by customer, 2.78% rejected, 1.66% no rider, 0.38% failed |
| Delivery profile | median trip 1.7 km; median order time 31.8 min; 30.8% later than the promised ETA |
| Satisfaction | mean rating 4.25; 11.8% of delivered orders unrated |
| Basket | AOV ₹476.70 |
| Deliberate defects | 12 documented classes, 53,511 affected rows/values (see below) |

## Architecture

Layered so raw data is immutable and every stage has exactly one job:

```
config/*.yaml                     single source of truth: paths, params, schema contract
      │
      ▼
generation ──► data/raw/          dirty CSVs + MANIFEST.json (SHA-256, rows, seed)
      │           │                defects audited in data/reference/
      │           └──► data/reference/   ground truth, never mutated
      ▼
ingestion ──► staging             typed, de-duplicated, standardised       (complete)
      ▼
cleaning  ──► processed           validated business tables + metrics      (complete)
      ▼
validation                        schema contract + domain rules           (complete)
      ▼
analysis  ──► marts               KPIs, time, restaurant, geo, ops        (Phase 3)
      ▼
insights  ──► catalogue           ranked actions, costs, recommendations  (Phase 4)
      ▼
dashboard                         Streamlit presentation layer             (Phase 5)
```

The contract between layers is `config/schema.yaml`: the same file drives validation,
the generated data dictionary and the tests, so documentation cannot drift from code.

## Repository layout

```
config/        settings.yaml · schema.yaml · generation.yaml
data/          raw/ · reference/ · staging/ · processed/ · sample/   (only sample/ is committed)
docs/          requirements · model · dictionary · generation · cleaning · eda · insights · dashboard · operations · state · adr/
notebooks/     01_data_profiling · 02_data_cleaning · 03_eda · 04_insights   (Phases 2–4)
src/fooddelivery/
  config.py logging_config.py io_utils.py docs_builder.py reporting.py cli.py
  faults.py backfill.py audit.py
  generation/  dimensions.py model.py issues.py build.py
  validation/  schema.py rules.py
  ingestion/   loaders.py
  cleaning/    records identifiers dedupe timestamps money distance durations
               categories missing quarantine features dtypes pipeline
  profiling/   profile.py
  analysis/    prep stats performance temporal restaurants geography
               operations satisfaction figures eda                       (Phase 3)
  insights/    models costing catalog reporting pipeline                 (Phase 4)
  visualization/ app data charts launch                                  (Phase 5)
reports/       figures/ · quality/ · cleaning_log/ · business_insights/ · logs/
tests/         generation · schema · defect recovery · cleaning · profiling · analysis · dashboard · operations · layout
```

## Quickstart

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/Scripts/activate        # Git Bash on Windows
# .venv\Scripts\activate             # PowerShell / CMD
pip install -r requirements-dev.txt
pip install -e . --no-deps
```

Build and verify the dataset:

```bash
python -m fooddelivery.cli generate     # writes data/raw/, data/reference/, data/sample/
python -m fooddelivery.cli verify       # re-hashes raw files, checks the column contract
python -m fooddelivery.cli profile      # profiles the raw snapshot and detects issues
python -m fooddelivery.cli clean        # cleans, validates and writes reports
python -m fooddelivery.cli docs         # regenerates docs/DATA_DICTIONARY.md
python -m fooddelivery.cli eda          # writes reports/eda/ and reports/figures/
python -m fooddelivery.cli insights     # writes reports/business_insights/
python -m fooddelivery.cli benchmark    # benchmarks against real 38,964-row Zomato data
python -m fooddelivery.cli backfill     # staged rebuild, atomic swap, rollback backup
python -m fooddelivery.cli audit        # structural documentation audit
python -m fooddelivery.cli dashboard    # serves the dashboard on http://localhost:8501
python -m pytest                        # 186 tests, 95.76% coverage gate
```

The build is deterministic: the same seed and configuration produce byte-identical CSVs.
A committed 1,000-row sample lives in `data/sample/` so the repository can be inspected
without running a full generation.

## Phase 1 deliverables

| Deliverable | Location |
| --- | --- |
| Requirements document | [`docs/PROJECT_REQUIREMENTS.md`](docs/PROJECT_REQUIREMENTS.md) |
| Dataset strategy + justification | [`docs/adr/0001-dataset-strategy.md`](docs/adr/0001-dataset-strategy.md) |
| Raw dataset | `data/raw/` (regenerable, git-ignored) |
| Ground truth + defect audit | `data/reference/` (regenerable, git-ignored) |
| Quickstart sample | `data/sample/` (committed) |
| Data dictionary | [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) (generated) |
| Data model | [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) |
| Generation model + defect catalogue | [`docs/DATA_GENERATION.md`](docs/DATA_GENERATION.md) |
| Verification report | `reports/quality/phase1_summary.md` (generated) |
| Project state | [`docs/PROJECT_STATE.md`](docs/PROJECT_STATE.md) |

## Phase 2 deliverables

| Deliverable | Location |
| --- | --- |
| Raw data profiling report | `reports/quality/raw_profile.md` + `.csv` |
| Reusable cleaning pipeline (19 steps) | `src/fooddelivery/cleaning/` |
| Cleaned dataset (CSV + Parquet) + quarantine file | `data/processed/` |
| Data cleaning log | `reports/cleaning_log/cleaning_log.csv` (and `.md`) |
| Before/after quality comparison | `reports/quality/before_after_quality.md` |
| Data validation report | `reports/quality/data_validation_report.md` |
| Cleaning methodology | [`docs/CLEANING_METHODOLOGY.md`](docs/CLEANING_METHODOLOGY.md) |
| Profiling and cleaning notebooks | `notebooks/01_data_profiling.ipynb`, `notebooks/02_data_cleaning.ipynb` |

### What cleaning achieved

| Measure | Raw | Cleaned |
| --- | --- | --- |
| Rows | 45,900 | 44,323 (+677 quarantined, 1,577 duplicates removed) |
| Quality score (completeness / uniqueness / validity / consistency) | 91.49 | **100.00** |
| Invalid ratings | 1,343 | 0 (1,305 flagged as unrecoverable) |
| Non-numeric distances | 12,099 | 0 |
| Duplicate order keys | 900 | 0 |
| Financial tie-out failures | 454 | 0 |

Recovery against ground truth: **99.73%** of rows identical on all 39 canonical
columns once rows with a documented, lossy source defect are excluded (62.60%
strictly). Two source formats destroy information — timestamps without seconds and
distances rounded to whole kilometres — so those rows are flagged rather than
guessed. See [`docs/CLEANING_METHODOLOGY.md`](docs/CLEANING_METHODOLOGY.md) §6.

## Phase 3 deliverables

| Deliverable | Location |
| --- | --- |
| EDA report (headlines, 16 tables, 10 figures) | `reports/eda/eda_report.md` |
| Machine-readable metrics | `reports/eda/eda_metrics.json` |
| Analysis tables | `reports/eda/tables/*.csv` |
| Figures | `reports/figures/*.png` |
| Reusable analysis layer (11 modules) | `src/fooddelivery/analysis/` |
| EDA methodology | [`docs/EDA_METHODOLOGY.md`](docs/EDA_METHODOLOGY.md) |
| EDA notebook | `notebooks/03_eda.ipynb` |

### What the EDA found

Measured from the committed seed (`42`), so these regenerate exactly:

| Finding | Value |
| --- | --- |
| Delivered orders later than the quoted ETA | **31.4%** (12,650 of 40,304; 95% CI 30.9–31.8) |
| Median overrun on a late order | 3.9 min (p90: 12.3 min) |
| Share of mean delivery time spent in the kitchen | **49.9%** (last mile: 36.4%) |
| Demand peak | 20:00, 4,200 orders (9.5% of the period) |
| Mean rating, on time vs late | **4.37 vs 4.00** (+0.38; Cohen's d 0.76; 95% CI 0.36–0.39) |
| Orders that never reached the customer | 9.1%, most often “no rider available in zone” |
| Slowest zone / worst restaurant (≥100 orders) | Andheri West 35.8% late / Grand Dhaba 39.9% late |

Every number is produced by `src/fooddelivery/analysis/`; the notebook only calls that
layer, and the report is assembled from the same tables as the metrics JSON.

### Real public dataset benchmark (Zomato Delivery Operations)

Benchmarked directly via `python -m fooddelivery.cli benchmark` against **38,964 real Indian
food-delivery orders** from the public Zomato Delivery Operations dataset
(`reports/benchmark/zomato_benchmark.md`):

| Metric | Real Zomato (38,964 rows) | Cleaned Platform (Delivered) |
| --- | ---: | ---: |
| Median delivery time | **26.00 min** (p90: 40.00 min) | 31.93 min (p90: 55.99 min) |
| Median trip distance | 9.22 km | 1.69 km |
| Traffic escalation (`Jam / Low`) | **1.46x** (31.44 vs 21.50 min) | 1.24x |
| Adverse weather vs clear/sunny | **+5.22 min** | +0.66 min |
| Festival delta | **+19.27 min** | -0.66 min |
| Distance-time correlation (Spearman) | **0.321** | 0.555 |

The benchmark confirms monotonic traffic escalation (`Low < Medium < High < Jam`) and
positive distance-duration correlation in both datasets, while highlighting that the
synthetic generator under-scales festival and severe-weather penalties relative to live
operations.

## Phase 4 deliverables

| Deliverable | Location |
| --- | --- |
| Ranked insight report (6 actions + 1 rejected hypothesis) | `reports/business_insights/insights.md` |
| Machine-readable catalogue + reconciliation | `reports/business_insights/insights.json` |
| One row per insight | `reports/business_insights/insights.csv` |
| Insight layer (models, cost model, catalogue, renderer, pipeline) | `src/fooddelivery/insights/` |
| Insights methodology | [`docs/INSIGHTS_METHODOLOGY.md`](docs/INSIGHTS_METHODOLOGY.md) |
| Insights notebook | `notebooks/04_insights.ipynb` |

### What the insights found

Measured from the same snapshot as the EDA. `insights` refuses to publish unless its
headline metrics reconcile with `reports/eda/eda_metrics.json` (6/6 in this run).

| Rank | Insight | Affected orders | Revenue exposed (upper bound) | Measured contrast |
| ---: | --- | ---: | ---: | --- |
| 1 | Lateness costs 0.38 stars, concentrated in the worst tail | 10,676 | ₹5,091,491 | 4.37 on time vs 4.00 late (d = 0.76); 30+ min band 2.16 stars |
| 2 | The kitchen, not the road, is the largest recoverable delay | 9,825 | ₹4,685,641 | prep median 22.4 vs 15.7 min; 55.7% of late-order time |
| 3 | Lateness is a peak-window problem | 5,548 | ₹2,645,897 | 52.3% late 19:00–21:59 vs 23.9% outside (95% CI 51.4–53.3) |
| 4 | Weather and traffic worsen lateness, but are not the main driver | 5,240 | ₹2,499,008 | 43.9% vs 26.1%; jam 55.3% vs low traffic 18.3% |
| 5 | Ten restaurants carry a disproportionate share of late orders | 4,740 | ₹2,260,553 | 37.5% of late orders from 10 of 60 restaurants; 34.6% vs 29.7% |
| 6 | Rider availability is the largest single reason orders never arrive | 4,019 | ₹1,916,701 | 9.1% non-delivered; top recorded reason 18.3% |

**A hypothesis that did not hold:** the static rider-supply index has no rank association
with the zone late rate (rho = 0.01; below-median zones 31.2% late vs 31.5% elsewhere).
It is published separately rather than ranked, so it cannot justify a costly rider
reallocation.

Costs are **not additive**: the six populations overlap, so summing revenue exposed would
double-count orders. Revenue exposed is affected orders × ₹476.91 delivered AOV — an upper
bound, not a loss forecast. Refunds, churn, LTV and rider cost are explicitly out of scope.

## Phase 5 deliverables

| Deliverable | Location |
| --- | --- |
| Streamlit dashboard | `src/fooddelivery/visualization/app.py` |
| Dashboard data and chart layer | `src/fooddelivery/visualization/{data,charts,launch}.py` |
| Launch command | `python -m fooddelivery.cli dashboard` |
| Theme | `.streamlit/config.toml` |
| Dashboard methodology | [`docs/DASHBOARD_METHODOLOGY.md`](docs/DASHBOARD_METHODOLOGY.md) |
| Render tests (16) | `tests/test_dashboard.py` |

### What the dashboard shows

- A KPI strip (orders, delivered, late rate, median delivery, AOV) recomputed from the
  current filter, with delivered orders as the timing and money denominator.
- Demand and late rate by hour, order outcomes and the EDA's stage mix.
- Zone and restaurant rankings behind the same 100-order volume guard as the EDA.
- The ranked insight catalogue with evidence, affected population, revenue exposure and
  recommendation, plus the rejected rider-supply hypothesis and a reconciliation badge.
- A method tab stating every definition and the commands that regenerate the inputs.

The app is verified by a Streamlit `AppTest` render against temporary fixture data, so
the suite fails if any tab stops executing.

## Phase 6 deliverables

| Deliverable | Location |
| --- | --- |
| Failure-injection layer (5 checkpoints) | `src/fooddelivery/faults.py` |
| Staged backfill with atomic swap and rollback backup | `src/fooddelivery/backfill.py` |
| Documentation audit + generated report | `src/fooddelivery/audit.py`, [`docs/DOCUMENTATION_AUDIT.md`](docs/DOCUMENTATION_AUDIT.md) |
| Operations runbook | [`docs/OPERATIONS.md`](docs/OPERATIONS.md) |
| Full-scale backfill and rollback validation | [`docs/OPERATIONAL_VALIDATION.md`](docs/OPERATIONAL_VALIDATION.md) |
| Drill and backfill tests (15) | `tests/test_operations.py` |
| Audit tests (4) | `tests/test_documentation.py` |

### What hardening guarantees

- **Deliberate failures only.** `clean --fail-at <checkpoint>` or
  `FOODDELIVERY_FAIL_AT` injects one of five checkpoints; the CLI exits 3 and a real
  contract or rule failure still exits 2. Nothing is mocked.
- **No half-published snapshot.** A normal `clean` validates before writing and replaces
  each table atomically, but an interruption between tables can still mix old and new
  files. `backfill` builds in a hidden sibling directory, validates it, then swaps the
  directory as a unit and retains the previous snapshot for rollback.
- **Live data is never the drill target.** A failure before `before_write` leaves the
  live snapshot untouched; a failed swap restores the previous directory, and a
  post-swap report failure names the backup to roll back from. The runbook in
  [`docs/OPERATIONS.md`](docs/OPERATIONS.md) covers rollback and recovery.
- **Documentation is checked, not trusted.** `audit` verifies required documents, README
  commands against the real parser, the current phase status, stale phase/metric markers
  and internal links, then writes `docs/DOCUMENTATION_AUDIT.md`.
- **Validated at full scale.** A non-destructive drill rebuilt the 44,323-order snapshot
  byte-for-byte in 13.007 s, restored the retained backup exactly in 0.001 s and
  recovered a simulated failed swap. A forced post-swap report failure left the backup
  intact and restored the prior 15-file snapshot in 0.002 s. A post-remediation copy
  drill then rebuilt 14/14 files in 9.453 s with the shared lock and retention enabled:
  two old backups were pruned, the retained backup held its sentinel, and all 44,323
  orders matched. See [`docs/OPERATIONAL_VALIDATION.md`](docs/OPERATIONAL_VALIDATION.md).

Operational limits are explicit: CLI `clean` and `backfill` share a local OS-level lock,
report publication restores the previous managed set if a copy fails, and the five newest
backups are kept by default. Direct library calls are not locked.

## Engineering quality gates

A report only counts if a gate reproduces it. CI
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on Python 3.11 and 3.12
and fails on any regression:

| Gate | Command | Threshold (measured) |
| --- | --- | --- |
| Lint | `ruff check src tests` | 0 findings |
| Static typing | `mypy` | 0 errors across 78 modules (src and tests) |
| Tests | `pytest` | 186 tests, **95.76%** line coverage, `fail_under = 90` |
| Dashboard | `pytest tests/test_dashboard.py` | 16 cases incl. AppTest and an in-process render of the real app |
| Operations | `pytest tests/test_operations.py tests/test_documentation.py` | 15 operations + 4 audit cases: drills, transactional report rollback, lock/retention, docs audit |
| Pipeline smoke | `generate → verify → profile → clean → backfill → eda → insights → audit` | exit 0, contract 6/6 PASS, rules 4/4 PASS, reconciliation 6/6, audit 5/5 |
| Notebooks | `pytest --nbmake notebooks` | 4/4 execute top to bottom |
| Raw integrity | `fooddelivery verify` | SHA-256 and row count match for 6/6 tables |

Four properties are enforced in code rather than promised in prose:

- **One definition per metric.** `src/fooddelivery/metrics.py` owns tie-out, orphan,
  duplicate, rating, currency and duration measurements; profiling and validation both
  import it, so the published report and the validation gate cannot disagree.
- **Atomic writes.** Every CSV and Parquet table is written to a sibling temporary file
  and `os.replace`d into place, so an interrupted run cannot leave a half-written snapshot.
- **Parquet alongside CSV.** `data/processed/` carries both: Parquet preserves the dtypes
  the cleaning layer enforced (`Int64`, `boolean`, `datetime64[ns]`) for Phase 3, while
  CSV stays human-inspectable.
- **The quarantine is a contract, not a by-product.** `data/processed/orders_quarantined.csv`
  is validated against required columns, non-null keys and a closed set of reasons.

## The twelve deliberate defects

These are the raw material for Phase 2. Each is injected at a known rate and audited to
an exact row count, so cleaning effectiveness is measurable rather than asserted.

| ID | Defect | Rows | Recoverable |
| --- | --- | ---: | --- |
| DQ01 | Exact duplicate rows | 540 | yes |
| DQ02 | Near-duplicates with a conflicting total | 360 | yes |
| DQ03 | Order-ID case/padding/separator drift | 872 | yes |
| DQ04 | Mixed timestamp formats (US-legacy, ISO, ISO-T, epoch) | 17,098 | yes |
| DQ05 | Causality violations (delivery before pickup) | 180 | yes |
| DQ06 | Junk ratings (`4 stars`, `-`, `N/A`, `0`, `6`) | 1,607 | yes |
| DQ07 | Money as `₹1,234.50` strings, some negative | 11,352 | yes |
| DQ08 | Categorical vocabulary drift | 2,763 | yes |
| DQ09 | Distances as `<1km` / `3.5 km` / blank | 16,113 | yes |
| DQ10 | Impossible durations (999 min prep, 0.2 min last mile) | 230 | yes |
| DQ11 | Legitimately missing rider on non-delivered orders | 1,708 | **no — preserve** |
| DQ12 | Foreign-currency (USD) slice | 688 | **no — quarantine** |

## Roadmap

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Foundation, schema contract, dataset engineering | **complete** |
| 2 | Profiling, reusable cleaning pipeline, cleaning log, before/after QA | **complete** |
| 3 | EDA across performance, time, restaurant, geography, operations, satisfaction | **complete** |
| 4 | 5–10 evidence-based insights and recommendations | **complete** |
| 5 | Streamlit dashboard over the snapshot and published artefacts | **complete** |
| 6 | Operational hardening, documentation audit, resume package | **complete** |

## Limitations (Phases 1–6)

- The dataset is simulated; absolute levels are assumptions, not measurements.
- Timestamps are naive local time (IST). Timezone handling is out of scope and documented.
- No line-item table: basket analysis is not in scope, so an `order_items` table would
  add join cost without answering a business question.
- Cancelled orders retain financial fields (charged, then refunded off-platform); revenue
  KPIs must filter on `order_status == 'Delivered'`.
- The `Pending`/`In Progress` state that a live export would contain is not simulated.
- Cleaning removes 1,577 of 45,900 raw rows (900 duplicates, 677 quarantined USD
  orders), so order-count KPIs are 1.5% below the raw export.
- Timestamp seconds and sub-kilometre distances are absent from two source formats;
  exact row-level equality with the ground truth therefore tops out below 100%.
- EDA findings are associations inside the simulation: weather and traffic are sampled
  conditions, not measured ones.
- Lateness is measured against the generator's padded ETA (1.12×), so absolute late
  rates reflect that modelling assumption.
- Insight costs are exposure bounds, not causal estimates; the populations overlap and
  must not be summed.
- The rider-supply null is a negative result inside the simulation; it argues against
  reallocating on that static index, not against managing supply with better data.
- The dashboard is a snapshot viewer, not a real-time monitor; there is no streaming
  source and no refresh beyond the files on disk.
- Dashboard filters produce descriptive subsets; they do not re-estimate effects or
  replace the insight reconciliation.
- A plain `clean` interrupted between table writes can leave a mixed snapshot; production
  rebuilds must use `backfill`, which builds and validates in staging before swapping.
- CLI `clean` and `backfill` share a local OS-level lock, so two writers cannot race;
  direct library calls are not locked and network filesystems may not honor the lock.
- Failure injection covers the cleaning pipeline only; EDA and insights fail closed by
  validation instead. Report publication rolls back the managed set on failure but is not
  a single atomic directory rename.

## License

MIT for the code. The simulated data carries no third-party rights; see the dataset
notice at the end of [`LICENSE`](LICENSE).
"# Food-Delivery-EDA" 
