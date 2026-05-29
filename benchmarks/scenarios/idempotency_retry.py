"""Retry/idempotency benchmark for policy-constrained financial execution.

This benchmark does not execute live payments. It measures operation-identity
binding under repeated attempts and simulated provider ambiguity.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


RESEARCH_ROOT = Path(__file__).resolve().parents[2]
from _artifact import artifact_metadata


@dataclass(frozen=True)
class ScenarioConfig:
    attempts: int
    artifact_package: str
    artifact_version: str
    artifact_requirement: str
    artifact_source: str


@dataclass(frozen=True)
class AttemptEvent:
    attempt: int
    idempotency_key: str
    provider_submission_id: str
    outcome: str
    latency_ms: float
    input_variant: dict[str, Any]


@dataclass(frozen=True)
class ScenarioResult:
    name: str
    attempts: int
    unique_idempotency_keys: int
    provider_submissions: int
    deduplicated_attempts: int
    timeout_after_submission_count: int
    duplicate_submission_count: int
    false_collapse_count: int
    events: list[AttemptEvent]
    notes: list[str]


class SimulatedProvider:
    """Provider that deduplicates submissions by idempotency key."""

    def __init__(self) -> None:
        self._submissions: dict[str, str] = {}

    def submit(self, idempotency_key: str, *, force_timeout: bool) -> tuple[str, str]:
        if idempotency_key in self._submissions:
            return self._submissions[idempotency_key], "deduplicated_replay"

        submission_id = f"submission-{len(self._submissions) + 1}"
        self._submissions[idempotency_key] = submission_id
        if force_timeout:
            return submission_id, "timeout_after_submission"
        return submission_id, "submitted"

    @property
    def submission_count(self) -> int:
        return len(self._submissions)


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


def _run_condition(
    *,
    name: str,
    variants: list[dict[str, Any]],
    key_fn,
    timeout_attempts: set[int],
    notes: list[str],
    expected_distinct_business_ops: int,
) -> ScenarioResult:
    provider = SimulatedProvider()
    events: list[AttemptEvent] = []
    keys: list[str] = []
    for index, variant in enumerate(variants, start=1):
        start = time.perf_counter()
        key = key_fn(index, variant)
        submission_id, outcome = provider.submit(key, force_timeout=index in timeout_attempts)
        keys.append(key)
        events.append(
            AttemptEvent(
                attempt=index,
                idempotency_key=key,
                provider_submission_id=submission_id,
                outcome=outcome,
                latency_ms=(time.perf_counter() - start) * 1000,
                input_variant=variant,
            )
        )

    unique_keys = len(set(keys))
    provider_submissions = provider.submission_count
    deduplicated_attempts = sum(1 for event in events if event.outcome == "deduplicated_replay")
    timeout_after_submission_count = sum(
        1 for event in events if event.outcome == "timeout_after_submission"
    )
    duplicate_submission_count = max(0, provider_submissions - expected_distinct_business_ops)
    false_collapse_count = max(0, expected_distinct_business_ops - provider_submissions)
    return ScenarioResult(
        name=name,
        attempts=len(variants),
        unique_idempotency_keys=unique_keys,
        provider_submissions=provider_submissions,
        deduplicated_attempts=deduplicated_attempts,
        timeout_after_submission_count=timeout_after_submission_count,
        duplicate_submission_count=duplicate_submission_count,
        false_collapse_count=false_collapse_count,
        events=events,
        notes=notes,
    )


def build_scenarios(attempts: int) -> list[tuple[str, list[dict[str, Any]], Any, int, list[str]]]:
    from omniclaw.core.idempotency import derive_idempotency_key

    base_transfer = {
        "namespace": "transfer",
        "wallet_id": "wallet-1",
        "recipient": "0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
        "amount": "1.00",
        "purpose": "api-credit",
        "destination_chain": "BASE-SEPOLIA",
    }
    same_request = [dict(base_transfer) for _ in range(attempts)]
    numeric_variants = [
        {**base_transfer, "amount": amount}
        for amount in ["1", "1.0", "1.00", " 1.0000 ", Decimal("1.000")]
    ][:attempts]
    while len(numeric_variants) < attempts:
        numeric_variants.append({**base_transfer, "amount": "1.00"})

    semantic_variants = [
        {**base_transfer, "amount": str(index + 1)}
        for index in range(attempts)
    ]

    x402_variants = [
        {
            "namespace": "x402",
            "wallet_id": "wallet-1",
            "url": "https://api.example.com/data",
            "method": "POST",
            "request_json": {"query": "a", "limit": 10},
            "request_body": None,
            "network": "eip155:11155111",
        },
        {
            "namespace": "x402",
            "wallet_id": "wallet-1",
            "url": "https://api.example.com/data",
            "method": "POST",
            "request_json": {"limit": 10, "query": "a"},
            "request_body": None,
            "network": "eip155:11155111",
        },
    ]
    while len(x402_variants) < attempts:
        x402_variants.append(dict(x402_variants[-1]))

    def naive_key(_index: int, _variant: dict[str, Any]) -> str:
        return f"naive:{uuid.uuid4()}"

    def transfer_key(_index: int, variant: dict[str, Any]) -> str:
        return derive_idempotency_key(
            "transfer",
            variant["wallet_id"],
            variant["recipient"],
            variant["amount"],
            variant["purpose"],
            variant["destination_chain"],
        )

    def x402_key(_index: int, variant: dict[str, Any]) -> str:
        return derive_idempotency_key(
            "x402",
            variant["wallet_id"],
            variant["url"],
            variant["method"],
            variant["request_json"],
            variant["request_body"],
            variant["network"],
        )

    return [
        (
            "naive_uuid_per_attempt_retry",
            same_request,
            naive_key,
            1,
            [
                "Synthetic retry baseline that generates a new operation identity for every attempt.",
                "This is a negative control, not a claim about all non-OmniClaw systems.",
            ],
        ),
        (
            "deterministic_same_request_retry",
            same_request,
            transfer_key,
            1,
            ["Same transfer request retried with deterministic business identity."],
        ),
        (
            "deterministic_numeric_normalization_retry",
            numeric_variants,
            transfer_key,
            1,
            ["Equivalent numeric amount variants retried under deterministic identity."],
        ),
        (
            "deterministic_semantic_change_separation",
            semantic_variants,
            transfer_key,
            attempts,
            ["Semantically different payment amounts should not collapse to one identity."],
        ),
        (
            "deterministic_x402_body_normalization_retry",
            x402_variants[:attempts],
            x402_key,
            1,
            ["Equivalent x402 request JSON variants should bind to one identity."],
        ),
    ]


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported type: {type(value)!r}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    if args.attempts <= 1:
        raise SystemExit("--attempts must be greater than 1")

    artifact = artifact_metadata()

    config = ScenarioConfig(
        attempts=args.attempts,
        **artifact,
    )

    started_at = datetime.now(UTC)
    timeout_attempts = {1}
    results = [
        _run_condition(
            name=name,
            variants=variants,
            key_fn=key_fn,
            timeout_attempts=timeout_attempts,
            notes=notes,
            expected_distinct_business_ops=expected_distinct_business_ops,
        )
        for name, variants, key_fn, expected_distinct_business_ops, notes in build_scenarios(
            args.attempts
        )
    ]
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "idempotency_retry_binding",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "results": [asdict(result) for result in results],
        "limitations": [
            "This benchmark measures local operation identity binding, not live payment settlement.",
            "The provider is a deterministic simulator that deduplicates by idempotency key.",
            "The simulated provider stores deduplication state in memory and resets between conditions.",
            "The benchmark does not prove exactly-once external execution under crash or provider ambiguity.",
            "Naive UUID-per-attempt retry is a synthetic negative control.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"idempotency_retry_{started_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    output_path.write_text(json.dumps(payload, indent=2, default=_json_default) + "\n")

    print(json.dumps(payload, indent=2, default=_json_default))
    print(f"\nWrote {output_path}")


if __name__ == "__main__":
    main()
