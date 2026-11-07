# Food Delivery Analytics & Operational Intelligence

An end-to-end analytics platform that turns raw, messy food-delivery order data into a
validated warehouse, evidence-based business insights and an interactive dashboard.

**Status: Phase 3 of 6 complete** — project foundation, dataset engineering, a measured
cleaning pipeline (raw → validated warehouse) and an evidence-based EDA.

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
> Findings produced from this dataset are recoveries of a modelled process, not claims
> about a real market.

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
analysis  ──► marts               KPIs, time, restaurant, geo, ops        (Phase 3/4)
      ▼
dashboard                         Streamlit presentation layer             (Phase 5)
```

The contract between layers is `config/schema.yaml`: the same file drives validation,
the generated data dictionary and the tests, so documentation cannot drift from code.

## Repository layout

```
config/        settings.yaml · schema.yaml · generation.yaml
data/          raw/ · reference/ · staging/ · processed/ · sample/   (only sample/ is committed)
docs/          requirements · data model · dictionary · generation · cleaning · state · adr/
notebooks/     01_data_profiling · 02_data_cleaning · 03 EDA                (Phases 2–3)
src/fooddelivery/
  config.py logging_config.py io_utils.py docs_builder.py reporting.py cli.py
  generation/  dimensions.py model.py issues.py build.py
  validation/  schema.py rules.py
  ingestion/   loaders.py
  cleaning/    records identifiers dedupe timestamps money distance durations
               categories missing quarantine features dtypes pipeline
  profiling/   profile.py
  analysis/    prep stats performance temporal restaurants geography
               operations satisfaction figures eda                       (Phase 3)
  visualization/                                                        (Phase 5)
reports/       figures/ · quality/ · cleaning_log/ · business_insights/ · logs/
tests/         generation · schema · defect recovery · cleaning · profiling · analysis · layout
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
python -m pytest                        # 126 tests, 96.6% coverage gate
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

## Engineering quality gates

A report only counts if a gate reproduces it. CI
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on Python 3.11 and 3.12
and fails on any regression:

| Gate | Command | Threshold (measured) |
| --- | --- | --- |
| Lint | `ruff check src tests` | 0 findings |
| Static typing | `mypy` | 0 errors across 34 modules |
| Tests | `pytest` | 126 tests, **96.59%** line coverage, `fail_under = 90` |
| Pipeline smoke | `generate → verify → profile → clean` | exit 0, contract 6/6 PASS, rules 4/4 PASS |
| Notebooks | `pytest --nbmake notebooks` | 2/2 execute top to bottom |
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
| 4 | 5–10 evidence-based insights and recommendations | next |
| 5 | Streamlit dashboard + engineering hardening | planned |
| 6 | Testing, documentation, resume package | planned |

## Limitations (Phases 1–2)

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

## License

MIT for the code. The simulated data carries no third-party rights; see the dataset
notice at the end of [`LICENSE`](LICENSE).
