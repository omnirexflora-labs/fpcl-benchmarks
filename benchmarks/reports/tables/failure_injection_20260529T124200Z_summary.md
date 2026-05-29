# Narrow Failure-Injection Summary

Raw run: `benchmarks/results/raw/failure_injection_20260529T124200Z.json`

Schema: `failure_injection.v2`

Artifact: `omniclaw==0.0.8` (PyPI)

Scenario SHA-256: `04a9e6a880ea3595ebd4782dab187850c2dfbb0ab8c3f47f2ffd77cd7d128e61`

Storage backend scope: `in_memory_and_injected_memory`

Live external payment rail: `False`

| Metric | Value |
| --- | --- |
| Cases | 4 |
| Conservative behavior observed | 4 |
| Unresolved state observed | 4 |
| Requires manual recovery | 4 |
| Narrow oracle failures | 0 |

Case results:

| Case | Injected failure | Observed behavior | Conservative behavior | Manual recovery |
| --- | --- | --- | ---: | ---: |
| corrupted_reservation_amount | fund reservation amount is non-decimal | raised ValueError | True | True |
| missing_budget_reservation_record | budget reservation record deleted before commit | commit raised and reserved counter remained unresolved | True | True |
| outcome_unknown_retains_reservation | provider result is ambiguous after possible submission | unknown state retained and replay blocked | True | True |
| ledger_update_failure_after_provider_success | storage update fails after mocked provider success | exception raised; local ledger remains pre-update | True | True |

Interpretation limits:

- These are local synthetic failure injections, not live payment failures.
- The benchmark does not prove crash recovery, distributed recovery, or automatic reconciliation.
- Unresolved states are reported as manual-recovery limitations, not hidden successes.
- Provider success is mocked; no external payment rail is used.

Case-specific limits:

- `corrupted_reservation_amount`: This evaluates one corrupted field in the local reservation service.
- `missing_budget_reservation_record`: This intentionally leaves a local reserved counter requiring manual reconciliation.
- `outcome_unknown_retains_reservation`: This uses mocked provider ambiguity, not authoritative live payment reconciliation.
- `ledger_update_failure_after_provider_success`: This simulates local storage failure after mocked provider success; it does not prove provider reconciliation or automatic recovery.
