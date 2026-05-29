"""Generate tables and SVG figures from a lifecycle enumeration run."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


RESEARCH_ROOT = Path(__file__).resolve().parents[2]


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(RESEARCH_ROOT))
    except ValueError:
        return str(resolved)


def _short_state(value: str) -> str:
    return {
        "requires_confirmation": "AwaitingConfirmation",
        "requires_review": "RequiresReview",
        "processing": "Processing",
        "requires_settlement_check": "ExternalOutcomeCheck",
        "succeeded": "Succeeded",
        "canceled": "Canceled",
        "failed": "Failed",
    }.get(value, value)


def _axis_state(value: str) -> str:
    return {
        "requires_confirmation": "Awaiting\nConfirm",
        "requires_review": "Requires\nReview",
        "processing": "Processing",
        "requires_settlement_check": "Outcome\nCheck",
        "succeeded": "Succeeded",
        "canceled": "Canceled",
        "failed": "Failed",
    }.get(value, value)


def load_payload(raw_path: Path) -> dict[str, Any]:
    return json.loads(raw_path.read_text())


def write_summary_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    fields = [
        "total_pairs",
        "accepted_transitions",
        "rejected_transitions",
        "terminal_to_executable_accepted",
        "terminal_to_nonself_accepted",
        "cancel_after_success_accepted",
        "failure_after_success_accepted",
        "processing_after_success_accepted",
        "success_after_cancel_accepted",
        "success_after_failure_accepted",
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({field: summary[field] for field in fields})


def write_markdown(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    states = summary["states"]
    accepted = {
        (event["current"], event["target"])
        for event in payload["events"]
        if event["accepted"]
    }

    lines = [
        "# Payment-Intent Lifecycle Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                "| Metric | Value |",
        "| --- | ---: |",
        f"| Total state pairs | {summary['total_pairs']} |",
        f"| Accepted transitions | {summary['accepted_transitions']} |",
        f"| Rejected transitions | {summary['rejected_transitions']} |",
        f"| Accepted terminal-to-executable transitions | {summary['terminal_to_executable_accepted']} |",
        f"| Accepted terminal-to-nonself transitions | {summary['terminal_to_nonself_accepted']} |",
        f"| Cancel after success accepted | {summary['cancel_after_success_accepted']} |",
        f"| Failure after success accepted | {summary['failure_after_success_accepted']} |",
        f"| Processing after success accepted | {summary['processing_after_success_accepted']} |",
        f"| Success after cancel accepted | {summary['success_after_cancel_accepted']} |",
        f"| Success after failure accepted | {summary['success_after_failure_accepted']} |",
        "",
        "Transition matrix:",
        "",
        "| From / To | " + " | ".join(_short_state(state) for state in states) + " |",
        "| --- | " + " | ".join("---" for _ in states) + " |",
    ]
    for current in states:
        cells = ["yes" if (current, target) in accepted else "no" for target in states]
        lines.append(f"| {_short_state(current)} | " + " | ".join(cells) + " |")

    lines.extend(
        [
            "",
            "Interpretation limits:",
            "",
            "- This table enumerates the local payment-intent transition validator.",
            "- Self-transitions are accepted as idempotent no-ops by the artifact validator.",
            "- The result does not evaluate external payment finality or every service wrapper around the validator.",
        ]
    )
    output_path.write_text("\n".join(lines) + "\n")


def write_matrix_svg(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    states = payload["summary"]["states"]
    accepted = {
        (event["current"], event["target"])
        for event in payload["events"]
        if event["accepted"]
    }
    cell = 68
    left = 164
    top = 120
    width = left + len(states) * cell + 40
    height = top + len(states) * cell + 80
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;font-size:12px;fill:#222}.title{font-size:17px;font-weight:700}.small{font-size:10px}.axis{font-weight:700}</style>',
        '<text x="30" y="32" class="title">Payment-Intent Transition Matrix</text>',
    ]
    for index, state in enumerate(states):
        x = left + index * cell + cell / 2
        for line_index, line in enumerate(_axis_state(state).split("\n")):
            svg.append(
                f'<text x="{x:.1f}" y="{78 + line_index * 12}" '
                f'text-anchor="middle" class="small">{line}</text>'
            )
        y = top + index * cell + cell / 2 + 4
        svg.append(
            f'<text x="28" y="{y:.1f}" class="small">{_short_state(state)}</text>'
        )
    for row, current in enumerate(states):
        for column, target in enumerate(states):
            ok = (current, target) in accepted
            x = left + column * cell
            y = top + row * cell
            fill = "#2f6f4e" if ok else "#d9d9d9"
            label = "yes" if ok else "no"
            svg.append(
                f'<rect x="{x}" y="{y}" width="{cell - 4}" height="{cell - 4}" '
                f'fill="{fill}" stroke="#ffffff" stroke-width="2"/>'
            )
            svg.append(
                f'<text x="{x + cell / 2 - 2:.1f}" y="{y + cell / 2 + 4:.1f}" '
                f'text-anchor="middle" fill="{"white" if ok else "#333"}">{label}</text>'
            )
    svg.append('<text x="30" y="108" class="axis">From / To</text>')
    svg.append('<text x="30" y="{:.1f}" class="small">Green = accepted, gray = rejected</text>'.format(height - 25))
    svg.append("</svg>")
    output_path.write_text("\n".join(svg) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_path")
    parser.add_argument("--processed-dir", default=str(RESEARCH_ROOT / "benchmarks/results/processed"))
    parser.add_argument("--tables-dir", default=str(RESEARCH_ROOT / "benchmarks/reports/tables"))
    parser.add_argument("--figures-dir", default=str(RESEARCH_ROOT / "benchmarks/reports/figures"))
    args = parser.parse_args()

    raw_path = Path(args.raw_path).resolve()
    payload = load_payload(raw_path)
    payload["source_raw_path"] = _display_path(raw_path)
    stem = raw_path.stem

    write_summary_csv(payload, Path(args.processed_dir) / f"{stem}_summary.csv")
    write_markdown(payload, Path(args.tables_dir) / f"{stem}_summary.md")
    write_matrix_svg(payload, Path(args.figures_dir) / f"{stem}_matrix.svg")

    print(f"Wrote {Path(args.processed_dir) / f'{stem}_summary.csv'}")
    print(f"Wrote {Path(args.tables_dir) / f'{stem}_summary.md'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_matrix.svg'}")


if __name__ == "__main__":
    main()
