# Phase 1 — Raw Dataset Verification

**Result:** PASS  
**Manifest:** `C:/Projects/Food Delivery EDA/data/raw/MANIFEST.json`  
**Seed:** 42  
**Generated at:** 2026-11-07T17:50:46Z

## Table integrity

| Table | Rows | Columns | Null cells | SHA-256 matches | Rows match |
| --- | --- | --- | --- | --- | --- |
| orders | 45,900 | 40 | 196,630 | yes | yes |
| restaurants | 60 | 13 | 0 | yes | yes |
| riders | 200 | 6 | 0 | yes | yes |
| customers | 9,000 | 6 | 0 | yes | yes |
| zones | 12 | 8 | 0 | yes | yes |
| calendar | 547 | 11 | 1,073 | yes | yes |

## Problems

None. Every raw file matches its manifest digest, row count and column contract.
