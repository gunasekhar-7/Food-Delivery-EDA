# Food Delivery Analytics & Operational Intelligence

An end-to-end analytics platform that turns raw, messy food-delivery order data into a
validated warehouse, evidence-based business insights and an interactive dashboard.

**Status: Phase 1 of 6 complete** — project foundation and dataset engineering.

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
ingestion ──► staging             typed, de-duplicated, standardised       (Phase 2)
      ▼
cleaning  ──► processed           validated business tables + metrics      (Phase 2)
      ▼
validation                        schema contract + domain rules           (Phase 1/2)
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
docs/          requirements · data model · dictionary · generation · state · adr/
notebooks/     profiling, cleaning, EDA                                  (Phases 2–3)
src/fooddelivery/
  config.py logging_config.py io_utils.py docs_builder.py cli.py
  generation/  dimensions.py model.py issues.py build.py
  validation/  schema.py rules.py
  ingestion/ cleaning/ analysis/ visualization/                         (Phases 2–5)
reports/       figures/ · quality/ · cleaning_log/ · business_insights/ · logs/
tests/         generation · schema contract · defect recovery · project layout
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
python -m fooddelivery.cli docs         # regenerates docs/DATA_DICTIONARY.md
python -m pytest                        # 50 tests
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
| 2 | Profiling, reusable cleaning pipeline, cleaning log, before/after QA | next |
| 3 | EDA across performance, time, restaurant, geography, operations, satisfaction | planned |
| 4 | 5–10 evidence-based insights and recommendations | planned |
| 5 | Streamlit dashboard + engineering hardening | planned |
| 6 | Testing, documentation, resume package | planned |

## Limitations (Phase 1)

- The dataset is simulated; absolute levels are assumptions, not measurements.
- Timestamps are naive local time (IST). Timezone handling is out of scope and documented.
- No line-item table: basket analysis is not in scope, so an `order_items` table would
  add join cost without answering a business question.
- Cancelled orders retain financial fields (charged, then refunded off-platform); revenue
  KPIs must filter on `order_status == 'Delivered'`.
- The `Pending`/`In Progress` state that a live export would contain is not simulated.

## License

MIT for the code. The simulated data carries no third-party rights; see the dataset
notice at the end of [`LICENSE`](LICENSE).
