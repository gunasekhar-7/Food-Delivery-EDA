# Data Model

**Grain:** one row per order. One fact table and five dimensions — deliberately.
**Contract:** [`config/schema.yaml`](../config/schema.yaml) · **Dictionary:**
[`DATA_DICTIONARY.md`](DATA_DICTIONARY.md) (generated)

---

## 1. Entity-relationship view

```
            ┌──────────┐
            │  zones   │◄──────────────┐
            └────┬─────┘               │
                 │ 1                   │ 1
                 │                     │
        ┌────────▼────────┐   ┌────────┴─────────┐
        │   restaurants   │   │    customers     │
        └────────┬────────┘   └────────┬─────────┘
                 │ 1                   │ 1
                 │                     │
                 └──────────┬──────────┘
                            │ N
                     ┌──────▼───────┐        ┌──────────┐
                     │    orders    │◄───────┤  riders  │
                     │  (fact table)│  N   1 └──────────┘
                     └──────┬───────┘
                            │ N
                     ┌──────▼───────┐
                     │   calendar   │   (joined on order date)
                     └──────────────┘
```

## 2. Tables

| Table | Grain | Primary key | Rows | Business meaning |
| --- | --- | --- | ---: | --- |
| `orders` | one row per order | `order_id` | 45,000 (45,900 raw) | The order, its lifecycle, money and rating |
| `restaurants` | one row per restaurant | `restaurant_id` | 60 | Supply-side entity, kitchen capacity, quality |
| `zones` | one row per delivery zone | `zone_id` | 12 | Demand area with supply/demand indices |
| `riders` | one row per delivery partner | `rider_id` | 200 | Delivery capacity and tenure |
| `customers` | one row per account | `customer_id` | 9,000 | Demand-side entity and loyalty tier |
| `calendar` | one row per date | `calendar_date` | 547 | Weekend, holiday, festival and payday flags |

## 3. Relationships

| Child | Column | Parent | Parent column | Cardinality |
| --- | --- | --- | --- | --- |
| `orders` | `customer_id` | `customers` | `customer_id` | N:1 |
| `orders` | `restaurant_id` | `restaurants` | `restaurant_id` | N:1 |
| `orders` | `rider_id` | `riders` | `rider_id` | N:1, nullable |
| `orders` | `zone_id` | `zones` | `zone_id` | N:1 (delivery zone) |
| `restaurants` | `zone_id` | `zones` | `zone_id` | N:1 (location zone) |
| `customers` | `home_zone_id` | `zones` | `zone_id` | N:1 |

`rider_id` is nullable by design: orders that are cancelled before rider assignment, and
orders that never find a rider, have no legitimate rider. Phase 2 must preserve this
missingness rather than impute it.

## 4. Order lifecycle

```
order_placed_at ──► order_accepted_at ──► prep_completed_at ──► picked_up_at ──► delivered_at
      │                    │                     │                    │
      └── rider_assignment_wait_min              │                    └── last_mile_time_min
                           └── preparation_time_min                   
                                                 └── pickup_wait_min
      └──────────────────────── total_time_min ──────────────────────────────────────┘
```

Non-delivered orders terminate at `cancelled_at` and carry no delivery timings.

## 5. Derived metrics (Phase 2/3 definitions)

All are computed in the analysis layer, never stored redundantly in raw data.

| Metric | Definition | Note |
| --- | --- | --- |
| `prep_time_min` | `prep_completed_at − order_accepted_at` | Kitchen service time |
| `last_mile_min` | `delivered_at − picked_up_at` | Rider service time |
| `total_time_min` | `delivered_at − order_placed_at` | End-to-end experience |
| `is_late` | `total_time_min > promised_eta_min` | Uses the ETA shown to the customer |
| `late_by_min` | `max(0, total_time_min − promised_eta_min)` | Severity, not just incidence |
| `net_food_revenue` | `subtotal − discount` | Delivered orders only |
| `platform_revenue` | `commission_rate × net_food_revenue + delivery_fee` | Restaurant commission from `restaurants` |
| `order_value` | `total_amount` | Customer-paid basket |
| `rating_coverage` | rated delivered orders ÷ delivered orders | Response-rate context for every satisfaction claim |
| `demand_index_hour` | orders per zone-hour ÷ mean orders per zone-hour | Normalised peak measure |

## 6. Modelling decisions

**No line-item table.** Basket analysis is not among the ten business questions, so an
`order_items` table would add a join and roughly 100k rows without answering anything.
`items_summary` preserves the item text for qualitative checks. Revisit only if a
menu-engineering question is added.

**No surrogate keys.** Natural business keys (`ord…`, `R001`, `Z01`) are readable in
review and stable under regeneration, which makes failures easier to debug.

**Durations stored alongside timestamps.** Both forms are kept so Phase 2 can
cross-validate one against the other — a duration that disagrees with its timestamps is
itself a quality signal.

**Cancellations keep financial fields.** A charged-then-refunded order is a real business
event. Rather than nulling the money, the model keeps it and the analysis layer filters on
`order_status == 'Delivered'`. This is documented in the requirements and enforced in the
KPI definitions.

**Status vocabulary is closed.** `Delivered`, `Cancelled by Customer`,
`Cancelled by Restaurant`, `Rejected`, `No Rider Found`, `Failed`. Raw data drifts from
this vocabulary (DQ08); the contract defines the target.

**Timestamps are naive IST.** The source export has no timezone column; inventing UTC
would create a false precision. The limitation is stated in the README and dictionary.

## 7. Contract versus raw reality

| Layer | What is enforced |
| --- | --- |
| Raw (`data/raw/`) | Column names only. Dtypes and values are dirty by design. |
| Canonical (ground truth, `data/reference/`) | Dtypes, nullability, domains, numeric bounds |
| Domain rules | Referential integrity, temporal causality, financial tie-out, status consistency |

The same `schema.yaml` drives the validator, the generated dictionary and the tests, so a
change to the contract propagates everywhere at once.
