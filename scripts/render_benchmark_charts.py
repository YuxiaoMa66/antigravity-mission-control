#!/usr/bin/env python3
"""Render the README benchmark chart from docs/benchmarks, in English and Chinese."""

from __future__ import annotations

import argparse
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "charts"
SANS = "Arial, Helvetica, 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif"
CONTEXT, ACCENT = "#747b70", "#d98a3d"


def load(name: str) -> dict:
    return json.loads((ROOT / "docs" / "benchmarks" / name).read_text(encoding="utf-8"))


def charts() -> dict[str, dict]:
    lean = load("v1.1.0.json")["runs"]

    def host(name: str, arm: str) -> list[float]:
        return [r["cost"] for r in lean if r["host"] == name and r["arm"] == arm]

    # Row: (English, Chinese), one value per run, highlighted. Panel: title, value format, axis ticks, rows.
    arms = (("Standard", "标准模式"), ("Lean", "节省额度"))
    return {
        "v1.1.0-lean-mode": {
            "title": ("Lean mode cut host cost by over a third", "节省额度模式让宿主费用降低三分之一以上"),
            "subtitle": ("v1.1.0 · estimated host cost for one three-stage task", "v1.1.0 · 完成同一个三阶段任务的宿主估算费用"),
            "panels": (
                (("Claude Code, Opus 5.6 (US$)", "Claude Code，Opus 5.6（美元）"), "${:.2f}", (0, 0.5, 1, 1.5), "${:g}",
                 ((arms[0], host("claude", "standard"), False), (arms[1], host("claude", "lean"), True))),
                (("Codex, GPT-6.3 Astra (credits)", "Codex，GPT-6.3 Astra（credits）"), "{:.1f}", (0, 10, 20, 30), "{:g}",
                 ((arms[0], host("codex", "standard"), False), (arms[1], host("codex", "lean"), True))),
            ),
            "note": ("Medium effort, five-file project. One costly standard run raises the Claude average.",
                     "推理强度 medium，五个文件的项目。Claude 有一次标准模式特别贵，拉高了平均值。"),
        },
    }


def render(chart: dict, lang: int) -> str:
    out = []

    def text(x: float, y: float, value: str, size: int = 20, fill: str = "#d8d4ca", extra: str = "") -> None:
        out.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}"{extra}>{escape(value)}</text>')

    summary = []
    y = 210
    left, width = 250, 850
    for title, fmt, ticks, tick_fmt, rows in chart["panels"]:
        text(64, y, title[lang], 22, "#f2eee5", ' font-weight="700"')
        top, bottom = y + 20, y + 28 + 54 * len(rows)
        for tick in ticks:
            x = left + width * tick / ticks[-1]
            out.append(f'<path d="M{x:g} {top}V{bottom}" stroke="#343a33"/>')
            text(x, bottom + 24, tick_fmt.format(tick), 16, "#a4a59c", ' text-anchor="middle"')
        for index, (label, values, accent) in enumerate(rows):
            mean = sum(values) / len(values)
            center = y + 50 + 54 * index
            end = left + width * mean / ticks[-1]
            text(left - 16, center + 7, label[lang], 20, "#d8d4ca", ' text-anchor="end"')
            out.append(f'<path d="M{left} {center - 12}H{end - 4:.1f}q4 0 4 4v16q0 4 -4 4H{left}z" '
                       f'fill="{ACCENT if accent else CONTEXT}"/>')
            for value in values:
                out.append(f'<circle cx="{left + width * value / ticks[-1]:.1f}" cy="{center}" r="5" '
                           'fill="#f2eee5" stroke="#141615" stroke-width="2"/>')
            text(max(end, left + width * max(values) / ticks[-1]) + 16, center + 7, fmt.format(mean), 22, "#f2eee5",
                 ' font-weight="700"')
            summary.append(f"{title[lang]}, {label[lang]}: {fmt.format(mean)}")
        y = bottom + 76
    height = y + 34
    key = ("Bar and number: mean. Dots: the two runs.", "条形和数字为平均值，圆点为两次运行。")[lang]
    text(64, y - 14, key, 16, "#a4a59c")
    text(64, y + 10, chart["note"][lang], 16, "#a4a59c")
    body = "\n".join(out)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="{height}" viewBox="0 0 1280 {height}" role="img" aria-labelledby="title desc" font-family="{SANS}">
<title id="title">{escape(chart["title"][lang])}</title>
<desc id="desc">{escape("; ".join(summary))}</desc>
<rect width="1280" height="{height}" rx="12" fill="#141615"/>
<rect x="64" y="48" width="7" height="86" fill="#e6a15d"/>
<text x="92" y="88" font-size="38" font-weight="700" fill="#f2eee5">{escape(chart["title"][lang])}</text>
<text x="92" y="126" font-size="21" fill="#a4a59c">{escape(chart["subtitle"][lang])}</text>
{body}
</svg>
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if checked-in charts differ from the data")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stale = []
    for name, chart in charts().items():
        for lang, suffix in enumerate(("", ".zh-CN")):
            target = OUTPUT / f"{name}{suffix}.svg"
            expected = render(chart, lang)
            if not args.check:
                target.write_text(expected, encoding="utf-8")
            elif not target.is_file() or target.read_text(encoding="utf-8") != expected:
                stale.append(target.name)
    if stale:
        raise SystemExit(f"benchmark charts are stale: {', '.join(stale)}")


if __name__ == "__main__":
    main()
