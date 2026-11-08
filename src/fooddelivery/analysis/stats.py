"""Uncertainty and effect-size helpers.

An EDA that reports only point estimates invites over-reading. Every comparison
in this phase is accompanied by one of these: a Wilson interval for a share, a
bootstrap interval for a mean or a difference, and Cohen's d for the size of a
two-group difference. The bootstrap seed is fixed so a regenerated report is
identical.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

BOOTSTRAP_DRAWS = 1000
BOOTSTRAP_SEED = 42


def _finite(values: object) -> np.ndarray:
    """Return the finite values of a sequence as a float array."""
    array = np.asarray(values, dtype=float).ravel()
    return np.asarray(array[np.isfinite(array)], dtype=float)


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial share, as proportions in [0, 1]."""
    if total <= 0:
        return (float("nan"), float("nan"))
    share = successes / total
    denominator = 1.0 + z * z / total
    centre = (share + z * z / (2 * total)) / denominator
    margin = z * np.sqrt((share * (1 - share) + z * z / (4 * total)) / total) / denominator
    return (float(max(0.0, centre - margin)), float(min(1.0, centre + margin)))


def bootstrap_mean_ci(
    values: object, draws: int = BOOTSTRAP_DRAWS, seed: int = BOOTSTRAP_SEED
) -> tuple[float, float]:
    """Percentile bootstrap interval for a mean."""
    array = _finite(values)
    if array.size == 0:
        return (float("nan"), float("nan"))
    if array.size == 1:
        return (float(array[0]), float(array[0]))
    rng = np.random.default_rng(seed)
    means = np.empty(draws, dtype=float)
    for index in range(draws):
        means[index] = rng.choice(array, size=array.size, replace=True).mean()
    low, high = np.percentile(means, [2.5, 97.5])
    return (float(low), float(high))


def bootstrap_diff_ci(
    group_a: object,
    group_b: object,
    draws: int = BOOTSTRAP_DRAWS,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float]:
    """Percentile bootstrap interval for ``mean(a) - mean(b)``."""
    a = _finite(group_a)
    b = _finite(group_b)
    if a.size < 2 or b.size < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    differences = np.empty(draws, dtype=float)
    for index in range(draws):
        differences[index] = (
            rng.choice(a, size=a.size, replace=True).mean()
            - rng.choice(b, size=b.size, replace=True).mean()
        )
    low, high = np.percentile(differences, [2.5, 97.5])
    return (float(low), float(high))


def spearman_correlation(x: object, y: object) -> float:
    """Spearman rank correlation with average ranks for ties.

    Zones are few, so this is used as a descriptive rank association, never as a
    significance test.
    """
    a = pd.Series(np.asarray(x, dtype=float))
    b = pd.Series(np.asarray(y, dtype=float))
    keep = a.notna() & b.notna()
    a, b = a[keep], b[keep]
    if len(a) < 3:
        return float("nan")
    ranked_a, ranked_b = a.rank(), b.rank()
    if ranked_a.std(ddof=0) == 0 or ranked_b.std(ddof=0) == 0:
        return float("nan")
    return float(np.corrcoef(ranked_a, ranked_b)[0, 1])


def cohens_d(treatment: object, control: object) -> float:
    """Standardised mean difference (treatment - control) with pooled variance."""
    a = _finite(treatment)
    b = _finite(control)
    if a.size < 2 or b.size < 2:
        return float("nan")
    pooled_variance = (
        (a.size - 1) * a.var(ddof=1) + (b.size - 1) * b.var(ddof=1)
    ) / (a.size + b.size - 2)
    if pooled_variance <= 0:
        return 0.0
    return float((a.mean() - b.mean()) / np.sqrt(pooled_variance))
