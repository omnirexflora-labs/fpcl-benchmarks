"""Generate tables and SVG figures from an outcome-unknown run."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from svg_utils import header, value_label_x, value_style, wrapped_label, write_svg


RESEARCH_ROOT = Path(__file__).resolve().parents[2]


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(RESEARCH_ROOT))
    except ValueError:
        return str(resolved)


def load_payload(raw_path: Path) -> dict[str, Any]:
    return json.loads(raw_path.read_text())


def write_summary_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    fields = [
        "total_cases",
        "matched_expectations",
        "unknown_results_recorded",
        "ledger_outcome_unknown_recorded",
        "replay_blocked_count",
        "duplicate_router_attempts_after_replay",
        "reservations_retained_while_unknown",
        "reservations_released_after_finalization",
        "settled_finalizations",
        "failed_finalizations",
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({field: summary[field] for field in fields})


def write_cases_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "case_id",
        "finalization_input_settled",
        "initial_confirm_status",
        "intent_status_after_unknown",
        "reserved_after_unknown",
        "pending_settlement_count",
        "ledger_status_after_unknown",
        "ledger_metadata_outcome_unknown",
        "replay_blocked",
        "router_attempts_after_replay",
        "finalized_ledger_status",
        "final_intent_status",
        "reserved_after_finalization",
        "expected_local_resolution",
        "matched_expectation",
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for case in payload["cases"]:
            writer.writerow({field: case[field] for field in fields})


def write_markdown(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    lines = [
        "# Outcome-Unknown Replay Blocking Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                f"Live external payment rail: `{payload['config']['live_settlement']}`",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Total cases | {summary['total_cases']} |",
        f"| Matched expectations | {summary['matched_expectations']} |",
        f"| Unknown results recorded | {summary['unknown_results_recorded']} |",
        f"| Ledger outcome-unknown records | {summary['ledger_outcome_unknown_recorded']} |",
        f"| Replay blocked count | {summary['replay_blocked_count']} |",
        f"| Duplicate router attempts after replay | {summary['duplicate_router_attempts_after_replay']} |",
        f"| Reservations retained while unknown | {summary['reservations_retained_while_unknown']} |",
        f"| Reservations released after finalization | {summary['reservations_released_after_finalization']} |",
        f"| Settled finalizations | {summary['settled_finalizations']} |",
        f"| Failed finalizations | {summary['failed_finalizations']} |",
        "",
        "Case matrix:",
        "",
        "| Case | Unknown status | Intent after unknown | Ledger after unknown | Replay blocked | Router attempts | Final intent | Reserved after finalization | Match |",
        "| --- | --- | --- | --- | --- | ---: | --- | ---: | --- |",
    ]
    for case in payload["cases"]:
        lines.append(
            "| {case_id} | {unknown_status} | {intent_status} | {ledger_status} | "
            "{replay_blocked} | {attempts} | {final_intent} | {reserved_final} | {match} |".format(
                case_id=case["case_id"],
                unknown_status=case["initial_confirm_status"],
                intent_status=case["intent_status_after_unknown"],
                ledger_status=case["ledger_status_after_unknown"],
                replay_blocked="yes" if case["replay_blocked"] else "no",
                attempts=case["router_attempts_after_replay"],
                final_intent=case["final_intent_status"],
                reserved_final=case["reserved_after_finalization"],
                match="yes" if case["matched_expectation"] else "no",
            )
        )

    lines.extend(
        [
            "",
            "Interpretation limits:",
            "",
        ]
    )
    for limitation in payload["limitations"]:
        lines.append(f"- {limitation}")
    output_path.write_text("\n".join(lines) + "\n")


def write_checks_svg(payload: dict[str, Any], output_path: Path) -> None:
    summary = payload["summary"]
    checks = [
        ("Unknown recorded", summary["unknown_results_recorded"] == summary["total_cases"]),
        (
            "Ledger unknown",
            summary["ledger_outcome_unknown_recorded"] == summary["total_cases"],
        ),
        ("Replay blocked", summary["replay_blocked_count"] == summary["total_cases"]),
        ("No duplicate attempt", summary["duplicate_router_attempts_after_replay"] == 0),
        (
            "Reservation retained",
            summary["reservations_retained_while_unknown"] == summary["total_cases"],
        ),
        (
            "Reservation released",
            summary["reservations_released_after_finalization"] == summary["total_cases"],
        ),
        ("Settled path", summary["settled_finalizations"] == 1),
        ("Failed path", summary["failed_finalizations"] == 1),
    ]
    width = 900
    height = 430
    left = 270
    top = 72
    chart_right = left + 410
    bar_height = 28
    gap = 12
    svg = header(
        width,
        height,
        "Outcome-Unknown Replay Checks",
        "Mocked provider ambiguity; not exactly-once external payment evidence.",
    )
    for index, (label, passed) in enumerate(checks):
        y = top + index * (bar_height + gap)
        fill = "#2f6f4e" if passed else "#b03a2e"
        svg.extend(wrapped_label(label, x=28, y=y + 20, max_chars=32))
        svg.append(
            f'<rect x="{left}" y="{y}" width="410" height="{bar_height}" fill="{fill}"/>'
        )
        label_x, anchor, inside = value_label_x(left, 410, chart_right)
        svg.append(f'<text x="{label_x:.1f}" y="{y + 20}" text-anchor="{anchor}" {value_style(inside)}>{"pass" if passed else "fail"}</text>')
    svg.append(
        '<text x="28" y="408" class="small">Mocked provider ambiguity; not exactly-once external payment effects proof.</text>'
    )
    svg.append("</svg>")
    write_svg(output_path, svg)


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
    write_cases_csv(payload, Path(args.processed_dir) / f"{stem}_cases.csv")
    write_markdown(payload, Path(args.tables_dir) / f"{stem}_summary.md")
    write_checks_svg(payload, Path(args.figures_dir) / f"{stem}_checks.svg")

    print(f"Wrote {Path(args.processed_dir) / f'{stem}_summary.csv'}")
    print(f"Wrote {Path(args.processed_dir) / f'{stem}_cases.csv'}")
    print(f"Wrote {Path(args.tables_dir) / f'{stem}_summary.md'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_checks.svg'}")


if __name__ == "__main__":
    main()
