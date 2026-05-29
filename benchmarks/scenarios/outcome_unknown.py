"""Outcome-unknown replay blocking benchmark for the OmniClaw artifact.

This scenario uses the artifact's intent confirmation path with a mocked
payment router that raises PaymentOutcomeUnknownError. It checks that the buyer
side records the uncertain outcome, blocks immediate blind reconfirmation, keeps
the reservation while the outcome is unresolved, and resolves the local buyer
state when settlement is later finalized.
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
    storage_backend: str
    live_settlement: bool
    run_id_kind: str


@dataclass(frozen=True)
class OutcomeUnknownCase:
    case_id: str
    finalization_input_settled: bool
    initial_confirm_status: str
    intent_status_after_unknown: str
    reserved_after_unknown: str
    pending_settlement_count: int
    ledger_status_after_unknown: str
    ledger_metadata_outcome_unknown: bool
    replay_blocked: bool
    replay_error_contains_cannot_confirm: bool
    router_attempts_after_replay: int
    finalized_ledger_status: str
    final_intent_status: str
    reserved_after_finalization: str
    audit_events: list[str]
    expected_local_resolution: str
    matched_expectation: bool


@dataclass(frozen=True)
class OutcomeUnknownSummary:
    total_cases: int
    matched_expectations: int
    unknown_results_recorded: int
    ledger_outcome_unknown_recorded: int
    replay_blocked_count: int
    duplicate_router_attempts_after_replay: int
    reservations_retained_while_unknown: int
    reservations_released_after_finalization: int
    settled_finalizations: int
    failed_finalizations: int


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


async def _build_client():
    from omniclaw.client import OmniClaw
    from omniclaw.core.types import Network, PaymentMethod, SimulationResult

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

    client._router.simulate = mock_simulate
    return client


async def _run_case(*, case_id: str, settled: bool) -> OutcomeUnknownCase:
    from omniclaw.core.exceptions import PaymentOutcomeUnknownError, ValidationError
    from omniclaw.core.types import PaymentStatus

    client = await _build_client()
    run_id = uuid.uuid4().hex
    wallet_id = f"wallet-outcome-{case_id}-{run_id}"
    idempotency_key = f"outcome-{case_id}-{run_id}"
    recipient = "0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0"
    router_attempts = 0

    async def unknown_pay(*args, **kwargs):
        nonlocal router_attempts
        router_attempts += 1
        raise PaymentOutcomeUnknownError(
            "payment submitted but final outcome is unknown",
            transaction_id=f"tx-unknown-{case_id}",
            blockchain_tx=f"0xmaybe{case_id}",
            recipient=kwargs["recipient"],
            amount=kwargs["amount"],
        )

    client._router.pay = unknown_pay

    intent = await client.intent.create(
        wallet_id=wallet_id,
        recipient=recipient,
        amount="10.00",
        purpose=f"outcome unknown {case_id}",
        idempotency_key=idempotency_key,
    )
    result = await client.intent.confirm(intent.id)
    updated = await client.intent.get(intent.id)
    reserved_after_unknown = await client._reservation.get_reserved_total(wallet_id)
    pending_settlements = await client.list_pending_settlements(wallet_id=wallet_id)
    [pending_entry] = pending_settlements
    ledger_status_after_unknown = pending_entry.status.value
    ledger_metadata_outcome_unknown = bool(pending_entry.metadata.get("outcome_unknown"))

    replay_blocked = False
    replay_error_contains = False
    try:
        await client.intent.confirm(intent.id)
    except ValidationError as exc:
        replay_blocked = True
        replay_error_contains = "cannot be confirmed" in str(exc).lower()

    router_attempts_after_replay = router_attempts
    finalized = await client.finalize_pending_settlement(
        pending_entry.id,
        settled=settled,
        settlement_tx_hash=f"0xresolved{case_id}" if settled else None,
    )
    final_intent = await client.intent.get(intent.id)
    reserved_after_finalization = await client._reservation.get_reserved_total(wallet_id)
    trace = await client.audit.trace(intent_id=intent.id)
    audit_events = [event.event_type for event in trace]

    expected_status = "succeeded" if settled else "failed"
    matched = (
        result.status == PaymentStatus.OUTCOME_UNKNOWN
        and updated is not None
        and getattr(updated.status, "value", updated.status) == "requires_settlement_check"
        and reserved_after_unknown == Decimal("10.00")
        and len(pending_settlements) == 1
        and ledger_status_after_unknown == "outcome_unknown"
        and ledger_metadata_outcome_unknown
        and replay_blocked
        and router_attempts_after_replay == 1
        and final_intent is not None
        and getattr(final_intent.status, "value", final_intent.status) == expected_status
        and reserved_after_finalization == Decimal("0")
    )

    return OutcomeUnknownCase(
        case_id=case_id,
        finalization_input_settled=settled,
        initial_confirm_status=result.status.value,
        intent_status_after_unknown=getattr(updated.status, "value", str(updated.status))
        if updated
        else "missing",
        reserved_after_unknown=str(reserved_after_unknown),
        pending_settlement_count=len(pending_settlements),
        ledger_status_after_unknown=ledger_status_after_unknown,
        ledger_metadata_outcome_unknown=ledger_metadata_outcome_unknown,
        replay_blocked=replay_blocked,
        replay_error_contains_cannot_confirm=replay_error_contains,
        router_attempts_after_replay=router_attempts_after_replay,
        finalized_ledger_status=finalized.status.value,
        final_intent_status=getattr(final_intent.status, "value", str(final_intent.status))
        if final_intent
        else "missing",
        reserved_after_finalization=str(reserved_after_finalization),
        audit_events=audit_events,
        expected_local_resolution=expected_status,
        matched_expectation=matched,
    )


async def _run_cases() -> tuple[OutcomeUnknownSummary, list[OutcomeUnknownCase]]:
    cases = [
        await _run_case(case_id="settled_true", settled=True),
        await _run_case(case_id="settled_false", settled=False),
    ]
    summary = OutcomeUnknownSummary(
        total_cases=len(cases),
        matched_expectations=sum(1 for case in cases if case.matched_expectation),
        unknown_results_recorded=sum(
            1 for case in cases if case.initial_confirm_status == "outcome_unknown"
        ),
        ledger_outcome_unknown_recorded=sum(
            1
            for case in cases
            if case.ledger_status_after_unknown == "outcome_unknown"
            and case.ledger_metadata_outcome_unknown
        ),
        replay_blocked_count=sum(1 for case in cases if case.replay_blocked),
        duplicate_router_attempts_after_replay=sum(
            max(0, case.router_attempts_after_replay - 1) for case in cases
        ),
        reservations_retained_while_unknown=sum(
            1 for case in cases if case.reserved_after_unknown == "10.00"
        ),
        reservations_released_after_finalization=sum(
            1 for case in cases if case.reserved_after_finalization == "0"
        ),
        settled_finalizations=sum(1 for case in cases if case.final_intent_status == "succeeded"),
        failed_finalizations=sum(1 for case in cases if case.final_intent_status == "failed"),
    )
    return summary, cases


async def _async_main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    artifact = artifact_metadata()

    config = ScenarioConfig(
        **artifact,
        storage_backend="in_memory",
        live_settlement=False,
        run_id_kind="uuid_for_storage_isolation_only",
    )

    started_at = datetime.now(UTC)
    summary, cases = await _run_cases()
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "outcome_unknown_replay_blocking",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "summary": asdict(summary),
        "cases": [asdict(case) for case in cases],
        "limitations": [
            "This uses mocked provider ambiguity, not a live payment rail.",
            "This evaluates the local buyer-side intent path and ledger finalization hooks.",
            "This does not prove exactly-once external payment execution.",
            "This does not prove authoritative provider reconciliation or recipient-side reconciliation.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = completed_at.strftime("%Y%m%dT%H%M%SZ")
    output_path = output_dir / f"outcome_unknown_{stamp}.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(output_path)

    if summary.matched_expectations != summary.total_cases:
        raise SystemExit("One or more outcome-unknown cases failed expectation checks")
    if summary.duplicate_router_attempts_after_replay:
        raise SystemExit("Immediate replay caused an additional router attempt")


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
