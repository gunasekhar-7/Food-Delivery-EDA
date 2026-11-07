"""Command-line interface for the Food Delivery Analytics platform.

Commands
--------
generate    Build the synthetic dataset, ground truth and audit manifest.
verify      Check the raw snapshot against its manifest and structural contract.
docs        Regenerate the data dictionary from the schema contract.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from fooddelivery.config import load_settings
from fooddelivery.docs_builder import render_data_dictionary
from fooddelivery.generation.build import build_dataset
from fooddelivery.io_utils import RunManifest, read_json, sha256_file
from fooddelivery.logging_config import configure_run_logging
from fooddelivery.validation.schema import validate_required_columns


def _print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


def cmd_generate(args: argparse.Namespace) -> int:
    """Build the dataset from the configured simulation model."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "generate")
    manifest = RunManifest(command="generate", seed=args.seed or 0)

    result = build_dataset(
        seed=args.seed,
        target_orders=args.orders,
        raw_dir=Path(args.raw_dir) if args.raw_dir else None,
        reference_dir=Path(args.reference_dir) if args.reference_dir else None,
        sample_dir=settings.path("sample"),
        write_sample=not args.no_sample,
        logger=logger,
    )
    manifest.seed = result.seed
    manifest.parameters = {
        "target_orders": int(len(result.truth["orders"])),
        "tables": list(result.tables),
        "write_sample": not args.no_sample,
    }
    manifest.outputs = result.files
    log_path = manifest.write(settings.path("logs"), "generate")

    summary = result.summary()
    summary["manifest"] = (result.manifest_path or Path("")).as_posix()
    summary["run_log"] = log_path.as_posix()
    _print(summary)
    logger.info("Generation complete: %s", summary["tables"])
    return 0


def _verify_raw(settings: Any) -> tuple[bool, dict[str, Any]]:
    """Validate the raw snapshot against its manifest and column contract."""
    manifest_path = settings.path("raw") / "MANIFEST.json"
    report: dict[str, Any] = {"manifest": manifest_path.as_posix(), "tables": {}, "problems": []}
    if not manifest_path.is_file():
        report["problems"].append(f"Manifest missing: {manifest_path}. Run `generate` first.")
        return False, report

    manifest = read_json(manifest_path)
    report["seed"] = manifest.get("seed")
    report["created_at"] = manifest.get("created_at")

    for table in settings.tables:
        path = settings.table_path(table, "raw")
        if not path.is_file():
            report["problems"].append(f"{table}: file missing ({path})")
            continue

        frame = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
        expected = manifest.get("tables", {}).get(table, {})
        actual_hash = sha256_file(path)
        structural = validate_required_columns(frame, table)
        report["problems"].extend(structural)

        digest_ok = actual_hash == expected.get("sha256")
        rows_ok = int(len(frame)) == int(expected.get("rows", -1))
        if not digest_ok:
            report["problems"].append(f"{table}: SHA-256 does not match the manifest")
        if not rows_ok:
            report["problems"].append(
                f"{table}: row count {len(frame)} does not match manifest {expected.get('rows')}"
            )

        report["tables"][table] = {
            "rows": int(len(frame)),
            "columns": int(frame.shape[1]),
            "null_cells": int(frame.isna().sum().sum()),
            "sha256_match": bool(digest_ok),
            "rows_match": bool(rows_ok),
        }

    return not report["problems"], report


def _render_verification_report(report: dict[str, Any], ok: bool) -> str:
    """Render the Phase 1 verification report as Markdown."""
    lines = [
        "# Phase 1 — Raw Dataset Verification",
        "",
        f"**Result:** {'PASS' if ok else 'FAIL'}  ",
        f"**Manifest:** `{report['manifest']}`  ",
        f"**Seed:** {report.get('seed')}  ",
        f"**Generated at:** {report.get('created_at', 'unknown')}",
        "",
        "## Table integrity",
        "",
        "| Table | Rows | Columns | Null cells | SHA-256 matches | Rows match |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for table, stats in report.get("tables", {}).items():
        lines.append(
            f"| {table} | {stats['rows']:,} | {stats['columns']} | {stats['null_cells']:,} | "
            f"{'yes' if stats['sha256_match'] else 'no'} | "
            f"{'yes' if stats['rows_match'] else 'no'} |"
        )
    lines += ["", "## Problems", ""]
    problems = report.get("problems", [])
    if problems:
        lines += [f"- {problem}" for problem in problems]
    else:
        lines.append("None. Every raw file matches its manifest digest, row count and column contract.")
    lines.append("")
    return "\n".join(lines)


def cmd_verify(args: argparse.Namespace) -> int:
    """Verify the raw snapshot and write a quality report."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "verify")
    ok, report = _verify_raw(settings)

    settings.path("quality").mkdir(parents=True, exist_ok=True)
    report_path = settings.path("quality") / "phase1_summary.md"
    report_path.write_text(_render_verification_report(report, ok), encoding="utf-8")

    manifest = RunManifest(command="verify")
    manifest.parameters = {"ok": ok, "problems": len(report["problems"])}
    manifest.outputs = {"report": report_path.as_posix()}
    manifest.write(settings.path("logs"), "verify")

    _print({"ok": ok, "report": report_path.as_posix(), "problems": report["problems"]})
    if not ok:
        logger.error("Verification failed with %s problem(s)", len(report["problems"]))
        return 1
    logger.info("Verification passed for %s tables", len(report["tables"]))
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    """Regenerate the data dictionary from the schema contract."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "docs")
    target = settings.path("docs") / "DATA_DICTIONARY.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_data_dictionary(), encoding="utf-8")

    manifest = RunManifest(command="docs")
    manifest.outputs = {"data_dictionary": target.as_posix()}
    manifest.write(settings.path("logs"), "docs")
    _print({"written": target.as_posix(), "bytes": target.stat().st_size})
    logger.info("Data dictionary written to %s", target)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="fooddelivery",
        description="Food Delivery Analytics & Operational Intelligence - pipeline CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="Build the synthetic dataset")
    generate.add_argument("--seed", type=int, default=None, help="Override the configured seed")
    generate.add_argument("--orders", type=int, default=None, help="Override the order count")
    generate.add_argument("--raw-dir", default=None, help="Directory for the raw snapshot")
    generate.add_argument("--reference-dir", default=None, help="Directory for ground truth")
    generate.add_argument("--no-sample", action="store_true", help="Skip the quickstart sample")
    generate.set_defaults(func=cmd_generate)

    verify = subparsers.add_parser("verify", help="Verify the raw snapshot against its manifest")
    verify.set_defaults(func=cmd_verify)

    docs = subparsers.add_parser("docs", help="Regenerate the data dictionary")
    docs.set_defaults(func=cmd_docs)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point used by the console script and ``python -m fooddelivery.cli``."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
