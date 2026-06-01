# FPCL Benchmarks

Reproducibility package for *Policy-Constrained Financial Execution for
Autonomous Agents*.

This repository evaluates the released OmniClaw implementation artifact as an
installed package:

```bash
omniclaw==0.0.8
```

It imports OmniClaw only from the installed PyPI package.

## Docker Reproduction

Docker Compose starts Redis and runs the deterministic benchmark suite:

```bash
docker compose up --build --abort-on-container-exit --exit-code-from benchmarks
```

Outputs are written to:

- `benchmarks/results/raw/`
- `benchmarks/results/processed/`
- `benchmarks/reports/tables/`
- `benchmarks/reports/figures/`

## Local Reproduction

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -U pip
python3 -m pip install -e .
scripts/run_benchmarks.sh
```

If Redis is not available locally, set `STORAGE_BACKENDS=memory` before running:

```bash
STORAGE_BACKENDS=memory scripts/run_benchmarks.sh
```

## Paper Artifacts

- Paper repository: <https://github.com/omnirexflora-labs/fpcl-paper>
- Implementation artifact: <https://pypi.org/project/omniclaw/0.0.8/>
- Benchmark release: <https://github.com/omnirexflora-labs/fpcl-benchmarks/releases/tag/v0.1.0>

## Scope

The benchmark suite supports bounded statements about the tested artifact paths:
local reservation behavior, deterministic idempotency derivation, local intent
lifecycle validation, buyer-side trust policy decisions, local audit
reconstruction, local unknown-outcome handling, descriptive local overhead, and
selected synthetic failure-injection behavior.

It does not establish exactly-once external payment effects, universal payment
finality, external payment-service correctness, distributed crash safety,
regulatory compliance, independent tamper-evident audit, or production latency.
