# Project State

> Single source of truth for where the project stands. Updated at every phase
> transition. Later phases read this file instead of redesigning completed work.

**Last updated:** 2026-11-07
**Current phase:** 1 — complete
**Next phase:** 2 — Data Cleaning & Quality Engineering

---

## 1. Phase status

| Phase | Scope | Status |
| --- | --- | --- |
| 1 | Foundation, schema contract, dataset engineering | **complete — awaiting review** |
| 2 | Profiling, cleaning pipeline, cleaning log, before/after QA | not started |
| 3 | EDA across six analytical dimensions | not started |
| 4 | Business insights and recommendations | not started |
| 5 | Streamlit dashboard + engineering hardening | not started |
| 6 | Testing, documentation, resume package | not started |

## 2. Completed deliverables (Phase 1)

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
| 11 | Test suite | `tests/` | yes — 55 tests pass |
| 12 | Verification report | `reports/quality/phase1_summary.md` | yes — generated |
| 13 | Environment + README | `README.md`, `requirements*.txt`, `pyproject.toml` | yes |

## 3. Dataset and schema facts

| Property | Value |
| --- | --- |
| Seed / generator version | 42 / 1.0.0 |
| True orders / raw rows | 45,000 / 45,900 |
| Dimensions | 60 restaurants · 12 zones · 3 cities · 200 riders · 9,000 customers · 547 dates |
| Period | 2024-01-01 → 2025-06-30 |
| Tables | `orders` (fact) + `restaurants`, `zones`, `riders`, `customers`, `calendar` |
| Columns | 40 in `orders`; 82 documented overall |
| Delivered share | 90.96% |
| Median total time | 31.83 min (p90 55.84) |
| Median trip distance | 1.66 km |
| Lateness | 30.84% of delivered orders exceed the promised ETA |
| Mean rating / coverage | 4.254 / 88.2% of delivered orders rated |
| AOV | ₹476.70 |
| Defect classes | 12 (10 recoverable, 2 preserve/quarantine) |

## 4. Implementation decisions

| # | Decision | Rationale | Reference |
| --- | --- | --- | --- |
| D1 | Simulated dataset instead of a public one | No public dataset covers operational timestamps + money + restaurants + ratings | ADR-0001 |
| D2 | Custom contract validator, not Pandera | Contract is data-driven from YAML; one dependency fewer; fully testable | `validation/schema.py` |
| D3 | Ground truth + exact defect counts | Makes Phase 2 cleaning measurable rather than asserted | `issues.py` |
| D4 | No line-item table | Basket analysis is out of scope; avoids 100k rows and a join | `docs/DATA_MODEL.md` |
| D5 | Cancellations retain financial fields | Mirrors charged-then-refunded reality; KPIs filter on status | `docs/DATA_MODEL.md` |
| D6 | Distance-decayed dispatch | Pure popularity draws produced 9 km average trips; decay gives a 1.7 km median | `model.py` |
| D7 | Padded ETA (1.12×) | An oracle ETA would make lateness meaningless | `generation.yaml` |
| D8 | Naive IST timestamps | The source export has no timezone; inventing UTC would be false precision | `README.md` |
| D9 | Raw files git-ignored, sample committed | Keeps the repo small while remaining inspectable without a build | `.gitignore` |
| D10 | Windows-safe CLI, no Makefile | One entry point works in PowerShell, Git Bash and CI | `cli.py` |

## 5. Verification evidence

| Check | Command | Result |
| --- | --- | --- |
| Determinism | `pytest tests/test_generation.py -k deterministic` | pass — identical SHA-256 |
| Raw integrity | `python -m fooddelivery.cli verify` | pass — 6/6 digests and row counts |
| Schema contract | `pytest tests/test_schema_contract.py` | pass — 9 negative/positive cases |
| Defect recovery | `pytest tests/test_defect_recovery.py` | pass — 10 classes |
| Lint | `ruff check src tests` | pass — no findings |
| Full suite | `pytest` | pass — 55 tests |

## 6. Known limitations

1. Absolute levels are simulation assumptions, not measurements; documented in
   `DATA_GENERATION.md` §3.
2. Phase 3 findings recover a modelled causal structure; the real-data benchmark is
   scheduled for Phase 3 and not yet executed.
3. No `Pending`/`In Progress` order state, no refunds table, no line items.
4. Timestamps are naive local time; no DST or multi-timezone handling.
5. Gross revenue is `total_amount`; net revenue uses commission from the restaurant
   dimension and is defined but not yet implemented.

## 7. Phase 2 objectives

1. Profile the raw snapshot: completeness, uniqueness, validity, consistency, distribution
   checks; produce `reports/quality/raw_profile.md` and `notebooks/01_data_profiling.ipynb`.
2. Implement reusable cleaning functions per defect class in
   `src/fooddelivery/cleaning/` — pure functions returning `(frame, CleaningRecord)`.
3. Build the cleaning pipeline and emit `data/processed/` plus
   `reports/cleaning_log/cleaning_log.csv` with issue, count, strategy, rows modified.
4. Produce a before/after quality comparison and a validation report.
5. Prove recovery against `data/reference/` — the measured claim Phase 1 made possible.
6. Extend tests to cover cleaning functions and empty/invalid inputs.

**Entry conditions met:** dataset verified, contract enforced, ground truth available.

## 8. How to resume

```bash
source .venv/Scripts/activate
python -m fooddelivery.cli generate      # rebuild if needed (deterministic)
python -m pytest                         # confirm the baseline is green
```

Then start Phase 2 at objective 1. Do not re-derive the schema or regenerate the
contract — `config/schema.yaml` is authoritative.
