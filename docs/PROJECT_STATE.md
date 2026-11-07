# Project State

> Single source of truth for where the project stands. Updated at every phase
> transition. Later phases read this file instead of redesigning completed work.

**Last updated:** 2026-11-07
**Current phase:** 2 — complete
**Engineering gates:** ruff · mypy (0 errors) · 101 tests at 95.83% (gate 90%) · CI on 3.11/3.12
**Next phase:** 3 — Exploratory Data Analysis

---

## 1. Phase status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Foundation, schema contract, dataset engineering | **complete** |
| 2 | Profiling, cleaning pipeline, cleaning log, before/after QA | **complete — hardened and gated** |
| 3 | EDA across six analytical dimensions | not started |
| 4 | Business insights and recommendations | not started |
| 5 | Streamlit dashboard + engineering hardening | not started |
| 6 | Testing, documentation, resume package | not started |

## 2. Completed deliverables

### Phase 1

| # | Deliverable | Path | Verified |
| --- | --- | --- | --- |
| 1 | Requirements document | `docs/PROJECT_REQUIREMENTS.md` | yes |
| 2 | Dataset strategy + justification | `docs/adr/0001-dataset-strategy.md` | yes |
| 3 | Raw dataset (6 tables) + audit manifest | `data/raw/`, `data/raw/MANIFEST.json` | yes — SHA-256 match |
| 4 | Ground truth + defect manifest | `data/reference/` | yes |
| 5 | Quickstart sample | `data/sample/` | yes — 1,000 orders |
| 6 | Data dictionary (generated) | `docs/DATA_DICTIONARY.md` | yes — 100% of columns |
| 7 | Data model | `docs/DATA_MODEL.md` | yes |
| 8 | Generation model + defect catalogue | `docs/DATA_GENERATION.md` | yes |
| 9 | Schema contract + rules | `config/schema.yaml`, `src/fooddelivery/validation/` | yes |
| 10 | Generator + CLI | `src/fooddelivery/generation/`, `cli.py` | yes |
| 11 | Test suite | `tests/` | yes |
| 12 | Verification report | `reports/quality/phase1_summary.md` | yes — generated |
| 13 | Environment + README | `README.md`, `requirements*.txt`, `pyproject.toml` | yes |

### Phase 2

| # | Deliverable | Path | Verified |
| --- | --- | --- | --- |
| 1 | Raw data profiling report | `reports/quality/raw_profile.md`, `raw_profile.csv` | yes — 17 issues detected |
| 2 | Reusable cleaning pipeline | `src/fooddelivery/cleaning/` (14 modules, 19 steps) | yes — unit-tested |
| 3 | Cleaned dataset | `data/processed/` (6 tables + quarantine, CSV + Parquet) | yes — contract + rules pass |
| 4 | Data cleaning log | `reports/cleaning_log/cleaning_log.{csv,md}` | yes — 19 steps, justification per step |
| 5 | Before/after quality comparison | `reports/quality/before_after_quality.md` | yes — 91.49 → 100.00 |
| 6 | Data validation report | `reports/quality/data_validation_report.md` | yes — schema PASS, rules PASS |
| 7 | Profiling + cleaning notebooks | `notebooks/01_data_profiling.ipynb`, `02_data_cleaning.ipynb` | yes |
| 8 | Cleaning methodology | `docs/CLEANING_METHODOLOGY.md` | yes |

## 3. Dataset and schema facts

| Property | Value |
| --- | --- |
| Seed / generator version | 42 / 1.0.0 |
| True orders / raw rows / cleaned rows | 45,000 / 45,900 / 44,323 |
| Dimensions | 60 restaurants · 12 zones · 3 cities · 200 riders · 9,000 customers · 547 dates |
| Period | 2024-01-01 → 2025-06-30 |
| Tables | `orders` (fact) + `restaurants`, `zones`, `riders`, `customers`, `calendar` |
| Columns | 40 in `orders`; 82 documented + 20 derived |
| Delivered share | 90.93% of cleaned orders |
| Median total time | 31.93 min |
| Lateness | 31.37% of delivered orders exceed the promised ETA |
| Mean rating / coverage | 4.254 |
| AOV | ₹476.70 (Phase 1 truth) |
| Defect classes | 12 (10 recoverable, 2 preserve/quarantine) |

## 4. Implementation decisions

| # | Decision | Rationale | Reference |
| --- | --- | --- | --- |
| D1 | Simulated dataset instead of a public one | No public dataset covers operational timestamps + money + restaurants + ratings | ADR-0001 |
| D2 | Custom contract validator, not Pandera | Contract is data-driven from YAML; one dependency fewer; fully testable | `validation/schema.py` |
| D3 | Ground truth + exact defect counts | Makes cleaning measurable rather than asserted | `issues.py` |
| D4 | No line-item table | Basket analysis is out of scope; avoids 100k rows and a join | `docs/DATA_MODEL.md` |
| D5 | Cancellations retain financial fields | Mirrors charged-then-refunded reality; KPIs filter on status | `docs/DATA_MODEL.md` |
| D6 | Distance-decayed dispatch | Pure popularity draws produced 9 km average trips; decay gives a 1.7 km median | `model.py` |
| D7 | Padded ETA (1.12×) | An oracle ETA would make lateness meaningless | `generation.yaml` |
| D8 | Naive IST timestamps | The source export has no timezone; inventing UTC would be false precision | `README.md` |
| D9 | Raw files git-ignored, sample committed | Keeps the repo small while remaining inspectable without a build | `.gitignore` |
| D10 | Windows-safe CLI, no Makefile | One entry point works in PowerShell, Git Bash and CI | `cli.py` |
| D11 | Parse timestamps per format, never one generic call | A generic parser silently drops ambiguous values; explicit formats make recovery auditable | `cleaning/timestamps.py` |
| D12 | Quarantine the USD slice instead of converting | No FX rate exists in the data; conversion would be unreproducible and would break the non-null money contract | `cleaning/quarantine.py` |
| D13 | Never impute ratings | Non-response is behavioural; a mean would bias satisfaction upwards and erase the lateness signal | `cleaning/missing.py` |
| D14 | Geometric distance imputation, not zone means | Conditional on the actual trip; the row is flagged so sensitivity checks can exclude it | `cleaning/distance.py` |
| D15 | Flag lossy repairs instead of hiding them | Minute-precision timestamps and rounded distances cannot be restored; the report publishes strict and adjusted recovery | `cleaning/pipeline.py` |
| D16 | Repairable causality violations are swapped back | The repaired interval is physically plausible and cross-checked against the recorded last-mile time; clearing would discard recoverable truth | `cleaning/timestamps.py` |
| D17 | Atomic writes (temp file + `os.replace`) | An interrupted run must never leave a half-written table in `data/processed/` | `io_utils.py` |
| D18 | Parquet alongside CSV | Parquet keeps the dtypes the cleaning layer enforced for Phase 3; CSV stays human-inspectable | `cleaning/pipeline.py` |
| D19 | One shared `metrics` module | Profiling and validation must measure tie-out, orphans, duplicates and durations identically or the report and the gate drift apart | `metrics.py` |
| D20 | The quarantine has its own schema contract | The quarantine file is a deliverable, not a by-product; it is validated like every other table | `config/schema.yaml`, `validation/schema.py` |
| D21 | Raw input digests recorded per cleaning run | A cleaning report can be tied to the exact raw bytes that produced it | `cleaning/pipeline.py` |

## 5. Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Determinism | `pytest tests/test_generation.py -k deterministic` | pass — identical SHA-256 |
| Raw integrity | `python -m fooddelivery.cli verify` | pass — 6/6 digests and row counts |
| Schema contract | `pytest tests/test_schema_contract.py` | pass — 9 negative/positive cases |
| Defect recovery | `pytest tests/test_defect_recovery.py` | pass — 10 classes |
| Cleaning units | `pytest tests/test_cleaning.py` | pass — 20 tests |
| Profiling | `pytest tests/test_profiling.py` | pass — 9 tests |
| Cleaned snapshot | `python -m fooddelivery.cli clean` | pass — contract PASS, 4/4 rules PASS, exit 0 |
| Recovery vs truth | `clean` → `recovery_headline` | 99.73% adjusted, 62.60% strict |
| Lint | `ruff check src tests` | pass — no findings |
| Static typing | `mypy` | pass — 0 errors across 34 modules |
| Full suite | `pytest` | pass — 101 tests, 95.83% line coverage (gate 90%) |
| Notebook execution | `pytest --nbmake notebooks --no-cov` | pass — 2/2 execute end to end |
| Parquet contract | `clean` → `data/processed/*.parquet` | pass — dtypes preserved (`Int64`, `boolean`, `datetime64[ns]`) |
| Quarantine contract | `clean` → `validate_quarantine` | pass — 677 rows, required keys non-null, reasons closed |
| CI | `.github/workflows/ci.yml` | ruff + mypy + pytest + pipeline smoke on Python 3.11 and 3.12 |

## 6. Known limitations

1. Absolute levels are simulation assumptions, not measurements; documented in
   `DATA_GENERATION.md` §3.
2. Phase 3 findings recover a modelled causal structure; the real-data benchmark is
   scheduled for Phase 3 and not yet executed.
3. No `Pending`/`In Progress` order state, no refunds table, no line items.
4. Timestamps are naive local time; no DST or multi-timezone handling.
5. Cleaning removes 1,577 of 45,900 raw rows: 900 duplicates and 677 quarantined
   USD orders. Order-count KPIs in Phase 3 are therefore 1.5% below the raw export.
6. Two source defects are lossy by construction (second-less timestamps, rounded
   distances), so exact row-level equality with the truth cannot reach 100%.
7. Blank ratings cannot be distinguished from non-response; they stay missing.

## 7. Phase 3 objectives

1. Load `data/processed/` through a typed reader and assert the contract on load.
2. Analysis across six dimensions: performance (times, lateness), time (hour/day/
   month/seasonality), restaurant, geography (zone/city), operations (cancellations,
   staffing, weather/traffic) and satisfaction (ratings vs lateness).
3. Every figure reproducible from a function in `src/fooddelivery/analysis/`, not a
   notebook cell; figures written to `reports/figures/`.
4. Quantify relationships with effect sizes and confidence intervals, not just charts.
5. Run the real-data benchmark (Zomato 45,593-row dataset) through the same interface
   to show the pipeline generalises.
6. Produce `reports/eda/` summary plus `notebooks/03_eda.ipynb`.

**Entry conditions met:** cleaned snapshot validated, contract enforced, ground truth
still available for recovery checks.

## 8. How to resume

```bash
source .venv/Scripts/activate
python -m fooddelivery.cli generate      # rebuild raw + truth if needed (deterministic)
python -m fooddelivery.cli clean         # rebuild processed + reports
python -m pytest                         # confirm the baseline is green (101 tests, 90% coverage gate)
```

Then start Phase 3 at objective 1. Do not re-derive the schema or regenerate the
contract — `config/schema.yaml` is authoritative. Do not re-clean inside analysis
code: `data/processed/` is the input, and `data/processed/orders_quarantined.csv`
is the documented exclusion.
