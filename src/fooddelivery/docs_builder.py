"""Documentation generation.

The data dictionary is generated from ``config/schema.yaml`` rather than
hand-written, so it is impossible for the documentation to drift away from the
contract the code enforces.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fooddelivery.config import load_schema


def _constraint_text(spec: dict[str, Any]) -> str:
    """Render the constraint column of a data-dictionary row."""
    parts: list[str] = []
    if spec.get("domain"):
        parts.append("one of " + ", ".join(f"`{value}`" for value in spec["domain"]))
    lower, upper = spec.get("min"), spec.get("max")
    if lower is not None and upper is not None:
        parts.append(f"{lower} – {upper}")
    elif lower is not None:
        parts.append(f"≥ {lower}")
    elif upper is not None:
        parts.append(f"≤ {upper}")
    return "; ".join(parts) if parts else "—"


def render_data_dictionary(contract: dict[str, Any] | None = None) -> str:
    """Return the data dictionary as Markdown."""
    contract = contract or load_schema()
    tables = contract["tables"]
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines: list[str] = [
        "# Data Dictionary",
        "",
        "> **Generated file — do not edit by hand.**",
        f"> Rendered from `config/schema.yaml` (contract v{contract['version']}) on {stamp}",
        "> by `python -m fooddelivery.cli docs`.",
        "",
        "This dictionary documents every column the platform produces and consumes. "
        "The same contract is enforced by the validation layer and asserted in tests, "
        "so the table below is a description of the running system, not an aspiration.",
        "",
        "**Data classification: SIMULATED.** The rows describe a simulated delivery "
        "platform, not any real company. See [DATA_GENERATION.md](DATA_GENERATION.md).",
        "",
        "## Contents",
        "",
    ]
    for name in tables:
        lines.append(f"- [{name}](#{name})")
    lines.append("- [Derived columns](#derived-columns)")
    lines += ["- [Relationships](#relationships)", ""]

    for name, spec in tables.items():
        lines += [
            f"## {name}",
            "",
            f"**Grain:** {spec.get('grain', '—')}  ",
            f"**Primary key:** `{spec.get('primary_key', '—')}`  ",
            f"**Columns:** {len(spec['columns'])}",
            "",
            str(spec.get("description", "")).strip(),
            "",
            "| Column | Type | Nullable | Constraints | Description |",
            "| --- | --- | --- | --- | --- |",
        ]
        for column, column_spec in spec["columns"].items():
            nullable = "yes" if column_spec.get("nullable", True) else "no"
            description = str(column_spec.get("description", "")).replace("|", "\\|")
            lines.append(
                f"| `{column}` | {column_spec['dtype']} | {nullable} | "
                f"{_constraint_text(column_spec)} | {description} |"
            )
        lines.append("")

    derived = contract.get("derived_columns") or {}
    if derived.get("columns"):
        lines += [
            "## Derived columns",
            "",
            str(derived.get("description", "")).strip(),
            "",
            "| Column | Type | Nullable | Constraints | Description |",
            "| --- | --- | --- | --- | --- |",
        ]
        for column, column_spec in derived["columns"].items():
            nullable = "yes" if column_spec.get("nullable", True) else "no"
            description = str(column_spec.get("description", "")).replace("|", "\\|")
            lines.append(
                f"| `{column}` | {column_spec['dtype']} | {nullable} | "
                f"{_constraint_text(column_spec)} | {description} |"
            )
        lines.append("")

    lines += [
        "## Relationships",
        "",
        "| Child table | Column | Parent table | Parent column |",
        "| --- | --- | --- | --- |",
    ]
    for relation in contract.get("foreign_keys", []):
        lines.append(
            f"| {relation['child']} | `{relation['column']}` | "
            f"{relation['parent']} | `{relation['parent_column']}` |"
        )
    lines += [
        "",
        "## Units and conventions",
        "",
        "- **Money** is in Indian rupees (INR), rounded to two decimals.",
        "- **Timestamps** are naive local time (IST, UTC+05:30). No timezone "
        "information is stored, which is a documented limitation of the source export.",
        "- **Durations** are in minutes and are stored both as timestamps and as "
        "derived durations, so the two can be cross-checked.",
        "- **`distance_km`** is road distance (straight-line distance scaled by a "
        "1.30 routing factor).",
        "- **`total_amount`** must equal "
        "`subtotal + packaging_charge + delivery_fee + tax - discount`.",
        "",
        "## Raw-data caveat",
        "",
        "The files in `data/raw/` intentionally violate this contract: duplicates, mixed "
        "timestamp formats, string-formatted money, junk ratings and drifting categorical "
        "vocabularies are all present by design. The defect catalogue in "
        "[DATA_GENERATION.md](DATA_GENERATION.md) lists each class, its injected volume "
        "and whether it is recoverable.",
        "",
    ]
    return "\n".join(lines)
