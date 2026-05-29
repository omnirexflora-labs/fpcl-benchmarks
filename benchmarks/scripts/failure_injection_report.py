"""Generate tables and SVG figures from a narrow failure-injection run."""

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
    fields = [
        "total_cases",
        "conservative_behavior_observed",
        "unresolved_state_observed",
        "requires_manual_recovery",
        "oracle_failures",
        "live_settlement",
        "storage_backend",
        "artifact_requirement",
        "artifact_source",
        "benchmark_schema_version",
        "scenario_sha256",
    ]
    summary = payload["summary"]
    config = payload["config"]
    row = {
        "total_cases": summary["total_cases"],
        "conservative_behavior_observed": summary["conservative_behavior_observed"],
        "unresolved_state_observed": summary["unresolved_state_observed"],
        "requires_manual_recovery": summary["requires_manual_recovery"],
        "oracle_failures": summary["oracle_failures"],
        "live_settlement": config["live_settlement"],
        "storage_backend": config["storage_backend"],
        "artifact_requirement": config["artifact_requirement"],
        "artifact_source": config["artifact_source"],
        "benchmark_schema_version": config["benchmark_schema_version"],
        "scenario_sha256": config["scenario_sha256"],
    }
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow(row)


def write_cases_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "case_id",
        "injected_failure",
        "expected_conservative_behavior",
        "observed_behavior",
        "conservative_behavior_observed",
        "unresolved_state_observed",
        "requires_manual_recovery",
        "limitation",
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for case in payload["cases"]:
            writer.writerow({field: case[field] for field in fields})


def write_markdown(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    config = payload["config"]
    lines = [
        "# Narrow Failure-Injection Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Schema: `{config['benchmark_schema_version']}`",
        "",
        f"Artifact: `{config['artifact_requirement']}` ({config['artifact_source']})",
        "",
        f"Scenario SHA-256: `{config['scenario_sha256']}`",
        "",
        f"Storage backend scope: `{config['storage_backend']}`",
        "",
        f"Live external payment rail: `{config['live_settlement']}`",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Cases | {summary['total_cases']} |",
        f"| Conservative behavior observed | {summary['conservative_behavior_observed']} |",
        f"| Unresolved state observed | {summary['unresolved_state_observed']} |",
        f"| Requires manual recovery | {summary['requires_manual_recovery']} |",
        f"| Narrow oracle failures | {summary['oracle_failures']} |",
        "",
        "Case results:",
        "",
        "| Case | Injected failure | Observed behavior | Conservative behavior | Manual recovery |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for case in payload["cases"]:
        lines.append(
            "| {case_id} | {failure} | {observed} | {safe} | {manual} |".format(
                case_id=case["case_id"],
                failure=case["injected_failure"],
                observed=case["observed_behavior"],
                safe=case["conservative_behavior_observed"],
                manual=case["requires_manual_recovery"],
            )
        )

    lines.extend(["", "Interpretation limits:", ""])
    for limitation in payload["limitations"]:
        lines.append(f"- {limitation}")
    lines.extend(["", "Case-specific limits:", ""])
    for case in payload["cases"]:
        lines.append(f"- `{case['case_id']}`: {case['limitation']}")
    output_path.write_text("\n".join(lines) + "\n")


def write_case_outcomes_svg(payload: dict[str, Any], output_path: Path) -> None:
    cases = payload["cases"]
    width = 1040
    row_height = 50
    top = 82
    left = 420
    height = top + len(cases) * row_height + 76
    svg = header(
        width,
        height,
        "Narrow Failure-Injection Case Outcomes",
        "Filled cells indicate observed behavior in a local synthetic injection.",
    )
    svg.extend([
        f'<text x="{left}" y="{top - 10}" class="small">Conservative</text>',
        f'<text x="{left + 100}" y="{top - 10}" class="small">Unresolved</text>',
        f'<text x="{left + 230}" y="{top - 10}" class="small">Manual recovery</text>',
    ])
    for index, case in enumerate(cases):
        y = top + index * row_height
        svg.extend(wrapped_label(case["case_id"], x=28, y=y + 18, max_chars=42))
        values = [
            case["conservative_behavior_observed"],
            case["unresolved_state_observed"],
            case["requires_manual_recovery"],
        ]
        labels_x = [left, left + 100, left + 230]
        for value, x in zip(values, labels_x, strict=True):
            fill = "#2f6f4e" if value else "#d8dde6"
            svg.append(f'<rect x="{x}" y="{y}" width="72" height="24" fill="{fill}"/>')
    svg.append(
        f'<text x="28" y="{height - 28}" class="small">This figure does not claim crash recovery, distributed recovery, or live-rail finality.</text>'
    )
    svg.append("</svg>")
    write_svg(output_path, svg)


def write_summary_svg(payload: dict[str, Any], output_path: Path) -> None:
    summary = payload["summary"]
    metrics = [
        ("conservative behavior observed", summary["conservative_behavior_observed"]),
        ("unresolved state observed", summary["unresolved_state_observed"]),
        ("requires manual recovery", summary["requires_manual_recovery"]),
    ]
    max_value = max(value for _, value in metrics) or 1
    width = 920
    height = 270
    left = 300
    chart_width = 440
    top = 72
    row_height = 48
    chart_right = left + chart_width
    svg = header(width, height, "Narrow Failure-Injection Summary")
    for index, (label, value) in enumerate(metrics):
        y = top + index * row_height
        bar_width = chart_width * (value / max_value)
        svg.extend(wrapped_label(label, x=28, y=y + 22, max_chars=34))
        svg.append(f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" height="26" fill="#2f6f4e"/>')
        label_x, anchor, inside = value_label_x(left, bar_width, chart_right)
        svg.append(f'<text x="{label_x:.1f}" y="{y + 20}" text-anchor="{anchor}" {value_style(inside)}>{value}</text>')
    svg.append(
        f'<text x="28" y="{height - 30}" class="small">All counts are from local synthetic injections over {summary["total_cases"]} cases.</text>'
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

    summary_path = Path(args.processed_dir) / f"{stem}_summary.csv"
    cases_path = Path(args.processed_dir) / f"{stem}_cases.csv"
    markdown_path = Path(args.tables_dir) / f"{stem}_summary.md"
    outcomes_svg_path = Path(args.figures_dir) / f"{stem}_case_outcomes.svg"
    summary_svg_path = Path(args.figures_dir) / f"{stem}_summary.svg"

    write_summary_csv(payload, summary_path)
    write_cases_csv(payload, cases_path)
    write_markdown(payload, markdown_path)
    write_case_outcomes_svg(payload, outcomes_svg_path)
    write_summary_svg(payload, summary_svg_path)

    print(f"Wrote {summary_path}")
    print(f"Wrote {cases_path}")
    print(f"Wrote {markdown_path}")
    print(f"Wrote {outcomes_svg_path}")
    print(f"Wrote {summary_svg_path}")


if __name__ == "__main__":
    main()
