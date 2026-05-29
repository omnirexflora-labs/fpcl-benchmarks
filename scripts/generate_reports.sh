#!/usr/bin/env bash
set -euo pipefail

latest_raw() {
  local pattern="$1"
  ls -1t ${pattern} | head -n 1
}

python3 benchmarks/scripts/concurrency_report.py "$(latest_raw 'benchmarks/results/raw/concurrency_*.json')"
python3 benchmarks/scripts/idempotency_report.py "$(latest_raw 'benchmarks/results/raw/idempotency_retry_*.json')"
python3 benchmarks/scripts/lifecycle_report.py "$(latest_raw 'benchmarks/results/raw/lifecycle_*.json')"
python3 benchmarks/scripts/trust_policy_report.py "$(latest_raw 'benchmarks/results/raw/trust_policy_*.json')"
python3 benchmarks/scripts/audit_reconstruction_report.py "$(latest_raw 'benchmarks/results/raw/audit_reconstruction_*.json')"
python3 benchmarks/scripts/outcome_unknown_report.py "$(latest_raw 'benchmarks/results/raw/outcome_unknown_*.json')"
python3 benchmarks/scripts/overhead_report.py "$(latest_raw 'benchmarks/results/raw/overhead_*.json')"
python3 benchmarks/scripts/failure_injection_report.py "$(latest_raw 'benchmarks/results/raw/failure_injection_*.json')"
