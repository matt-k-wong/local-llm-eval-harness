#!/usr/bin/env python3
"""Paired statistical comparison for two scored JSONL evaluation runs.

Zero external dependencies (Python 3 stdlib only). Computes:
- Paired contingency table (both correct, A only, B only, both wrong)
- Exact two-sided McNemar p-value via math.comb
- Paired bootstrap 95% confidence interval on accuracy delta (deterministic seed)
- Per-category accuracy breakdown
- Latency and completion-token percentiles (median / p90) when present
- JSON or Markdown summary table output (--markdown)
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any


def load_scored_run(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Load run metadata header and result rows keyed by item id."""
    meta: dict[str, Any] = {}
    rows: dict[str, dict[str, Any]] = {}
    for line_num, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as err:
            raise SystemExit(f"Invalid JSON in {path}:{line_num}: {err}")
        rec_type = obj.get("type")
        if rec_type == "run":
            meta = obj
        elif rec_type == "result" or ("id" in obj and "correct" in obj):
            item_id = str(obj["id"])
            rows[item_id] = obj
    if not rows:
        raise SystemExit(f"No scored result rows found in {path}")
    return meta, rows


def exact_mcnemar_pvalue(a_only: int, b_only: int) -> float:
    """Exact two-sided McNemar test p-value using binomial probabilities."""
    if a_only < 0 or b_only < 0:
        raise ValueError("Discordant counts must be non-negative")
    m = a_only + b_only
    if m == 0:
        return 1.0
    k = min(a_only, b_only)
    tail_sum = sum(math.comb(m, i) for i in range(k + 1))
    p = 2.0 * tail_sum / (2**m)
    return min(1.0, p)


def percentile(values: list[float], q: float) -> float | None:
    """Linear-interpolated percentile (0 <= q <= 100), matching numpy default."""
    if not values:
        return None
    xs = sorted(values)
    if len(xs) == 1:
        return float(xs[0])
    pos = (len(xs) - 1) * (q / 100.0)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(xs[lo])
    frac = pos - lo
    return float(xs[lo] + frac * (xs[hi] - xs[lo]))


def paired_bootstrap_ci(
    a_correct: list[int],
    b_correct: list[int],
    *,
    n_bootstrap: int = 10_000,
    seed: int = 20261206,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Deterministic paired bootstrap confidence interval on accuracy delta (A - B)."""
    n = len(a_correct)
    if n == 0 or n != len(b_correct):
        raise ValueError("Paired lists must be non-empty and of equal length")
    diffs = [a - b for a, b in zip(a_correct, b_correct)]
    observed_delta = sum(diffs) / n
    rng = random.Random(seed)
    samples: list[float] = []
    for _ in range(n_bootstrap):
        total = 0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        samples.append(total / n)
    lo = percentile(samples, 100.0 * (alpha / 2.0))
    hi = percentile(samples, 100.0 * (1.0 - alpha / 2.0))
    assert lo is not None and hi is not None
    return {
        "delta": round(observed_delta, 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
        "confidence": round(1.0 - alpha, 4),
        "n_bootstrap": n_bootstrap,
        "seed": seed,
    }


def _extract_run_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    latencies: list[float] = []
    comp_tokens: list[float] = []
    valid_json = 0
    correct = 0
    for r in rows:
        if r.get("correct"):
            correct += 1
        if r.get("valid_json"):
            valid_json += 1
        outcome = r.get("outcome")
        elapsed = r.get("elapsed_seconds")
        if isinstance(elapsed, (int, float)) and outcome != "infrastructure_error":
            latencies.append(float(elapsed))
        usage = r.get("usage")
        if isinstance(usage, dict):
            ct = usage.get("completion_tokens")
            if isinstance(ct, (int, float)):
                comp_tokens.append(float(ct))

    n = len(rows)
    med_lat = percentile(latencies, 50.0)
    p90_lat = percentile(latencies, 90.0)
    med_tok = percentile(comp_tokens, 50.0)
    p90_tok = percentile(comp_tokens, 90.0)
    return {
        "n": n,
        "correct": correct,
        "accuracy": round(correct / max(1, n), 4),
        "valid_json": valid_json,
        "latency_s": {
            "count": len(latencies),
            "median": round(med_lat, 3) if med_lat is not None else None,
            "p90": round(p90_lat, 3) if p90_lat is not None else None,
        },
        "completion_tokens": {
            "count": len(comp_tokens),
            "median": round(med_tok, 1) if med_tok is not None else None,
            "p90": round(p90_tok, 1) if p90_tok is not None else None,
        },
    }


def compare_runs(
    path_a: Path,
    path_b: Path,
    *,
    label_a: str | None = None,
    label_b: str | None = None,
    n_bootstrap: int = 10_000,
    seed: int = 20261206,
) -> dict[str, Any]:
    """Compare two scored JSONL runs on their shared item IDs."""
    meta_a, rows_a = load_scored_run(path_a)
    meta_b, rows_b = load_scored_run(path_b)

    ids_a = set(rows_a.keys())
    ids_b = set(rows_b.keys())
    if ids_a != ids_b:
        only_a = sorted(ids_a - ids_b)
        only_b = sorted(ids_b - ids_a)
        raise SystemExit(
            f"Run item IDs do not match (only in A: {only_a[:5]}, only in B: {only_b[:5]})"
        )

    ordered_ids = list(rows_a.keys())
    paired_a = [rows_a[i] for i in ordered_ids]
    paired_b = [rows_b[i] for i in ordered_ids]

    name_a = label_a or meta_a.get("profile") or path_a.stem
    name_b = label_b or meta_b.get("profile") or path_b.stem

    both_correct = 0
    a_only = 0
    b_only = 0
    both_wrong = 0
    a_only_ids: list[str] = []
    b_only_ids: list[str] = []
    both_wrong_ids: list[str] = []

    a_vec: list[int] = []
    b_vec: list[int] = []
    categories: dict[str, dict[str, int]] = {}

    for item_id, ra, rb in zip(ordered_ids, paired_a, paired_b):
        ca = int(bool(ra.get("correct")))
        cb = int(bool(rb.get("correct")))
        a_vec.append(ca)
        b_vec.append(cb)

        cat = str(ra.get("category") or rb.get("category") or "uncategorized")
        cat_bucket = categories.setdefault(cat, {"n": 0, "a_correct": 0, "b_correct": 0})
        cat_bucket["n"] += 1
        cat_bucket["a_correct"] += ca
        cat_bucket["b_correct"] += cb

        if ca and cb:
            both_correct += 1
        elif ca and not cb:
            a_only += 1
            a_only_ids.append(item_id)
        elif not ca and cb:
            b_only += 1
            b_only_ids.append(item_id)
        else:
            both_wrong += 1
            both_wrong_ids.append(item_id)

    p_value = exact_mcnemar_pvalue(a_only, b_only)
    boot = paired_bootstrap_ci(a_vec, b_vec, n_bootstrap=n_bootstrap, seed=seed)

    suite_hash_a = meta_a.get("suite_sha256")
    suite_hash_b = meta_b.get("suite_sha256")
    suite_hash_match = (
        suite_hash_a == suite_hash_b
        if (suite_hash_a is not None and suite_hash_b is not None)
        else None
    )

    return {
        "n_paired": len(ordered_ids),
        "suite": meta_a.get("suite") or meta_b.get("suite"),
        "suite_sha256_match": suite_hash_match,
        "run_a": {
            "label": name_a,
            "path": str(path_a),
            "model": meta_a.get("model"),
            "runtime": meta_a.get("runtime"),
            "quantization": meta_a.get("quantization"),
            "reasoning_effort": meta_a.get("reasoning_effort"),
            **_extract_run_metrics(paired_a),
        },
        "run_b": {
            "label": name_b,
            "path": str(path_b),
            "model": meta_b.get("model"),
            "runtime": meta_b.get("runtime"),
            "quantization": meta_b.get("quantization"),
            "reasoning_effort": meta_b.get("reasoning_effort"),
            **_extract_run_metrics(paired_b),
        },
        "contingency": {
            "both_correct": both_correct,
            "a_only": a_only,
            "b_only": b_only,
            "both_wrong": both_wrong,
            "a_only_ids": a_only_ids,
            "b_only_ids": b_only_ids,
            "both_wrong_ids": both_wrong_ids,
        },
        "mcnemar_exact_p": round(p_value, 6),
        "bootstrap_delta_a_minus_b": boot,
        "by_category": {
            cat: {
                "n": v["n"],
                "a_correct": v["a_correct"],
                "a_accuracy": round(v["a_correct"] / max(1, v["n"]), 4),
                "b_correct": v["b_correct"],
                "b_accuracy": round(v["b_correct"] / max(1, v["n"]), 4),
            }
            for cat, v in sorted(categories.items())
        },
    }


def _fmt_num(val: float | None, suffix: str = "", digits: int = 2) -> str:
    if val is None:
        return "—"
    return f"{val:.{digits}f}{suffix}"


def _fmt_pct(val: float) -> str:
    return f"{val * 100:.1f}%"


def format_markdown(report: dict[str, Any]) -> str:
    ra = report["run_a"]
    rb = report["run_b"]
    cont = report["contingency"]
    boot = report["bootstrap_delta_a_minus_b"]
    n = report["n_paired"]

    lines: list[str] = []
    lines.append(f"### Paired Run Comparison ({n} items)")
    lines.append("")
    lines.append(
        "| Run | Score | Valid JSON | Median Latency | p90 Latency | Median Comp. Tokens | p90 Comp. Tokens |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for r in (ra, rb):
        lat = r["latency_s"]
        tok = r["completion_tokens"]
        lines.append(
            f"| **{r['label']}** | {r['correct']}/{r['n']} ({_fmt_pct(r['accuracy'])}) "
            f"| {r['valid_json']}/{r['n']} "
            f"| {_fmt_num(lat['median'], ' s', 2)} "
            f"| {_fmt_num(lat['p90'], ' s', 2)} "
            f"| {_fmt_num(tok['median'], '', 1)} "
            f"| {_fmt_num(tok['p90'], '', 1)} |"
        )

    lines.append("")
    lines.append("**Paired Statistical Summary (A − B)**")
    lines.append("")
    lines.append(
        f"- **Accuracy delta:** `{boot['delta'] * 100:+.2f} pp` "
        f"(95% paired bootstrap CI: `[{boot['ci_low'] * 100:+.2f} pp, {boot['ci_high'] * 100:+.2f} pp]`, "
        f"B={boot['n_bootstrap']}, seed={boot['seed']})"
    )
    lines.append(f"- **Exact two-sided McNemar p-value:** `{report['mcnemar_exact_p']:.4f}`")
    a_only_str = f" ({', '.join(cont['a_only_ids'])})" if cont["a_only_ids"] else ""
    b_only_str = f" ({', '.join(cont['b_only_ids'])})" if cont["b_only_ids"] else ""
    lines.append(
        f"- **Contingency table:** {cont['both_correct']} both correct · "
        f"{cont['a_only']} {ra['label']} only{a_only_str} · "
        f"{cont['b_only']} {rb['label']} only{b_only_str} · "
        f"{cont['both_wrong']} both wrong"
    )

    if report["by_category"]:
        lines.append("")
        lines.append(f"| Category | Items | {ra['label']} | {rb['label']} |")
        lines.append("|---|---:|---:|---:|")
        for cat, stats in report["by_category"].items():
            lines.append(
                f"| `{cat}` | {stats['n']} "
                f"| {stats['a_correct']}/{stats['n']} ({_fmt_pct(stats['a_accuracy'])}) "
                f"| {stats['b_correct']}/{stats['n']} ({_fmt_pct(stats['b_accuracy'])}) |"
            )

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Paired statistical comparison (McNemar + bootstrap CI + latency/tokens) for two scored JSONL runs."
    )
    parser.add_argument("run_a", type=Path, help="Path to scored JSONL for run A")
    parser.add_argument("run_b", type=Path, help="Path to scored JSONL for run B")
    parser.add_argument("--label-a", default=None, help="Display label for run A")
    parser.add_argument("--label-b", default=None, help="Display label for run B")
    parser.add_argument("--bootstrap", type=int, default=10_000, help="Bootstrap replicates (default: 10000)")
    parser.add_argument("--seed", type=int, default=20261206, help="Deterministic RNG seed")
    parser.add_argument("--markdown", action="store_true", help="Emit Markdown summary table instead of JSON")
    args = parser.parse_args()

    report = compare_runs(
        args.run_a,
        args.run_b,
        label_a=args.label_a,
        label_b=args.label_b,
        n_bootstrap=args.bootstrap,
        seed=args.seed,
    )
    if args.markdown:
        print(format_markdown(report))
    else:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
