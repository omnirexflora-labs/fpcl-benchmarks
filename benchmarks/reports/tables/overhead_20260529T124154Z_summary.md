# Local Control-Plane Overhead Summary

Raw run: `benchmarks/results/raw/overhead_20260529T124154Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

Iterations per condition: `500`

Warmup iterations per condition: `50`

Live external payment rail: `False`

| Metric | Value |
| --- | --- |
| Conditions | 10 |
| Fastest condition | baseline_async_noop |
| Slowest p95 condition | combined_local_controls |
| Slowest p95 ms | 3.358151 |

Condition results:

| Condition | Median ms | p95 ms | p99 ms | Mean ms | Local microbenchmark ops/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline_async_noop | 0.020675 | 0.065739 | 0.389058 | 0.053211 | 18792.94 |
| idempotency_derivation | 0.048054 | 0.302866 | 4.276875 | 0.166454 | 6007.68 |
| authorization_binding_verify | 0.064677 | 0.895691 | 3.780282 | 0.221501 | 4514.66 |
| budget_check_memory | 0.052803 | 0.299640 | 3.036210 | 0.149430 | 6692.09 |
| budget_reserve_commit_memory | 0.157852 | 1.626698 | 4.251128 | 0.402624 | 2483.70 |
| trust_policy_evaluation | 0.032968 | 0.269996 | 2.207207 | 0.103179 | 9691.93 |
| route_detect_transfer | 0.034644 | 0.258206 | 0.964020 | 0.076168 | 13128.81 |
| route_detect_x402_exact | 0.037716 | 0.309194 | 2.323576 | 0.123837 | 8075.10 |
| route_detect_x402_gateway | 0.026542 | 0.243511 | 1.382741 | 0.085170 | 11741.20 |
| combined_local_controls | 0.495627 | 3.358151 | 5.925689 | 0.919663 | 1087.35 |

Interpretation limits:

- This measures local control-plane primitives, not live payment execution.
- This does not include network latency, recipient endpoint latency, provider latency, or payment-rail finalization latency.
- This does not evaluate crash recovery or distributed deployment overhead.
- Microbenchmark values are local-machine descriptive measurements and should not be generalized as production latency.
