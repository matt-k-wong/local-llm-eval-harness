#!/usr/bin/env python3
"""Deterministic grader and OpenAI-compatible runner for v0.3-agentic tasks.

Zero external dependencies (Python 3 stdlib only). Supports two task types:
- tool_call: strict JSON {"tool_calls": [{"name": ..., "arguments": {...}}]} dispatch grading
- code_fix: isolated subprocess unit-test execution for Python bug-fix tasks
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TOOL_CALL_WRAPPER = (
    '\n\nReturn ONLY a JSON object of the form {"tool_calls": [{"name": "<tool>", "arguments": {...}}]}. '
    "Do not include any text outside the JSON object."
)

CODE_FIX_WRAPPER = (
    "\n\nReturn ONLY the corrected Python code inside a single ```python ... ``` block "
    '(or a JSON object {"code": "..."}). Do not include extra commentary.'
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_agentic_tasks(path: Path) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for line_num, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as err:
            raise SystemExit(f"Invalid JSON in {path}:{line_num}: {err}")
        for req in ("id", "task_type", "category", "difficulty", "prompt"):
            if req not in row:
                raise SystemExit(f"Missing {req!r} in {path}:{line_num}")
        if row["id"] in seen_ids:
            raise SystemExit(f"Duplicate task id {row['id']!r} in {path}:{line_num}")
        seen_ids.add(row["id"])
        if row["task_type"] == "tool_call":
            for req in ("tools", "expected_calls"):
                if req not in row:
                    raise SystemExit(f"Missing {req!r} for tool_call task {row['id']}")
        elif row["task_type"] == "code_fix":
            for req in ("starter_code", "test_code"):
                if req not in row:
                    raise SystemExit(f"Missing {req!r} for code_fix task {row['id']}")
        else:
            raise SystemExit(f"Unsupported task_type {row['task_type']!r} in {path}:{line_num}")
        tasks.append(row)
    return tasks


def strip_channels(raw_content: str) -> tuple[str, bool]:
    """Strip Inkling channel wrappers if present; return (text, has_final)."""
    text = raw_content.strip()
    if "<|content_text|>" in text:
        text = text.rsplit("<|content_text|>", 1)[1]
        if "<|end_message|>" in text:
            text = text.split("<|end_message|>", 1)[0]
        text = text.replace("<|content_model_end_sampling|>", "").strip()
        return text, bool(text)
    if "<|content_thinking|>" in text:
        return "", False
    return text, bool(text)


def _strict_equal(actual: Any, expected: Any) -> bool:
    """Strict JSON-type-preserving equality (distinguishes bool from int)."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(expected, dict) and isinstance(actual, dict):
        if set(actual.keys()) != set(expected.keys()):
            return False
        return all(_strict_equal(actual[k], expected[k]) for k in expected)
    if isinstance(expected, list) and isinstance(actual, list):
        if len(actual) != len(expected):
            return False
        return all(_strict_equal(a, e) for a, e in zip(actual, expected))
    return type(actual) is type(expected) and actual == expected


def grade_tool_call(task: dict[str, Any], raw_content: str | None, error: str | None = None) -> dict[str, Any]:
    """Deterministically grade a structured tool_call dispatch response."""
    if error is not None or raw_content is None:
        return {
            "outcome": "infrastructure_error",
            "correct": False,
            "valid_format": False,
            "detail": error or "empty response",
            "parsed_calls": None,
        }

    text, has_final = strip_channels(raw_content)
    if not has_final:
        return {
            "outcome": "invalid_format",
            "correct": False,
            "valid_format": False,
            "detail": "no final text channel",
            "parsed_calls": None,
        }

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        return {
            "outcome": "invalid_format",
            "correct": False,
            "valid_format": False,
            "detail": f"invalid JSON: {err.msg}",
            "parsed_calls": None,
        }

    if not isinstance(data, dict) or set(data.keys()) != {"tool_calls"} or not isinstance(data["tool_calls"], list):
        return {
            "outcome": "invalid_format",
            "correct": False,
            "valid_format": False,
            "detail": "expected JSON object with sole key 'tool_calls' (list)",
            "parsed_calls": None,
        }

    calls = data["tool_calls"]
    for idx, call in enumerate(calls):
        if (
            not isinstance(call, dict)
            or set(call.keys()) != {"name", "arguments"}
            or not isinstance(call["name"], str)
            or not isinstance(call["arguments"], dict)
        ):
            return {
                "outcome": "invalid_format",
                "correct": False,
                "valid_format": False,
                "detail": f"malformed call at index {idx}",
                "parsed_calls": None,
            }

    expected_calls = task["expected_calls"]
    if len(calls) != len(expected_calls):
        return {
            "outcome": "wrong_tool",
            "correct": False,
            "valid_format": True,
            "detail": f"expected {len(expected_calls)} call(s), got {len(calls)}",
            "parsed_calls": calls,
        }

    for idx, (got, exp) in enumerate(zip(calls, expected_calls)):
        if got["name"] != exp["name"]:
            return {
                "outcome": "wrong_tool",
                "correct": False,
                "valid_format": True,
                "detail": f"call[{idx}] name {got['name']!r} != {exp['name']!r}",
                "parsed_calls": calls,
            }

        exp_args: dict[str, Any] = exp.get("arguments", {})
        non_empty_str_keys = set(exp.get("non_empty_string_args", []))
        expected_keys = set(exp_args.keys()) | non_empty_str_keys
        got_args: dict[str, Any] = got["arguments"]

        if set(got_args.keys()) != expected_keys:
            return {
                "outcome": "wrong_args",
                "correct": False,
                "valid_format": True,
                "detail": f"call[{idx}] arg keys {sorted(got_args.keys())} != {sorted(expected_keys)}",
                "parsed_calls": calls,
            }

        for k, exp_val in exp_args.items():
            if not _strict_equal(got_args[k], exp_val):
                return {
                    "outcome": "wrong_args",
                    "correct": False,
                    "valid_format": True,
                    "detail": f"call[{idx}] arg {k!r}: {got_args[k]!r} != {exp_val!r}",
                    "parsed_calls": calls,
                }

        for k in non_empty_str_keys:
            val = got_args.get(k)
            if not isinstance(val, str) or not val.strip():
                return {
                    "outcome": "wrong_args",
                    "correct": False,
                    "valid_format": True,
                    "detail": f"call[{idx}] arg {k!r} must be a non-empty string",
                    "parsed_calls": calls,
                }

    return {
        "outcome": "correct",
        "correct": True,
        "valid_format": True,
        "detail": "all tool calls matched",
        "parsed_calls": calls,
    }


def extract_python_code(raw_content: str) -> str | None:
    """Extract Python source from JSON {'code': ...}, ```python fence, or raw text."""
    text, has_final = strip_channels(raw_content)
    if not has_final:
        return None

    # 1. JSON {"code": "..."}
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and isinstance(obj.get("code"), str):
                return obj["code"].strip()
        except json.JSONDecodeError:
            pass

    # 2. Markdown fenced code block
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S | re.I)
    if m:
        return m.group(1).strip()

    return text


def grade_code_fix(
    task: dict[str, Any],
    raw_content: str | None,
    *,
    error: str | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    """Deterministically grade a Python bug-fix response via isolated subprocess tests."""
    if error is not None or raw_content is None:
        return {
            "outcome": "infrastructure_error",
            "correct": False,
            "valid_format": False,
            "detail": error or "empty response",
        }

    code = extract_python_code(raw_content)
    if not code:
        return {
            "outcome": "invalid_format",
            "correct": False,
            "valid_format": False,
            "detail": "no code extracted",
        }

    try:
        ast.parse(code)
    except SyntaxError as err:
        return {
            "outcome": "syntax_error",
            "correct": False,
            "valid_format": False,
            "detail": f"SyntaxError: {err.msg} (line {err.lineno})",
        }

    combined = code + "\n\n# --- Deterministic verification tests ---\n" + task["test_code"] + "\n"
    with tempfile.TemporaryDirectory() as td:
        script_path = Path(td) / "verify_task.py"
        script_path.write_text(combined, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(script_path)],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {
                "outcome": "timeout",
                "correct": False,
                "valid_format": True,
                "detail": f"execution exceeded {timeout}s timeout",
            }

    if proc.returncode == 0:
        return {
            "outcome": "correct",
            "correct": True,
            "valid_format": True,
            "detail": "all unit tests passed",
        }

    stderr_tail = (proc.stderr or proc.stdout or "").strip().splitlines()
    summary_line = stderr_tail[-1] if stderr_tail else f"exit code {proc.returncode}"
    return {
        "outcome": "tests_failed",
        "correct": False,
        "valid_format": True,
        "detail": summary_line,
    }


def grade_task(
    task: dict[str, Any],
    raw_content: str | None,
    *,
    error: str | None = None,
    timeout: float = 5.0,
) -> dict[str, Any]:
    if task["task_type"] == "tool_call":
        return grade_tool_call(task, raw_content, error=error)
    if task["task_type"] == "code_fix":
        return grade_code_fix(task, raw_content, error=error, timeout=timeout)
    raise ValueError(f"Unsupported task_type: {task['task_type']}")


def build_agentic_prompt(task: dict[str, Any]) -> str:
    if task["task_type"] == "tool_call":
        tools_json = json.dumps(task["tools"], indent=2)
        return (
            f"Available tools (JSON schema):\n{tools_json}\n\n"
            f"User request:\n{task['prompt']}"
            f"{TOOL_CALL_WRAPPER}"
        )
    return task["prompt"] + CODE_FIX_WRAPPER


def cmd_validate(args: argparse.Namespace) -> None:
    tasks = read_agentic_tasks(args.input)
    refs: dict[str, str] = {}
    if args.references and args.references.exists():
        refs = json.loads(args.references.read_text(encoding="utf-8"))

    failures: list[str] = []
    for task in tasks:
        tid = task["id"]
        if task["task_type"] == "code_fix":
            starter_res = grade_code_fix(task, task["starter_code"])
            if starter_res["correct"]:
                failures.append(f"{tid}: buggy starter_code unexpectedly PASSED tests")
        if tid in refs:
            ref_res = grade_task(task, refs[tid])
            if not ref_res["correct"]:
                failures.append(f"{tid}: reference solution FAILED ({ref_res['outcome']}: {ref_res['detail']})")

    if failures:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        raise SystemExit(1)

    print(
        f"VALIDATED {len(tasks)} agentic tasks "
        f"({sum(1 for t in tasks if t['task_type'] == 'tool_call')} tool_call, "
        f"{sum(1 for t in tasks if t['task_type'] == 'code_fix')} code_fix; "
        f"all buggy starters fail, all {len(refs)} reference solutions pass)."
    )


def cmd_run(args: argparse.Namespace) -> None:
    tasks = read_agentic_tasks(args.input)
    endpoint = args.base_url.rstrip("/") + "/chat/completions"
    meta = {
        "type": "run",
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "profile": args.profile,
        "model": args.model,
        "suite": str(args.input),
        "suite_sha256": sha256_file(args.input),
        "grader_sha256": sha256_file(Path(__file__)),
        "n": len(tasks),
        "temperature": args.temperature,
        "seed": args.seed,
        "max_tokens": args.max_tokens,
        "endpoint": endpoint,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    correct = 0
    with args.output.open("w", encoding="utf-8") as out_f:
        out_f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        for idx, task in enumerate(tasks, 1):
            payload = {
                "model": args.model,
                "messages": [{"role": "user", "content": build_agentic_prompt(task)}],
                "temperature": args.temperature,
                "seed": args.seed,
                "max_tokens": args.max_tokens,
                "stream": False,
            }
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            started = time.monotonic()
            raw_content: str | None = None
            usage: dict[str, Any] = {}
            err_str: str | None = None
            try:
                with urllib.request.urlopen(req, timeout=args.timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    raw_content = body["choices"][0]["message"]["content"]
                    usage = body.get("usage", {})
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as err:
                err_str = f"{type(err).__name__}: {err}"
            elapsed = round(time.monotonic() - started, 3)

            graded = grade_task(task, raw_content, error=err_str)
            correct += int(graded["correct"])
            row = {
                "type": "result",
                "id": task["id"],
                "task_type": task["task_type"],
                "category": task["category"],
                "difficulty": task["difficulty"],
                **graded,
                "elapsed_seconds": elapsed,
                "usage": usage,
                "response": raw_content,
                "error": err_str,
            }
            out_f.write(json.dumps(row, ensure_ascii=False) + "\n")
            out_f.flush()
            print(f"[{idx:02d}/{len(tasks):02d}] {row['outcome']:16} {task['id']} ({elapsed}s)")

    print(f"\nScore: {correct}/{len(tasks)} ({correct / max(1, len(tasks)) * 100:.1f}%)")


def main() -> None:
    parser = argparse.ArgumentParser(description="v0.3-agentic deterministic grader & runner")
    sub = parser.add_subparsers(dest="cmd", required=True)

    val_p = sub.add_parser("validate", help="Validate task spec, buggy starters, and reference solutions")
    val_p.add_argument("--input", type=Path, default=Path("evals/v0.3-agentic/tasks.jsonl"))
    val_p.add_argument("--references", type=Path, default=Path("evals/v0.3-agentic/reference_solutions.json"))
    val_p.set_defaults(func=cmd_validate)

    run_p = sub.add_parser("run", help="Run agentic suite against an OpenAI-compatible endpoint")
    run_p.add_argument("--profile", required=True)
    run_p.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    run_p.add_argument("--model", required=True)
    run_p.add_argument("--input", type=Path, default=Path("evals/v0.3-agentic/tasks.jsonl"))
    run_p.add_argument("--output", type=Path, required=True)
    run_p.add_argument("--temperature", type=float, default=0.0)
    run_p.add_argument("--seed", type=int, default=20261206)
    run_p.add_argument("--max-tokens", type=int, default=1024)
    run_p.add_argument("--timeout", type=int, default=180)
    run_p.set_defaults(func=cmd_run)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
