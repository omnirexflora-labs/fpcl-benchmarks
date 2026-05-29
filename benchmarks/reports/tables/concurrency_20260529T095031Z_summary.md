# Concurrent Overspend Summary

Raw run: `benchmarks/results/raw/concurrency_20260529T095031Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Condition | Workers | Trials | Successes Mean | Rejections Mean | Exceptions Mean | Authorized Mean | Overspend Mean | Under-Auth Mean | p95 Latency Mean (ms) | Counters Verified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Synthetic check-only | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 19.42 | n/a |
| Synthetic check-only | 20 | 5 | 20.00 | 0.00 | 0.00 | 120.00 | 20.00 | 0.00 | 29.47 | n/a |
| Synthetic check-only | 50 | 5 | 50.00 | 0.00 | 0.00 | 300.00 | 200.00 | 0.00 | 48.57 | n/a |
| Synthetic check-only | 100 | 5 | 100.00 | 0.00 | 0.00 | 600.00 | 500.00 | 0.00 | 131.03 | n/a |
| OmniClaw memory | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 22.73 | yes |
| OmniClaw memory | 20 | 5 | 16.00 | 4.00 | 0.00 | 96.00 | 0.00 | 0.00 | 45.38 | yes |
| OmniClaw memory | 50 | 5 | 16.00 | 34.00 | 0.00 | 96.00 | 0.00 | 0.00 | 60.18 | yes |
| OmniClaw memory | 100 | 5 | 16.00 | 84.00 | 0.00 | 96.00 | 0.00 | 0.00 | 144.73 | yes |
| OmniClaw Redis | 10 | 5 | 10.00 | 0.00 | 0.00 | 60.00 | 0.00 | 0.00 | 845.05 | yes |
| OmniClaw Redis | 20 | 5 | 16.00 | 4.00 | 0.00 | 96.00 | 0.00 | 0.00 | 987.95 | yes |
| OmniClaw Redis | 50 | 5 | 16.00 | 34.00 | 0.00 | 96.00 | 0.00 | 0.00 | 1241.76 | yes |
| OmniClaw Redis | 100 | 5 | 16.00 | 84.00 | 0.00 | 96.00 | 0.00 | 0.00 | 1939.65 | yes |

Interpretation limits:

- This table summarizes single-process asyncio authorization behavior.
- It directly exercises `BudgetGuard.reserve/commit`, not live payment.
- Latency is local benchmark timing, not payment-rail latency.
- The recorded sweep uses integer-like budget and amount values; fractional currency precision remains a separate evaluation point.
