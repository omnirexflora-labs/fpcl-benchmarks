"""Concurrent overspend benchmark for policy-constrained financial execution.

This benchmark compares:

1. A synthetic race-prone negative control with an intentional race window.
2. The OmniClaw artifact's single-process BudgetGuard reservation path
   with a selected storage backend.

The naive baseline is deliberately simple. It is a control condition for the
research question, not an implementation recommendation.
"""

from __future__ import annotations

import argparse
import asyncio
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
from statistics import mean, median
from typing import Any


RESEARCH_ROOT = Path(__file__).resolve().parents[2]
from _artifact import artifact_metadata


@dataclass(frozen=True)
class ScenarioConfig:
    worker_counts: list[int]
    storage_backends: list[str]
    trials: int
    budget: str
    amount: str
    race_delay_ms: float
    execution_delay_ms: float
    artifact_package: str
    artifact_version: str
    artifact_requirement: str
    artifact_source: str
    redis_url: str | None


@dataclass(frozen=True)
class LatencyStats:
    count: int
    p50: float
    p95: float
    p99: float
    mean: float


@dataclass(frozen=True)
class ScenarioResult:
    name: str
    trial: int
    workers: int
    successes: int
    rejections: int
    exceptions: int
    attempted_total: str
    authorized_total: str
    budget: str
    expected_max_successes: int
    under_authorized_count: int
    capacity_utilization: float
    overspend_amount: str
    overspend_rate: float
    latency_ms: dict[str, LatencyStats]
    verification: dict[str, Any]
    worker_events: list[dict[str, Any]]
    notes: list[str]


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * q)))
    return ordered[index]


def _latency_stats(values: list[float]) -> LatencyStats:
    return LatencyStats(
        count=len(values),
        p50=median(values) if values else 0.0,
        p95=_quantile(values, 0.95),
        p99=_quantile(values, 0.99),
        mean=mean(values) if values else 0.0,
    )


def _summary(
    *,
    name: str,
    trial: int,
    workers: int,
    successes: int,
    rejections: int,
    exceptions: int,
    amount: Decimal,
    budget: Decimal,
    worker_events: list[dict[str, Any]],
    verification: dict[str, Any],
    notes: list[str],
) -> ScenarioResult:
    authorized_total = amount * successes
    attempted_total = amount * (successes + rejections + exceptions)
    overspend = max(Decimal("0"), authorized_total - budget)
    expected_max_successes = min(workers, int(budget // amount))
    under_authorized_count = max(0, expected_max_successes - successes)
    latencies_by_outcome: dict[str, list[float]] = {"success": [], "rejected": [], "exception": []}
    for event in worker_events:
        outcome = str(event.get("outcome", "exception"))
        latencies_by_outcome.setdefault(outcome, []).append(float(event["latency_ms"]))
    all_latencies = [float(event["latency_ms"]) for event in worker_events]
    return ScenarioResult(
        name=name,
        trial=trial,
        workers=workers,
        successes=successes,
        rejections=rejections,
        exceptions=exceptions,
        attempted_total=str(attempted_total),
        authorized_total=str(authorized_total),
        budget=str(budget),
        expected_max_successes=expected_max_successes,
        under_authorized_count=under_authorized_count,
        capacity_utilization=float(authorized_total / budget) if budget else 0.0,
        overspend_amount=str(overspend),
        overspend_rate=float(overspend / budget) if budget else 0.0,
        latency_ms={
            "all": _latency_stats(all_latencies),
            "success": _latency_stats(latencies_by_outcome.get("success", [])),
            "rejected": _latency_stats(latencies_by_outcome.get("rejected", [])),
            "exception": _latency_stats(latencies_by_outcome.get("exception", [])),
        },
        verification=verification,
        worker_events=worker_events,
        notes=notes,
    )


async def run_naive_check_only(
    *,
    trial: int,
    workers: int,
    budget: Decimal,
    amount: Decimal,
    race_delay_ms: float,
    execution_delay_ms: float,
) -> ScenarioResult:
    spent = Decimal("0")
    successes = 0
    rejections = 0
    exceptions = 0
    worker_events: list[dict[str, Any]] = []

    async def worker(index: int) -> None:
        nonlocal spent, successes, rejections, exceptions
        start = time.perf_counter()
        outcome = "exception"
        reason = ""
        try:
            if spent + amount > budget:
                rejections += 1
                outcome = "rejected"
                reason = "budget_check_failed"
                return

            # Intentional race window: many workers can pass the check before
            # any worker commits the spend.
            await asyncio.sleep(race_delay_ms / 1000)
            await asyncio.sleep(execution_delay_ms / 1000)
            spent += amount
            successes += 1
            outcome = "success"
            reason = "authorized_without_reservation"
        except Exception:
            exceptions += 1
            reason = "exception"
        finally:
            worker_events.append(
                {
                    "worker": index,
                    "outcome": outcome,
                    "reason": reason,
                    "latency_ms": (time.perf_counter() - start) * 1000,
                }
            )

    await asyncio.gather(*(worker(i) for i in range(workers)))

    expected_authorized_total = amount * successes
    verification = {
        "measured_spent": str(spent),
        "expected_authorized_total": str(expected_authorized_total),
        "spent_matches_success_count": spent == expected_authorized_total,
    }

    return _summary(
        name="synthetic_race_prone_negative_control",
        trial=trial,
        workers=workers,
        successes=successes,
        rejections=rejections,
        exceptions=exceptions,
        amount=amount,
        budget=budget,
        worker_events=worker_events,
        verification=verification,
        notes=[
            "Synthetic race-prone negative control with no atomic reservation or locking.",
            "Race window is intentional and controlled by race_delay_ms.",
            "This is not presented as a fair representative implementation of non-OmniClaw systems.",
        ],
    )


async def run_omniclaw_reservation(
    *,
    trial: int,
    workers: int,
    storage_backend: str,
    redis_url: str | None,
    budget: Decimal,
    amount: Decimal,
    execution_delay_ms: float,
) -> ScenarioResult:
    from omniclaw.guards.base import PaymentContext
    from omniclaw.guards.budget import BudgetGuard
    from omniclaw.storage.memory import InMemoryStorage

    benchmark_prefix = f"omniclaw-research-bench:{uuid.uuid4()}"
    if storage_backend == "memory":
        storage = InMemoryStorage()
        storage_notes = ["Storage backend: InMemoryStorage."]
    elif storage_backend == "redis":
        from omniclaw.storage.redis import RedisStorage

        storage = RedisStorage(redis_url=redis_url, prefix=benchmark_prefix)
        if not await storage.health_check():
            raise SystemExit(
                "Redis storage backend was requested but Redis is unavailable. "
                "Start Redis or pass --storage-backends memory."
            )
        storage_notes = [
            "Storage backend: RedisStorage.",
            f"Redis key prefix for this run: {benchmark_prefix}.",
        ]
    else:
        raise SystemExit(f"unsupported storage backend: {storage_backend}")

    guard = BudgetGuard(total_limit=budget, name="benchmark_budget", storage=storage)
    wallet_id = f"bench-wallet-{storage_backend}-{trial}-{workers}"
    recipient = "0x742d35Cc6634C0532925a3b844Bc9e7595f5e4a0"

    successes = 0
    rejections = 0
    exceptions = 0
    worker_events: list[dict[str, Any]] = []

    async def worker(index: int) -> None:
        nonlocal successes, rejections, exceptions
        start = time.perf_counter()
        token: str | None = None
        outcome = "exception"
        reason = ""
        context = PaymentContext(
            wallet_id=wallet_id,
            recipient=recipient,
            amount=amount,
            purpose=f"benchmark-{index}",
        )
        try:
            token = await guard.reserve(context)
            await asyncio.sleep(execution_delay_ms / 1000)
            await guard.commit(token)
            successes += 1
            outcome = "success"
            reason = "reserved_and_committed"
        except ValueError:
            rejections += 1
            outcome = "rejected"
            reason = "budget_reservation_rejected"
            if token:
                await guard.release(token)
        except Exception:
            exceptions += 1
            reason = "exception"
            if token:
                await guard.release(token)
        finally:
            worker_events.append(
                {
                    "worker": index,
                    "outcome": outcome,
                    "reason": reason,
                    "latency_ms": (time.perf_counter() - start) * 1000,
                }
            )

    await asyncio.gather(*(worker(i) for i in range(workers)))

    total_key = f"budget:{wallet_id}:benchmark_budget:total"
    reserved_key = f"{total_key}:reserved"
    stored_total = await storage.get("guard_state", total_key)
    stored_reserved = await storage.get("guard_state", reserved_key)

    def parse_storage_decimal(value: Any) -> Decimal:
        if value is None:
            return Decimal("0")
        if isinstance(value, dict):
            return Decimal(str(value.get("value", "0")))
        return Decimal(str(value))

    stored_total_dec = parse_storage_decimal(stored_total)
    stored_reserved_dec = parse_storage_decimal(stored_reserved)
    expected_authorized_total = amount * successes
    verification = {
        "stored_total_key": total_key,
        "stored_reserved_key": reserved_key,
        "stored_total": str(stored_total_dec),
        "stored_reserved": str(stored_reserved_dec),
        "expected_authorized_total": str(expected_authorized_total),
        "stored_total_matches_success_count": stored_total_dec == expected_authorized_total,
        "stored_reserved_zero": stored_reserved_dec == Decimal("0"),
    }
    notes = [
        "Uses OmniClaw BudgetGuard.reserve/commit from the artifact.",
        "Uses single-process asyncio concurrency.",
        "This evaluates the BudgetGuard reservation path, not the full OmniClaw client, wallet lock, router, intent, ledger, or settlement path.",
        *storage_notes,
    ]
    if not verification["stored_total_matches_success_count"]:
        notes.append("WARNING: stored total did not match success_count * amount.")
    if not verification["stored_reserved_zero"]:
        notes.append("WARNING: reserved budget did not return to zero.")

    result = _summary(
        name=f"omniclaw_budgetguard_{storage_backend}_reservation",
        trial=trial,
        workers=workers,
        successes=successes,
        rejections=rejections,
        exceptions=exceptions,
        amount=amount,
        budget=budget,
        worker_events=worker_events,
        verification=verification,
        notes=notes,
    )
    clear = getattr(storage, "clear", None)
    if clear:
        await clear("guard_state")
    close = getattr(storage, "close", None)
    if close:
        await close()
    return result


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Unsupported type: {type(value)!r}")


def _parse_worker_counts(raw: str | None, fallback: int) -> list[int]:
    if not raw:
        return [fallback]
    counts = [int(part.strip()) for part in raw.split(",") if part.strip()]
    if not counts:
        raise SystemExit("--worker-counts must include at least one integer")
    return counts


def _parse_storage_backends(raw: str) -> list[str]:
    backends = [part.strip().lower() for part in raw.split(",") if part.strip()]
    if not backends:
        raise SystemExit("--storage-backends must include at least one backend")
    unsupported = sorted(set(backends) - {"memory", "redis"})
    if unsupported:
        raise SystemExit(f"unsupported storage backend(s): {', '.join(unsupported)}")
    return backends


def _validate_args(
    *,
    worker_counts: list[int],
    storage_backends: list[str],
    trials: int,
    budget: Decimal,
    amount: Decimal,
    race_delay_ms: float,
    execution_delay_ms: float,
) -> None:
    if any(count <= 0 for count in worker_counts):
        raise SystemExit("all worker counts must be positive")
    if not storage_backends:
        raise SystemExit("at least one storage backend is required")
    if trials <= 0:
        raise SystemExit("--trials must be positive")
    if budget <= 0:
        raise SystemExit("--budget must be positive")
    if amount <= 0:
        raise SystemExit("--amount must be positive")
    if race_delay_ms < 0:
        raise SystemExit("--race-delay-ms must be non-negative")
    if execution_delay_ms < 0:
        raise SystemExit("--execution-delay-ms must be non-negative")


def _environment_manifest() -> dict[str, Any]:
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "quantile_method": "nearest-rank via rounded zero-based index over sorted samples",
    }


def _resolve_output_dir(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = RESEARCH_ROOT / path
    return path.resolve()


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=20)
    parser.add_argument("--worker-counts", default=None, help="Comma-separated worker counts.")
    parser.add_argument(
        "--storage-backends",
        default="memory",
        help="Comma-separated storage backends to evaluate: memory,redis.",
    )
    parser.add_argument("--redis-url", default=None)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--budget", default="100.00")
    parser.add_argument("--amount", default="6.00")
    parser.add_argument("--race-delay-ms", type=float, default=10.0)
    parser.add_argument("--execution-delay-ms", type=float, default=1.0)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    artifact = artifact_metadata()

    budget = Decimal(args.budget)
    amount = Decimal(args.amount)
    worker_counts = _parse_worker_counts(args.worker_counts, args.workers)
    storage_backends = _parse_storage_backends(args.storage_backends)
    _validate_args(
        worker_counts=worker_counts,
        storage_backends=storage_backends,
        trials=args.trials,
        budget=budget,
        amount=amount,
        race_delay_ms=args.race_delay_ms,
        execution_delay_ms=args.execution_delay_ms,
    )
    config = ScenarioConfig(
        worker_counts=worker_counts,
        storage_backends=storage_backends,
        trials=args.trials,
        budget=str(budget),
        amount=str(amount),
        race_delay_ms=args.race_delay_ms,
        execution_delay_ms=args.execution_delay_ms,
        **artifact,
        redis_url=args.redis_url,
    )

    started_at = datetime.now(UTC)
    results: list[ScenarioResult] = []
    for trial in range(1, args.trials + 1):
        for workers in worker_counts:
            results.append(
                await run_naive_check_only(
                    trial=trial,
                    workers=workers,
                    budget=budget,
                    amount=amount,
                    race_delay_ms=args.race_delay_ms,
                    execution_delay_ms=args.execution_delay_ms,
                )
            )
            for storage_backend in storage_backends:
                results.append(
                    await run_omniclaw_reservation(
                        trial=trial,
                        workers=workers,
                        storage_backend=storage_backend,
                        redis_url=args.redis_url,
                        budget=budget,
                        amount=amount,
                        execution_delay_ms=args.execution_delay_ms,
                    )
                )
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "concurrent_overspend",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "results": [asdict(result) for result in results],
        "limitations": [
            "The naive baseline is a synthetic race-prone negative control, not a representative competent non-OmniClaw implementation.",
            "The OmniClaw runs use single-process asyncio concurrency.",
            "When Redis is selected, the benchmark uses RedisStorage counters with a unique key prefix for the run.",
            "The OmniClaw condition directly exercises BudgetGuard.reserve/commit, not the full client, wallet lock, intent, ledger, router, or settlement path.",
            "Production storage atomicity, backend linearizability, multi-process behavior, crashes, lock expiry, rollback failure, and live rail behavior require separate evaluation.",
            "The recorded numeric parameters may use integer-like budget and amount values; fractional currency precision should be evaluated separately when claimed.",
            "Latency fields are per-condition descriptive measurements and must not be used as end-to-end overhead evidence.",
            "This benchmark measures authorization/reservation behavior, not live payment finality.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"concurrency_{started_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    output_path.write_text(json.dumps(payload, indent=2, default=_json_default) + "\n")

    print(json.dumps(payload, indent=2, default=_json_default))
    print(f"\nWrote {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
