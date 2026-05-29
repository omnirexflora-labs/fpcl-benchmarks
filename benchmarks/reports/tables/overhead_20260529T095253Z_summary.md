# Local Control-Plane Overhead Summary

Raw run: `benchmarks/results/raw/overhead_20260529T095253Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

Iterations per condition: `500`

Warmup iterations per condition: `50`

Live external payment rail: `False`

| Metric | Value |
| --- | --- |
| Conditions | 10 |
| Fastest condition | baseline_async_noop |
| Slowest p95 condition | combined_local_controls |
| Slowest p95 ms | 6.536848 |

Condition results:

| Condition | Median ms | p95 ms | p99 ms | Mean ms | Local microbenchmark ops/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline_async_noop | 0.021790 | 0.317362 | 2.209077 | 0.116327 | 8596.49 |
| idempotency_derivation | 0.050566 | 0.669226 | 3.171267 | 0.198921 | 5027.13 |
| authorization_binding_verify | 0.075150 | 1.181182 | 3.090838 | 0.266075 | 3758.34 |
| budget_check_memory | 0.056991 | 2.192033 | 4.760003 | 0.343516 | 2911.07 |
| budget_reserve_commit_memory | 0.276435 | 4.473799 | 7.108077 | 1.027962 | 972.80 |
| trust_policy_evaluation | 0.033525 | 0.832209 | 3.053948 | 0.190389 | 5252.41 |
| route_detect_transfer | 0.036877 | 0.782133 | 3.352654 | 0.184715 | 5413.75 |
| route_detect_x402_exact | 0.041486 | 1.955464 | 7.276629 | 0.401755 | 2489.08 |
| route_detect_x402_gateway | 0.028216 | 0.331233 | 6.426104 | 0.215493 | 4640.52 |
| combined_local_controls | 0.753177 | 6.536848 | 8.745746 | 1.725644 | 579.49 |

Interpretation limits:

- This measures local control-plane primitives, not live payment execution.
- This does not include network latency, recipient endpoint latency, provider latency, or payment-rail finalization latency.
- This does not evaluate crash recovery or distributed deployment overhead.
- Microbenchmark values are local-machine descriptive measurements and should not be generalized as production latency.
