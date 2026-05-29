# Payment-Intent Lifecycle Summary

Raw run: `benchmarks/results/raw/lifecycle_20260529T124118Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Metric | Value |
| --- | ---: |
| Total state pairs | 49 |
| Accepted transitions | 20 |
| Rejected transitions | 29 |
| Accepted terminal-to-executable transitions | 0 |
| Accepted terminal-to-nonself transitions | 0 |
| Cancel after success accepted | False |
| Failure after success accepted | False |
| Processing after success accepted | False |
| Success after cancel accepted | False |
| Success after failure accepted | False |

Transition matrix:

| From / To | AwaitingConfirmation | RequiresReview | Processing | ExternalOutcomeCheck | Succeeded | Canceled | Failed |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AwaitingConfirmation | yes | yes | yes | no | no | yes | yes |
| RequiresReview | yes | yes | yes | no | no | yes | yes |
| Processing | no | no | yes | yes | yes | no | yes |
| ExternalOutcomeCheck | no | no | no | yes | yes | no | yes |
| Succeeded | no | no | no | no | yes | no | no |
| Canceled | no | no | no | no | no | yes | no |
| Failed | no | no | no | no | no | no | yes |

Interpretation limits:

- This table enumerates the local payment-intent transition validator.
- Self-transitions are accepted as idempotent no-ops by the artifact validator.
- The result does not evaluate external payment finality or every service wrapper around the validator.
