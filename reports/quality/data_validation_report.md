# Data Validation Report

**Generated:** 2026-11-08T16:16:08Z  
**Schema contract:** PASS  
**Domain rules:** PASS

## Schema contract

| Table | Result | Problems |
| --- | --- | --- |
| orders | PASS | — |
| restaurants | PASS | — |
| riders | PASS | — |
| customers | PASS | — |
| zones | PASS | — |
| calendar | PASS | — |
| orders_quarantined | PASS | — |

## Domain rules

| Rule | Result | Detail |
| --- | --- | --- |
| referential_integrity | PASS | — |
| time_ordering | PASS | — |
| amount_tie_out | PASS | — |
| status_consistency | PASS | — |

## Derived-column checks

| Check | Value |
| --- | --- |
| rows | 44323 |
| delivered orders | 40304 |
| delivered share pct | 90.93 |
| late share pct | 31.39 |
| median total time min | 31.93 |
| mean customer rating | 4.254 |
| rows with a documented flag | 22998 |
| flagged by type | {'currency_quarantined': 0, 'time_order_violation': 178, 'rating_invalid': 1305, 'distance_imputed': 3886, 'distance_approximate': 11652, 'timestamp_minute_precision': 10216} |

## What is enforced

- The contract checks column presence, dtype family, nullability, domains and numeric bounds for every canonical column.
- Domain rules check what a schema cannot express: referential integrity, temporal causality, financial tie-out and status/timing consistency.
