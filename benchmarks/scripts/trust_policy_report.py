"""Generate tables and SVG figures from a trust-policy matrix run."""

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

CASE_LABELS = {
    "above_threshold_counterparty": "Known counterparty above threshold",
    "missing_identity": "Missing identity",
    "blocklisted_recipient": "Blocklisted recipient",
    "fraud_tag": "Fraud risk tag",
    "new_agent": "New agent",
    "insufficient_feedback": "Insufficient feedback",
    "low_wts": "Low trust score",
    "high_value_requires_stronger_wts": "High value requires stronger trust",
    "missing_attestation": "Missing attestation",
    "org_whitelist_priority": "Organization whitelist priority",
}


def display_case(case_id: str) -> str:
    return CASE_LABELS.get(case_id, case_id.replace("_", " "))


def load_payload(raw_path: Path) -> dict[str, Any]:
    return json.loads(raw_path.read_text())


def write_summary_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "case_id",
        "policy_id",
        "amount_usd",
        "recipient_address",
        "identity_present",
        "organization",
        "attestations",
        "wts",
        "sample_size",
        "reputation_flags",
        "new_agent",
        "expected_verdict",
        "expected_reason",
        "actual_verdict",
        "actual_reason",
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
        "# Trust-Policy Decision Matrix",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                "| Metric | Value |",
        "| --- | ---: |",
        f"| Total cases | {summary['total_cases']} |",
        f"| Matched expectations | {summary['matched_expectations']} |",
        f"| Unexpected outcomes | {summary['unexpected_count']} |",
        f"| False automatic approvals | {summary['false_automatic_approvals']} |",
        f"| Approved outcomes | {summary['approved_count']} |",
        f"| Held outcomes | {summary['held_count']} |",
        f"| Blocked outcomes | {summary['blocked_count']} |",
        "",
        "Case matrix:",
        "",
        "| Case | Input condition | Expected | Actual | Reason | Match |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for case in payload["cases"]:
        reason = case["actual_reason"] or ""
        lines.append(
            "| {case_id} | {description} | {expected_verdict} | {actual_verdict} | "
            "{reason} | {matched} |".format(
                case_id=case["case_id"],
                description=case["description"],
                expected_verdict=case["expected_verdict"],
                actual_verdict=case["actual_verdict"],
                reason=reason,
                matched="yes" if case["matched_expectation"] else "no",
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


def write_verdict_counts_svg(payload: dict[str, Any], output_path: Path) -> None:
    summary = payload["summary"]
    values = [
        ("APPROVED", summary["approved_count"], "#2f6f4e"),
        ("HELD", summary["held_count"], "#c7821f"),
        ("BLOCKED", summary["blocked_count"], "#b03a2e"),
    ]
    max_value = max(value for _, value, _ in values) or 1
    width = 820
    height = 340
    left = 150
    top = 72
    bar_height = 46
    gap = 28
    chart_width = 520
    chart_right = left + chart_width
    svg = header(
        width,
        height,
        "Trust-Policy Outcomes by Verdict",
        "Controlled local inputs; not external trust-registry validation.",
    )
    for index, (label, value, color) in enumerate(values):
        y = top + index * (bar_height + gap)
        bar_width = chart_width * (value / max_value)
        svg.append(f'<text x="28" y="{y + 30}" text-anchor="start">{label}</text>')
        svg.append(
            f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" height="{bar_height}" '
            f'fill="{color}"/>'
        )
        label_x, anchor, inside = value_label_x(left, bar_width, chart_right)
        svg.append(f'<text x="{label_x:.1f}" y="{y + 30}" text-anchor="{anchor}" {value_style(inside)}>{value}</text>')
    svg.append(
        f'<text x="28" y="{height - 24}" class="small">Controlled local inputs; not external trust-registry validation.</text>'
    )
    svg.append("</svg>")
    write_svg(output_path, svg)


def write_case_matrix_svg(payload: dict[str, Any], output_path: Path) -> None:
    cases = payload["cases"]
    verdict_order = ["APPROVED", "HELD", "BLOCKED"]
    cell = 82
    left = 330
    top = 82
    row_height = 42
    width = left + len(verdict_order) * cell + 60
    height = top + len(cases) * row_height + 62
    colors = {
        "APPROVED": "#2f6f4e",
        "HELD": "#c7821f",
        "BLOCKED": "#b03a2e",
    }
    svg = header(width, height, "Trust-Policy Case Matrix", "Colored cell = actual local buyer-side policy verdict.")
    for index, verdict in enumerate(verdict_order):
        x = left + index * cell + cell / 2
        svg.append(f'<text x="{x:.1f}" y="63" text-anchor="middle" class="small">{verdict}</text>')
    for row, case in enumerate(cases):
        y = top + row * row_height
        svg.extend(wrapped_label(display_case(case["case_id"]), x=28, y=y + 18, max_chars=34, max_lines=2))
        for column, verdict in enumerate(verdict_order):
            selected = case["actual_verdict"] == verdict
            x = left + column * cell
            fill = colors[verdict] if selected else "#e6e6e6"
            svg.append(
                f'<rect x="{x}" y="{y}" width="{cell - 5}" height="{row_height - 6}" '
                f'fill="{fill}" stroke="#ffffff" stroke-width="2"/>'
            )
            if selected:
                svg.append(
                    f'<text x="{x + cell / 2 - 2:.1f}" y="{y + 23}" text-anchor="middle" '
                    'fill="white" class="value">yes</text>'
                )
    svg.append('<text x="28" y="63" class="value">Case / Verdict</text>')
    svg.append(
        f'<text x="28" y="{height - 36}" class="small">Colored cell = actual local buyer-side policy verdict.</text>'
    )
    svg.append(
        f'<text x="28" y="{height - 20}" class="small">Controlled local inputs; not external trust-registry validation.</text>'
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
    write_markdown(payload, Path(args.tables_dir) / f"{stem}_summary.md")
    write_verdict_counts_svg(payload, Path(args.figures_dir) / f"{stem}_verdict_counts.svg")
    write_case_matrix_svg(payload, Path(args.figures_dir) / f"{stem}_matrix.svg")

    print(f"Wrote {Path(args.processed_dir) / f'{stem}_summary.csv'}")
    print(f"Wrote {Path(args.tables_dir) / f'{stem}_summary.md'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_verdict_counts.svg'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_matrix.svg'}")


if __name__ == "__main__":
    main()
