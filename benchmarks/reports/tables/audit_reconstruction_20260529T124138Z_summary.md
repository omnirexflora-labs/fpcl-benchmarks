# Audit Reconstruction Summary

Raw run: `benchmarks/results/raw/audit_reconstruction_20260529T124138Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Metric | Value |
| --- | ---: |
| Total audit events for intent | 7 |
| All required events present | True |
| Authorization digest matches intent | True |
| Execution-start digest matches intent | True |
| Policy snapshot hash matches intent | True |
| Ledger entry linked | True |
| Ledger completed | True |
| Final intent succeeded | True |
| Wallet chain verified before tamper | True |
| Tamper detected after payload change | True |

Required event coverage:

| Required event | Present |
| --- | --- |
| intent.authorized | yes |
| intent.execution_started | yes |
| payment.requested | yes |
| policy.reserved | yes |
| execution.attempted | yes |
| payment.outcome_recorded | yes |
| intent.succeeded | yes |

Observed event sequence:

| Index | Event type | Ledger linked | Correlation linked | Payload keys |
| ---: | --- | --- | --- | --- |
| 1 | intent.authorized | no | yes | authorization_digest, authorization_snapshot, policy_snapshot_hash, route |
| 2 | intent.execution_started | no | yes | authorization_digest |
| 3 | payment.requested | yes | yes | amount, idempotency_key, purpose, recipient, trust |
| 4 | policy.reserved | yes | yes | guards, reservation_token_count |
| 5 | execution.attempted | yes | yes | amount, recipient, route |
| 6 | payment.outcome_recorded | yes | yes | blockchain_tx, status, success, transaction_id |
| 7 | intent.succeeded | no | yes | status |

Interpretation limits:

- This executes a local artifact path with mocked payment execution, not live payment.
- This evaluates reconstruction from local buyer-side records, not independent audit immutability.
- Local hash verification detects modified event payloads, but it is not append-only storage, external anchoring, or a signed audit log.
- This does not prove external service reconciliation, external payment-service correctness, or provider finality.
