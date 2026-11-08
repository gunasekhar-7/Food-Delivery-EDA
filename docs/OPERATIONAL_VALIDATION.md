# Operational Validation — Full-Scale Backfill and Rollback

**Run:** 2026-11-08T17:11Z (one measured run)  
**Host:** Windows 10.0.26300, Python 3.11.7, local NTFS  
**Snapshot:** `data/processed/` — 44,323 orders, 677 quarantined orders, 14 files  
**Inputs:** `data/raw/` (45,900 raw rows) and `data/reference/`

## Why this drill exists

The Phase 6 tests exercise failure injection, staged backfill and rollback against a
2,500-order fixture. This drill asks the operational question at production scale: does
the real snapshot rebuild exactly, does the retained backup restore exactly, and does a
failed swap leave the live directory intact?

It is non-destructive. The live `data/processed/` directory was copied to a temporary
sibling; every swap and rollback happened on that copy. The workspace was removed at the
end.

## Method

1. Copy `data/processed/` to a temporary live directory.
2. Record the SHA-256 digest and size of every source file.
3. Run `backfill_processed` with `data/raw/` as input, the temporary live directory as
   the target and a temporary reports directory. The function performs the staged
   rebuild, validation, directory swap and report publication.
4. Hash the rebuilt snapshot and the retained `live.previous-<timestamp>` backup.
5. Roll back manually: rename the rebuilt live directory aside, rename the retained
   backup into place, then hash the restored directory.
6. Simulate a failed swap by calling the real `_swap` with a missing staging directory;
   confirm the previous directory is restored and no backup copy is left behind.
7. Remove the temporary workspace.

## Measured results

| Check | Measurement |
| --- | ---: |
| Orders rebuilt | 44,323 |
| Quarantined orders | 677 |
| Snapshot files | 14 |
| Snapshot size | 27,613,221 bytes (26.3 MiB) |
| Backfill wall time (rebuild + validation + swap + reports) | **13.007 s** |
| Retained backup size | 27,613,221 bytes |
| Manual rollback wall time (two renames) | **0.001 s** |
| Failed-swap restore wall time | 0.002 s |
| Reports published | 58,347 bytes; validation report and cleaning log present |
| Workspace cleanup | removed |

| Equality check | Result |
| --- | --- |
| Rebuilt snapshot vs source, 14 files | **14/14 SHA-256 match** |
| Retained backup vs source, 14 files | **14/14 SHA-256 match** |
| Restored rollback vs source, 14 files | **14/14 SHA-256 match** |
| Failed swap restored the previous snapshot | **yes**, `FileNotFoundError`, no leftover backup |
| `clean` contract and rules | PASS (the backfill completed and published) |

## Interpretation

The staged rebuild reproduced the live snapshot **byte-for-byte**, not just row-for-row.
That means the deterministic seed and the cleaning path remain stable after the operational
changes, and the backup is a usable rollback artifact rather than a best-effort copy.

The rollback itself is metadata work: two directory renames. The measured 1 ms is
therefore a property of the filesystem, not of the cleaning pipeline. The 13.007 s backfill
time includes reading raw data, cleaning, validation, the swap and report publication; it
is a single laptop run, not a benchmark.

## What this does not prove

- **Post-swap report-publication failure.** The code path exists and names the backup for
  rollback, but this drill did not force it at full scale. The fixture suite does not
  exercise that specific branch either.
- **Concurrency.** Two `clean` or `backfill` runs against one directory are still
  unguarded; there is no cross-host or cross-process lock.
- **Other filesystems and operating systems.** Timings and rename behaviour were measured
  on local NTFS only.
- **Downstream refresh.** The drill rebuilt `data/processed/` and its cleaning reports; it
  did not rebuild EDA, insights or the dashboard against the copy.
- **Real resource failures.** Disk-full, permission and network-share failures were not
  simulated; the failed swap used a missing staging directory.
- **Backup retention.** Backups are intentionally retained and are not pruned by this
  drill or by the CLI.

## Reproducing

Use the procedure in [`OPERATIONS.md`](OPERATIONS.md) §3 and the checks above. The drill
must always target a copy; never run a failed-swap or rollback exercise against the live
snapshot.
