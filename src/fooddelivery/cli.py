"""Command-line interface for the Food Delivery Analytics platform.

Commands
--------
generate    Build the synthetic dataset, ground truth and audit manifest.
verify      Check the raw snapshot against its manifest and structural contract.
profile     Profile the raw snapshot and report every detected issue.
clean       Run the cleaning pipeline, validate the result and write reports.
docs        Regenerate the data dictionary from the schema contract.
eda         Run the exploratory analysis and publish figures, tables and the report.
insights    Turn the EDA into ranked, evidence-backed business insights.
dashboard   Launch the Streamlit dashboard over the processed snapshot.
backfill    Rebuild the processed snapshot in staging and swap it into place.
audit       Verify the structural claims in the documentation.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from fooddelivery.analysis.eda import run_eda
from fooddelivery.analysis.prep import MIN_ORDERS_FOR_RANKING
from fooddelivery.audit import audit_documentation, render_documentation_audit
from fooddelivery.backfill import backfill_processed, snapshot_lock
from fooddelivery.benchmark import run_benchmark
from fooddelivery.cleaning.pipeline import run_cleaning
from fooddelivery.config import load_settings
from fooddelivery.docs_builder import render_data_dictionary
from fooddelivery.faults import CHECKPOINTS, FailureInjection, InjectedFailure
from fooddelivery.generation.build import build_dataset
from fooddelivery.ingestion.loaders import read_raw_tables
from fooddelivery.insights.pipeline import run_insights
from fooddelivery.io_utils import (
    RunManifest,
    read_json,
    sha256_file,
    utc_now,
    write_csv,
    write_json,
)
from fooddelivery.logging_config import configure_run_logging
from fooddelivery.profiling.profile import (
    detect_issues,
    profile_columns,
    quality_metrics,
    scorecard,
)
from fooddelivery.reporting import render_raw_profile
from fooddelivery.validation.schema import validate_required_columns


def _print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


def _write_failure_manifest(command: str, exc: BaseException, exit_code: int) -> None:
    """Record a failed CLI run even when no command-level manifest was written."""
    try:
        settings = load_settings()
        manifest = RunManifest(command=command)
        manifest.status = "failed"
        manifest.exit_code = exit_code
        manifest.error = f"{type(exc).__name__}: {exc}"
        manifest.notes.append("Failure manifest written by the CLI error handler")
        manifest.write(settings.path("logs"), command)
    except Exception:
        pass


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
    manifest.status = "ok" if ok else "failed"
    manifest.exit_code = 0 if ok else 1
    manifest.parameters = {"ok": ok, "problems": len(report["problems"])}
    manifest.outputs = {"report": report_path.as_posix()}
    manifest.write(settings.path("logs"), "verify")

    _print({"ok": ok, "report": report_path.as_posix(), "problems": report["problems"]})
    if not ok:
        logger.error("Verification failed with %s problem(s)", len(report["problems"]))
        return 1
    logger.info("Verification passed for %s tables", len(report["tables"]))
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    """Profile the raw snapshot, detect issues and write the profiling report."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "profile")
    raw = read_raw_tables(settings, Path(args.raw_dir) if args.raw_dir else None)

    profile = profile_columns(raw)
    issues = detect_issues(raw)
    metrics = quality_metrics(raw)
    score = scorecard(metrics)
    generated_at = utc_now()

    quality_dir = settings.path("quality")
    quality_dir.mkdir(parents=True, exist_ok=True)
    profile_csv = quality_dir / "raw_profile.csv"
    write_csv(profile, profile_csv)

    report = quality_dir / "raw_profile.md"
    report.write_text(
        render_raw_profile(profile, issues, score, metrics, generated_at=generated_at),
        encoding="utf-8",
    )
    metrics_path = quality_dir / "raw_profile_metrics.json"
    write_json(
        {
            "generated_at": generated_at,
            "score": score,
            "metrics": metrics,
            "issues": [issue.to_dict() for issue in issues],
        },
        metrics_path,
    )

    run = RunManifest(command="profile")
    run.parameters = {"tables": list(raw), "issues": len(issues)}
    run.outputs = {
        "report": report.as_posix(),
        "profile_csv": profile_csv.as_posix(),
        "metrics": metrics_path.as_posix(),
    }
    manifest_path = run.write(settings.path("logs"), "profile")

    _print(
        {
            "report": report.as_posix(),
            "profile_csv": profile_csv.as_posix(),
            "issues": len(issues),
            "high_severity_issues": sum(1 for issue in issues if issue.severity == "high"),
            "score": score,
            "rows": {table: int(len(frame)) for table, frame in raw.items()},
            "run_log": manifest_path.as_posix(),
        }
    )
    logger.info("Profiled %s tables; %s issues detected", len(raw), len(issues))
    return 0


def cmd_clean(args: argparse.Namespace) -> int:
    """Run the cleaning pipeline and write the cleaned snapshot plus reports."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "clean")

    fail_at = args.fail_at or FailureInjection.from_environment().checkpoint
    processed = (
        Path(args.processed_dir) if args.processed_dir else settings.path("processed")
    )
    processed.parent.mkdir(parents=True, exist_ok=True)
    with snapshot_lock(processed):
        result = run_cleaning(
            raw_dir=Path(args.raw_dir) if args.raw_dir else None,
            processed_dir=processed,
            reports_dir=Path(args.reports_dir) if args.reports_dir else None,
            settings=settings,
            fail_at=fail_at,
        )

    run = RunManifest(command="clean")
    run.status = "ok" if result.ok else "failed"
    run.exit_code = 0 if result.ok else 1
    run.parameters = {
        "raw_dir": (Path(args.raw_dir) if args.raw_dir else settings.path("raw")).as_posix(),
        "steps": len(result.records),
        "ok": result.ok,
        "fail_at": fail_at,
    }
    run.outputs = result.outputs
    log_path = run.write(settings.path("logs"), "clean")

    summary = result.summary()
    summary["run_log"] = log_path.as_posix()
    _print(summary)

    if result.ok:
        logger.info("Cleaning complete: %s rows", summary["orders"]["after"])
        return 0
    logger.error(
        "Cleaning produced %s contract problem(s) and %s rule violation(s)",
        sum(len(problems) for problems in result.contract_problems.values()),
        sum(len(problems) for problems in result.rule_violations.values()),
    )
    return 1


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


def cmd_eda(args: argparse.Namespace) -> int:
    """Run the Phase 3 exploratory analysis and publish its artefacts."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "eda")
    result = run_eda(
        processed_dir=Path(args.processed_dir) if args.processed_dir else None,
        figures_dir=Path(args.figures_dir) if args.figures_dir else None,
        reports_dir=Path(args.reports_dir) if args.reports_dir else None,
        settings=settings,
        min_orders=args.min_orders,
    )

    run = RunManifest(command="eda")
    run.parameters = {
        "processed_dir": (
            Path(args.processed_dir) if args.processed_dir else settings.path("processed")
        ).as_posix(),
        "min_orders": args.min_orders,
    }
    run.outputs = result.outputs
    log_path = run.write(settings.path("logs"), "eda")

    summary = result.summary()
    summary["run_log"] = log_path.as_posix()
    _print(summary)
    logger.info("EDA complete: %s tables, %s figures", len(result.tables), len(result.figures))
    return 0


def cmd_insights(args: argparse.Namespace) -> int:
    """Build the ranked insight catalogue and publish it."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "insights")
    result = run_insights(
        processed_dir=Path(args.processed_dir) if args.processed_dir else None,
        reports_dir=Path(args.reports_dir) if args.reports_dir else None,
        eda_metrics_path=Path(args.eda_metrics) if args.eda_metrics else None,
        settings=settings,
        min_orders=args.min_orders,
    )

    run = RunManifest(command="insights")
    run.parameters = {
        "processed_dir": (
            Path(args.processed_dir) if args.processed_dir else settings.path("processed")
        ).as_posix(),
        "eda_metrics": (
            Path(args.eda_metrics)
            if args.eda_metrics
            else (settings.path("eda") / "eda_metrics.json")
        ).as_posix(),
        "min_orders": args.min_orders,
    }
    run.outputs = result.outputs
    log_path = run.write(settings.path("logs"), "insights")

    summary = result.summary()
    summary["run_log"] = log_path.as_posix()
    _print(summary)
    logger.info(
        "Insights complete: %s ranked, %s rejected",
        summary["ranked"],
        summary["rejected"],
    )
    return 0


def cmd_backfill(args: argparse.Namespace) -> int:
    """Rebuild the snapshot in staging, validate it and swap it into place."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "backfill")
    fail_at = args.fail_at or FailureInjection.from_environment().checkpoint
    result = backfill_processed(
        raw_dir=Path(args.raw_dir) if args.raw_dir else None,
        processed_dir=Path(args.processed_dir) if args.processed_dir else None,
        reports_dir=Path(args.reports_dir) if args.reports_dir else None,
        settings=settings,
        keep_backup=not args.no_backup,
        fail_at=fail_at,
        backup_retention=args.keep_backups,
    )

    run = RunManifest(command="backfill")
    run.parameters = {
        "raw_dir": (Path(args.raw_dir) if args.raw_dir else settings.path("raw")).as_posix(),
        "keep_backup": not args.no_backup,
        "keep_backups": args.keep_backups,
        "fail_at": fail_at,
    }
    run.outputs = result.summary()
    log_path = run.write(settings.path("logs"), "backfill")

    summary = result.summary()
    summary["run_log"] = log_path.as_posix()
    _print(summary)
    logger.info(
        "Backfill complete: %s orders; backup %s", summary["orders"], summary["backup"]
    )
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    """Run the structural documentation audit and write its report."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "audit")
    findings = audit_documentation(settings.root)
    target = settings.path("docs") / "DOCUMENTATION_AUDIT.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_documentation_audit(findings), encoding="utf-8")

    manifest = RunManifest(command="audit")
    passed = sum(1 for finding in findings if finding.ok)
    ok = passed == len(findings)
    manifest.status = "ok" if ok else "failed"
    manifest.exit_code = 0 if ok else 1
    manifest.parameters = {
        "checks": len(findings),
        "failed": len(findings) - passed,
    }
    manifest.outputs = {"report": target.as_posix()}
    manifest.write(settings.path("logs"), "audit")
    _print(
        {
            "report": target.as_posix(),
            "checks": len(findings),
            "passed": passed,
            "failed": len(findings) - passed,
            "ok": ok,
        }
    )
    logger.info("Documentation audit: %s/%s checks passed", passed, len(findings))
    return 0 if ok else 1


def cmd_benchmark(args: argparse.Namespace) -> int:
    """Compare the cleaned snapshot against the real public Zomato dataset."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "benchmark")
    result = run_benchmark(
        source_path=Path(args.input) if args.input else None,
        processed_dir=Path(args.processed_dir) if args.processed_dir else None,
        reports_dir=Path(args.reports_dir) if args.reports_dir else None,
        settings=settings,
        refresh=bool(args.refresh),
    )
    manifest = RunManifest(command="benchmark")
    manifest.parameters = {"input": args.input, "refresh": bool(args.refresh)}
    manifest.outputs = {
        "report": result.report_path.as_posix(),
        "metrics": result.metrics_path.as_posix(),
    }
    log_path = manifest.write(settings.path("logs"), "benchmark")
    summary = result.summary()
    summary["run_log"] = log_path.as_posix()
    _print(summary)
    logger.info("Benchmark complete: %s Zomato rows", summary["zomato_rows"])
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    """Launch the Streamlit dashboard on the configured address and port."""
    settings = load_settings()
    logger, _ = configure_run_logging(settings.path("logs"), "dashboard")
    if importlib.util.find_spec("streamlit") is None:
        print(
            "error: Streamlit is not installed. Run `pip install -r requirements.txt`.",
            file=sys.stderr,
        )
        return 2

    from fooddelivery.visualization.launch import (
        build_dashboard_command,
        dashboard_environment,
    )

    command = build_dashboard_command(port=args.port, address=args.address)
    env = dashboard_environment(
        processed_dir=(
            Path(args.processed_dir) if args.processed_dir else settings.path("processed")
        ),
        eda_metrics=(
            Path(args.eda_metrics)
            if args.eda_metrics
            else settings.path("eda") / "eda_metrics.json"
        ),
        insights=(
            Path(args.insights)
            if args.insights
            else settings.path("insights") / "insights.json"
        ),
    )
    url = f"http://{args.address}:{args.port}"
    _print({"dashboard": url, "app": command[4], "port": args.port})
    logger.info("Starting dashboard at %s", url)
    return int(subprocess.call(command, env=env))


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

    profile = subparsers.add_parser("profile", help="Profile the raw snapshot and detect issues")
    profile.add_argument("--raw-dir", default=None, help="Directory of the raw snapshot")
    profile.set_defaults(func=cmd_profile)

    clean = subparsers.add_parser("clean", help="Clean the raw snapshot and validate the result")
    clean.add_argument("--raw-dir", default=None, help="Directory of the raw snapshot")
    clean.add_argument("--processed-dir", default=None, help="Directory for the cleaned tables")
    clean.add_argument("--reports-dir", default=None, help="Directory for generated reports")
    clean.add_argument(
        "--fail-at",
        choices=CHECKPOINTS,
        default=None,
        help="Inject a failure at a pipeline checkpoint (drill only)",
    )
    clean.set_defaults(func=cmd_clean)

    backfill = subparsers.add_parser(
        "backfill", help="Rebuild the processed snapshot in staging and swap it"
    )
    backfill.add_argument("--raw-dir", default=None, help="Directory of the raw snapshot")
    backfill.add_argument("--processed-dir", default=None, help="Directory for the cleaned tables")
    backfill.add_argument("--reports-dir", default=None, help="Directory for generated reports")
    backfill.add_argument(
        "--no-backup",
        action="store_true",
        help="Delete the previous snapshot after a successful swap",
    )
    backfill.add_argument(
        "--keep-backups",
        type=int,
        default=5,
        metavar="N",
        help="Keep at most N snapshot backups (default: 5)",
    )
    backfill.add_argument(
        "--fail-at",
        choices=CHECKPOINTS,
        default=None,
        help="Inject a failure at a pipeline checkpoint (drill only)",
    )
    backfill.set_defaults(func=cmd_backfill)

    docs = subparsers.add_parser("docs", help="Regenerate the data dictionary")
    docs.set_defaults(func=cmd_docs)

    eda = subparsers.add_parser("eda", help="Run the exploratory analysis and publish figures")
    eda.add_argument("--processed-dir", default=None, help="Directory of the cleaned snapshot")
    eda.add_argument("--figures-dir", default=None, help="Directory for generated figures")
    eda.add_argument("--reports-dir", default=None, help="Directory for the EDA report and tables")
    eda.add_argument(
        "--min-orders",
        type=int,
        default=MIN_ORDERS_FOR_RANKING,
        help="Minimum placed orders for a restaurant or zone ranking",
    )
    eda.set_defaults(func=cmd_eda)

    insights = subparsers.add_parser(
        "insights", help="Rank the EDA into evidence-backed business insights"
    )
    insights.add_argument("--processed-dir", default=None, help="Directory of the cleaned snapshot")
    insights.add_argument("--reports-dir", default=None, help="Directory for the insight artefacts")
    insights.add_argument(
        "--eda-metrics", default=None, help="Path to reports/eda/eda_metrics.json"
    )
    insights.add_argument(
        "--min-orders",
        type=int,
        default=MIN_ORDERS_FOR_RANKING,
        help="Minimum placed orders for a restaurant or zone ranking",
    )
    insights.set_defaults(func=cmd_insights)

    dashboard = subparsers.add_parser("dashboard", help="Launch the Streamlit dashboard")
    dashboard.add_argument("--port", type=int, default=8501, help="Port to bind")
    dashboard.add_argument("--address", default="localhost", help="Address to bind")
    dashboard.add_argument("--processed-dir", default=None, help="Directory of the cleaned snapshot")
    dashboard.add_argument(
        "--eda-metrics", default=None, help="Path to reports/eda/eda_metrics.json"
    )
    dashboard.add_argument(
        "--insights", default=None, help="Path to reports/business_insights/insights.json"
    )
    dashboard.set_defaults(func=cmd_dashboard)

    audit = subparsers.add_parser("audit", help="Verify the structural documentation claims")
    audit.set_defaults(func=cmd_audit)

    benchmark = subparsers.add_parser(
        "benchmark", help="Benchmark delay structure against the real public Zomato dataset"
    )
    benchmark.add_argument("--input", default=None, help="Optional local Zomato CSV path")
    benchmark.add_argument("--processed-dir", default=None, help="Directory of the cleaned snapshot")
    benchmark.add_argument("--reports-dir", default=None, help="Directory for benchmark output")
    benchmark.add_argument("--refresh", action="store_true", help="Re-download the cached public CSV")
    benchmark.set_defaults(func=cmd_benchmark)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point used by the console script and ``python -m fooddelivery.cli``."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except InjectedFailure as exc:
        _write_failure_manifest(args.command, exc, 3)
        print(f"error: {exc}", file=sys.stderr)
        return 3
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        _write_failure_manifest(args.command, exc, 2)
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        _write_failure_manifest(args.command, exc, 1)
        raise


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
