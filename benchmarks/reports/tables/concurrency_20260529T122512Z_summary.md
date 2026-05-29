# Concurrent Overspend Summary

Raw run: `benchmarks/results/raw/concurrency_20260529T122512Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Condition | Workers | Trials | Successes Mean | Rejections Mean | Exceptions Mean | Authorized Mean | Overspend Mean | Under-Auth Mean | p95 Latency Mean (ms) | Counters Verified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Synthetic check-only | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 18.68 | n/a |
| Synthetic check-only | 20 | 5 | 20.00 | 0.00 | 0.00 | 120.00 | 20.00 | 0.00 | 18.62 | n/a |
| Synthetic check-only | 50 | 5 | 50.00 | 0.00 | 0.00 | 300.00 | 200.00 | 0.00 | 27.05 | n/a |
| Synthetic check-only | 100 | 5 | 100.00 | 0.00 | 0.00 | 600.00 | 500.00 | 0.00 | 69.48 | n/a |
| OmniClaw memory | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 12.37 | yes |
| OmniClaw memory | 20 | 5 | 16.00 | 4.00 | 0.00 | 96.00 | 0.00 | 0.00 | 16.88 | yes |
| OmniClaw memory | 50 | 5 | 16.00 | 34.00 | 0.00 | 96.00 | 0.00 | 0.00 | 35.90 | yes |
| OmniClaw memory | 100 | 5 | 16.00 | 84.00 | 0.00 | 96.00 | 0.00 | 0.00 | 80.14 | yes |
| OmniClaw Redis | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 317.87 | yes |
| OmniClaw Redis | 20 | 5 | 16.00 | 4.00 | 0.00 | 96.00 | 0.00 | 0.00 | 445.69 | yes |
| OmniClaw Redis | 50 | 5 | 16.00 | 34.00 | 0.00 | 96.00 | 0.00 | 0.00 | 468.97 | yes |
| OmniClaw Redis | 100 | 5 | 16.00 | 84.00 | 0.00 | 96.00 | 0.00 | 0.00 | 869.97 | yes |

Interpretation limits:

- This table summarizes single-process asyncio authorization behavior.
- It directly exercises `BudgetGuard.reserve/commit`, not live payment.
- Latency is local benchmark timing, not payment-rail latency.
- The recorded sweep uses integer-like budget and amount values; fractional currency precision remains a separate evaluation point.
