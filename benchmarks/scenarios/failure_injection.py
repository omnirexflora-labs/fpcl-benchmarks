"""Narrow failure-injection scenarios for the OmniClaw artifact.

These scenarios are local and synthetic. They do not execute live payments.
The goal is to characterize selected failure behavior without claiming broad
crash-safety or distributed recovery.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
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
    benchmark_schema_version: str
    scenario_path: str
    scenario_sha256: str
    artifact_package: str
    artifact_version: str
    artifact_requirement: str
    artifact_source: str
    storage_backend: str
    live_settlement: bool
    run_id_kind: str
    command_argv: list[str]
    output_dir: str
    dependency_snapshot: dict[str, Any]


@dataclass(frozen=True)
class FailureCase:
    case_id: str
    injected_failure: str
    expected_conservative_behavior: str
    observed_behavior: str
    conservative_behavior_observed: bool
    unresolved_state_observed: bool
    requires_manual_recovery: bool
    evidence: dict[str, Any]
    limitation: str


@dataclass(frozen=True)
class FailureSummary:
    total_cases: int
    conservative_behavior_observed: int
    unresolved_state_observed: int
    requires_manual_recovery: int
    oracle_failures: int


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dependency_snapshot() -> dict[str, Any]:
    from importlib import metadata

    selected_versions: dict[str, str] = {}
    for package in [
        "aiohttp",
        "eth-account",
        "httpx",
        "pydantic",
        "redis",
        "web3",
    ]:
        try:
            selected_versions[package] = metadata.version(package)
        except Exception:
            selected_versions[package] = "not-installed"

    installed_lines: list[str] = []
    try:
        for distribution in metadata.distributions():
            name = distribution.metadata.get("Name", "")
            version = distribution.version
            if name:
                installed_lines.append(f"{name.lower()}=={version}")
    except Exception:
        pass
    installed_snapshot = "\n".join(sorted(installed_lines))

    return {
        "selected_package_versions": selected_versions,
        "installed_distributions_count": len(installed_lines),
        "installed_distributions_sha256": hashlib.sha256(
            installed_snapshot.encode()
        ).hexdigest(),
    }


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


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(RESEARCH_ROOT))
    except ValueError:
        return str(resolved)


async def _case_corrupted_reservation_amount() -> FailureCase:
    from omniclaw.intents.reservation import ReservationService
    from omniclaw.storage.memory import InMemoryStorage

    storage = InMemoryStorage()
    service = ReservationService(storage)
    await storage.save(
        service.COLLECTION,
        "intent-corrupt",
        {
            "wallet_id": "wallet-corrupt",
            "amount": "not-a-decimal",
            "intent_id": "intent-corrupt",
            "created_at": "2026-05-28T00:00:00",
        },
    )

    error = ""
    failed_closed = False
    try:
        await service.get_reserved_total("wallet-corrupt")
    except ValueError as exc:
        error = str(exc)
        failed_closed = "Corrupted reservation amount" in error

    corrupted_record_remaining = await storage.get(service.COLLECTION, "intent-corrupt")
    requires_recovery = failed_closed and corrupted_record_remaining is not None

    return FailureCase(
        case_id="corrupted_reservation_amount",
        injected_failure="fund reservation amount is non-decimal",
        expected_conservative_behavior="reserved total calculation raises instead of silently undercounting",
        observed_behavior="raised ValueError" if failed_closed else "did not fail closed",
        conservative_behavior_observed=failed_closed,
        unresolved_state_observed=requires_recovery,
        requires_manual_recovery=requires_recovery,
        evidence={
            "error": error,
            "corrupted_record_remaining": corrupted_record_remaining is not None,
        },
        limitation="This evaluates one corrupted field in the local reservation service.",
    )


async def _case_missing_budget_reservation_record() -> FailureCase:
    from omniclaw.guards.base import PaymentContext
    from omniclaw.guards.budget import BudgetGuard
    from omniclaw.storage.memory import InMemoryStorage

    storage = InMemoryStorage()
    guard = BudgetGuard(total_limit=Decimal("100.00"), name="failure_budget", storage=storage)
    context = PaymentContext(
        wallet_id="wallet-missing-budget-record",
        recipient="0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
        amount=Decimal("10.00"),
    )
    token = await guard.reserve(context)
    token_data = json.loads(token or "{}")
    reservation_key = f"budget_reservation:failure_budget:{token_data['id']}"
    deleted = await storage.delete("guard_state", reservation_key)

    error = ""
    failed_closed = False
    budget_logger = logging.getLogger("omniclaw.guards.budget")
    previous_disabled = budget_logger.disabled
    budget_logger.disabled = True
    try:
        try:
            await guard.commit(token)
        except RuntimeError as exc:
            error = str(exc)
            failed_closed = "commit failed" in error.lower()
    finally:
        budget_logger.disabled = previous_disabled

    reserved_counter = await storage.get(
        "guard_state",
        "budget:wallet-missing-budget-record:failure_budget:total:reserved",
    )
    committed_counter = await storage.get(
        "guard_state",
        "budget:wallet-missing-budget-record:failure_budget:total",
    )
    unresolved = reserved_counter == "10.00" and committed_counter is None

    return FailureCase(
        case_id="missing_budget_reservation_record",
        injected_failure="budget reservation record deleted before commit",
        expected_conservative_behavior="commit raises instead of silently committing or losing accounting state",
        observed_behavior="commit raised and reserved counter remained unresolved"
        if failed_closed and unresolved
        else "unexpected commit behavior",
        conservative_behavior_observed=failed_closed,
        unresolved_state_observed=unresolved,
        requires_manual_recovery=unresolved,
        evidence={
            "reservation_record_deleted": deleted,
            "error": error,
            "reserved_counter_after_commit_attempt": reserved_counter,
            "committed_counter_after_commit_attempt": committed_counter,
        },
        limitation="This intentionally leaves a local reserved counter requiring manual reconciliation.",
    )


async def _case_outcome_unknown_retains_reservation() -> FailureCase:
    from omniclaw.client import OmniClaw
    from omniclaw.core.exceptions import PaymentOutcomeUnknownError, ValidationError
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

    attempts = 0

    async def unknown_pay(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        raise PaymentOutcomeUnknownError(
            "payment submitted but final outcome is unknown",
            transaction_id="tx-failure-injection-unknown",
            blockchain_tx="0xfailureunknown",
            recipient=kwargs["recipient"],
            amount=kwargs["amount"],
        )

    client._router.simulate = mock_simulate
    client._router.pay = unknown_pay

    run_id = uuid.uuid4().hex
    wallet_id = f"wallet-unknown-failure-{run_id}"
    idempotency_key = f"failure-unknown-{run_id}"
    intent = await client.intent.create(
        wallet_id=wallet_id,
        recipient="0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
        amount="10.00",
        idempotency_key=idempotency_key,
    )
    result = await client.intent.confirm(intent.id)
    updated = await client.intent.get(intent.id)
    reserved = await client._reservation.get_reserved_total(wallet_id)
    pending = await client.list_pending_settlements(wallet_id=wallet_id)

    replay_blocked = False
    try:
        await client.intent.confirm(intent.id)
    except ValidationError:
        replay_blocked = True

    safe = (
        result.status.value == "outcome_unknown"
        and updated is not None
        and updated.status.value == "requires_settlement_check"
        and reserved == Decimal("10.00")
        and len(pending) == 1
        and pending[0].status.value == "outcome_unknown"
        and replay_blocked
        and attempts == 1
    )

    return FailureCase(
        case_id="outcome_unknown_retains_reservation",
        injected_failure="provider result is ambiguous after possible submission",
        expected_conservative_behavior="intent moves to settlement check, reservation remains, immediate replay is blocked",
        observed_behavior="unknown state retained and replay blocked" if safe else "unexpected unknown-outcome behavior",
        conservative_behavior_observed=safe,
        unresolved_state_observed=safe,
        requires_manual_recovery=safe,
        evidence={
            "run_id": run_id,
            "wallet_id": wallet_id,
            "intent_id": intent.id,
            "idempotency_key": idempotency_key,
            "result_status": result.status.value,
            "intent_status": updated.status.value if updated else "missing",
            "reserved_total": str(reserved),
            "pending_settlement_count": len(pending),
            "pending_ledger_status": pending[0].status.value if pending else "missing",
            "replay_blocked": replay_blocked,
            "router_attempts": attempts,
        },
        limitation="This uses mocked provider ambiguity, not authoritative live payment reconciliation.",
    )


async def _case_ledger_update_failure_after_provider_success() -> FailureCase:
    from omniclaw.client import OmniClaw
    from omniclaw.core.types import Network, PaymentMethod, PaymentResult, PaymentStatus
    from omniclaw.storage.base import register_storage_backend
    from omniclaw.storage.memory import InMemoryStorage

    class LedgerUpdateFailStorage(InMemoryStorage):
        async def update(self, collection: str, key: str, data: dict[str, Any]) -> bool:
            if collection == "ledger_entries":
                raise RuntimeError("injected ledger update failure")
            return await super().update(collection, key, data)

    register_storage_backend("failure_injection_memory", LedgerUpdateFailStorage)
    previous_storage_backend = os.environ.get("OMNICLAW_STORAGE_BACKEND")
    os.environ["OMNICLAW_STORAGE_BACKEND"] = "failure_injection_memory"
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

    async def mock_pay(*args, **kwargs):
        return PaymentResult(
            success=True,
            transaction_id="tx-provider-success-storage-fail",
            blockchain_tx="0xproviderokstoragefail",
            amount=kwargs["amount"],
            recipient=kwargs["recipient"],
            method=PaymentMethod.TRANSFER,
            status=PaymentStatus.COMPLETED,
        )

    client._router.pay = mock_pay
    raised = False
    error = ""
    run_id = uuid.uuid4().hex
    idempotency_key = f"failure-ledger-{run_id}"
    wallet_id = "wallet-ledger-update-failure"
    try:
        await client.pay(
            wallet_id=wallet_id,
            recipient="0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
            amount=Decimal("3.00"),
            skip_guards=True,
            check_trust=False,
            idempotency_key=idempotency_key,
        )
    except RuntimeError as exc:
        raised = True
        error = str(exc)

    ledger_rows = await client._storage.query("ledger_entries", filters={"wallet_id": wallet_id})
    ledger_statuses = [row.get("status") for row in ledger_rows]
    not_silent_success = raised and "injected ledger update failure" in error

    return FailureCase(
        case_id="ledger_update_failure_after_provider_success",
        injected_failure="storage update fails after mocked provider success",
        expected_conservative_behavior="client does not return a successful payment result when local ledger update fails",
        observed_behavior="exception raised; local ledger remains pre-update"
        if not_silent_success
        else "unexpectedly returned or masked success",
        conservative_behavior_observed=not_silent_success,
        unresolved_state_observed=bool(ledger_rows),
        requires_manual_recovery=bool(ledger_rows),
        evidence={
            "run_id": run_id,
            "wallet_id": wallet_id,
            "idempotency_key": idempotency_key,
            "raised": raised,
            "error": error,
            "ledger_row_count": len(ledger_rows),
            "ledger_statuses_after_failure": ledger_statuses,
        },
        limitation="This simulates local storage failure after mocked provider success; it does not prove provider reconciliation or automatic recovery.",
    )


async def _run_cases() -> tuple[FailureSummary, list[FailureCase]]:
    cases = [
        await _case_corrupted_reservation_amount(),
        await _case_missing_budget_reservation_record(),
        await _case_outcome_unknown_retains_reservation(),
        await _case_ledger_update_failure_after_provider_success(),
    ]
    summary = FailureSummary(
        total_cases=len(cases),
        conservative_behavior_observed=sum(
            1 for case in cases if case.conservative_behavior_observed
        ),
        unresolved_state_observed=sum(1 for case in cases if case.unresolved_state_observed),
        requires_manual_recovery=sum(1 for case in cases if case.requires_manual_recovery),
        oracle_failures=sum(1 for case in cases if not case.conservative_behavior_observed),
    )
    return summary, cases


async def _async_main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    artifact = artifact_metadata()
    output_dir = _resolve_output_dir(args.output_dir)
    scenario_path = Path(__file__).resolve()

    config = ScenarioConfig(
        benchmark_schema_version="failure_injection.v2",
        scenario_path=str(scenario_path.relative_to(RESEARCH_ROOT)),
        scenario_sha256=_file_sha256(scenario_path),
        **artifact,
        storage_backend="in_memory_and_injected_memory",
        live_settlement=False,
        run_id_kind="uuid_for_storage_isolation_only",
        command_argv=[
            str(Path(arg).relative_to(RESEARCH_ROOT)) if Path(arg).is_absolute() and Path(arg).is_relative_to(RESEARCH_ROOT) else arg
            for arg in sys.argv[:]
        ],
        output_dir=_display_path(output_dir),
        dependency_snapshot=_dependency_snapshot(),
    )

    started_at = datetime.now(UTC)
    summary, cases = await _run_cases()
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "narrow_failure_injection",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "summary": asdict(summary),
        "cases": [asdict(case) for case in cases],
        "limitations": [
            "These are local synthetic failure injections, not live payment failures.",
            "The benchmark does not prove crash recovery, distributed recovery, or automatic reconciliation.",
            "Unresolved states are reported as manual-recovery limitations, not hidden successes.",
            "Provider success is mocked; no external payment rail is used.",
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = completed_at.strftime("%Y%m%dT%H%M%SZ")
    output_path = output_dir / f"failure_injection_{stamp}.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(output_path)

    if summary.oracle_failures:
        raise SystemExit("One or more failure-injection cases failed its narrow oracle")


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
