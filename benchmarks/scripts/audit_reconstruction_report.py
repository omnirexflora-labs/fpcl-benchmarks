"""Generate tables and SVG figures from an audit reconstruction run."""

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
        "total_audit_events_for_intent",
        "all_required_events_present",
        "authorization_digest_matches_intent",
        "execution_started_digest_matches_intent",
        "policy_snapshot_hash_matches_intent",
        "ledger_entry_linked",
        "local_ledger_completed_mocked_execution",
        "local_final_intent_succeeded_mocked_execution",
        "local_wallet_chain_verified_before_tamper",
        "local_tamper_detected_after_payload_change",
        "missing_event_types",
    ]
    row = dict(summary)
    row["local_ledger_completed_mocked_execution"] = summary["ledger_completed"]
    row["local_final_intent_succeeded_mocked_execution"] = summary["final_intent_succeeded"]
    row["local_wallet_chain_verified_before_tamper"] = summary[
        "wallet_chain_verified_before_tamper"
    ]
    row["local_tamper_detected_after_payload_change"] = summary[
        "tamper_detected_after_payload_change"
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow({field: row[field] for field in fields})


def write_events_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "event_type",
        "event_id",
        "intent_id",
        "ledger_entry_id",
        "correlation_id",
        "has_event_hash",
        "has_previous_hash",
        "payload_keys",
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for event in payload["events"]:
            writer.writerow({field: event[field] for field in fields})


def write_markdown(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    lines = [
        "# Audit Reconstruction Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                "| Metric | Value |",
        "| --- | ---: |",
        f"| Total audit events for intent | {summary['total_audit_events_for_intent']} |",
        f"| All required events present | {summary['all_required_events_present']} |",
        f"| Authorization digest matches intent | {summary['authorization_digest_matches_intent']} |",
        f"| Execution-start digest matches intent | {summary['execution_started_digest_matches_intent']} |",
        f"| Policy snapshot hash matches intent | {summary['policy_snapshot_hash_matches_intent']} |",
        f"| Ledger entry linked | {summary['ledger_entry_linked']} |",
        f"| Ledger completed | {summary['ledger_completed']} |",
        f"| Final intent succeeded | {summary['final_intent_succeeded']} |",
        f"| Wallet chain verified before tamper | {summary['wallet_chain_verified_before_tamper']} |",
        f"| Tamper detected after payload change | {summary['tamper_detected_after_payload_change']} |",
        "",
        "Required event coverage:",
        "",
        "| Required event | Present |",
        "| --- | --- |",
    ]
    observed = set(summary["observed_event_types"])
    for event_type in summary["required_event_types"]:
        lines.append(f"| {event_type} | {'yes' if event_type in observed else 'no'} |")

    lines.extend(
        [
            "",
            "Observed event sequence:",
            "",
            "| Index | Event type | Ledger linked | Correlation linked | Payload keys |",
            "| ---: | --- | --- | --- | --- |",
        ]
    )
    for index, event in enumerate(payload["events"], start=1):
        lines.append(
            "| {index} | {event_type} | {ledger_linked} | {correlation_linked} | {payload_keys} |".format(
                index=index,
                event_type=event["event_type"],
                ledger_linked="yes" if event["ledger_entry_id"] else "no",
                correlation_linked="yes" if event["correlation_id"] else "no",
                payload_keys=", ".join(event["payload_keys"]),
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


def write_coverage_svg(payload: dict[str, Any], output_path: Path) -> None:
    summary = payload["summary"]
    required = summary["required_event_types"]
    observed = set(summary["observed_event_types"])
    cell_width = 132
    left = 42
    top = 82
    width = left + len(required) * cell_width + 42
    height = 250
    svg = header(
        width,
        height,
        "Audit Reconstruction Event Coverage",
        "Local artifact records with mocked payment execution.",
    )
    for index, event_type in enumerate(required):
        x = left + index * cell_width
        present = event_type in observed
        fill = "#2f6f4e" if present else "#d9d9d9"
        label = event_type.replace(".", ".\n")
        svg.append(
            f'<rect x="{x}" y="{top}" width="{cell_width - 8}" height="54" fill="{fill}" '
            'stroke="#ffffff" stroke-width="2"/>'
        )
        svg.append(f'<text x="{x + cell_width / 2 - 4:.1f}" y="{top + 33}" text-anchor="middle" class="value">{"present" if present else "missing"}</text>')
        svg.extend(wrapped_label(label.replace(".\n", "."), x=x + 4, y=top + 78, max_chars=16, line_height=12))
    svg.append(
        f'<text x="28" y="{height - 28}" class="small">Not independent audit immutability.</text>'
    )
    svg.append("</svg>")
    write_svg(output_path, svg)


def write_checks_svg(payload: dict[str, Any], output_path: Path) -> None:
    summary = payload["summary"]
    checks = [
        ("Auth digest", summary["authorization_digest_matches_intent"]),
        ("Execution digest", summary["execution_started_digest_matches_intent"]),
        ("Policy snapshot", summary["policy_snapshot_hash_matches_intent"]),
        ("Ledger linked", summary["ledger_entry_linked"]),
        ("Local ledger completed", summary["ledger_completed"]),
        ("Local intent succeeded", summary["final_intent_succeeded"]),
        ("Local chain verifies", summary["wallet_chain_verified_before_tamper"]),
        ("Local tamper detected", summary["tamper_detected_after_payload_change"]),
    ]
    width = 900
    height = 430
    left = 260
    top = 72
    chart_right = left + 420
    bar_height = 28
    gap = 12
    svg = header(width, height, "Audit Reconstruction Checks", "Local artifact with mocked payment execution.")
    for index, (label, passed) in enumerate(checks):
        y = top + index * (bar_height + gap)
        fill = "#2f6f4e" if passed else "#b03a2e"
        svg.extend(wrapped_label(label, x=28, y=y + 20, max_chars=30))
        svg.append(
            f'<rect x="{left}" y="{y}" width="420" height="{bar_height}" fill="{fill}"/>'
        )
        label_x, anchor, inside = value_label_x(left, 420, chart_right)
        svg.append(f'<text x="{label_x:.1f}" y="{y + 20}" text-anchor="{anchor}" {value_style(inside)}>{"pass" if passed else "fail"}</text>')
    svg.append(
        '<text x="28" y="412" class="small">Local artifact with mocked payment execution; not independent audit immutability or live payment.</text>'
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
    write_events_csv(payload, Path(args.processed_dir) / f"{stem}_events.csv")
    write_markdown(payload, Path(args.tables_dir) / f"{stem}_summary.md")
    write_coverage_svg(payload, Path(args.figures_dir) / f"{stem}_coverage.svg")
    write_checks_svg(payload, Path(args.figures_dir) / f"{stem}_checks.svg")

    print(f"Wrote {Path(args.processed_dir) / f'{stem}_summary.csv'}")
    print(f"Wrote {Path(args.processed_dir) / f'{stem}_events.csv'}")
    print(f"Wrote {Path(args.tables_dir) / f'{stem}_summary.md'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_coverage.svg'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_checks.svg'}")


if __name__ == "__main__":
    main()
