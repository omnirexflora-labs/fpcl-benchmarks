# FPCL Benchmarks

This directory contains the reproducibility harness for the paper
*Policy-Constrained Financial Execution for Autonomous Agents*.

The benchmark suite is separate from the OmniClaw product repository. It uses
OmniClaw only as the implementation artifact and installs the released package
from PyPI:

```bash
omniclaw==0.0.8
```

## Scenarios

| Scenario | Question |
| --- | --- |
| `concurrency.py` | In a single-process benchmark, does `BudgetGuard.reserve/commit` avoid overspend across selected storage backends compared with a synthetic race-prone negative control? |
| `idempotency_retry.py` | Does deterministic idempotency reduce duplicate execution under retries? |
| `lifecycle.py` | Do terminal-state rules reject invalid lifecycle rollback? |
| `trust_policy.py` | Does counterparty trust policy alter automatic execution decisions? |
| `overhead.py` | What local control-plane latency overhead does policy, trust, reservation, and route selection add? |
| `audit_reconstruction.py` | Can buyer-side authorization be reconstructed from artifact records? |
| `outcome_unknown.py` | Does unknown-outcome handling block blind immediate replay in the local buyer-side intent path? |
| `failure_injection.py` | What conservative behavior is observed under selected local corruptions and injected failures? |

## Rules

- Every benchmark records the installed OmniClaw package requirement and source.
- Every benchmark records configuration. If random sampling is used, it records
  seed values; UUID run identifiers used only for isolation are labeled as such.
- Baselines are clearly labeled.
- Synthetic simulations are labeled as synthetic.
- Live rail smoke tests are separated from local deterministic tests.
- Results include limitations.

## Reproduction

From the benchmark repository root, the Docker path is:

```bash
docker compose up --build --abort-on-container-exit --exit-code-from benchmarks
```

For a local Python environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -U pip
python3 -m pip install -e .
scripts/run_benchmarks.sh
```

The commands below show the underlying deterministic local benchmark set:

```bash
python3 benchmarks/scenarios/concurrency.py \
  --worker-counts 10,20,50,100 \
  --trials 5 \
  --storage-backends memory,redis \
  --redis-url redis://localhost:6379/0 \
  --budget 100.00 \
  --amount 6.00

python3 benchmarks/scenarios/idempotency_retry.py --attempts 5
python3 benchmarks/scenarios/lifecycle.py
python3 benchmarks/scenarios/trust_policy.py
python3 benchmarks/scenarios/audit_reconstruction.py
python3 benchmarks/scenarios/outcome_unknown.py
python3 benchmarks/scenarios/overhead.py --iterations 500 --warmup-iterations 50
python3 benchmarks/scenarios/failure_injection.py
```

Generate tables and figures:

```bash
python3 benchmarks/scripts/concurrency_report.py benchmarks/results/raw/<concurrency>.json
python3 benchmarks/scripts/idempotency_report.py benchmarks/results/raw/<idempotency>.json
python3 benchmarks/scripts/lifecycle_report.py benchmarks/results/raw/<lifecycle>.json
python3 benchmarks/scripts/trust_policy_report.py benchmarks/results/raw/<trust>.json
python3 benchmarks/scripts/audit_reconstruction_report.py benchmarks/results/raw/<audit>.json
python3 benchmarks/scripts/outcome_unknown_report.py benchmarks/results/raw/<outcome>.json
python3 benchmarks/scripts/overhead_report.py benchmarks/results/raw/<overhead>.json
python3 benchmarks/scripts/failure_injection_report.py benchmarks/results/raw/<failure>.json
```

Redis is optional for the concurrency benchmark. If Redis is unavailable, run
the memory-only variant and report it separately.

## Scope

The results support bounded statements about the released OmniClaw artifact in
the tested paths. They do not establish exactly-once external payment effects,
universal payment finality, external payment-service correctness, distributed
crash safety, regulatory compliance, independent tamper-evident audit, or
production latency.
