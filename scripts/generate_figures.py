#!/usr/bin/env python3
"""Generate clean, zero-dependency SVG comparison figures from real recorded JSONL runs."""

from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

from compare_runs import compare_runs


def build_holdout_svg(report: dict) -> str:
    """Build an 800x360 SVG comparing two paired holdout runs."""
    ra = report["run_a"]
    rb = report["run_b"]
    cont = report["contingency"]
    boot = report["bootstrap_delta_a_minus_b"]
    cats = report["by_category"]
    n_paired = report["n_paired"]

    cat_rows = [
        ("Overall", n_paired, ra["correct"], ra["accuracy"], rb["correct"], rb["accuracy"]),
        (
            "Multi-Step Reasoning",
            cats["multi_step_reasoning"]["n"],
            cats["multi_step_reasoning"]["a_correct"],
            cats["multi_step_reasoning"]["a_accuracy"],
            cats["multi_step_reasoning"]["b_correct"],
            cats["multi_step_reasoning"]["b_accuracy"],
        ),
        (
            "Programming",
            cats["programming_reasoning"]["n"],
            cats["programming_reasoning"]["a_correct"],
            cats["programming_reasoning"]["a_accuracy"],
            cats["programming_reasoning"]["b_correct"],
            cats["programming_reasoning"]["b_accuracy"],
        ),
        (
            "Instruction Following",
            cats["instruction_following"]["n"],
            cats["instruction_following"]["a_correct"],
            cats["instruction_following"]["a_accuracy"],
            cats["instruction_following"]["b_correct"],
            cats["instruction_following"]["b_accuracy"],
        ),
    ]

    bar_x = 185
    bar_max_w = 205
    label_x = bar_x + bar_max_w + 8  # 398

    parts: list[str] = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="360" viewBox="0 0 800 360" role="img" '
        'aria-label="Frozen Holdout v0.2 comparison between Qwen4 MoE and Inkling 2 Mini">',
        "  <style>",
        "    text { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }",
        "    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }",
        "  </style>",
        '  <rect x="0.5" y="0.5" width="799" height="359" rx="10" fill="#ffffff" stroke="#e2e8f0"/>',
        "",
        "  <!-- Header -->",
        f'  <text x="24" y="31" font-size="15" font-weight="700" fill="#0f172a">Frozen Holdout v0.2 ({n_paired} items)</text>',
        '  <text x="24" y="49" font-size="11" fill="#64748b">Apple M1 Max (64 GB) · temperature=0 · max_tokens=1024 · strict {"answer"} JSON</text>',
        "",
        "  <!-- Legend -->",
        '  <rect x="498" y="21" width="10" height="10" rx="2" fill="#2563eb"/>',
        f'  <text x="513" y="30" font-size="11" font-weight="600" fill="#1e293b">{escape(ra["label"])}</text>',
        '  <rect x="638" y="21" width="10" height="10" rx="2" fill="#0d9488"/>',
        f'  <text x="653" y="30" font-size="11" font-weight="600" fill="#1e293b">{escape(rb["label"])}</text>',
        '  <line x1="24" y1="62" x2="776" y2="62" stroke="#e2e8f0" stroke-width="1"/>',
        "",
        "  <!-- Left Panel: Accuracy by Category -->",
        '  <text x="24" y="84" font-size="12" font-weight="700" fill="#334155">Accuracy by Category</text>',
    ]

    # Subtle vertical gridlines at 0%, 50%, 100%
    for frac, tick_lbl in ((0.0, "0%"), (0.5, "50%"), (1.0, "100%")):
        gx = bar_x + round(frac * bar_max_w)
        parts.append(f'  <line x1="{gx}" y1="94" x2="{gx}" y2="322" stroke="#e2e8f0" stroke-dasharray="3,3"/>')
        parts.append(f'  <text x="{gx}" y="336" font-size="10" fill="#64748b" text-anchor="middle">{tick_lbl}</text>')

    start_y = 102
    row_step = 56
    for idx, (title, n_items, a_cor, a_acc, b_cor, b_acc) in enumerate(cat_rows):
        gy = start_y + idx * row_step
        wa = max(2, round(a_acc * bar_max_w))
        wb = max(2, round(b_acc * bar_max_w))
        parts.extend(
            [
                f'  <text x="24" y="{gy + 12}" font-size="11.5" font-weight="600" fill="#1e293b">{escape(title)}</text>',
                f'  <text x="24" y="{gy + 26}" font-size="10" fill="#64748b">n = {n_items}</text>',
                # Track backgrounds
                f'  <rect x="{bar_x}" y="{gy}" width="{bar_max_w}" height="13" rx="3" fill="#f1f5f9"/>',
                f'  <rect x="{bar_x}" y="{gy + 17}" width="{bar_max_w}" height="13" rx="3" fill="#f1f5f9"/>',
                # Data bars
                f'  <rect x="{bar_x}" y="{gy}" width="{wa}" height="13" rx="3" fill="#2563eb"/>',
                f'  <rect x="{bar_x}" y="{gy + 17}" width="{wb}" height="13" rx="3" fill="#0d9488"/>',
                # Value labels
                f'  <text x="{label_x}" y="{gy + 10.5}" font-size="10.5" font-weight="600" fill="#1e293b" class="mono">{a_cor}/{n_items} ({a_acc * 100:.1f}%)</text>',
                f'  <text x="{label_x}" y="{gy + 27.5}" font-size="10.5" font-weight="600" fill="#1e293b" class="mono">{b_cor}/{n_items} ({b_acc * 100:.1f}%)</text>',
            ]
        )

    # Right Panel: Card 1 (Latency & Tokens)
    lat_a, lat_b = ra["latency_s"], rb["latency_s"]
    tok_a, tok_b = ra["completion_tokens"], rb["completion_tokens"]

    def fmt_s(v: float | None) -> str:
        return f"{v:.2f} s" if v is not None else "—"

    def fmt_t(v: float | None) -> str:
        return f"{v:.1f}" if v is not None else "—"

    eff_rows = [
        ("Median latency", fmt_s(lat_a["median"]), fmt_s(lat_b["median"])),
        ("p90 latency", fmt_s(lat_a["p90"]), fmt_s(lat_b["p90"])),
        ("Median comp. tok", fmt_t(tok_a["median"]), fmt_t(tok_b["median"])),
        ("p90 comp. tok", fmt_t(tok_a["p90"]), fmt_t(tok_b["p90"])),
    ]

    parts.extend(
        [
            "",
            "  <!-- Right Panel: Card 1 (Latency & Output Efficiency) -->",
            '  <rect x="504" y="76" width="272" height="142" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>',
            '  <text x="518" y="96" font-size="11.5" font-weight="700" fill="#334155">Latency &amp; Output Efficiency</text>',
            '  <text x="518" y="114" font-size="10" fill="#64748b">Metric</text>',
            '  <text x="688" y="114" font-size="10" font-weight="700" fill="#2563eb" text-anchor="end">Qwen4</text>',
            '  <text x="762" y="114" font-size="10" font-weight="700" fill="#0d9488" text-anchor="end">Inkling</text>',
            '  <line x1="518" y1="121" x2="762" y2="121" stroke="#e2e8f0" stroke-width="1"/>',
        ]
    )

    for i, (m_label, va, vb) in enumerate(eff_rows):
        ry = 139 + i * 22
        parts.extend(
            [
                f'  <text x="518" y="{ry}" font-size="10.5" fill="#334155">{escape(m_label)}</text>',
                f'  <text x="688" y="{ry}" font-size="10.5" font-weight="600" fill="#0f172a" text-anchor="end" class="mono">{escape(va)}</text>',
                f'  <text x="762" y="{ry}" font-size="10.5" font-weight="600" fill="#0f172a" text-anchor="end" class="mono">{escape(vb)}</text>',
            ]
        )

    # Right Panel: Card 2 (Paired Statistics)
    delta_pp = f"{boot['delta'] * 100:+.2f} pp"
    ci_str = f"[{boot['ci_low'] * 100:+.2f}, {boot['ci_high'] * 100:+.2f}] pp"
    p_str = f"{report['mcnemar_exact_p']:.4f} (exact)"
    cont_str = (
        f"{cont['both_correct']} both · {cont['a_only']} A · "
        f"{cont['b_only']} B · {cont['both_wrong']} neither"
    )

    parts.extend(
        [
            "",
            "  <!-- Right Panel: Card 2 (Paired Statistics) -->",
            '  <rect x="504" y="230" width="272" height="110" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>',
            '  <text x="518" y="250" font-size="11.5" font-weight="700" fill="#334155">Paired Statistics (Qwen4 − Inkling)</text>',
            '  <text x="518" y="272" font-size="10.5" fill="#475569">Accuracy Δ</text>',
            f'  <text x="762" y="272" font-size="10.5" font-weight="700" fill="#0f172a" text-anchor="end" class="mono">{escape(delta_pp)}</text>',
            '  <text x="518" y="291" font-size="10.5" fill="#475569">95% Bootstrap CI</text>',
            f'  <text x="762" y="291" font-size="10.5" font-weight="600" fill="#0f172a" text-anchor="end" class="mono">{escape(ci_str)}</text>',
            '  <text x="518" y="310" font-size="10.5" fill="#475569">McNemar p-value</text>',
            f'  <text x="762" y="310" font-size="10.5" font-weight="600" fill="#0f172a" text-anchor="end" class="mono">{escape(p_str)}</text>',
            '  <text x="518" y="329" font-size="10" fill="#475569">Paired</text>',
            f'  <text x="762" y="329" font-size="10" font-weight="600" fill="#334155" text-anchor="end" class="mono">{escape(cont_str)}</text>',
            "</svg>",
        ]
    )
    return "\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SVG comparison figures from recorded holdout runs.")
    parser.add_argument(
        "--run-a",
        type=Path,
        default=Path("runs/qwen4/holdout_qwen4_high_1024.jsonl"),
        help="Path to Run A scored JSONL",
    )
    parser.add_argument(
        "--run-b",
        type=Path,
        default=Path("runs/inkling-2-mini/v0.2/scored/holdout_inkling_ref_minimal_1024.jsonl"),
        help="Path to Run B scored JSONL",
    )
    parser.add_argument("--label-a", default="Qwen4 MoE (NVFP4)")
    parser.add_argument("--label-b", default="Inkling 2 Mini (4-bit)")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/figures/holdout-comparison.svg"),
        help="Output SVG file path",
    )
    args = parser.parse_args()

    report = compare_runs(args.run_a, args.run_b, label_a=args.label_a, label_b=args.label_b)
    svg = build_holdout_svg(report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
