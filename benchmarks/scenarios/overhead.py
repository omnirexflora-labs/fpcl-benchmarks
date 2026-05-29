"""Local control-plane overhead benchmark for the OmniClaw artifact.

This benchmark measures local artifact primitives only. It does not execute a
payment, call a live payment rail, query a paid endpoint, or measure network
latency. The goal is to characterize the local overhead of buyer-side controls
such as idempotency, authorization binding, budget reservation, trust policy,
and route detection.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import statistics
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Awaitable, Callable


RESEARCH_ROOT = Path(__file__).resolve().parents[2]
from _artifact import artifact_metadata


@dataclass(frozen=True)
class ScenarioConfig:
    artifact_package: str
    artifact_version: str
    artifact_requirement: str
    artifact_source: str
    iterations: int
    warmup_iterations: int
    storage_backend: str
    live_settlement: bool


@dataclass(frozen=True)
class OverheadResult:
    condition: str
    iterations: int
    mean_ms: float
    median_ms: float
    p95_ms: float
    p99_ms: float
    min_ms: float
    max_ms: float
    operations_per_second: float
    description: str


@dataclass(frozen=True)
class OverheadSummary:
    conditions: int
    iterations_per_condition: int
    fastest_condition: str
    slowest_condition: str
    slowest_p95_ms: float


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


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (len(sorted_values) - 1) * percentile
    lower = int(rank)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = rank - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


async def _measure(
    condition: str,
    description: str,
    operation: Callable[[], Awaitable[None]],
    *,
    iterations: int,
    warmup_iterations: int,
) -> OverheadResult:
    for _ in range(warmup_iterations):
        await operation()

    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter_ns()
        await operation()
        elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000
        samples.append(elapsed_ms)

    total_seconds = sum(samples) / 1000
    return OverheadResult(
        condition=condition,
        iterations=iterations,
        mean_ms=statistics.fmean(samples),
        median_ms=statistics.median(samples),
        p95_ms=_percentile(samples, 0.95),
        p99_ms=_percentile(samples, 0.99),
        min_ms=min(samples),
        max_ms=max(samples),
        operations_per_second=(iterations / total_seconds) if total_seconds else 0.0,
        description=description,
    )


async def _run_overhead(iterations: int, warmup_iterations: int) -> tuple[OverheadSummary, list[OverheadResult]]:
    from omniclaw.core.authorization import (
        bind_authorization,
        build_authorization_snapshot,
        verify_authorization_binding,
    )
    from omniclaw.core.config import Config
    from omniclaw.core.idempotency import derive_idempotency_key
    from omniclaw.core.types import Network
    from omniclaw.guards.base import GuardChain, PaymentContext
    from omniclaw.guards.budget import BudgetGuard
    from omniclaw.identity.types import AgentIdentity, ReputationScore, TrustPolicy
    from omniclaw.payment.router import PaymentRouter
    from omniclaw.protocols.nanopayments.adapter import NanopaymentProtocolAdapter
    from omniclaw.protocols.transfer import TransferAdapter
    from omniclaw.protocols.x402 import X402Adapter
    from omniclaw.storage.memory import InMemoryStorage
    from omniclaw.trust.policy import PolicyEngine

    async def noop() -> None:
        return None

    fixed_snapshot = build_authorization_snapshot(
        intent_id="intent-overhead",
        created_at=datetime(2026, 5, 28, tzinfo=UTC),
        wallet_id="wallet-overhead",
        recipient="0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
        amount=Decimal("1.25"),
        currency="USDC",
        purpose="overhead measurement",
        expires_at=None,
        route="transfer",
        idempotency_key="overhead-key",
        policy_snapshot_hash="policy-hash",
        execution_params={"destination_chain": "ETH-SEPOLIA"},
    )
    fixed_binding = bind_authorization(fixed_snapshot, "research-secret")

    async def idempotency() -> None:
        derive_idempotency_key(
            "payment",
            "wallet-overhead",
            "0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
            Decimal("1.2500"),
            {"route": "transfer", "purpose": "overhead measurement"},
        )

    async def authorization_binding() -> None:
        binding = bind_authorization(fixed_snapshot, "research-secret")
        verify_authorization_binding(
            stored_snapshot=binding["authorization_snapshot"],
            stored_digest=binding["authorization_digest"],
            current_snapshot=fixed_snapshot,
            secret="research-secret",
        )

    storage = InMemoryStorage()
    budget_guard = BudgetGuard(total_limit=Decimal("1000000000"), storage=storage)
    guard_chain = GuardChain([budget_guard])
    reservation_context = PaymentContext(
        wallet_id=f"wallet-overhead-{uuid.uuid4().hex}",
        recipient="0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
        amount=Decimal("0.01"),
        purpose="overhead measurement",
    )

    async def budget_check() -> None:
        result = await budget_guard.check(reservation_context)
        if not result.allowed:
            raise RuntimeError("budget check unexpectedly failed")

    async def budget_reserve_commit() -> None:
        tokens = await guard_chain.reserve(reservation_context)
        await guard_chain.commit(tokens)

    policy_engine = PolicyEngine()
    trust_policy = TrustPolicy.standard()
    identity = AgentIdentity(
        agent_id=1,
        wallet_address="0xAgent",
        organization="bench-vendor",
        attestations=["kyb"],
    )
    reputation = ReputationScore(wts=86, sample_size=12, new_agent=False, flags=[])

    async def trust_policy_eval() -> None:
        result = policy_engine.evaluate(
            identity=identity,
            reputation=reputation,
            amount=Decimal("100"),
            recipient_address="0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0",
            policy=trust_policy,
        )
        if result.verdict.value != "APPROVED":
            raise RuntimeError("trust policy unexpectedly failed")

    class WalletStub:
        def get_wallet(self, wallet_id: str):
            return type("Wallet", (), {"blockchain": "ETH-SEPOLIA"})()

    class NanoClientStub:
        has_api_key = True

    class NanoAdapterStub:
        _client = NanoClientStub()

    route_config = Config(
        circle_api_key="",
        entity_secret="",
        network=Network.ARC_TESTNET,
        buyer_mode="x402",
        enable_circle_transfer=False,
        enable_gateway=True,
        enable_x402_exact=True,
        nanopayments_enabled=True,
        nanopayments_private_key="0x" + "1" * 64,
        rpc_url="http://127.0.0.1:8545",
        storage_backend="memory",
    )
    router = PaymentRouter(route_config, WalletStub())
    router.register_adapter(NanopaymentProtocolAdapter(NanoAdapterStub(), "1.00"))
    router.register_adapter(X402Adapter(route_config, WalletStub()))
    router.register_adapter(TransferAdapter(route_config, WalletStub()))

    address = "0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0"
    url = "http://127.0.0.1:4023/compute?size=20"

    async def route_transfer() -> None:
        router.detect_method(address, source_network=Network.ETH_SEPOLIA, amount=Decimal("10"))

    async def route_x402_exact() -> None:
        router.detect_method(
            url,
            source_network=Network.ARC_TESTNET,
            amount=Decimal("0.001"),
            preferred_url_route="x402",
        )

    async def route_x402_gateway() -> None:
        router.detect_method(url, source_network=Network.ARC_TESTNET, amount=Decimal("0.001"))

    async def combined_controls() -> None:
        await idempotency()
        await authorization_binding()
        await trust_policy_eval()
        tokens = await guard_chain.reserve(reservation_context)
        router.detect_method(url, source_network=Network.ARC_TESTNET, amount=Decimal("0.001"))
        await guard_chain.commit(tokens)
        verify_authorization_binding(
            stored_snapshot=fixed_binding["authorization_snapshot"],
            stored_digest=fixed_binding["authorization_digest"],
            current_snapshot=fixed_snapshot,
            secret="research-secret",
        )

    operations: list[tuple[str, str, Callable[[], Awaitable[None]]]] = [
        ("baseline_async_noop", "Async no-op baseline for measurement overhead.", noop),
        ("idempotency_derivation", "Deterministic idempotency-key derivation.", idempotency),
        ("authorization_binding_verify", "HMAC authorization binding and verification.", authorization_binding),
        ("budget_check_memory", "BudgetGuard local check using in-memory storage.", budget_check),
        ("budget_reserve_commit_memory", "Budget reservation and commit using GuardChain and in-memory storage.", budget_reserve_commit),
        ("trust_policy_evaluation", "Local PolicyEngine trust verdict evaluation.", trust_policy_eval),
        ("route_detect_transfer", "Local route detection for direct transfer address.", route_transfer),
        ("route_detect_x402_exact", "Local route detection for x402 exact URL path.", route_x402_exact),
        ("route_detect_x402_gateway", "Local route detection for x402 Gateway/nanopayment URL path.", route_x402_gateway),
        ("combined_local_controls", "Idempotency, authorization, trust, reservation, route detection, and commit.", combined_controls),
    ]

    results = [
        await _measure(
            condition,
            description,
            operation,
            iterations=iterations,
            warmup_iterations=warmup_iterations,
        )
        for condition, description, operation in operations
    ]
    fastest = min(results, key=lambda result: result.median_ms)
    slowest = max(results, key=lambda result: result.p95_ms)
    summary = OverheadSummary(
        conditions=len(results),
        iterations_per_condition=iterations,
        fastest_condition=fastest.condition,
        slowest_condition=slowest.condition,
        slowest_p95_ms=slowest.p95_ms,
    )
    return summary, results


async def _async_main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    parser.add_argument("--iterations", type=int, default=500)
    parser.add_argument("--warmup-iterations", type=int, default=50)
    args = parser.parse_args()

    if args.iterations <= 0 or args.warmup_iterations < 0:
        raise SystemExit("iterations must be positive and warmup-iterations cannot be negative")

    artifact = artifact_metadata()

    config = ScenarioConfig(
        **artifact,
        iterations=args.iterations,
        warmup_iterations=args.warmup_iterations,
        storage_backend="in_memory",
        live_settlement=False,
    )

    started_at = datetime.now(UTC)
    summary, results = await _run_overhead(args.iterations, args.warmup_iterations)
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "local_control_plane_overhead",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "summary": asdict(summary),
        "results": [asdict(result) for result in results],
        "limitations": [
            "This measures local control-plane primitives, not live payment execution.",
            "This does not include network latency, recipient endpoint latency, provider latency, or payment-rail finalization latency.",
            "This does not evaluate crash recovery or distributed deployment overhead.",
            "Microbenchmark values are local-machine descriptive measurements and should not be generalized as production latency.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = completed_at.strftime("%Y%m%dT%H%M%SZ")
    output_path = output_dir / f"overhead_{stamp}.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(output_path)


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
