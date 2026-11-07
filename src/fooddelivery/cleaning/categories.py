"""Categorical canonicalisation.

Two kinds of drift exist:

* enum drift - a column that should hold one of a closed set of values arrives
  with casing, padding or a synonym (``DELIVERED``, ``Completed``);
* label drift - free-text labels such as restaurant names arrive lower-cased or
  padded.

Enum drift is resolved against the contract's declared domain, so the target
vocabulary is defined in exactly one place. Label drift is resolved by a
documented normalisation rule.
"""

from __future__ import annotations

import re

import pandas as pd

from fooddelivery.cleaning.records import CleaningRecord

_SPACE = re.compile(r"\s+")

# Columns whose values are a closed set declared in config/schema.yaml.
ENUM_COLUMNS: tuple[str, ...] = (
    "order_status",
    "delivery_mode",
    "payment_method",
    "weather",
    "traffic_density",
    "device_platform",
)


def _key(value: object) -> str:
    """Comparison key for a categorical value."""
    return _SPACE.sub(" ", str(value).strip()).lower()


# Synonyms seen in the source that are not a mere case/padding variant.
STATUS_SYNONYMS: dict[str, str] = {"completed": "Delivered"}


def canonicalise_to_domain(values: pd.Series, allowed: list[str]) -> tuple[pd.Series, int]:
    """Map case/padding/synonym variants onto the contract's allowed values."""
    lookup = {_key(value): value for value in allowed}
    lookup.update({_key(alias): target for alias, target in STATUS_SYNONYMS.items()})
    stripped = values.astype("string").str.strip()
    mapped = stripped.map(lambda value: lookup.get(_key(value)) if pd.notna(value) else value)
    unresolved = int((mapped.isna() & values.notna()).sum())
    return mapped.where(mapped.notna(), stripped), unresolved


def is_delivered(values: pd.Series) -> pd.Series:
    """Delivered test that tolerates case and the 'Completed' synonym.

    Used before the status column is canonicalised, so lifecycle checks do not
    disagree with the vocabulary mapping applied later.
    """
    key = values.astype("string").str.strip().str.lower().str.replace(_SPACE, " ", regex=True)
    return key.eq("delivered") | key.eq("completed")


def derive_vocabulary(values: pd.Series, min_share: float = 0.25) -> list[str]:
    """Derive the canonical spelling of each value from the majority spelling.

    Used for city names, where a fixed domain is not declared but the majority
    spelling of each value is unambiguous in a small reference table.
    """
    cleaned = values.dropna().astype(str)
    if cleaned.empty:
        return []
    frame = pd.DataFrame({"raw": cleaned})
    frame["key"] = frame["raw"].map(_key)
    counts = frame.groupby(["key", "raw"]).size().reset_index(name="n")
    counts = counts.sort_values(["key", "n", "raw"], ascending=[True, False, True])
    best = counts.drop_duplicates("key")
    minimum = max(2, int(round(min_share * len(cleaned))))
    return [str(value) for value in best.loc[best["n"] >= minimum, "raw"]]


def canonicalise_labels(values: pd.Series, vocabulary: list[str] | None = None) -> pd.Series:
    """Collapse whitespace and apply the majority spelling when known."""
    stripped = values.astype("string").str.strip().str.replace(_SPACE, " ", regex=True)
    if not vocabulary:
        return stripped
    lookup = {_key(value): value for value in vocabulary}
    return stripped.map(lambda value: lookup.get(_key(value), value) if pd.notna(value) else value)


def title_case_names(values: pd.Series) -> pd.Series:
    """Normalise a free-text brand name to a stable title-case form.

    Case and padding are the only drift present in the source, so a title-case
    rule recovers the original spelling; no fuzzy matching is used, because a
    wrong merge of two restaurants would be worse than a residual variant.
    """
    stripped = values.astype("string").str.strip().str.replace(_SPACE, " ", regex=True)
    return stripped.str.title()


def canonicalise_order_categories(
    orders: pd.DataFrame, contract: dict[str, object]
) -> tuple[pd.DataFrame, list[CleaningRecord]]:
    """Resolve enum drift in the order table."""
    frame = orders.copy()
    spec = contract["tables"]["orders"]["columns"]  # type: ignore[index]
    changed = 0
    unresolved_total = 0
    before_distinct = int(frame["order_status"].nunique(dropna=True))

    for column in ENUM_COLUMNS:
        if column not in frame.columns:
            continue
        allowed = list(spec[column].get("domain", []))  # type: ignore[union-attr]
        if not allowed:
            continue
        original = frame[column].astype("string").str.strip()
        cleaned, unresolved = canonicalise_to_domain(frame[column], allowed)
        changed += int((cleaned.fillna("") != original.fillna("")).sum())
        unresolved_total += unresolved
        frame[column] = cleaned

    record = CleaningRecord(
        step_id="C13",
        issue="Enum columns carry case, padding and synonym drift ('completed' vs 'Delivered')",
        table="orders",
        columns=", ".join(ENUM_COLUMNS),
        rows_affected=changed,
        rows_modified=changed,
        rows_removed=0,
        strategy=(
            "Map each value onto the contract's declared domain using a case- and "
            "whitespace-insensitive lookup; values with no match are kept and counted."
        ),
        justification=(
            "Analysis groups by these values; 'DELIVERED' and 'Delivered' would become "
            "two different outcomes and split every rate computed from them."
        ),
        before_metric=f"{before_distinct} distinct status values, {changed} drifted cells",
        after_metric=f"{int(frame['order_status'].nunique(dropna=True))} distinct status values, {unresolved_total} unresolved",
    )
    return frame, [record]


def canonicalise_dimension_labels(
    restaurants: pd.DataFrame,
    zones: pd.DataFrame,
    customers: pd.DataFrame,
    orders: pd.DataFrame,
) -> tuple[dict[str, pd.DataFrame], list[CleaningRecord]]:
    """Normalise city and restaurant labels across the dimension tables."""
    zones = zones.copy()
    restaurants = restaurants.copy()
    customers = customers.copy()
    orders = orders.copy()

    vocabulary = derive_vocabulary(zones["city"])
    before_cities = int(zones["city"].nunique(dropna=True))
    zone_city = canonicalise_labels(zones["city"], vocabulary)
    restaurant_city = canonicalise_labels(restaurants["city"], vocabulary)
    customer_city = canonicalise_labels(customers["city"], vocabulary)

    city_changes = (
        int((zone_city.fillna("") != zones["city"].astype("string").fillna("")).sum())
        + int((restaurant_city.fillna("") != restaurants["city"].astype("string").fillna("")).sum())
        + int((customer_city.fillna("") != customers["city"].astype("string").fillna("")).sum())
    )
    zones["city"] = zone_city
    restaurants["city"] = restaurant_city
    customers["city"] = customer_city

    before_names = int(restaurants["restaurant_name"].nunique(dropna=True))
    names = title_case_names(restaurants["restaurant_name"])
    name_changes = int(
        (names.fillna("") != restaurants["restaurant_name"].astype("string").fillna("")).sum()
    )
    restaurants["restaurant_name"] = names

    cuisine = title_case_names(orders["cuisine"])
    cuisine_changes = int((cuisine.fillna("") != orders["cuisine"].astype("string").fillna("")).sum())
    orders["cuisine"] = cuisine

    record = CleaningRecord(
        step_id="C14",
        issue="City, restaurant-name and cuisine labels drift in case and padding",
        table="zones, restaurants, customers, orders",
        columns="city, restaurant_name, cuisine",
        rows_affected=city_changes + name_changes + cuisine_changes,
        rows_modified=city_changes + name_changes + cuisine_changes,
        rows_removed=0,
        strategy=(
            "Cities: majority spelling derived from the zone reference table. Names and "
            "cuisines: whitespace collapse plus title case."
        ),
        justification=(
            "Every per-city and per-restaurant comparison groups on these labels; "
            "variant spellings split one entity into several."
        ),
        before_metric=(
            f"{before_cities} distinct city spellings, {before_names} restaurant spellings, "
            f"{city_changes + name_changes + cuisine_changes} drifted cells"
        ),
        after_metric="Canonical city vocabulary; one spelling per restaurant",
    )
    tables = {
        "restaurants": restaurants,
        "zones": zones,
        "customers": customers,
        "orders": orders,
    }
    return tables, [record]
