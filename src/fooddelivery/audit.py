"""Structural documentation audit.

The audit checks claims that can be verified without recomputing the analysis:
every required document exists, every CLI command shown in the README exists in
the parser, internal document links resolve, the status line is current and no
retired phase or metric marker survives.

Numeric results (test count, coverage, EDA values) are owned by the gate that
produces them; this audit deliberately does not restate them.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

from fooddelivery.config import project_root
from fooddelivery.io_utils import utc_now

REQUIRED_DOCS = (
    "README.md",
    "LICENSE",
    "docs/PROJECT_REQUIREMENTS.md",
    "docs/DATA_MODEL.md",
    "docs/DATA_DICTIONARY.md",
    "docs/DATA_GENERATION.md",
    "docs/PROJECT_STATE.md",
    "docs/CLEANING_METHODOLOGY.md",
    "docs/EDA_METHODOLOGY.md",
    "docs/INSIGHTS_METHODOLOGY.md",
    "docs/DASHBOARD_METHODOLOGY.md",
    "docs/OPERATIONS.md",
    "docs/OPERATIONAL_VALIDATION.md",
    "docs/adr/0001-dataset-strategy.md",
)

STALE_MARKERS = (
    "126 tests",
    "135 tests",
    "149 tests",
    "160 tests",
    "92.04",
    "96.59",
    "96.64",
    "91.94",
    "Phase 3 of 6",
    "Phase 4 of 6",
    "Phase 5 of 6",
)

COMMAND_PATTERN = re.compile(r"python -m fooddelivery\.cli ([a-z]+)")
LINK_PATTERN = re.compile(r"\]\((docs/[^)\s]+\.md)\)")
GENERATED_LINKS = {"docs/DOCUMENTATION_AUDIT.md"}


@dataclass(frozen=True)
class AuditFinding:
    """One check and its evidence."""

    name: str
    ok: bool
    detail: str


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def documented_commands(readme: str) -> set[str]:
    """CLI commands named in the README."""
    return set(COMMAND_PATTERN.findall(readme))


def parser_commands(cli_source: str) -> set[str]:
    """CLI commands registered by `build_parser`, including multi-line calls."""
    tree = ast.parse(cli_source)
    commands: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        if not isinstance(node.func, ast.Attribute) or node.func.attr != "add_parser":
            continue
        name = node.args[0]
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            commands.add(name.value)
    return commands


def audit_documentation(root: Path | None = None) -> list[AuditFinding]:
    """Run the structural audit and return one finding per check."""
    root = Path(root) if root is not None else project_root()
    findings: list[AuditFinding] = []

    missing = [name for name in REQUIRED_DOCS if not (root / name).is_file()]
    findings.append(
        AuditFinding(
            "Required documents exist",
            not missing,
            "all present" if not missing else "missing: " + ", ".join(missing),
        )
    )

    readme = _read(root / "README.md")
    state = _read(root / "docs/PROJECT_STATE.md")
    documented = documented_commands(readme)
    available = parser_commands(_read(root / "src/fooddelivery/cli.py"))
    unknown = sorted(documented - available)
    findings.append(
        AuditFinding(
            "README commands exist in the CLI",
            not unknown,
            (
                f"{len(documented)} commands checked"
                if not unknown
                else "unknown: " + ", ".join(unknown)
            ),
        )
    )

    findings.append(
        AuditFinding(
            "Status line is current",
            "Phase 6 of 6 complete" in readme,
            "README declares Phase 6 of 6 complete"
            if "Phase 6 of 6 complete" in readme
            else "README status line is not Phase 6 of 6 complete",
        )
    )

    stale = [marker for marker in STALE_MARKERS if marker in readme or marker in state]
    findings.append(
        AuditFinding(
            "No retired phase or metric markers",
            not stale,
            "clean" if not stale else "found: " + ", ".join(stale),
        )
    )

    links = sorted(set(LINK_PATTERN.findall(readme)) - GENERATED_LINKS)
    broken = [link for link in links if not (root / link).is_file()]
    findings.append(
        AuditFinding(
            "Internal README links resolve",
            not broken,
            f"{len(links)} links checked" if not broken else "broken: " + ", ".join(broken),
        )
    )

    return findings


def render_documentation_audit(
    findings: list[AuditFinding], generated_at: str | None = None
) -> str:
    """Render the audit as a small, reviewable Markdown report."""
    generated_at = generated_at or utc_now()
    passed = sum(1 for finding in findings if finding.ok)
    lines = [
        "# Documentation Audit",
        "",
        f"**Generated:** {generated_at}  ",
        f"**Result:** {'PASS' if passed == len(findings) else 'FAIL'} — "
        f"{passed}/{len(findings)} checks",
        "",
        "## Checks",
        "",
        "| Check | Result | Evidence |",
        "| --- | --- | --- |",
    ]
    for finding in findings:
        lines.append(
            f"| {finding.name} | {'pass' if finding.ok else 'fail'} | {finding.detail} |"
        )
    lines += [
        "",
        "## Scope and limits",
        "",
        "- Structural checks only: documents, CLI commands, status, stale markers and links.",
        "- Numeric claims (test count, coverage, EDA and insight values) are owned by the",
        "  gate or stage that produces them, not duplicated here.",
        "- The check is deterministic apart from the generation timestamp.",
        "",
    ]
    return "\n".join(lines)
