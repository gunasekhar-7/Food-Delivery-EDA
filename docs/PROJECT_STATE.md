# Project State

> Single source of truth for where the project stands. Updated at every phase
> transition. Later phases read this file instead of redesigning completed work.

**Last updated:** 2026-11-12
**Current phase:** 6 — complete
**Engineering gates:** ruff · mypy (0 errors, 78 modules) · 186 tests at 95.76% (gate 90%) · CI on 3.11/3.12
**Next phase:** none — the project is complete; operate from the runbook and resume package

---

## 1. Phase status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Foundation, schema contract, dataset engineering | **complete** |
| 2 | Profiling, cleaning pipeline, cleaning log, before/after QA | **complete — hardened and gated** |
| 3 | EDA across six analytical dimensions | **complete** |
| 4 | Business insights and recommendations | **complete** |
| 5 | Streamlit dashboard over the snapshot and published artefacts | **complete** |
| 6 | Operational hardening, documentation audit, resume package | **complete** |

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

### Phase 3

| # | Deliverable | Path | Verified |
| --- | --- | --- | --- |
| 1 | Analysis layer (11 modules) | `src/fooddelivery/analysis/` | yes — 25 tests |
| 2 | EDA report | `reports/eda/eda_report.md` | yes — generated from computed tables |
| 3 | Machine-readable metrics | `reports/eda/eda_metrics.json` | yes |
| 4 | Analysis tables (16) | `reports/eda/tables/*.csv` | yes |
| 5 | Figures (10) | `reports/figures/*.png` | yes — deterministic Agg output |
| 6 | EDA methodology | `docs/EDA_METHODOLOGY.md` | yes |
| 7 | EDA notebook | `notebooks/03_eda.ipynb` | yes — executes in CI |

### Phase 4

| # | Deliverable | Path | Verified |
| --- | --- | --- | --- |
| 1 | Insight layer (5 modules) | `src/fooddelivery/insights/` | yes — 9 tests |
| 2 | Ranked report (6 actions + 1 rejected hypothesis) | `reports/business_insights/insights.md` | yes — generated |
| 3 | Machine-readable catalogue + reconciliation | `reports/business_insights/insights.json` | yes — 6/6 match |
| 4 | One row per insight | `reports/business_insights/insights.csv` | yes |
| 5 | Insights methodology | `docs/INSIGHTS_METHODOLOGY.md` | yes |
| 6 | Insights notebook | `notebooks/04_insights.ipynb` | yes — executes in CI |
| 7 | Reconciliation guard | `src/fooddelivery/insights/pipeline.py` | yes — aborts on stale EDA |

### Phase 5

| # | Deliverable | Path | Verified |
| --- | --- | --- | --- |
| 1 | Streamlit dashboard (4 tabs, filters, insight detail) | `src/fooddelivery/visualization/app.py` | yes — 16 tests incl. AppTest and in-process render |
| 2 | Data and chart layer | `src/fooddelivery/visualization/data.py`, `charts.py` | yes — unit-tested |
| 3 | Launch command and path overrides | `src/fooddelivery/visualization/launch.py`, `cli.py` | yes — command/env test |
| 4 | Theme | `.streamlit/config.toml` | yes — served in preview |
| 5 | Dashboard methodology | `docs/DASHBOARD_METHODOLOGY.md` | yes |
| 6 | Health check | `http://127.0.0.1:8501/_stcore/health` | pass — HTTP 200 `ok` |

### Phase 6

| # | Deliverable | Path | Verified |
| --- | --- | --- | --- |
| 1 | Failure-injection checkpoints | `src/fooddelivery/faults.py`, `cleaning/pipeline.py` | yes — 5 checkpoints; 15 operations tests |
| 2 | Staged backfill + atomic swap + backup | `src/fooddelivery/backfill.py` | yes — swap, backup, discard and failure drills |
| 3 | Documentation audit + report | `src/fooddelivery/audit.py`, `docs/DOCUMENTATION_AUDIT.md` | yes — 5/5 structural checks |
| 4 | Operations runbook | `docs/OPERATIONS.md` | yes — guarantees, drills, rollback, limits |
| 5 | CLI integration | `src/fooddelivery/cli.py` | yes — `backfill`, `audit`, `clean --fail-at`, exit 3 |
| 6 | Operations and documentation tests | `tests/test_operations.py`, `tests/test_documentation.py` | yes — 16 cases |
| 7 | Full-scale backfill/rollback validation | `docs/OPERATIONAL_VALIDATION.md` | yes — 14/14 files byte-identical; forced report failure 15/15 restore |

## 3. Dataset and schema facts

| Property | Value |
| --- | --- |
| Seed / generator version | 42 / 1.0.0 |
| True orders / raw rows / cleaned rows | 45,000 / 45,900 / 44,323 |
| Dimensions | 60 restaurants · 12 zones · 3 cities · 200 riders · 9,000 customers · 547 dates |
| Period | 2024-01-01 → 2025-06-30 |
| Tables | `orders` (fact) + `restaurants`, `zones`, `riders`, `customers`, `calendar` |
| Columns | 40 in `orders`; 82 documented + 20 derived |
| Delivered orders | 40,304 of 44,323 (90.93%) |
| Median total time | 31.93 min |
| Lateness | 31.39% of delivered orders exceed the promised ETA (95% CI 30.9–31.8) |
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
| D22 | One analysis frame, joined once | Every dimension must share grain, lateness definition and filters; five separate merges would drift | `analysis/prep.py` |
| D23 | Delivered-only denominators for timing and satisfaction | A cancelled order has no arrival; counting it would fabricate a zero | `analysis/prep.py` |
| D24 | 100-order volume guard on rankings | A three-order restaurant must not be able to top a lateness table | `analysis/prep.py` |
| D25 | Wilson intervals and bootstrap instead of p-values | The snapshot is a census of a simulated population; intervals show precision without implying significance | `analysis/stats.py` |
| D26 | Agg canvas, no pyplot | Headless, deterministic figures that render identically in CI and notebooks | `analysis/figures.py` |
| D27 | Insights are computed, not narrated | Every finding is a function in `insights/catalog.py`; the report only formats records, so prose cannot drift from data | `insights/catalog.py` |
| D28 | Cost model limited to measurable quantities | Revenue exposed, excess late minutes and a rating counterfactual are auditable; refunds, churn, LTV and rider cost would be invented | `insights/costing.py` |
| D29 | Insights must reconcile with the EDA | Recomputes six shared metrics and aborts with `InsightError` on mismatch, preventing two reports from describing two snapshots | `insights/pipeline.py` |
| D30 | Rank by affected orders; rejections separately | Transparent population-based ordering; a tested null carries rank 0 and no revenue figure rather than being deleted or dressed as an action | `insights/catalog.py` |
| D31 | Confidence is a stated heuristic | Each insight publishes its basis; no p-values because the snapshot is a census of a simulated population | `insights/models.py` |
| D32 | Exposures are never summed | The six populations overlap; adding revenue exposed would double-count orders, so the report states this explicitly | `insights/reporting.py` |
| D33 | Dashboard is a presentation layer | It reuses `analysis_frame` and the analysis scorecards instead of reimplementing metrics, so dashboard numbers cannot drift from the EDA | `visualization/data.py` |
| D34 | Artefacts are optional, the snapshot is not | Missing EDA or insight files produce an actionable notice; an empty snapshot stops with the command to rebuild it | `visualization/app.py` |
| D35 | Same denominators and volume guard as the EDA | Delivered-only timing, AOV and ratings; 100-order ranking guard, both visible in the Method tab | `visualization/data.py` |
| D36 | Cache the load, filter in memory | `st.cache_data` keys on the three input paths; sidebar filters never re-read Parquet | `visualization/app.py` |
| D37 | Render test uses Streamlit AppTest | The real app executes against temporary fixture Parquet data in CI without launching a server | `tests/test_dashboard.py` |
| D38 | Path overrides via environment | The CLI and tests point the app at non-default directories without argument parsing inside the Streamlit script | `visualization/launch.py` |
| D39 | Opt-in failure injection, never mocks | Checkpoints live inside the real pipeline and fire only when requested, so a drill exercises the actual code path | `faults.py` |
| D40 | Checkpoints at both sides of the write boundary | `before_write` proves no partial publish; `after_first_table` proves each file is internally whole | `cleaning/pipeline.py` |
| D41 | Backfill stages and swaps directories | A validated staging snapshot is renamed into place, so readers never see a mixed old/new table set | `backfill.py` |
| D42 | Keep the previous snapshot by default | Rollback must be one rename, not a rebuild; `--no-backup` makes the trade-off explicit | `backfill.py` |
| D43 | Audit structure, not numeric claims | Test count, coverage and analysis values are owned by the gate that measures them; duplication would drift | `audit.py` |
| D44 | Discover CLI commands with `ast` | Regex missed multi-line `add_parser` calls and produced a false audit failure | `audit.py` |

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
| EDA units | `pytest tests/test_analysis.py` | pass — 25 cases incl. empty-frame guards |
| EDA output | `python -m fooddelivery.cli eda` | pass — 16 tables, 10 figures, report written |
| EDA notebook | `pytest --nbmake notebooks/03_eda.ipynb --no-cov` | pass — 21 cells execute end to end |
| Insight units | `pytest tests/test_insights.py` | pass — 9 cases incl. ranking, cost, rejection and stale input |
| Insight output | `python -m fooddelivery.cli insights` | pass — 6 ranked + 1 rejected, 6/6 reconciliation |
| Stale-EDA guard | `pytest tests/test_insights.py -k stale` | pass — `InsightError` on mismatched metrics |
| Insight notebook | `pytest --nbmake notebooks/04_insights.ipynb --no-cov` | pass — 11 cells execute end to end |
| Dashboard units | `pytest tests/test_dashboard.py` | pass — 16 cases incl. AppTest and in-process render |
| Dashboard CLI | `pytest tests/test_cli.py -k dashboard` | pass — command and environment built |
| Dashboard health | `streamlit run …` → `/_stcore/health` | pass — HTTP 200 `ok` on 127.0.0.1:8501 |
| Failure drills | `pytest tests/test_operations.py` | pass — 15 cases: checkpoints, no partial publish, backfill swap/backup/failure, transactional report rollback, lock and retention |
| Documentation audit | `python -m fooddelivery.cli audit` | pass — 5/5 checks, report written |
| Backfill | `python -m fooddelivery.cli backfill --no-backup` | pass — staged rebuild, swap, no residual backup |
| Full-scale drill | copy of `data/processed` → `backfill_processed` | pass — 44,323 orders, 14/14 files byte-identical, 13.007 s backfill, 0.001 s rollback; forced report failure restored 15/15 files in 0.002 s; post-remediation lock/retention drill 9.453 s, 14/14, 2 pruned, sentinel retained |
| Full suite | `pytest` | pass — 186 tests, 95.76% line coverage (gate 90%) |
| Static typing | `mypy` | pass — 0 errors across 78 modules |
| Notebook execution | `pytest --nbmake notebooks --no-cov` | pass — 4/4 execute end to end |
| Parquet contract | `clean` → `data/processed/*.parquet` | pass — dtypes preserved (`Int64`, `boolean`, `datetime64[ns]`) |
| Quarantine contract | `clean` → `validate_quarantine` | pass — 677 rows, required keys non-null, reasons closed |
| CI | `.github/workflows/ci.yml` | ruff + mypy + pytest + pipeline smoke on Python 3.11 and 3.12 |

## 6. Known limitations

1. Absolute levels are simulation assumptions, not measurements; documented in
   `DATA_GENERATION.md` §3.
2. Findings recover a modelled causal structure; no external validation has been run.
3. No `Pending`/`In Progress` order state, no refunds table, no line items.
4. Timestamps are naive local time; no DST or multi-timezone handling.
5. Cleaning removes 1,577 of 45,900 raw rows: 900 duplicates and 677 quarantined
   USD orders. Order-count KPIs in Phase 3 are therefore 1.5% below the raw export.
6. Two source defects are lossy by construction (second-less timestamps, rounded
   distances), so exact row-level equality with the truth cannot reach 100%.
7. Blank ratings cannot be distinguished from non-response; they stay missing.
8. Insight costs are exposure bounds, not causal estimates; the populations overlap and
   must not be summed.
9. The rider-supply null reflects the static index in this simulation; it argues against
   reallocating on that index, not against managing supply with better data.
10. The dashboard is a snapshot viewer, not a real-time monitor; there is no streaming
    source and no refresh beyond the files on disk.
11. AppTest proves the app executes and renders its elements, not that every browser or
    viewport lays it out identically.
12. A plain `clean` interrupted between table writes can leave a mixed snapshot; use
    `backfill` for production-like rebuilds.
13. CLI `clean` and `backfill` share an OS-level lock on the local filesystem; direct
    library calls are not locked, and network filesystems may not honor the lock.
14. Failure injection covers cleaning only, and post-swap report publication rolls back
    the managed set on failure rather than replacing a whole directory atomically.
    Backups are pruned to the five newest by default.

## 7. Phase 3 outcomes

Delivered in `src/fooddelivery/analysis/` (11 modules), `reports/eda/`,
`reports/figures/` and `notebooks/03_eda.ipynb`:

| # | Objective | Result |
| --- | --- | --- |
| 1 | Load the processed snapshot through the typed reader | `prep.analysis_frame` joins all five dimensions and refuses a snapshot missing a derived column |
| 2 | Six dimensions, functions not notebook cells | performance, temporal, restaurants, geography, operations, satisfaction — 16 tables |
| 3 | Figures reproducible from functions | 10 Agg-rendered PNGs, fixed DPI, no embedded timestamp |
| 4 | Effect sizes and intervals, not charts alone | Wilson intervals on shares; 1,000-draw bootstrap and Cohen's d on the rating gap |
| 5 | A single generated report | `reports/eda/eda_report.md`, assembled from the same objects as the metrics JSON |
| 6 | Notebook as orchestration only | `notebooks/03_eda.ipynb`, executed in CI by `pytest --nbmake` |

Measured: 31.39% of 40,304 delivered orders missed the ETA (95% CI 30.9–31.8);
kitchen 49.9% of mean total time versus last mile 36.4%; demand peaks at 20:00;
on-time mean rating 4.37 versus 4.00 late (+0.38, d = 0.76, 95% CI 0.36–0.39);
9.1% of orders never completed; slowest zone Andheri West (35.8% late).

## 8. Phase 4 outcomes

Delivered in `src/fooddelivery/insights/` (5 modules), `reports/business_insights/` and
`notebooks/04_insights.ipynb`:

| # | Objective | Result |
| --- | --- | --- |
| 1 | 5–10 ranked insights with evidence, population and recommendation | 6 ranked actions plus 1 rejected hypothesis |
| 2 | Quantify cost, not only rate | revenue exposed, excess late minutes, rating-lift counterfactual |
| 3 | Separate kitchen from last-mile | kitchen prep 22.4 vs 15.7 min; 77.7% of late orders above the on-time median |
| 4 | Test the zone supply-gap hypothesis | rejected: rho = 0.01; 31.2% vs 31.5% |
| 5 | Publish artefacts and notebook | `insights.{md,json,csv}`; 11-cell notebook |
| 6 | Keep every number traceable to the EDA | 6/6 reconciliation checks; stale metrics raise `InsightError` |

Measured: 10,676 rated late orders show a 0.38-star gap (d = 0.76; +0.12 counterfactual
lift); kitchen time is the largest recoverable delay (9,825 orders); 52.3% of peak-window
orders are late versus 23.9% off-peak; bad weather or jam is 43.9% versus 26.1%; 10 of 60
restaurants carry 37.5% of late orders; 9.1% of orders never arrive, with rider
availability the largest recorded reason (18.3%).

## 9. Phase 5 outcomes

Delivered in `src/fooddelivery/visualization/` (4 modules), `.streamlit/config.toml` and
`tests/test_dashboard.py`:

| # | Objective | Result |
| --- | --- | --- |
| 1 | Dashboard over the snapshot and published artefacts | 4 tabs with filters, rankings and insight detail |
| 2 | Every chart has a definition and a filter | shared sidebar filters; Method tab documents every denominator |
| 3 | Harden operations (logs, failure injection, backfill) | delivered in Phase 6 — see §10 |
| 4 | Keep the catalogue and EDA reproducible in CI | unchanged; the AppTest render runs inside `pytest` |

Measured in the running preview: 44,323 orders and 40,304 delivered visible; the KPI
strip matches the EDA (31.4% late, 31.9 min median delivery, ₹477 AOV); the server
answered HTTP 200 on `/_stcore/health`; the console was clean. The Insights tab reads
the published catalogue and reports its reconciliation badge; the 13 dashboard tests
include a full AppTest render of every tab.

## 10. Phase 6 outcomes

Delivered in `src/fooddelivery/{faults,backfill,audit}.py`, `docs/OPERATIONS.md` and
`docs/DOCUMENTATION_AUDIT.md`:

| # | Objective | Result |
| --- | --- | --- |
| 1 | Failure injection through the real pipeline | 5 checkpoints, opt-in via `--fail-at` or `FOODDELIVERY_FAIL_AT`, exit 3 |
| 2 | A backfill story with rollback | staging build + validation + atomic directory swap; previous snapshot retained by default |
| 3 | Prove the guarantees | 8 drills: no snapshot before write, whole files after the first table, live data preserved on failure, backup kept/discarded, post-swap report failure restorable |
| 4 | Audit every document against the code | 5/5 checks: required docs, README commands (AST), current status, stale markers, links |
| 5 | Package the resume artefacts | README phase tables, architecture, measured results, runbook and reproducible commands |
| 6 | Final gate | 186 tests at 95.76%, ruff 0, mypy 0 across 78 modules, notebooks 4/4, dashboard AppTest + in-process render |

Operational evidence: `clean --fail-at before_write` exits 3 and leaves no snapshot;
`after_first_table` leaves a readable orders CSV + Parquet, no `.tmp` files and no later
tables; `backfill` preserves a sentinel in the retained backup and republishes reports;
a failed backfill leaves the live sentinel untouched; a forced post-swap report failure
leaves the backup in place and a restore reproduces the prior snapshot byte-for-byte
(`test_report_failure_after_swap_keeps_restorable_backup`); `audit` reports 5/5 and
writes `docs/DOCUMENTATION_AUDIT.md`. A non-destructive full-scale drill then rebuilt the
44,323-order snapshot byte-for-byte (14/14 files, 13.007 s), restored the backup exactly
(0.001 s), and recovered a simulated failed swap. A second full-scale run forced report
publication to fail after the swap: no reports were published, the backup matched the
prior 15-file snapshot, and the restore took 0.002 s with all digests matching; see
[`OPERATIONAL_VALIDATION.md`](OPERATIONAL_VALIDATION.md).

## 11. How to resume

```bash
source .venv/Scripts/activate
python -m fooddelivery.cli generate      # rebuild raw + truth if needed (deterministic)
python -m fooddelivery.cli clean         # rebuild processed + Phase 2 reports
python -m fooddelivery.cli eda           # rebuild EDA tables, figures and report
python -m fooddelivery.cli insights      # rebuild the ranked catalogue (reconciles with EDA)
python -m fooddelivery.cli backfill      # staged rebuild + swap; keep the previous snapshot
python -m fooddelivery.cli audit         # structural documentation audit (5 checks)
python -m fooddelivery.cli benchmark     # real 38,964-row Zomato dataset benchmark
python -m pytest                         # confirm the gate is green (186 tests, 90% coverage)
python -m fooddelivery.cli dashboard     # serve on http://localhost:8501
```

Read `docs/OPERATIONS.md` before touching a live snapshot. Do not re-derive the schema or
regenerate the contract — `config/schema.yaml` is authoritative. Do not re-clean or
re-profile inside analysis, insight or dashboard code: `data/processed/` and
`reports/eda/eda_metrics.json` are the inputs, and
`data/processed/orders_quarantined.csv` is the documented exclusion.
