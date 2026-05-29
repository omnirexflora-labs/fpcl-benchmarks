"""Generate tables and SVG figures from a local overhead benchmark run."""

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

CONDITION_LABELS = {
    "baseline_async_noop": "Async no-op baseline",
    "idempotency_derivation": "Idempotency key derivation",
    "authorization_binding_verify": "Authorization binding check",
    "budget_check_memory": "Budget check (memory)",
    "budget_reserve_commit_memory": "Budget reserve+commit (memory)",
    "trust_policy_evaluation": "Trust policy evaluation",
    "route_detect_transfer": "Direct transfer route detection",
    "route_detect_x402_exact": "x402 exact route detection",
    "route_detect_x402_gateway": "x402 Gateway route detection",
    "combined_local_controls": "Combined local controls",
}


def display_condition(condition: str) -> str:
    return CONDITION_LABELS.get(condition, condition.replace("_", " "))


def load_payload(raw_path: Path) -> dict[str, Any]:
    return json.loads(raw_path.read_text())


def write_summary_csv(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "condition",
        "iterations",
        "mean_ms",
        "median_ms",
        "p95_ms",
        "p99_ms",
        "min_ms",
        "max_ms",
        "local_microbenchmark_ops_per_second",
        "description",
    ]
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for result in payload["results"]:
            row = dict(result)
            row["local_microbenchmark_ops_per_second"] = result["operations_per_second"]
            writer.writerow({field: row[field] for field in fields})


def write_markdown(payload: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = payload["summary"]
    lines = [
        "# Local Control-Plane Overhead Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                f"Iterations per condition: `{payload['config']['iterations']}`",
        "",
        f"Warmup iterations per condition: `{payload['config']['warmup_iterations']}`",
        "",
        f"Live external payment rail: `{payload['config']['live_settlement']}`",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Conditions | {summary['conditions']} |",
        f"| Fastest condition | {summary['fastest_condition']} |",
        f"| Slowest p95 condition | {summary['slowest_condition']} |",
        f"| Slowest p95 ms | {summary['slowest_p95_ms']:.6f} |",
        "",
        "Condition results:",
        "",
        "| Condition | Median ms | p95 ms | p99 ms | Mean ms | Local microbenchmark ops/s |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in payload["results"]:
        lines.append(
            "| {condition} | {median:.6f} | {p95:.6f} | {p99:.6f} | {mean:.6f} | {ops:.2f} |".format(
                condition=result["condition"],
                median=result["median_ms"],
                p95=result["p95_ms"],
                p99=result["p99_ms"],
                mean=result["mean_ms"],
                ops=result["operations_per_second"],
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


def write_latency_svg(payload: dict[str, Any], output_path: Path) -> None:
    results = payload["results"]
    max_value = max(result["p95_ms"] for result in results) or 1
    width = 1120
    row_height = 48
    top = 76
    label_left = 28
    left = 360
    chart_width = 560
    chart_right = left + chart_width
    height = top + len(results) * row_height + 70
    svg = header(
        width,
        height,
        "Local Control-Plane p95 Latency",
        "Local microbenchmark; excludes network, provider, paid API endpoint, and payment-rail finalization latency.",
    )
    svg.append(f'<line x1="{left}" y1="{top - 8}" x2="{chart_right}" y2="{top - 8}" class="axis"/>')
    for index, result in enumerate(results):
        y = top + index * row_height
        value = result["p95_ms"]
        bar_width = chart_width * (value / max_value)
        svg.extend(wrapped_label(display_condition(result["condition"]), x=label_left, y=y + 17, max_chars=40))
        svg.append(
            f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" height="24" fill="#2f6f4e"/>'
        )
        label_x, anchor, inside = value_label_x(left, bar_width, chart_right)
        svg.append(f'<text x="{label_x:.1f}" y="{y + 18}" text-anchor="{anchor}" {value_style(inside)}>{value:.4f} ms</text>')
    svg.append(f'<text x="28" y="{height - 28}" class="small">Values are descriptive for this machine and run.</text>')
    svg.append("</svg>")
    write_svg(output_path, svg)


def write_median_vs_p95_svg(payload: dict[str, Any], output_path: Path) -> None:
    results = payload["results"]
    max_value = max(result["p95_ms"] for result in results) or 1
    width = 1120
    row_height = 50
    top = 78
    label_left = 28
    left = 360
    chart_width = 560
    chart_right = left + chart_width
    height = top + len(results) * row_height + 78
    svg = header(
        width,
        height,
        "Median vs p95 Local Latency",
        "Local microbenchmark; p95 bar is drawn above median for each condition.",
    )
    for index, result in enumerate(results):
        y = top + index * row_height
        median_width = chart_width * (result["median_ms"] / max_value)
        p95_width = chart_width * (result["p95_ms"] / max_value)
        svg.extend(wrapped_label(display_condition(result["condition"]), x=label_left, y=y + 19, max_chars=40))
        svg.append(f'<rect x="{left}" y="{y}" width="{p95_width:.1f}" height="12" fill="#8aa7c7"/>')
        svg.append(f'<rect x="{left}" y="{y + 14}" width="{median_width:.1f}" height="12" fill="#2f6f4e"/>')
        label_x, anchor, inside = value_label_x(left, p95_width, chart_right)
        style = 'class="small" style="fill:white"' if inside else 'class="small"'
        svg.append(f'<text x="{label_x:.1f}" y="{y + 11}" text-anchor="{anchor}" {style}>{result["p95_ms"]:.4f} ms</text>')
    svg.append(f'<rect x="{left}" y="{height - 52}" width="16" height="10" fill="#8aa7c7"/>')
    svg.append(f'<text x="{left + 24}" y="{height - 43}" class="small">p95</text>')
    svg.append(f'<rect x="{left + 74}" y="{height - 52}" width="16" height="10" fill="#2f6f4e"/>')
    svg.append(f'<text x="{left + 98}" y="{height - 43}" class="small">median</text>')
    svg.append(
        f'<text x="28" y="{height - 22}" class="small">Local microbenchmark; values are descriptive for this machine and run.</text>'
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
    write_latency_svg(payload, Path(args.figures_dir) / f"{stem}_p95_latency.svg")
    write_median_vs_p95_svg(payload, Path(args.figures_dir) / f"{stem}_median_p95.svg")

    print(f"Wrote {Path(args.processed_dir) / f'{stem}_summary.csv'}")
    print(f"Wrote {Path(args.tables_dir) / f'{stem}_summary.md'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_p95_latency.svg'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_median_p95.svg'}")


if __name__ == "__main__":
    main()
