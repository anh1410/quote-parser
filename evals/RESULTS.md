# Eval results

11 (sample, part) pairs from 10 supplier replies, 6 fields each.

**Overall: 64/66 fields correct (97%)**

| Field | Correct |
|---|---|
| found | 11/11 |
| currency | 11/11 |
| moq | 9/11 |
| lead_time_days | 11/11 |
| validity_date | 11/11 |
| unit_price | 11/11 |

## Misses

- `07_arrowline_quote.pdf` / ESP32-WROOM-32E / **moq**: expected `1`, got `None`
- `10_reelco_forwarded.txt` / RC0805FR-0710KL / **moq**: expected `5000`, got `None`
