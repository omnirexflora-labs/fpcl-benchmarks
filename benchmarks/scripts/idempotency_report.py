"""Generate tables and SVG figures from an idempotency retry benchmark run."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from statistics import mean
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
    "naive_uuid_per_attempt_retry": "Synthetic UUID retry",
    "deterministic_same_request_retry": "Deterministic same request",
    "deterministic_numeric_normalization_retry": "Numeric normalization",
    "deterministic_semantic_change_separation": "Semantic separation",
    "deterministic_x402_body_normalization_retry": "x402 body normalization",
}


CONDITION_ORDER = [
    "naive_uuid_per_attempt_retry",
    "deterministic_same_request_retry",
    "deterministic_numeric_normalization_retry",
    "deterministic_semantic_change_separation",
    "deterministic_x402_body_normalization_retry",
]


CONDITION_COLORS = {
    "naive_uuid_per_attempt_retry": "#b33f3f",
    "deterministic_same_request_retry": "#2f6f4e",
    "deterministic_numeric_normalization_retry": "#4c7f64",
    "deterministic_semantic_change_separation": "#7a5c9f",
    "deterministic_x402_body_normalization_retry": "#2f5f9f",
}


@dataclass(frozen=True)
class SummaryRow:
    condition: str
    condition_label: str
    attempts: int
    unique_idempotency_keys: int
    provider_submissions: int
    deduplicated_attempts: int
    timeout_after_submission_count: int
    duplicate_submission_count: int
    false_collapse_count: int
    mean_latency_ms: float


def _as_float(value: Any) -> float:
    return float(Decimal(str(value)))


def load_rows(raw_path: Path) -> tuple[dict[str, Any], list[SummaryRow]]:
    payload = json.loads(raw_path.read_text())
    by_name = {result["name"]: result for result in payload["results"]}
    rows: list[SummaryRow] = []
    for condition in CONDITION_ORDER:
        result = by_name[condition]
        latencies = [_as_float(event["latency_ms"]) for event in result["events"]]
        rows.append(
            SummaryRow(
                condition=condition,
                condition_label=CONDITION_LABELS[condition],
                attempts=int(result["attempts"]),
                unique_idempotency_keys=int(result["unique_idempotency_keys"]),
                provider_submissions=int(result["provider_submissions"]),
                deduplicated_attempts=int(result["deduplicated_attempts"]),
                timeout_after_submission_count=int(result["timeout_after_submission_count"]),
                duplicate_submission_count=int(result["duplicate_submission_count"]),
                false_collapse_count=int(result["false_collapse_count"]),
                mean_latency_ms=mean(latencies) if latencies else 0.0,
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
        "# Idempotency Retry Summary",
        "",
        f"Raw run: `{payload['source_raw_path']}`",
        "",
        f"Artifact: `{payload['config']['artifact_requirement']}` ({payload['config']['artifact_source']})",
        "",
                "| Condition | Attempts | Unique Keys | Provider Submissions | "
        "Deduplicated Attempts | Timeouts After Submission | Duplicate Submissions | "
        "False Collapses | Mean Latency (ms) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            "| "
            f"{row.condition_label} | "
            f"{row.attempts} | "
            f"{row.unique_idempotency_keys} | "
            f"{row.provider_submissions} | "
            f"{row.deduplicated_attempts} | "
            f"{row.timeout_after_submission_count} | "
            f"{row.duplicate_submission_count} | "
            f"{row.false_collapse_count} | "
            f"{row.mean_latency_ms:.4f} |"
        )
    lines.extend(
        [
            "",
            "Interpretation limits:",
            "",
            "- This table measures local idempotency-key derivation and simulated provider deduplication.",
            "- The synthetic UUID retry condition is a negative control for one repeated business request.",
            "- The simulated provider keeps in-memory deduplication state and resets between benchmark conditions.",
            "- The result does not prove exactly-once external payment execution.",
            "- Mean latency is local key-derivation and simulator timing, not payment-rail latency.",
        ]
    )
    output_path.write_text("\n".join(lines) + "\n")


def _write_bar_chart(
    rows: list[SummaryRow],
    output_path: Path,
    *,
    title: str,
    field: str,
    y_label: str,
) -> None:
    width = 1040
    row_height = 54
    top = 76
    label_left = 28
    bar_left = 350
    chart_width = 560
    height = top + len(rows) * row_height + 62
    values = [float(getattr(row, field)) for row in rows]
    max_value = max(values + [1.0])
    chart_right = bar_left + chart_width

    svg = header(
        width,
        height,
        title,
        "Local deterministic simulator; not exactly-once external payment evidence.",
    )
    svg.append(f'<text x="{bar_left}" y="{top - 16}" class="small">{y_label}</text>')
    svg.append(f'<line x1="{bar_left}" y1="{top - 6}" x2="{chart_right}" y2="{top - 6}" class="axis"/>')

    for index, row in enumerate(rows):
        value = float(getattr(row, field))
        y = top + index * row_height
        bar_width = chart_width * (value / max_value)
        svg.extend(wrapped_label(row.condition_label, x=label_left, y=y + 18, max_chars=34))
        svg.append(
            f'<rect x="{bar_left}" y="{y}" width="{bar_width:.1f}" height="24" '
            f'fill="{CONDITION_COLORS[row.condition]}"/>'
        )
        label_x, anchor, inside = value_label_x(bar_left, bar_width, chart_right)
        svg.append(
            f'<text x="{label_x:.1f}" y="{y + 17}" text-anchor="{anchor}" {value_style(inside)}>{value:.0f}</text>'
        )
    svg.append(f'<text x="28" y="{height - 24}" class="small">Bars show local simulator counts for one benchmark run.</text>')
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
    payload, rows = load_rows(raw_path)
    payload["source_raw_path"] = _display_path(raw_path)

    stem = raw_path.stem
    write_csv(rows, Path(args.processed_dir) / f"{stem}_summary.csv")
    write_markdown(payload, rows, Path(args.tables_dir) / f"{stem}_summary.md")
    _write_bar_chart(
        rows,
        Path(args.figures_dir) / f"{stem}_duplicate_submissions.svg",
        title="Duplicate Submissions Under Retry",
        field="duplicate_submission_count",
        y_label="Duplicate submissions",
    )
    _write_bar_chart(
        rows,
        Path(args.figures_dir) / f"{stem}_identity_counts.svg",
        title="Unique Operation Identities by Condition",
        field="unique_idempotency_keys",
        y_label="Unique keys",
    )

    print(f"Wrote {Path(args.processed_dir) / f'{stem}_summary.csv'}")
    print(f"Wrote {Path(args.tables_dir) / f'{stem}_summary.md'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_duplicate_submissions.svg'}")
    print(f"Wrote {Path(args.figures_dir) / f'{stem}_identity_counts.svg'}")


if __name__ == "__main__":
    main()
