# Operations Runbook

The pipeline is designed so an interruption cannot silently corrupt the published
snapshot. This runbook covers the guarantees, the deliberate failure drills and the
recovery procedure.

## 1. Write guarantees

| Layer | Guarantee |
| --- | --- |
| Each table file | Written to a sibling temporary file and `os.replace`d, so a reader never sees a half-written CSV or Parquet |
| A full cleaning run | Validates the contract and rules **before** writing anything |
| Reports | Staged with the backfill, published only after the snapshot, and rolled back as a managed set if a copy fails |
| Backfill | Builds a complete replacement in staging, validates it, then swaps directories as a unit |

A failure between the first and last table of a normal `clean` can leave a **mixed**
snapshot: the orders file from the new run and dimensions from the old one. That is
the reason `backfill` exists. Use it for production-like rebuilds; use `clean` for
day-to-day development.

## 2. Failure injection

Failures are explicit. Nothing is injected unless a checkpoint is requested, either
with `--fail-at` or `FOODDELIVERY_FAIL_AT`.

```bash
python -m fooddelivery.cli clean --fail-at before_write
```

| Checkpoint | State when it raises | Safe on live data? |
| --- | --- | --- |
| `after_load` | Raw tables read, nothing written | yes |
| `after_clean` | Cleaned and validated in memory, nothing written | yes |
| `before_write` | Publish loop has not started | yes |
| `after_first_table` | Orders CSV + Parquet written; snapshot is mixed | **no — scratch directory only** |
| `after_tables` | All tables and quarantine written; reports are not | **no — use backfill** |

`clean` exits with status **3** for an injected failure and keeps the stack trace out of
the console. A drill is not a data-quality failure: the contract was already validated.

### Drill procedure

```bash
# Safe drill against a scratch directory; the real snapshot is untouched.
python -m fooddelivery.cli clean \
  --processed-dir data/scratch/processed \
  --reports-dir data/scratch/reports \
  --fail-at before_write
```

Then confirm the scratch directory has no tables and re-run without `--fail-at`.

## 3. Backfill runbook

Preconditions: `data/raw/` and `data/reference/` are present and verified. The CLI
`clean` and `backfill` commands share a local OS-level lock, so two writers cannot run
against the same processed snapshot.

```bash
# 1. Optional: verify the raw inputs first.
python -m fooddelivery.cli verify

# 2. Rebuild into staging, validate, swap, keep the old directory as a backup.
python -m fooddelivery.cli backfill

# 3. Rebuild dependent artefacts against the new snapshot.
python -m fooddelivery.cli eda
python -m fooddelivery.cli insights
python -m fooddelivery.cli audit
```

What happens:

1. Cleaning runs into a hidden staging directory next to `data/processed/`.
2. The staged snapshot must pass the contract and all domain rules.
3. The live directory is renamed to `data/processed.previous-<timestamp>`.
4. The staged directory is renamed to `data/processed`.
5. Cleaning reports are copied into `reports/` only after the swap; the previous managed
   report set is restored if a later copy fails.

If step 1–2 fails, the live snapshot is untouched. If the swap fails, the previous
directory is restored. If report publication fails after the swap, the managed report set
is restored and the error names the backup directory to roll back from.

### Rollback

```bash
mv data/processed data/processed.failed
mv data/processed.previous-<timestamp> data/processed
python -m fooddelivery.cli eda
python -m fooddelivery.cli insights
```

The five newest backups are kept by default; `backfill --keep-backups N` changes the
bound. `backfill --no-backup` deletes the current previous directory after a successful
swap, so there is no rollback copy; use it when disk retention matters more than rollback.

### Validated at full scale

On 2026-11-08 a non-destructive drill copied the 44,323-order snapshot, rebuilt it with
`backfill_processed`, and compared SHA-256 digests for all 14 files. The rebuilt snapshot,
the retained backup and the manual rollback were all byte-identical to the source. The
backfill took 13.007 s, the rollback 0.001 s, and a simulated failed swap restored the
previous directory in 0.002 s with no residual backup. A second run forced report
publication to fail after the swap: `BackfillError` named the backup, no reports were
published, and the prior 15-file snapshot restored in 0.002 s with all digests matching.
A post-remediation copy drill then exercised the shared lock and retention: 44,323 orders,
14/14 rebuilt files byte-identical, 9.453 s, two old backups pruned, and the retained
sentinel present in the backup. See
[`OPERATIONAL_VALIDATION.md`](OPERATIONAL_VALIDATION.md) for the method and the limits
of that evidence.

## 4. After a real interruption

1. Check the last run manifest in `reports/logs/` and the matching `pipeline_*.log`.
2. Do not trust `data/processed/` if the log shows a failure between table writes;
   run `backfill`.
3. Re-run `eda` and `insights`; the insight stage refuses to publish if its metrics
   disagree with the EDA snapshot.
4. Restart the dashboard after a snapshot swap; its cache holds the previous load.

## 5. Documentation audit

```bash
python -m fooddelivery.cli audit
```

The audit writes `docs/DOCUMENTATION_AUDIT.md` and exits non-zero if a required
document, a README CLI command, a status claim, a stale phase/metric marker or an
internal link is wrong. It checks structure, not the numeric results: those are owned
by the stage that produces them.

## 6. What is not covered

- The CLI writer lock is local to one filesystem; network filesystems may not honor it,
  and direct library calls are not locked.
- Report publication rolls back the managed set on failure, but it is not one atomic
  directory rename.
- Backups are pruned to the five newest by default; `--keep-backups N` changes the bound.
- Failure injection covers the cleaning pipeline only; EDA and insight stages fail
  closed by validation rather than by injected checkpoints.
