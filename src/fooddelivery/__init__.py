"""Food Delivery Analytics & Operational Intelligence.

An end-to-end analytics platform that turns raw, messy food-delivery order
data into a validated warehouse, business insights and an interactive dashboard.

Phase 1 provides the dataset engineering layer:

    fooddelivery.generation  ->  synthetic operational dataset + defect layer
    fooddelivery.validation  ->  schema contract + business rules
    fooddelivery.config      ->  single settings surface for the whole project

The datasets produced by this package are SIMULATED. See docs/DATA_GENERATION.md.
"""

from __future__ import annotations

__version__ = "0.1.0"
__all__ = ["__version__"]
