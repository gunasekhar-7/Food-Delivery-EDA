# Project Requirements — Food Delivery Analytics & Operational Intelligence

**Version:** 1.0 · **Status:** approved for Phase 1 · **Owner:** analytics portfolio project

---

## 1. Business context

A food-delivery platform records every order it takes: who ordered, from which
restaurant, to which address, when each step happened, what it cost and how the customer
rated it. In practice those records arrive as several exports that disagree with each
other — timestamps in three formats, duplicated rows from an at-least-once export job,
money stored as display strings, ratings polluted with placeholder text.

The business cannot act on that data. Operations cannot tell whether a slow zone is slow
because of kitchens or because of riders; commercial cannot size demand peaks reliably;
support cannot explain why ratings dip on specific days.

This project builds the analytics layer that makes the data trustworthy, then answers the
operational questions the business actually has.

## 2. Stakeholders and decisions supported

| Stakeholder | Decision supported |
| --- | --- |
| Operations manager | Shift rider supply toward zones and hours where demand outruns capacity |
| City/zone manager | Target interventions at structurally slow zones rather than blaming riders |
| Restaurant success manager | Identify kitchens whose preparation time damages the platform's promise |
| Commercial / growth | Size peak windows, evaluate discount and subscription behaviour |
| Customer experience lead | Quantify the satisfaction cost of lateness and cancellations |
| Analytics engineering | Maintain a reproducible, validated pipeline others can trust |

## 3. Scope

### In scope

- A reproducible dataset with order-level operational, financial and satisfaction fields.
- A schema contract enforced in code, plus domain rules a schema cannot express
  (referential integrity, temporal causality, financial tie-out, status consistency).
- A documented data-quality defect layer with known ground truth.
- Cleaning, EDA, business insights and a dashboard (Phases 2–5).
- Tests, documentation and a resume package (Phases 2–6).

### Out of scope (explicitly)

- Real customer PII, real company data or live API integration.
- Demand forecasting or predictive modelling as a deliverable (analysis is descriptive
  and inferential; any model would be a separate scope).
- Basket/menu-level analysis (no line-item table — see `docs/DATA_MODEL.md`).
- Production deployment, orchestration (Airflow/Dagster), cloud warehousing.
- Timezone-normalised, multi-region data (single market, naive IST).

## 4. Business questions → analysis → deliverable

| # | Business question | Analysis dimension | Phase | Deliverable |
| --- | --- | --- | --- | --- |
| Q1 | What is the overall health of the order book (volume, completion, AOV, ratings)? | A. Performance | 3 | KPI table + executive summary |
| Q2 | When do customers order, and where are the demand peaks? | B. Time | 3 | Hour × weekday heatmap, peak table |
| Q3 | Which restaurants drive volume and revenue, and at what service cost? | C. Restaurant | 3 | Restaurant scorecard, revenue concentration |
| Q4 | Which delivery zones are structurally slow? | D. Geography | 3 | Zone performance table, bottleneck chart |
| Q5 | How much of total time is kitchen versus last mile? | E. Operations | 3 | Time decomposition, stage comparison |
| Q6 | What operational factors associate with lateness? | E. Operations | 3 | Lateness by traffic/weather/distance/load |
| Q7 | Do late or long orders actually reduce ratings? | F. Satisfaction | 3 | Rating vs lateness curve, statistical test |
| Q8 | What characterises cancelled and failed orders? | E. Operations | 3 | Cancellation mix by stage, zone, hour |
| Q9 | Which restaurants/zones need operational improvement? | C + D + E | 4 | Prioritised action list |
| Q10 | Where should the business act first, and what is the expected mechanism? | Synthesis | 4 | 5–10 insights with recommendations |

Every question maps to a specific metric and chart; charts that answer none of these are
not produced.

## 5. Data requirements

The fact table must support all six analytical dimensions, which requires:

| Field family | Required for | Present |
| --- | --- | --- |
| Order identifier, status, cancellation reason | Q1, Q8 | yes |
| Event timestamps (placed, accepted, prep complete, pickup, delivered, cancelled) | Q2, Q5, Q6, Q7 | yes |
| Restaurant identity, cuisine, capacity, quality | Q3, Q9 | yes |
| Delivery zone, coordinates, distance | Q4, Q9 | yes |
| Preparation, pickup wait, last-mile, total durations | Q5, Q6 | yes |
| Money: subtotal, charges, discount, tax, total | Q1, Q3 | yes |
| Rating (and rating coverage) | Q1, Q7 | yes |
| Rider assignment, vehicle, tenure | Q6 | yes |
| Calendar: weekend, holiday, festival, payday | Q2 | yes |

## 6. Acceptance criteria

### Phase 1 (this phase)

1. Fresh virtual environment installs from `requirements.txt` with exit status 0.
2. Two runs with the same seed produce byte-identical CSV files.
3. Volume floors: ≥40k orders, ≥50 restaurants, ≥10 zones, ≥3 cities, ≥150 riders,
   ≥8k customers, ≥18 months, delivered share 85–92%.
4. Zero orphan foreign keys; financial tie-out exact; temporal causality holds.
5. All 12 defect classes present with counts matching the audit manifest.
6. The schema contract fails loudly on a missing column, wrong dtype or broken domain.
7. Data dictionary covers 100% of columns and is generated from the contract.
8. Generated data is git-ignored; a 1,000-row sample is committed for inspection.
9. Every CLI run writes a timestamped log and a run manifest.
10. Documentation set complete and consistent with the generated artefacts.

### Phase 2–6

Defined at the start of each phase and recorded in `docs/PROJECT_STATE.md`.

## 7. Non-functional requirements

| Requirement | Target |
| --- | --- |
| Reproducibility | One seed + one config → identical dataset; no manual steps |
| Runtime | Full generation < 30 s on a laptop; test suite < 3 min |
| Portability | Windows, macOS, Linux; Python ≥ 3.10; no OS-specific code |
| Code quality | PEP 8 (Ruff, line length 100), type hints on public functions |
| Testability | Generation, schema and defect recovery covered by automated tests |
| Auditability | Every defect injection, file digest and run recorded |
| Privacy | No real personal data anywhere in the repository |

## 8. Assumptions

- Single market (India), single currency (INR), naive local timestamps.
- A cancelled or rejected order still carries its financial fields (charged, refunded
  off-platform); revenue analysis must filter to delivered orders.
- Ratings are optional: non-response is ~12% of delivered orders.
- Restaurant commission is a property of the restaurant, not the order.

## 9. Constraints

- No Kaggle account or external download is required to reproduce the project.
- No cloud services, containers or orchestration.
- The dataset must remain small enough to regenerate quickly and to commit a sample.
