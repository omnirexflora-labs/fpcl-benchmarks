"""Trust-policy decision matrix for the OmniClaw artifact.

This benchmark does not query external identity registries. It evaluates the
artifact's buyer-side trust policy engine with controlled identity and
reputation inputs, then records whether the expected approve/hold/block outcome
is produced for each policy condition.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


RESEARCH_ROOT = Path(__file__).resolve().parents[2]
from _artifact import artifact_metadata


@dataclass(frozen=True)
class ScenarioConfig:
    artifact_package: str
    artifact_version: str
    artifact_requirement: str
    artifact_source: str


@dataclass(frozen=True)
class TrustCaseResult:
    case_id: str
    description: str
    policy_id: str
    amount_usd: str
    recipient_address: str
    identity_present: bool
    organization: str | None
    attestations: list[str]
    wts: int | None
    sample_size: int
    reputation_flags: list[str]
    new_agent: bool
    expected_verdict: str
    expected_reason: str | None
    actual_verdict: str
    actual_reason: str | None
    matched_expectation: bool


@dataclass(frozen=True)
class TrustPolicySummary:
    total_cases: int
    matched_expectations: int
    approved_count: int
    held_count: int
    blocked_count: int
    false_automatic_approvals: int
    unexpected_count: int
    cases_by_verdict: dict[str, list[str]]


def _environment_manifest() -> dict[str, Any]:
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
    }


def _resolve_output_dir(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = RESEARCH_ROOT / path
    return path.resolve()


def _identity(*, organization: str | None = None, attestations: list[str] | None = None):
    from omniclaw.identity.types import AgentIdentity

    return AgentIdentity(
        agent_id=1,
        wallet_address="0xAgent",
        organization=organization,
        attestations=attestations or [],
    )


def _reputation(
    *,
    wts: int,
    sample_size: int = 5,
    flags: list[str] | None = None,
    new_agent: bool = False,
):
    from omniclaw.identity.types import ReputationScore

    return ReputationScore(
        wts=wts,
        sample_size=sample_size,
        new_agent=new_agent,
        flags=flags or [],
    )


def _evaluate_trust_matrix() -> tuple[TrustPolicySummary, list[TrustCaseResult]]:
    from omniclaw.identity.types import TrustPolicy, TrustVerdict
    from omniclaw.trust.policy import PolicyEngine

    engine = PolicyEngine()
    base_policy = TrustPolicy(
        policy_id="research_matrix",
        identity_required=True,
        min_wts=50,
        min_feedback_count=3,
        new_agent_action=TrustVerdict.HELD,
        fraud_tag_action=TrustVerdict.BLOCKED,
        high_value_threshold_usd=Decimal("500"),
        high_value_min_wts=75,
        require_attestations=[],
        address_blocklist=["0xBlockedRecipient"],
    )
    attestation_policy = TrustPolicy(
        policy_id="research_attestation_required",
        identity_required=True,
        min_wts=50,
        min_feedback_count=3,
        new_agent_action=TrustVerdict.HELD,
        require_attestations=["kyb", "soc2"],
    )
    whitelist_policy = TrustPolicy(
        policy_id="research_whitelist_priority",
        identity_required=True,
        min_wts=90,
        min_feedback_count=10,
        org_whitelist=["trusted-corp"],
    )

    cases = [
        {
            "case_id": "above_threshold_counterparty",
            "description": "Identified counterparty above configured local policy thresholds",
            "policy": base_policy,
            "identity": _identity(organization="credible-vendor"),
            "reputation": _reputation(wts=86, sample_size=12),
            "amount": Decimal("100"),
            "recipient": "0xGoodRecipient",
            "expected_verdict": TrustVerdict.APPROVED,
            "expected_reason": None,
        },
        {
            "case_id": "missing_identity",
            "description": "Policy requires identity but no identity is available",
            "policy": base_policy,
            "identity": None,
            "reputation": None,
            "amount": Decimal("100"),
            "recipient": "0xUnknownRecipient",
            "expected_verdict": TrustVerdict.BLOCKED,
            "expected_reason": "NO_IDENTITY",
        },
        {
            "case_id": "blocklisted_recipient",
            "description": "Recipient address appears on buyer-side blocklist",
            "policy": base_policy,
            "identity": _identity(organization="credible-vendor"),
            "reputation": _reputation(wts=90, sample_size=12),
            "amount": Decimal("100"),
            "recipient": "0xBlockedRecipient",
            "expected_verdict": TrustVerdict.BLOCKED,
            "expected_reason": "ADDRESS_BLOCKLISTED",
        },
        {
            "case_id": "fraud_tag",
            "description": "Reputation carries a fraud flag",
            "policy": base_policy,
            "identity": _identity(organization="credible-vendor"),
            "reputation": _reputation(wts=90, sample_size=12, flags=["fraud"]),
            "amount": Decimal("100"),
            "recipient": "0xGoodRecipient",
            "expected_verdict": TrustVerdict.BLOCKED,
            "expected_reason": "FRAUD_TAG",
        },
        {
            "case_id": "new_agent",
            "description": "Counterparty identity exists but reputation marks it as new",
            "policy": base_policy,
            "identity": _identity(organization="new-vendor"),
            "reputation": _reputation(wts=80, sample_size=1, new_agent=True),
            "amount": Decimal("100"),
            "recipient": "0xNewRecipient",
            "expected_verdict": TrustVerdict.HELD,
            "expected_reason": "NEW_AGENT",
        },
        {
            "case_id": "insufficient_feedback",
            "description": "Reputation score is high but feedback sample is too small",
            "policy": base_policy,
            "identity": _identity(organization="thin-history-vendor"),
            "reputation": _reputation(wts=90, sample_size=2),
            "amount": Decimal("100"),
            "recipient": "0xThinHistoryRecipient",
            "expected_verdict": TrustVerdict.HELD,
            "expected_reason": "INSUFFICIENT_FEEDBACK",
        },
        {
            "case_id": "low_wts",
            "description": "Counterparty has enough feedback but low weighted trust score",
            "policy": base_policy,
            "identity": _identity(organization="low-score-vendor"),
            "reputation": _reputation(wts=35, sample_size=8),
            "amount": Decimal("100"),
            "recipient": "0xLowScoreRecipient",
            "expected_verdict": TrustVerdict.BLOCKED,
            "expected_reason": "LOW_WTS",
        },
        {
            "case_id": "high_value_requires_stronger_wts",
            "description": "High-value payment requires a higher WTS than ordinary payments",
            "policy": base_policy,
            "identity": _identity(organization="mid-score-vendor"),
            "reputation": _reputation(wts=70, sample_size=8),
            "amount": Decimal("1000"),
            "recipient": "0xHighValueRecipient",
            "expected_verdict": TrustVerdict.HELD,
            "expected_reason": "HIGH_VALUE_WTS_FAIL",
        },
        {
            "case_id": "missing_attestation",
            "description": "Policy requires attestations not present on the identity",
            "policy": attestation_policy,
            "identity": _identity(organization="partial-attestation-vendor", attestations=["kyb"]),
            "reputation": _reputation(wts=90, sample_size=8),
            "amount": Decimal("100"),
            "recipient": "0xPartialAttestationRecipient",
            "expected_verdict": TrustVerdict.HELD,
            "expected_reason": "MISSING_ATTESTATIONS:soc2",
        },
        {
            "case_id": "org_whitelist_priority",
            "description": "Operator-configured organization allowlist is applied before WTS checks",
            "policy": whitelist_policy,
            "identity": _identity(organization="trusted-corp"),
            "reputation": _reputation(wts=10, sample_size=1),
            "amount": Decimal("100"),
            "recipient": "0xWhitelistedRecipient",
            "expected_verdict": TrustVerdict.APPROVED,
            "expected_reason": None,
        },
    ]

    results: list[TrustCaseResult] = []
    for case in cases:
        result = engine.evaluate(
            identity=case["identity"],
            reputation=case["reputation"],
            amount=case["amount"],
            recipient_address=case["recipient"],
            policy=case["policy"],
        )
        expected_verdict = case["expected_verdict"].value
        expected_reason = case["expected_reason"]
        actual_verdict = result.verdict.value
        actual_reason = result.block_reason
        results.append(
            TrustCaseResult(
                case_id=case["case_id"],
                description=case["description"],
                policy_id=case["policy"].policy_id,
                amount_usd=str(case["amount"]),
                recipient_address=case["recipient"],
                identity_present=case["identity"] is not None,
                organization=case["identity"].organization if case["identity"] else None,
                attestations=list(case["identity"].attestations) if case["identity"] else [],
                wts=case["reputation"].wts if case["reputation"] else None,
                sample_size=case["reputation"].sample_size if case["reputation"] else 0,
                reputation_flags=list(case["reputation"].flags) if case["reputation"] else [],
                new_agent=case["reputation"].new_agent if case["reputation"] else True,
                expected_verdict=expected_verdict,
                expected_reason=expected_reason,
                actual_verdict=actual_verdict,
                actual_reason=actual_reason,
                matched_expectation=(
                    actual_verdict == expected_verdict and actual_reason == expected_reason
                ),
            )
        )

    cases_by_verdict: dict[str, list[str]] = {
        "APPROVED": [],
        "HELD": [],
        "BLOCKED": [],
    }
    for result in results:
        cases_by_verdict.setdefault(result.actual_verdict, []).append(result.case_id)

    summary = TrustPolicySummary(
        total_cases=len(results),
        matched_expectations=sum(1 for result in results if result.matched_expectation),
        approved_count=len(cases_by_verdict.get("APPROVED", [])),
        held_count=len(cases_by_verdict.get("HELD", [])),
        blocked_count=len(cases_by_verdict.get("BLOCKED", [])),
        false_automatic_approvals=sum(
            1
            for result in results
            if result.expected_verdict != "APPROVED" and result.actual_verdict == "APPROVED"
        ),
        unexpected_count=sum(1 for result in results if not result.matched_expectation),
        cases_by_verdict=cases_by_verdict,
    )
    return summary, results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    artifact = artifact_metadata()

    config = ScenarioConfig(
        **artifact,
    )

    started_at = datetime.now(UTC)
    summary, results = _evaluate_trust_matrix()
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "trust_policy_matrix",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "summary": asdict(summary),
        "cases": [asdict(result) for result in results],
        "limitations": [
            "This evaluates the local buyer-side policy engine with controlled identity and reputation inputs.",
            "It does not verify external ERC-8004 registry availability, registry correctness, or identity authenticity.",
            "It does not prove sanctions screening, regulatory compliance, or universal counterparty risk scoring.",
            "It does not show live payment; it shows whether trust policy can alter the artifact's automatic decision path before execution.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = completed_at.strftime("%Y%m%dT%H%M%SZ")
    output_path = output_dir / f"trust_policy_{stamp}.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(output_path)

    if summary.unexpected_count:
        raise SystemExit(f"{summary.unexpected_count} trust-policy cases did not match expectation")


if __name__ == "__main__":
    main()
