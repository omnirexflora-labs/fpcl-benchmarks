# Outcome-Unknown Replay Blocking Summary

Raw run: `benchmarks/results/raw/outcome_unknown_20260529T122630Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

Live external payment rail: `False`

| Metric | Value |
| --- | ---: |
| Total cases | 2 |
| Matched expectations | 2 |
| Unknown results recorded | 2 |
| Ledger outcome-unknown records | 2 |
| Replay blocked count | 2 |
| Duplicate router attempts after replay | 0 |
| Reservations retained while unknown | 2 |
| Reservations released after finalization | 2 |
| Settled finalizations | 1 |
| Failed finalizations | 1 |

Case matrix:

| Case | Unknown status | Intent after unknown | Ledger after unknown | Replay blocked | Router attempts | Final intent | Reserved after finalization | Match |
| --- | --- | --- | --- | --- | ---: | --- | ---: | --- |
| settled_true | outcome_unknown | requires_settlement_check | outcome_unknown | yes | 1 | succeeded | 0 | yes |
| settled_false | outcome_unknown | requires_settlement_check | outcome_unknown | yes | 1 | failed | 0 | yes |

Interpretation limits:

- This uses mocked provider ambiguity, not a live payment rail.
- This evaluates the local buyer-side intent path and ledger finalization hooks.
- This does not prove exactly-once external payment execution.
- This does not prove authoritative provider reconciliation or recipient-side reconciliation.
