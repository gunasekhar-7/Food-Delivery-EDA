# Real Public Dataset Benchmark — Zomato Delivery Operations

**Generated:** 2026-11-12T08:18:18Z  
**Public source:** `https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA/resolve/main/zomato_cleaned.csv`  
**Local file:** `data/external/zomato_operations.csv` (`sha256:a76ed049cd69...`)  
**Rows measured:** 38,964 real delivery orders

## Real-dataset findings

- **Delivery time:** median 26.00 min, mean 26.58 min, p90 40.00 min (median distance 9.22 km).
- **Traffic escalation (`Low -> Jam`):** Low 21.50 min, Medium 26.93 min, High 27.41 min, Jam 31.44 min (`Jam / Low = 1.46x`).
- **Adverse weather vs Sunny:** +5.22 min.
- **Festival vs Non-festival:** +19.27 min.
- **Distance-duration rank correlation:** Spearman rho = 0.321.

## Side-by-side vs. cleaned platform snapshot

| Metric | Real Zomato (38,964 rows) | Cleaned Platform (Delivered) |
| --- | ---: | ---: |
| Orders evaluated | 38,964 | 40,304 |
| Median distance (km) | 9.22 | 1.69 |
| Median time (min) | 26.00 | 31.93 |
| p90 time (min) | 40.00 | 55.99 |
| Traffic Jam / Low ratio | 1.46x | 1.24x |
| Adverse weather delta (min) | +5.22 | +0.66 |
| Festival delta (min) | +19.27 | -0.66 |
| Distance-time Spearman rho | 0.321 | 0.555 |

Both datasets show `Jam > Low` traffic escalation, adverse weather slowdown, and positive distance-duration correlation; however, real Zomato operations show a sharp festival penalty not captured at the same magnitude in the synthetic configuration.
