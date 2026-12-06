#!/usr/bin/env python3
"""Unit and integration tests for compare_runs.py, eval_agentic.py, and generate_figures.py."""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from compare_runs import (
    compare_runs,
    exact_mcnemar_pvalue,
    format_markdown,
    paired_bootstrap_ci,
    percentile,
)
from eval_agentic import grade_code_fix, grade_task, grade_tool_call, read_agentic_tasks
from generate_figures import build_holdout_svg

REPO_ROOT = Path(__file__).resolve().parent.parent
QWEN4_RUN = REPO_ROOT / "runs/qwen4/holdout_qwen4_high_1024.jsonl"
INKLING_RUN = REPO_ROOT / "runs/inkling-2-mini/v0.2/scored/holdout_inkling_ref_minimal_1024.jsonl"
AGENTIC_TASKS = REPO_ROOT / "evals/v0.3-agentic/tasks.jsonl"
AGENTIC_REFS = REPO_ROOT / "evals/v0.3-agentic/reference_solutions.json"
FIGURE_SVG = REPO_ROOT / "docs/figures/holdout-comparison.svg"


def test_compare_runs_statistics() -> None:
    # Exact two-sided McNemar p-values
    assert exact_mcnemar_pvalue(0, 0) == 1.0
    assert exact_mcnemar_pvalue(2, 1) == 1.0
    assert exact_mcnemar_pvalue(5, 5) == 1.0
    assert math.isclose(exact_mcnemar_pvalue(6, 0), 2.0 / 64.0, rel_tol=1e-12)
    assert math.isclose(exact_mcnemar_pvalue(0, 6), 2.0 / 64.0, rel_tol=1e-12)
    assert math.isclose(exact_mcnemar_pvalue(10, 0), 2.0 / 1024.0, rel_tol=1e-12)

    # Percentile edge cases
    assert percentile([], 50.0) is None
    assert percentile([7.0], 90.0) == 7.0
    assert math.isclose(percentile([1.0, 2.0, 3.0, 4.0], 50.0) or 0.0, 2.5)
    assert math.isclose(percentile([10.0, 20.0, 30.0, 40.0, 50.0], 90.0) or 0.0, 46.0)

    # Paired bootstrap determinism and bounds
    a = [1, 1, 1, 1, 0, 1, 1, 0]
    b = [1, 0, 1, 0, 0, 1, 1, 0]
    ci1 = paired_bootstrap_ci(a, b, n_bootstrap=2000, seed=42)
    ci2 = paired_bootstrap_ci(a, b, n_bootstrap=2000, seed=42)
    assert ci1 == ci2
    assert ci1["ci_low"] <= ci1["delta"] <= ci1["ci_high"]

    # Zero-variance identical runs
    ci_zero = paired_bootstrap_ci([1, 0, 1, 1], [1, 0, 1, 1], n_bootstrap=500, seed=7)
    assert ci_zero["delta"] == 0.0 and ci_zero["ci_low"] == 0.0 and ci_zero["ci_high"] == 0.0

    # End-to-end on real recorded holdout runs
    report = compare_runs(
        QWEN4_RUN,
        INKLING_RUN,
        label_a="Qwen4 MoE (NVFP4)",
        label_b="Inkling 2 Mini (4-bit)",
    )
    assert report["n_paired"] == 24
    assert report["suite_sha256_match"] is True
    assert report["run_a"]["correct"] == 23
    assert report["run_b"]["correct"] == 22
    cont = report["contingency"]
    assert (cont["both_correct"], cont["a_only"], cont["b_only"], cont["both_wrong"]) == (21, 2, 1, 0)
    assert cont["b_only_ids"] == ["prg-hold-h3"]
    assert report["mcnemar_exact_p"] == 1.0
    assert report["run_a"]["latency_s"]["median"] is not None
    assert report["run_b"]["latency_s"]["median"] is not None
    assert report["run_a"]["completion_tokens"]["p90"] is not None

    md = format_markdown(report)
    assert "Qwen4 MoE (NVFP4)" in md and "Inkling 2 Mini (4-bit)" in md
    assert "McNemar p-value" in md


def test_agentic_grader_and_spec() -> None:
    tasks = read_agentic_tasks(AGENTIC_TASKS)
    assert len(tasks) == 8
    tool_tasks = [t for t in tasks if t["task_type"] == "tool_call"]
    code_tasks = [t for t in tasks if t["task_type"] == "code_fix"]
    assert len(tool_tasks) == 4 and len(code_tasks) == 4

    refs = json.loads(AGENTIC_REFS.read_text(encoding="utf-8"))
    for task in tasks:
        res = grade_task(task, refs[task["id"]])
        assert res["correct"] and res["outcome"] == "correct", f"Reference failed on {task['id']}: {res}"

    for task in code_tasks:
        starter_res = grade_code_fix(task, task["starter_code"])
        assert not starter_res["correct"] and starter_res["outcome"] == "tests_failed", (
            f"Buggy starter unexpectedly passed on {task['id']}: {starter_res}"
        )

    # Tool-call negative & wrapper cases
    t1 = tool_tasks[0]
    # Inkling channel wrapper around valid tool call
    wrapped = f"<|message_model|><|content_thinking|>checking<|end_message|><|content_text|>{refs['tool-01']}<|end_message|>"
    assert grade_tool_call(t1, wrapped)["outcome"] == "correct"

    # Wrong tool name
    wrong_tool = json.dumps({"tool_calls": [{"name": "restart_service", "arguments": {"service": "checkout-api", "env": "prod", "dry_run": True}}]})
    assert grade_tool_call(t1, wrong_tool)["outcome"] == "wrong_tool"

    # Bool vs int strict type check (True != 120, and True != 1)
    wrong_type = json.dumps({"tool_calls": [{"name": "query_metrics", "arguments": {"service": "checkout-api", "metric": "p99_latency", "window_minutes": True, "env": "prod"}}]})
    assert grade_tool_call(t1, wrong_type)["outcome"] == "wrong_args"

    # Guardrail task: empty question must fail
    t4 = tool_tasks[3]
    empty_q = json.dumps({"tool_calls": [{"name": "request_clarification", "arguments": {"missing_fields": ["confirm_token"], "question": "   "}}]})
    assert grade_tool_call(t4, empty_q)["outcome"] == "wrong_args"

    # Malformed JSON
    assert grade_tool_call(t1, "{not valid json")["outcome"] == "invalid_format"

    # Code-fix negative & wrapper cases
    c1 = code_tasks[0]
    # JSON {"code": "..."} wrapper
    raw_ref_code = refs["code-01"].replace("```python\n", "").replace("```", "").strip()
    assert grade_code_fix(c1, json.dumps({"code": raw_ref_code}))["outcome"] == "correct"
    # Syntax error
    assert grade_code_fix(c1, "def merge_closed_intervals(:\n    pass")["outcome"] == "syntax_error"
    # Timeout
    assert grade_code_fix(c1, "def merge_closed_intervals(intervals):\n    while True:\n        pass", timeout=0.5)["outcome"] == "timeout"
    # Infrastructure error
    assert grade_code_fix(c1, None, error="TimeoutError")["outcome"] == "infrastructure_error"


def test_figure_generation_sync() -> None:
    report = compare_runs(
        QWEN4_RUN,
        INKLING_RUN,
        label_a="Qwen4 MoE (NVFP4)",
        label_b="Inkling 2 Mini (4-bit)",
    )
    svg = build_holdout_svg(report)
    try:
        root = ET.fromstring(svg)
        assert root.attrib["width"] == "800"
        assert root.attrib["height"] == "360"
    except ImportError:
        # Fallback for Python builds without libexpat
        assert svg.lstrip().startswith("<svg ") and svg.rstrip().endswith("</svg>")
        assert 'width="800"' in svg and 'height="360"' in svg
    assert FIGURE_SVG.exists(), f"Missing committed figure: {FIGURE_SVG}"
    assert FIGURE_SVG.read_text(encoding="utf-8") == svg, (
        "docs/figures/holdout-comparison.svg is out of sync; re-run scripts/generate_figures.py"
    )


def run_all() -> None:
    test_compare_runs_statistics()
    test_agentic_grader_and_spec()
    test_figure_generation_sync()
    print("ALL HARNESS TESTS PASSED (compare_runs, eval_agentic, generate_figures)")


if __name__ == "__main__":
    run_all()
