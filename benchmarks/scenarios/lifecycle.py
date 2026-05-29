"""Payment-intent lifecycle enumeration for the OmniClaw artifact.

This benchmark does not execute payments. It enumerates the artifact's
payment-intent transition validator and records which transitions are accepted
or rejected.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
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
class TransitionEvent:
    current: str
    target: str
    accepted: bool
    terminal_source: bool
    target_executable: bool
    error: str | None


@dataclass(frozen=True)
class LifecycleSummary:
    states: list[str]
    terminal_states: list[str]
    executable_states: list[str]
    total_pairs: int
    accepted_transitions: int
    rejected_transitions: int
    terminal_to_executable_accepted: int
    terminal_to_nonself_accepted: int
    cancel_after_success_accepted: bool
    failure_after_success_accepted: bool
    processing_after_success_accepted: bool
    success_after_cancel_accepted: bool
    success_after_failure_accepted: bool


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


def _enumerate_intent_transitions() -> tuple[LifecycleSummary, list[TransitionEvent]]:
    from omniclaw.core.exceptions import ValidationError
    from omniclaw.core.state_machine import ensure_intent_transition
    from omniclaw.core.types import PaymentIntentStatus

    states = list(PaymentIntentStatus)
    terminal_states = (
        PaymentIntentStatus.SUCCEEDED,
        PaymentIntentStatus.CANCELED,
        PaymentIntentStatus.FAILED,
    )
    executable_states = (
        PaymentIntentStatus.REQUIRES_CONFIRMATION,
        PaymentIntentStatus.REQUIRES_REVIEW,
        PaymentIntentStatus.PROCESSING,
    )
    terminal_set = set(terminal_states)
    executable_set = set(executable_states)
    events: list[TransitionEvent] = []

    for current in states:
        for target in states:
            error: str | None = None
            try:
                ensure_intent_transition(current, target)
                accepted = True
            except ValidationError as exc:
                accepted = False
                error = str(exc)
            events.append(
                TransitionEvent(
                    current=current.value,
                    target=target.value,
                    accepted=accepted,
                    terminal_source=current in terminal_set,
                    target_executable=target in executable_set,
                    error=error,
                )
            )

    def accepted(current: PaymentIntentStatus, target: PaymentIntentStatus) -> bool:
        return any(
            event.current == current.value and event.target == target.value and event.accepted
            for event in events
        )

    summary = LifecycleSummary(
        states=[state.value for state in states],
        terminal_states=[state.value for state in terminal_states],
        executable_states=[state.value for state in executable_states],
        total_pairs=len(events),
        accepted_transitions=sum(1 for event in events if event.accepted),
        rejected_transitions=sum(1 for event in events if not event.accepted),
        terminal_to_executable_accepted=sum(
            1
            for event in events
            if event.accepted and event.terminal_source and event.target_executable
        ),
        terminal_to_nonself_accepted=sum(
            1
            for event in events
            if event.accepted and event.terminal_source and event.current != event.target
        ),
        cancel_after_success_accepted=accepted(
            PaymentIntentStatus.SUCCEEDED, PaymentIntentStatus.CANCELED
        ),
        failure_after_success_accepted=accepted(
            PaymentIntentStatus.SUCCEEDED, PaymentIntentStatus.FAILED
        ),
        processing_after_success_accepted=accepted(
            PaymentIntentStatus.SUCCEEDED, PaymentIntentStatus.PROCESSING
        ),
        success_after_cancel_accepted=accepted(
            PaymentIntentStatus.CANCELED, PaymentIntentStatus.SUCCEEDED
        ),
        success_after_failure_accepted=accepted(
            PaymentIntentStatus.FAILED, PaymentIntentStatus.SUCCEEDED
        ),
    )
    return summary, events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(RESEARCH_ROOT / "benchmarks" / "results" / "raw"))
    args = parser.parse_args()

    artifact = artifact_metadata()

    config = ScenarioConfig(
        **artifact,
    )

    started_at = datetime.now(UTC)
    summary, events = _enumerate_intent_transitions()
    completed_at = datetime.now(UTC)

    payload = {
        "benchmark": "intent_lifecycle_enumeration",
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "environment": _environment_manifest(),
        "config": asdict(config),
        "summary": asdict(summary),
        "events": [asdict(event) for event in events],
        "limitations": [
            "This benchmark enumerates the local payment-intent transition validator.",
            "It does not execute payments or evaluate external payment finality.",
            "It treats self-transitions as accepted because the artifact validator treats idempotent status updates as no-ops.",
            "It does not evaluate every service method that may wrap the state machine.",
        ],
    }

    output_dir = _resolve_output_dir(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"lifecycle_{started_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    output_path.write_text(json.dumps(payload, indent=2) + "\n")

    print(json.dumps(payload, indent=2))
    print(f"\nWrote {output_path}")


if __name__ == "__main__":
    main()
