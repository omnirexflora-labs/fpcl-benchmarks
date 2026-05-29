"""Small SVG helpers for benchmark report figures.

The report figures are intended for paper drafts, so layout favors legibility
over density: no rotated category labels, no value text outside the canvas, and
wide label columns for long benchmark condition names.
"""

from __future__ import annotations

from html import escape
from pathlib import Path
import re
from textwrap import wrap


def text(value: object) -> str:
    return escape(str(value), quote=True)


def header(width: int, height: int, title: str, subtitle: str | None = None) -> list[str]:
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">',
        '<rect width="100%" height="100%" fill="white"/>',
        "<style>"
        "text{font-family:Arial,sans-serif;font-size:12px;fill:#222}"
        ".title{font-size:17px;font-weight:700}"
        ".subtitle{font-size:11px;fill:#555}"
        ".small{font-size:10px;fill:#555}"
        ".axis{stroke:#333;stroke-width:1}"
        ".grid{stroke:#e5e7eb;stroke-width:1}"
        ".value{font-size:11px;font-weight:700}"
        "</style>",
        f'<text x="28" y="32" class="title">{text(title)}</text>',
    ]
    if subtitle:
        lines.append(f'<text x="28" y="51" class="subtitle">{text(subtitle)}</text>')
    return lines


def footer(note: str | None = None, *, width: int = 960, y: int | None = None) -> list[str]:
    lines: list[str] = []
    if note:
        lines.append(f'<text x="28" y="{y if y is not None else 0}" class="small">{text(note)}</text>')
    lines.append("</svg>")
    return lines


def wrapped_label(
    label: str,
    *,
    x: float,
    y: float,
    max_chars: int = 34,
    line_height: int = 13,
    max_lines: int = 3,
) -> list[str]:
    normalized = re.sub(r"([._/])", r"\1 ", label)
    parts = wrap(
        normalized,
        width=max_chars,
        break_long_words=True,
        break_on_hyphens=True,
    ) or [label]
    if len(parts) > max_lines:
        parts = parts[:max_lines]
        parts[-1] = parts[-1].rstrip(". ") + "..."
    return [
        f'<text x="{x:.1f}" y="{y + index * line_height:.1f}">{text(part)}</text>'
        for index, part in enumerate(parts)
    ]


def value_label_x(
    bar_x: float, bar_width: float, chart_right: float, *, pad: int = 8
) -> tuple[float, str, bool]:
    outside = bar_x + bar_width + pad
    if outside <= chart_right - 58:
        return outside, "start", False
    if bar_width >= 54:
        return max(bar_x + bar_width - pad, bar_x + 6), "end", True
    return min(chart_right - 58, outside), "start", False


def value_style(inside: bool) -> str:
    return 'class="value" style="fill:white"' if inside else 'class="value"'


def write_svg(output_path: Path, lines: list[str]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n")
