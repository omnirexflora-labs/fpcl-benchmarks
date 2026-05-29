#!/usr/bin/env bash
set -euo pipefail

REDIS_URL="${REDIS_URL:-redis://localhost:6379/0}"
STORAGE_BACKENDS="${STORAGE_BACKENDS:-memory,redis}"
WORKER_COUNTS="${WORKER_COUNTS:-10,20,50,100}"
TRIALS="${TRIALS:-5}"
BUDGET="${BUDGET:-100.00}"
AMOUNT="${AMOUNT:-6.00}"

mkdir -p benchmarks/results/raw benchmarks/results/processed benchmarks/reports/tables benchmarks/reports/figures

if [[ "${STORAGE_BACKENDS}" == *redis* ]]; then
  python3 - <<'PY'
import os
import redis

url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
client = redis.Redis.from_url(url)
client.ping()
PY
fi

python3 benchmarks/scenarios/concurrency.py \
  --worker-counts "${WORKER_COUNTS}" \
  --trials "${TRIALS}" \
  --storage-backends "${STORAGE_BACKENDS}" \
  --redis-url "${REDIS_URL}" \
  --budget "${BUDGET}" \
  --amount "${AMOUNT}" \
  > /tmp/fpcl_concurrency.json

python3 benchmarks/scenarios/idempotency_retry.py --attempts 5 > /tmp/fpcl_idempotency.json
python3 benchmarks/scenarios/lifecycle.py > /tmp/fpcl_lifecycle.json
python3 benchmarks/scenarios/trust_policy.py > /tmp/fpcl_trust.json
python3 benchmarks/scenarios/audit_reconstruction.py > /tmp/fpcl_audit.json
python3 benchmarks/scenarios/outcome_unknown.py > /tmp/fpcl_outcome.json
python3 benchmarks/scenarios/overhead.py --iterations 500 --warmup-iterations 50 > /tmp/fpcl_overhead.json
python3 benchmarks/scenarios/failure_injection.py > /tmp/fpcl_failure.json

bash scripts/generate_reports.sh

echo "FPCL benchmark run complete."
