# Idempotency Retry Summary

Raw run: `benchmarks/results/raw/idempotency_retry_20260529T124106Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Condition | Attempts | Unique Keys | Provider Submissions | Deduplicated Attempts | Timeouts After Submission | Duplicate Submissions | False Collapses | Mean Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Synthetic UUID retry | 5 | 5 | 5 | 0 | 1 | 4 | 0 | 0.0468 |
| Deterministic same request | 5 | 1 | 1 | 4 | 1 | 0 | 0 | 0.1817 |
| Numeric normalization | 5 | 1 | 1 | 4 | 1 | 0 | 0 | 0.0000 |
| Semantic separation | 5 | 5 | 5 | 0 | 1 | 0 | 0 | 0.1874 |
| x402 body normalization | 5 | 1 | 1 | 4 | 1 | 0 | 0 | 0.1112 |

Interpretation limits:

- This table measures local idempotency-key derivation and simulated provider deduplication.
- The synthetic UUID retry condition is a negative control for one repeated business request.
- The simulated provider keeps in-memory deduplication state and resets between benchmark conditions.
- The result does not prove exactly-once external payment execution.
- Mean latency is local key-derivation and simulator timing, not payment-rail latency.
