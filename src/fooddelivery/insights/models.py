"""The insight record shared by the catalogue, the report and the JSON output."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Insight:
    """One ranked, evidence-backed operational finding.

    ``cost`` is intentionally a plain mapping of measurable quantities. It never
    contains a fabricated rupee loss: ``revenue_exposed_inr`` is an upper bound
    (affected orders x AOV), not a forecast of lost revenue.
    """

    insight_id: str
    title: str
    finding: str
    evidence: list[str]
    population_label: str
    population: int
    cost: dict[str, float]
    recommendation: str
    confidence: str
    confidence_basis: str
    caveats: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    status: str = "actionable"
    rank: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Machine-readable form written to the insights JSON."""
        return {
            "rank": self.rank,
            "insight_id": self.insight_id,
            "title": self.title,
            "finding": self.finding,
            "evidence": list(self.evidence),
            "population": {"label": self.population_label, "orders": self.population},
            "cost": dict(self.cost),
            "recommendation": self.recommendation,
            "confidence": self.confidence,
            "confidence_basis": self.confidence_basis,
            "caveats": list(self.caveats),
            "metrics": dict(self.metrics),
            "status": self.status,
        }

    def to_row(self) -> dict[str, Any]:
        """Flattened form for the insights CSV."""
        return {
            "rank": self.rank,
            "insight_id": self.insight_id,
            "title": self.title,
            "affected_orders": self.population,
            "affected_population": self.population_label,
            "revenue_exposed_inr": round(self.cost.get("revenue_exposed_inr", 0.0), 2),
            "excess_late_minutes": round(self.cost.get("excess_late_minutes", 0.0), 2),
            "confidence": self.confidence,
            "recommendation": self.recommendation,
            "status": self.status,
        }
