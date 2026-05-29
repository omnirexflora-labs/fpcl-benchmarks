# Concurrent Overspend Summary

Raw run: `benchmarks/results/raw/concurrency_20260529T124036Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Condition | Workers | Trials | Successes Mean | Rejections Mean | Exceptions Mean | Authorized Mean | Overspend Mean | Under-Auth Mean | p95 Latency Mean (ms) | Counters Verified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Synthetic check-only | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 20.30 | n/a |
| Synthetic check-only | 20 | 5 | 20.00 | 0.00 | 0.00 | 120.00 | 20.00 | 0.00 | 20.98 | n/a |
| Synthetic check-only | 50 | 5 | 50.00 | 0.00 | 0.00 | 300.00 | 200.00 | 0.00 | 39.59 | n/a |
| Synthetic check-only | 100 | 5 | 100.00 | 0.00 | 0.00 | 600.00 | 500.00 | 0.00 | 42.84 | n/a |
| OmniClaw memory | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 9.39 | yes |
| OmniClaw memory | 20 | 5 | 16.00 | 4.00 | 0.00 | 96.00 | 0.00 | 0.00 | 13.37 | yes |
| OmniClaw memory | 50 | 5 | 16.00 | 34.00 | 0.00 | 96.00 | 0.00 | 0.00 | 43.14 | yes |
| OmniClaw memory | 100 | 5 | 16.00 | 84.00 | 0.00 | 96.00 | 0.00 | 0.00 | 65.91 | yes |
| OmniClaw Redis | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 353.11 | yes |
| OmniClaw Redis | 20 | 5 | 16.00 | 4.00 | 0.00 | 96.00 | 0.00 | 0.00 | 562.14 | yes |
| OmniClaw Redis | 50 | 5 | 16.00 | 34.00 | 0.00 | 96.00 | 0.00 | 0.00 | 571.44 | yes |
| OmniClaw Redis | 100 | 5 | 16.00 | 84.00 | 0.00 | 96.00 | 0.00 | 0.00 | 1050.99 | yes |

Interpretation limits:

- This table summarizes single-process asyncio authorization behavior.
- It directly exercises `BudgetGuard.reserve/commit`, not live payment.
- Latency is local benchmark timing, not payment-rail latency.
- The recorded sweep uses integer-like budget and amount values; fractional currency precision remains a separate evaluation point.
