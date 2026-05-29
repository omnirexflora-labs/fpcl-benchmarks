# Local Control-Plane Overhead Summary

Raw run: `benchmarks/results/raw/overhead_20260529T122645Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

Iterations per condition: `500`

Warmup iterations per condition: `50`

Live external payment rail: `False`

| Metric | Value |
| --- | --- |
| Conditions | 10 |
| Fastest condition | baseline_async_noop |
| Slowest p95 condition | combined_local_controls |
| Slowest p95 ms | 8.968633 |

Condition results:

| Condition | Median ms | p95 ms | p99 ms | Mean ms | Local microbenchmark ops/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline_async_noop | 0.021789 | 0.301728 | 4.012078 | 0.140213 | 7131.99 |
| idempotency_derivation | 0.049723 | 0.679045 | 4.367632 | 0.224655 | 4451.26 |
| authorization_binding_verify | 0.069556 | 1.492441 | 5.746537 | 0.330134 | 3029.07 |
| budget_check_memory | 0.057264 | 0.410000 | 3.400697 | 0.175550 | 5696.39 |
| budget_reserve_commit_memory | 0.251685 | 3.217039 | 7.094114 | 0.731396 | 1367.25 |
| trust_policy_evaluation | 0.038689 | 0.470254 | 5.168248 | 0.196121 | 5098.90 |
| route_detect_transfer | 0.037152 | 0.436831 | 1.383607 | 0.112870 | 8859.72 |
| route_detect_x402_exact | 0.038828 | 0.438744 | 2.184095 | 0.131769 | 7589.02 |
| route_detect_x402_gateway | 0.026537 | 0.369579 | 2.924585 | 0.129173 | 7741.58 |
| combined_local_controls | 0.669855 | 8.968633 | 15.978675 | 2.448247 | 408.46 |

Interpretation limits:

- This measures local control-plane primitives, not live payment execution.
- This does not include network latency, recipient endpoint latency, provider latency, or payment-rail finalization latency.
- This does not evaluate crash recovery or distributed deployment overhead.
- Microbenchmark values are local-machine descriptive measurements and should not be generalized as production latency.
