# Trust-Policy Decision Matrix

Raw run: `benchmarks/results/raw/trust_policy_20260529T095203Z.json`

Artifact: `omniclaw==0.0.8` (PyPI)

| Metric | Value |
| --- | ---: |
| Total cases | 10 |
| Matched expectations | 10 |
| Unexpected outcomes | 0 |
| False automatic approvals | 0 |
| Approved outcomes | 2 |
| Held outcomes | 4 |
| Blocked outcomes | 4 |

Case matrix:

| Case | Input condition | Expected | Actual | Reason | Match |
| --- | --- | --- | --- | --- | --- |
| above_threshold_counterparty | Identified counterparty above configured local policy thresholds | APPROVED | APPROVED |  | yes |
| missing_identity | Policy requires identity but no identity is available | BLOCKED | BLOCKED | NO_IDENTITY | yes |
| blocklisted_recipient | Recipient address appears on buyer-side blocklist | BLOCKED | BLOCKED | ADDRESS_BLOCKLISTED | yes |
| fraud_tag | Reputation carries a fraud flag | BLOCKED | BLOCKED | FRAUD_TAG | yes |
| new_agent | Counterparty identity exists but reputation marks it as new | HELD | HELD | NEW_AGENT | yes |
| insufficient_feedback | Reputation score is high but feedback sample is too small | HELD | HELD | INSUFFICIENT_FEEDBACK | yes |
| low_wts | Counterparty has enough feedback but low weighted trust score | BLOCKED | BLOCKED | LOW_WTS | yes |
| high_value_requires_stronger_wts | High-value payment requires a higher WTS than ordinary payments | HELD | HELD | HIGH_VALUE_WTS_FAIL | yes |
| missing_attestation | Policy requires attestations not present on the identity | HELD | HELD | MISSING_ATTESTATIONS:soc2 | yes |
| org_whitelist_priority | Operator-configured organization allowlist is applied before WTS checks | APPROVED | APPROVED |  | yes |

Interpretation limits:

- This evaluates the local buyer-side policy engine with controlled identity and reputation inputs.
- It does not verify external ERC-8004 registry availability, registry correctness, or identity authenticity.
- It does not prove sanctions screening, regulatory compliance, or universal counterparty risk scoring.
- It does not show live payment; it shows whether trust policy can alter the artifact's automatic decision path before execution.
