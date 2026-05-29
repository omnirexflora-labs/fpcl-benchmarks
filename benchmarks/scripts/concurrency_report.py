"""Generate tables and SVG figures from a concurrency benchmark run."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from statistics import mean, stdev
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
    "synthetic_race_prone_negative_control": "Synthetic check-only",
    "omniclaw_budgetguard_memory_reservation": "OmniClaw memory",
    "omniclaw_budgetguard_redis_reservation": "OmniClaw Redis",
}


CONDITION_ORDER = [
    "synthetic_race_prone_negative_control",
    "omniclaw_budgetguard_memory_reservation",
    "omniclaw_budgetguard_redis_reservation",
]


CONDITION_COLORS = {
    "synthetic_race_prone_negative_control": "#b33f3f",
    "omniclaw_budgetguard_memory_reservation": "#2f6f4e",
    "omniclaw_budgetguard_redis_reservation": "#2f5f9f",
}


@dataclass(frozen=True)
class SummaryRow:
    condition: str
    condition_label: str
    workers: int
    trials: int
    successes_mean: float
    rejections_mean: float
    exceptions_mean: float
    authorized_total_mean: float
    overspend_amount_mean: float
    overspend_rate_mean: float
    under_authorized_count_mean: float
    p95_latency_ms_mean: float
    p95_latency_ms_stdev: float
    stored_total_all_match: str
    stored_reserved_all_zero: str


def _as_float(value: Any) -> float:
    return float(Decimal(str(value)))


def _std(values: list[float]) -> float:
    return stdev(values) if len(values) > 1 else 0.0


def load_rows(raw_path: Path) -> tuple[dict[str, Any], list[SummaryRow]]:
    payload = json.loads(raw_path.read_text())
    groups: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for result in payload["results"]:
        groups[(result["name"], int(result["workers"]))].append(result)

    rows: list[SummaryRow] = []
    for condition in CONDITION_ORDER:
        worker_counts = sorted(workers for name, workers in groups if name == condition)
        for workers in worker_counts:
            results = groups[(condition, workers)]
            p95_values = [_as_float(result["latency_ms"]["all"]["p95"]) for result in results]
            verification = [result.get("verification", {}) for result in results]
            if condition == "synthetic_race_prone_negative_control":
                stored_total_all_match = "n/a"
                stored_reserved_all_zero = "n/a"
            else:
                stored_total_all_match = (
                    "yes"
                    if all(
                        item.get("stored_total_matches_success_count", False)
                        for item in verification
                    )
                    else "no"
                )
                stored_reserved_all_zero = (
                    "yes"
                    if all(item.get("stored_reserved_zero", False) for item in verification)
                    else "no"
                )
            rows.append(
                SummaryRow(
                    condition=condition,
                    condition_label=CONDITION_LABELS[condition],
                    workers=workers,
                    trials=len(results),
                    successes_mean=mean(float(result["successes"]) for result in results),
                    rejections_mean=mean(float(result["rejections"]) for result in results),
                    exceptions_mean=mean(float(result["exceptions"]) for result in results),
                    authorized_total_mean=mean(
                        _as_float(result["authorized_total"]) for result in results
                    ),
                    overspend_amount_mean=mean(
                        _as_float(result["overspend_amount"]) for result in results
                    ),
                    overspend_rate_mean=mean(float(result["overspend_rate"]) for result in results),
                    under_authorized_count_mean=mean(
                        float(result["under_authorized_count"]) for result in results
                    ),
                    p95_latency_ms_mean=mean(p95_values),
                    p95_latency_ms_stdev=_std(p95_values),
                    stored_total_all_match=stored_total_all_match,
                    stored_reserved_all_zero=stored_reserved_all_zero,
                )
            )
    return payload, rows


def write_csv(rows: list[SummaryRow], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SummaryRow.__dataclass_fields__))
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def write_markdown(payload: dict[str, Any], rows: list[SummaryRow], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Concurrent Overspend Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                "| Condition | Workers | Trials | Successes Mean | Rejections Mean | "
        "Exceptions Mean | Authorized Mean | Overspend Mean | Under-Auth Mean | "
        "p95 Latency Mean (ms) | Counters Verified |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in rows:
        verified = (
            "yes"
            if row.stored_total_all_match == "yes" and row.stored_reserved_all_zero == "yes"
            else "n/a" if row.stored_total_all_match == "n/a" else "no"
        )
        lines.append(
            "| "
            f"{row.condition_label} | "
            f"{row.workers} | "
            f"{row.trials} | "
            f"{row.successes_mean:.2f} | "
            f"{row.rejections_mean:.2f} | "
            f"{row.exceptions_mean:.2f} | "
            f"{row.authorized_total_mean:.2f} | "
            f"{row.overspend_amount_mean:.2f} | "
            f"{row.under_authorized_count_mean:.2f} | "
            f"{row.p95_latency_ms_mean:.2f} | "
            f"{verified} |"
        )
    lines.extend(
        [
            "",
            "Interpretation limits:",
            "",
            "- This table summarizes single-process asyncio authorization behavior.",
            "- It directly exercises `BudgetGuard.reserve/commit`, not live payment.",
            "- Latency is local benchmark timing, not payment-rail latency.",
            "- The recorded sweep uses integer-like budget and amount values; fractional currency precision remains a separate evaluation point.",
        ]
    )
    output_path.write_text("\n".join(lines) + "\n")


def _svg_header(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;font-size:12px;fill:#222}.title{font-size:16px;font-weight:700}.axis{stroke:#333;stroke-width:1}.grid{stroke:#ddd;stroke-width:1}.label{font-size:11px}.legend{font-size:12px}</style>',
    ]


def _svg_footer() -> list[str]:
    return ["</svg>"]


def _write_overspend_bars(rows: list[SummaryRow], output_path: Path) -> None:
    width = 1120
    row_height = 42
    top = 78
    label_left = 28
    bar_left = 390
    chart_width = 560
    height = top + len(rows) * row_height + 70
    max_value = max([row.overspend_amount_mean for row in rows] + [1.0])
    chart_right = bar_left + chart_width

    svg = header(
        width,
        height,
        "Overspend Amount by Worker Count",
        "Single-process asyncio benchmark; bars show mean overspend by condition and worker count.",
    )
    svg.append(f'<line x1="{bar_left}" y1="{top - 8}" x2="{chart_right}" y2="{top - 8}" class="axis"/>')
    for index, row in enumerate(rows):
        y = top + index * row_height
        label = f"{row.condition_label}, {row.workers} workers"
        svg.extend(wrapped_label(label, x=label_left, y=y + 17, max_chars=44))
        bar_width = chart_width * (row.overspend_amount_mean / max_value)
        svg.append(
            f'<rect x="{bar_left}" y="{y}" width="{bar_width:.1f}" height="22" '
            f'fill="{CONDITION_COLORS[row.condition]}"/>'
        )
        label_x, anchor, inside = value_label_x(bar_left, bar_width, chart_right)
        svg.append(
            f'<text x="{label_x:.1f}" y="{y + 16}" text-anchor="{anchor}" {value_style(inside)}>'
            f'{row.overspend_amount_mean:.2f}</text>'
        )
    svg.append(f'<text x="28" y="{height - 28}" class="small">OmniClaw rows are artifact paths; synthetic check-only is a negative control.</text>')
    svg.append("</svg>")
    write_svg(output_path, svg)


def _write_latency_lines(rows: list[SummaryRow], output_path: Path) -> None:
    width = 1120
    row_height = 42
    top = 78
    label_left = 28
    bar_left = 390
    chart_width = 560
    height = top + len(rows) * row_height + 70
    max_latency = max([row.p95_latency_ms_mean for row in rows] + [1.0])
    chart_right = bar_left + chart_width

    svg = header(
        width,
        height,
        "Mean p95 Local Latency by Worker Count",
        "Local benchmark timing only; not payment-rail latency.",
    )
    for index, row in enumerate(rows):
        y = top + index * row_height
        label = f"{row.condition_label}, {row.workers} workers"
        svg.extend(wrapped_label(label, x=label_left, y=y + 17, max_chars=44))
        bar_width = chart_width * (row.p95_latency_ms_mean / max_latency)
        svg.append(
            f'<rect x="{bar_left}" y="{y}" width="{bar_width:.1f}" height="22" '
            f'fill="{CONDITION_COLORS[row.condition]}"/>'
        )
        label_x, anchor, inside = value_label_x(bar_left, bar_width, chart_right)
        svg.append(
            f'<text x="{label_x:.1f}" y="{y + 16}" text-anchor="{anchor}" {value_style(inside)}>'
            f'{row.p95_latency_ms_mean:.2f} ms</text>'
        )
    svg.append(f'<text x="28" y="{height - 28}" class="small">Values are means across benchmark trials.</text>')
    svg.append("</svg>")
    write_svg(output_path, svg)


def _write_outcome_stacked_bars(rows: list[SummaryRow], output_path: Path) -> None:
    width = 1180
    row_height = 44
    top = 86
    label_left = 28
    bar_left = 390
    chart_width = 610
    height = top + len(rows) * row_height + 92
    max_total = max(
        [row.successes_mean + row.rejections_mean + row.exceptions_mean for row in rows] + [1.0]
    )
    segment_colors = {
        "success": "#2f6f4e",
        "rejected": "#d89b2b",
        "exception": "#b33f3f",
    }

    svg = header(
        width,
        height,
        "Authorization Outcomes by Worker Count",
        "Stacked mean counts by condition; single-process asyncio benchmark.",
    )
    legend_x = bar_left
    for index, (segment, color) in enumerate(segment_colors.items()):
        y = 62
        x = legend_x + index * 120
        svg.append(f'<rect x="{x}" y="{y - 10}" width="12" height="12" fill="{color}"/>')
        svg.append(f'<text x="{x + 18}" y="{y}" class="small">{segment}</text>')

    for index, row in enumerate(rows):
        y = top + index * row_height
        label = f"{row.condition_label}, {row.workers} workers"
        svg.extend(wrapped_label(label, x=label_left, y=y + 17, max_chars=44))
        x_cursor = bar_left
        for segment, value in [
            ("success", row.successes_mean),
            ("rejected", row.rejections_mean),
            ("exception", row.exceptions_mean),
        ]:
            segment_width = chart_width * (value / max_total)
            svg.append(
                f'<rect x="{x_cursor:.1f}" y="{y}" width="{segment_width:.1f}" height="24" '
                f'fill="{segment_colors[segment]}"/>'
            )
            x_cursor += segment_width
        total = row.successes_mean + row.rejections_mean + row.exceptions_mean
        label_x, anchor, inside = value_label_x(bar_left, x_cursor - bar_left, bar_left + chart_width)
        svg.append(
            f'<text x="{label_x:.1f}" y="{y + 17}" text-anchor="{anchor}" {value_style(inside)}>'
            f'{total:.1f}</text>'
        )
    svg.append(f'<text x="28" y="{height - 28}" class="small">Total label shows mean outcomes per condition and worker count.</text>')
    svg.append("</svg>")
    write_svg(output_path, svg)


def write_figures(rows: list[SummaryRow], output_prefix: Path) -> None:
    _write_overspend_bars(rows, output_prefix.with_name(output_prefix.name + "_overspend.svg"))
    _write_outcome_stacked_bars(rows, output_prefix.with_name(output_prefix.name + "_outcomes.svg"))
    _write_latency_lines(rows, output_prefix.with_name(output_prefix.name + "_p95_latency.svg"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_json", help="Raw concurrency benchmark JSON file.")
    parser.add_argument("--output-stem", default=None)
    parser.add_argument("--processed-dir", default=str(RESEARCH_ROOT / "benchmarks/results/processed"))
    parser.add_argument("--tables-dir", default=str(RESEARCH_ROOT / "benchmarks/reports/tables"))
    parser.add_argument("--figures-dir", default=str(RESEARCH_ROOT / "benchmarks/reports/figures"))
    args = parser.parse_args()

    raw_path = Path(args.raw_json)
    if not raw_path.is_absolute():
        raw_path = (RESEARCH_ROOT / raw_path).resolve()
    payload, rows = load_rows(raw_path)
    payload["source_raw_path"] = _display_path(raw_path)

    stem = args.output_stem or raw_path.stem
    csv_path = Path(args.processed_dir) / f"{stem}_summary.csv"
    table_path = Path(args.tables_dir) / f"{stem}_summary.md"
    figure_prefix = Path(args.figures_dir) / stem

    write_csv(rows, csv_path)
    write_markdown(payload, rows, table_path)
    write_figures(rows, figure_prefix)

    print(f"Wrote {csv_path}")
    print(f"Wrote {table_path}")
    print(f"Wrote {figure_prefix.with_name(figure_prefix.name + '_overspend.svg')}")
    print(f"Wrote {figure_prefix.with_name(figure_prefix.name + '_outcomes.svg')}")
    print(f"Wrote {figure_prefix.with_name(figure_prefix.name + '_p95_latency.svg')}")


if __name__ == "__main__":
    main()
