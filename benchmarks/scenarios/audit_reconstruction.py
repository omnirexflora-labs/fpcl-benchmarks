"""Buyer-side authorization reconstruction benchmark for the OmniClaw artifact.

This scenario executes the artifact's local intent confirmation path with a
mocked successful payment route. It then reconstructs the buyer-side audit
chain and checks whether the records link the intent authorization, execution
attempt, ledger entry, and final outcome.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock


RESEARCH_ROOT = Path(__file__).resolve().parents[2]
from _artifact import artifact_metadata


@dataclass(frozen=True)
class ScenarioConfig:
    artifact_package: str
    artifact_version: str
    artifact_requirement: str
    artifact_source: str
    payment_route: str
    storage_backend: str
    live_settlement: bool
    run_id_kind: str


@dataclass(frozen=True)
class AuditEventObservation:
    event_type: str
    event_id: str
    intent_id: str | None
    ledger_entry_id: str | None
    correlation_id: str | None
    has_event_hash: bool
    has_previous_hash: bool
    payload_keys: list[str]


@dataclass(frozen=True)
class AuditReconstructionSummary:
    required_event_types: list[str]
    observed_event_types: list[str]
    missing_event_types: list[str]
    total_audit_events_for_intent: int
    all_required_events_present: bool
    authorization_digest_matches_intent: bool
    execution_started_digest_matches_intent: bool
    policy_snapshot_hash_matches_intent: bool
    ledger_entry_linked: bool
    ledger_completed: bool
    final_intent_succeeded: bool
    wallet_chain_verified_before_tamper: bool
    tamper_detected_after_payload_change: bool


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


async def _run_reconstruction() -> tuple[AuditReconstructionSummary, list[AuditEventObservation]]:
    from omniclaw.client import OmniClaw
    from omniclaw.core.types import (
        Network,
        PaymentMethod,
        PaymentResult,
        PaymentStatus,
        SimulationResult,
    )
    from omniclaw.ledger.ledger import LedgerEntryStatus

    run_id = uuid.uuid4().hex
    wallet_id = f"wallet-audit-benchmark-{run_id}"
    recipient = "0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0"
    idempotency_key = f"audit-benchmark-{run_id}"
    required_event_types = [
        "intent.authorized",
        "intent.execution_started",
        "payment.requested",
        "policy.reserved",
        "execution.attempted",
        "payment.outcome_recorded",
        "intent.succeeded",
    ]

    previous_storage_backend = os.environ.get("OMNICLAW_STORAGE_BACKEND")
    os.environ["OMNICLAW_STORAGE_BACKEND"] = "memory"
    try:
        client = OmniClaw(
            network=Network.ARC_TESTNET,
            circle_api_key="mock_key",
            entity_secret="mock_secret",
        )
    finally:
        if previous_storage_backend is None:
            os.environ.pop("OMNICLAW_STORAGE_BACKEND", None)
        else:
            os.environ["OMNICLAW_STORAGE_BACKEND"] = previous_storage_backend
    client._wallet_service = MagicMock()
    client._wallet_service.get_usdc_balance_amount.return_value = Decimal("500.00")
    client._wallet_service.get_wallet.return_value = MagicMock(blockchain="ETH-SEPOLIA")

    async def mock_simulate(*args, **kwargs):
        return SimulationResult(would_succeed=True, route=PaymentMethod.TRANSFER)

    async def mock_pay(*args, **kwargs):
        return PaymentResult(
            success=True,
            transaction_id="tx-audit-benchmark",
            blockchain_tx="0xauditbenchmark",
            amount=kwargs["amount"],
            recipient=kwargs["recipient"],
            method=PaymentMethod.TRANSFER,
            status=PaymentStatus.COMPLETED,
        )

    client._router.simulate = mock_simulate
    client._router.pay = mock_pay

    intent = await client.intent.create(
        wallet_id=wallet_id,
        recipient=recipient,
        amount="7.50",
        purpose="audit reconstruction benchmark",
        idempotency_key=idempotency_key,
    )
    await client.intent.confirm(intent.id)

    final_intent = await client.intent.get(intent.id)
    trace = await client.audit.trace(intent_id=intent.id)
    observed_event_types = [event.event_type for event in trace]
    missing_event_types = [
        event_type for event_type in required_event_types if event_type not in observed_event_types
    ]
    authorized = next(
        (event for event in trace if event.event_type == "intent.authorized"),
        None,
    )
    execution_started = next(
        (event for event in trace if event.event_type == "intent.execution_started"),
        None,
    )
    linked_ledger_ids = {
        event.ledger_entry_id for event in trace if event.ledger_entry_id is not None
    }
    ledger_entries = await client._ledger.query(wallet_id=wallet_id)
    ledger_entry = ledger_entries[0] if ledger_entries else None

    wallet_chain_verified_before_tamper = await client.audit.verify_wallet_chain(wallet_id)
    await client._storage.update(
        client.audit.COLLECTION,
        trace[0].id,
        {"payload": {"tampered": True}},
    )
    tampered_trace = await client.audit.trace(wallet_id=wallet_id)
    tamper_detected_after_payload_change = not client.audit.verify_events(tampered_trace)

    observations = [
        AuditEventObservation(
            event_type=event.event_type,
            event_id=event.id,
            intent_id=event.intent_id,
            ledger_entry_id=event.ledger_entry_id,
            correlation_id=event.correlation_id,
            has_event_hash=bool(event.event_hash),
            has_previous_hash=bool(event.previous_hash),
            payload_keys=sorted(event.payload.keys()),
        )
        for event in trace
    ]
    summary = AuditReconstructionSummary(
        required_event_types=required_event_types,
        observed_event_types=observed_event_types,
        missing_event_types=missing_event_types,
        total_audit_events_for_intent=len(trace),
        all_required_events_present=not missing_event_types,
        authorization_digest_matches_intent=bool(
            authorized
            and authorized.payload.get("authorization_digest")
            == intent.metadata.get("authorization_digest")
        ),
        execution_started_digest_matches_intent=bool(
            execution_started
            and execution_started.payload.get("authorization_digest")
            == intent.metadata.get("authorization_digest")
        ),
        policy_snapshot_hash_matches_intent=bool(
            authorized
            and authorized.payload.get("policy_snapshot_hash")
            == intent.metadata.get("policy_snapshot_hash")
        ),
        ledger_entry_linked=bool(
            ledger_entry
            and ledger_entry.id in linked_ledger_ids
            and any(event.ledger_entry_id == ledger_entry.id for event in trace)
        ),
        ledger_completed=bool(ledger_entry and ledger_entry.status == LedgerEntryStatus.COMPLETED),
        final_intent_succeeded=bool(
            final_intent and getattr(final_intent.status, "value", final_intent.status) == "succeeded"
        ),
        wallet_chain_verified_before_tamper=wallet_chain_verified_before_tamper,
        tamper_detected_after_payload_change=tamper_detected_after_payload_change,
    )
    return summary, observations


async def _async_main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    artifact = artifact_metadata()

    config = ScenarioConfig(
        **artifact,
        payment_route="transfer",
        storage_backend="in_memory",
        live_settlement=False,
        run_id_kind="uuid_for_storage_isolation_only",
    )

    started_at = datetime.now(UTC)
    summary, observations = await _run_reconstruction()
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "audit_reconstruction",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "summary": asdict(summary),
        "events": [asdict(observation) for observation in observations],
        "limitations": [
            "This executes a local artifact path with mocked payment execution, not live payment.",
            "This evaluates reconstruction from local buyer-side records, not independent audit immutability.",
            "Local hash verification detects modified event payloads, but it is not append-only storage, external anchoring, or a signed audit log.",
            "This does not prove external service reconciliation, external payment-service correctness, or provider finality.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = completed_at.strftime("%Y%m%dT%H%M%SZ")
    output_path = output_dir / f"audit_reconstruction_{stamp}.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(output_path)

    if not summary.all_required_events_present:
        raise SystemExit(f"Missing audit events: {summary.missing_event_types}")
    if not summary.authorization_digest_matches_intent:
        raise SystemExit("Authorization digest did not match the intent metadata")
    if not summary.execution_started_digest_matches_intent:
        raise SystemExit("Execution-start digest did not match the intent metadata")
    if not summary.policy_snapshot_hash_matches_intent:
        raise SystemExit("Policy snapshot hash did not match the intent metadata")
    if not summary.ledger_entry_linked:
        raise SystemExit("No linked ledger entry was found in the audit trace")
    if not summary.ledger_completed:
        raise SystemExit("Linked local ledger entry was not completed")
    if not summary.final_intent_succeeded:
        raise SystemExit("Final local intent state was not succeeded")
    if not summary.wallet_chain_verified_before_tamper:
        raise SystemExit("Wallet audit chain failed verification before tamper check")
    if not summary.tamper_detected_after_payload_change:
        raise SystemExit("Tamper check did not detect the modified event payload")


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
