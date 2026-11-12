"""The documentation audit must pass on the committed documents."""

from __future__ import annotations

import re

from fooddelivery.audit import (
    AuditFinding,
    audit_documentation,
    documented_commands,
    parser_commands,
    render_documentation_audit,
)
from fooddelivery.config import project_root


def test_documentation_audit_passes() -> None:
    findings = audit_documentation()
    failures = [f"{finding.name}: {finding.detail}" for finding in findings if not finding.ok]
    assert failures == []


def test_audit_report_renders_a_failure() -> None:
    findings = [
        AuditFinding("Required documents exist", True, "all present"),
        AuditFinding("Internal README links resolve", False, "broken: docs/missing.md"),
    ]
    report = render_documentation_audit(findings, generated_at="2026-01-01T00:00:00Z")
    assert "**Result:** FAIL — 1/2 checks" in report
    assert "| Internal README links resolve | fail | broken: docs/missing.md |" in report


def test_measured_gate_claims_are_consistent() -> None:
    root = project_root()
    claims = []
    for name in ("README.md", "docs/PROJECT_STATE.md"):
        text = (root / name).read_text(encoding="utf-8")
        claims.append(
            {
                (int(tests), round(float(coverage), 1))
                for tests, coverage in re.findall(
                    r"(\d+)\s+tests?[^\n]*?(\d+\.\d+)%", text
                )
            }
        )
    assert claims[0], "README has no measured test/coverage claim"
    assert claims[0] == claims[1], "README and PROJECT_STATE gate claims disagree"


def test_readme_commands_are_registered() -> None:
    root = project_root()
    readme = (root / "README.md").read_text(encoding="utf-8")
    source = (root / "src/fooddelivery/cli.py").read_text(encoding="utf-8")
    assert documented_commands(readme) <= parser_commands(source)
