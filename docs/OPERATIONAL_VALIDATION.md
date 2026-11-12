# Operational Validation — Full-Scale Backfill and Rollback

**Runs:** 2026-11-08 (two measured runs: successful backfill, then forced post-swap report failure)  
**Host:** Windows 10.0.26300, Python 3.11.7, local NTFS  
**Snapshot:** `data/processed/` — 44,323 orders, 677 quarantined orders, 14 files  
**Inputs:** `data/raw/` (45,900 raw rows) and `data/reference/`

## Why this drill exists

The Phase 6 tests exercise failure injection, staged backfill, rollback and a forced
post-swap report failure against a 2,500-order fixture. These drills ask the operational
question at production scale: does the real snapshot rebuild exactly, does the retained
backup restore exactly, and does a failed swap or report failure leave a usable rollback?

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
7. Repeat on a fresh copy with a sentinel marker: patch `_publish_reports` to raise
   immediately after the swap, verify the retained backup, restore it, and hash the
   restored tree.
8. Remove the temporary workspace.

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

### Forced post-swap report failure

A second copy of the same snapshot, with a `sentinel.txt` marker added, forced
`_publish_reports` to raise immediately after the swap. The marker makes the restore
check stronger than a table-only comparison.

| Check | Measurement |
| --- | ---: |
| Time to forced failure (rebuild + swap, no report copy) | **10.576 s** |
| Rollback wall time (two renames) | **0.002 s** |
| Original / backup files | 15 / 15 |
| Error | `BackfillError`, naming the backup |
| Reports published before failure | no |
| Rebuilt live snapshot vs original | differs (expected) |
| Backup vs original, 15 files | **15/15 SHA-256 match** |
| Restored snapshot vs original, 15 files | **15/15 SHA-256 match** |
| Restored sentinel / orders | exact marker / 44,323 rows |
| Rebuilt live snapshot orders | 44,323 |

## Interpretation

The staged rebuild reproduced the live snapshot **byte-for-byte**, not just row-for-row.
That means the deterministic seed and the cleaning path remain stable after the operational
changes, and the backup is a usable rollback artifact rather than a best-effort copy.

The forced run reached the swap in 10.576 s, faster than the successful 13.007 s because it
stopped before publishing any reports. Its error was a `BackfillError` naming the backup,
no report file had been replaced, and the restored 15-file tree matched the prior snapshot
exactly, including the sentinel.

The rollback itself is metadata work: two directory renames. The measured 1 ms and 2 ms are
therefore properties of the filesystem, not of the cleaning pipeline. The 13.007 s and
10.576 s figures are single laptop runs, not benchmarks.

## What this does not prove

- **Partial report publication at full scale.** The full-scale forced failure is raised
  before `_publish_reports` copies anything. Transactional rollback after a partial copy
  is covered at fixture scale by
  `test_partial_report_failure_restores_previous_report_set`, not at full scale.
- **Concurrency.** The CLI `clean` and `backfill` paths share a local OS-level lock;
  competing writers are covered at fixture scale. Cross-host and network-filesystem
  locking are not tested.
- **Other filesystems and operating systems.** Timings and rename behaviour were measured
  on local NTFS only.
- **Downstream refresh.** The drill rebuilt `data/processed/` and its cleaning reports; it
  did not rebuild EDA, insights or the dashboard against the copy.
- **Real resource failures.** Disk-full, permission and network-share failures were not
  simulated; the failed swap used a missing staging directory and the report failure was
  injected at the function boundary.
- **Backup retention under failure.** The post-remediation drill exercised pruning on a
  successful publication (two old backups pruned, two retained). Retention after a failed
  report publication is not separately exercised at full scale.

## Post-remediation lock/retention drill

On 2026-11-08 a fresh copy of the 44,323-order snapshot was rebuilt with the shared lock
and `backup_retention=2`. The copy contained a sentinel and three synthetic old backups.
The rebuild completed in 9.453 s, produced 14/14 digests identical to the source snapshot,
left the lock file in place, published all five managed reports, retained two backups
(the current one plus the newest synthetic), pruned the other two, and preserved the
sentinel in the retained backup. This is a single laptop run, not a benchmark; it proves
the lock and pruning paths execute on the real dataset, not that every filesystem
supports the lock.

## Reproducing

Use the procedure in [`OPERATIONS.md`](OPERATIONS.md) §3 and the checks above. The
forced-failure run patches `_publish_reports` to raise immediately after the swap, then
applies the same digest checks. The drill must always target a copy; never run a
failed-swap or rollback exercise against the live snapshot.
