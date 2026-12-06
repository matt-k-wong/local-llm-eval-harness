#!/usr/bin/env python3
"""v0.2 evaluation runner, deterministic scorer, and replay aggregator."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PROMPT_WRAPPER = (
    '\n\nReturn only a JSON object with one string field named "answer". '
    "Do not include any text outside the JSON object. Keep the answer concise."
)

OUTCOMES = (
    "correct",
    "wrong_answer",
    "invalid_final_format",
    "output_limit_no_final",
    "infrastructure_error",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit(f"Invalid JSON in {path}:{line_number}: {error}")
        for required in ("id", "category", "difficulty", "prompt", "expected"):
            if required not in row:
                raise SystemExit(f"Missing {required!r} in {path}:{line_number}")
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 1. Request / Response Adapter Boundary
# ---------------------------------------------------------------------------


def build_user_prompt(task_prompt: str) -> str:
    return task_prompt + PROMPT_WRAPPER


def build_openai_payload(
    *,
    model: str,
    task_prompt: str,
    temperature: float,
    top_p: float,
    seed: int,
    max_tokens: int,
    extra_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": build_user_prompt(task_prompt)}],
        "temperature": temperature,
        "top_p": top_p,
        "seed": seed,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if extra_body:
        payload.update(extra_body)
    return payload


def extract_final_channel(raw_content: str) -> tuple[str, bool]:
    """Strip Inkling channel wrappers and optional markdown fences.

    Returns (extracted_text, had_final_channel_or_plain_text).
    If Inkling's <|content_thinking|> is present without <|content_text|>,
    the response contains only reasoning and no final text channel.
    """
    text = raw_content.strip()
    if "<|content_text|>" in text:
        text = text.rsplit("<|content_text|>", 1)[1]
        if "<|end_message|>" in text:
            text = text.split("<|end_message|>", 1)[0]
        text = text.replace("<|content_model_end_sampling|>", "").strip()
        has_final_channel = True
    elif "<|content_thinking|>" in text:
        return "", False
    else:
        has_final_channel = bool(text)

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    return text, has_final_channel


def post_json_with_retry(
    url: str,
    payload: dict[str, Any],
    timeout: int,
    headers: dict[str, str] | None = None,
    max_retries: int = 1,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Send POST request, retrying transient transport failures up to max_retries."""
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    body = json.dumps(payload).encode("utf-8")
    attempts: list[dict[str, Any]] = []

    for attempt_num in range(1, max_retries + 2):
        started = time.monotonic()
        try:
            req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_resp = resp.read().decode("utf-8")
                parsed = json.loads(raw_resp)
            attempts.append(
                {
                    "attempt": attempt_num,
                    "ok": True,
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                }
            )
            return parsed, attempts
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as err:
            attempts.append(
                {
                    "attempt": attempt_num,
                    "ok": False,
                    "error": f"{type(err).__name__}: {err}",
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                }
            )
    return None, attempts


# ---------------------------------------------------------------------------
# 2. Deterministic Scorer Boundary
# ---------------------------------------------------------------------------


def normalize(value: str) -> str:
    value = str(value).strip().casefold()
    value = re.sub(r"\s+", " ", value)
    return value.strip(" `\t\r\n.,;:")


def parse_single_answer_json(text: str) -> tuple[str | None, bool]:
    """Parse a JSON object with exactly one string field named 'answer'."""
    if not text:
        return None, False
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None, False
    if not isinstance(data, dict):
        return None, False
    if set(data.keys()) != {"answer"}:
        return None, False
    if not isinstance(data["answer"], str):
        return None, False
    return data["answer"], True


def score_response(
    *,
    expected: list[str],
    raw_content: str | None,
    finish_reason: str | None,
    usage: dict[str, Any] | None,
    max_tokens: int,
    error: str | None,
) -> dict[str, Any]:
    """Deterministically classify a single model output into one of 5 outcomes."""
    if error is not None or raw_content is None:
        return {
            "outcome": "infrastructure_error",
            "answer": None,
            "valid_json": False,
            "correct": False,
        }

    final_text, has_final_channel = extract_final_channel(raw_content)
    answer, valid_json = parse_single_answer_json(final_text) if has_final_channel else (None, False)

    if valid_json and answer is not None:
        is_correct = normalize(answer) in {normalize(v) for v in expected}
        return {
            "outcome": "correct" if is_correct else "wrong_answer",
            "answer": answer,
            "valid_json": True,
            "correct": is_correct,
        }

    comp_tokens = (usage or {}).get("completion_tokens")
    hit_limit = finish_reason == "length" or (
        isinstance(comp_tokens, int) and max_tokens > 0 and comp_tokens >= max_tokens
    )
    if hit_limit:
        return {
            "outcome": "output_limit_no_final",
            "answer": None,
            "valid_json": False,
            "correct": False,
        }

    return {
        "outcome": "invalid_final_format",
        "answer": None,
        "valid_json": False,
        "correct": False,
    }


# ---------------------------------------------------------------------------
# 3. Report Aggregation & Replay Boundary
# ---------------------------------------------------------------------------


def aggregate_results(rows: list[dict[str, Any]], planned_n: int) -> dict[str, Any]:
    outcome_counts = {o: 0 for o in OUTCOMES}
    cells: dict[str, dict[str, Any]] = {}
    latencies_all: list[float] = []
    latencies_by_diff: dict[str, list[float]] = {}
    tokens_all: list[int] = []

    for r in rows:
        outcome = r["outcome"]
        outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1
        cell_key = f"{r['category']}/{r['difficulty']}"
        cell = cells.setdefault(cell_key, {"n": 0, "correct": 0, "cap_no_final": 0, "invalid": 0})
        cell["n"] += 1
        cell["correct"] += int(outcome == "correct")
        cell["cap_no_final"] += int(outcome == "output_limit_no_final")
        cell["invalid"] += int(outcome == "invalid_final_format")

        if isinstance(r.get("elapsed_seconds"), (int, float)) and outcome != "infrastructure_error":
            lat = float(r["elapsed_seconds"])
            latencies_all.append(lat)
            latencies_by_diff.setdefault(r["difficulty"], []).append(lat)
        comp = (r.get("usage") or {}).get("completion_tokens")
        if isinstance(comp, int):
            tokens_all.append(comp)

    return {
        "planned": planned_n,
        "completed": len(rows),
        "incomplete": len(rows) != planned_n or outcome_counts["infrastructure_error"] > 0,
        "outcomes": outcome_counts,
        "accuracy": round(outcome_counts["correct"] / max(1, planned_n), 4),
        "median_latency_s": round(statistics.median(latencies_all), 3) if latencies_all else None,
        "median_latency_by_difficulty_s": {
            k: round(statistics.median(v), 3) for k, v in sorted(latencies_by_diff.items()) if v
        },
        "median_completion_tokens": round(statistics.median(tokens_all), 1) if tokens_all else None,
        "cells": dict(sorted(cells.items())),
    }


def replay_saved_run(suite_path: Path, raw_path: Path, write_scored: Path | None = None) -> dict[str, Any]:
    tasks = {t["id"]: t for t in read_jsonl(suite_path)}
    lines = [json.loads(l) for l in raw_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    meta = next((r for r in lines if r.get("type") == "run"), {})
    max_tokens = int(meta.get("max_tokens", 1024))
    raw_rows = [r for r in lines if r.get("type") == "result"]

    replayed: list[dict[str, Any]] = []
    for r in raw_rows:
        task = tasks.get(r["id"])
        expected = task["expected"] if task else r["expected"]
        scored = score_response(
            expected=expected,
            raw_content=r.get("response"),
            finish_reason=r.get("finish_reason"),
            usage=r.get("usage"),
            max_tokens=max_tokens,
            error=r.get("error"),
        )
        updated = dict(r)
        updated.update(scored)
        replayed.append(updated)

    if write_scored is not None:
        write_scored.parent.mkdir(parents=True, exist_ok=True)
        with write_scored.open("w", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
            for r in replayed:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = aggregate_results(replayed, len(tasks))
    return {"meta": meta, "summary": summary, "rows": replayed}


# ---------------------------------------------------------------------------
# CLI Commands
# ---------------------------------------------------------------------------


def cmd_run(args: argparse.Namespace) -> None:
    tasks = read_jsonl(args.input)
    suite_hash = sha256_file(args.input)
    solutions_hash = sha256_file(args.solutions) if args.solutions and args.solutions.exists() else None
    prompt_hash = sha256_text(PROMPT_WRAPPER)
    grader_hash = sha256_file(Path(__file__))
    endpoint = args.base_url.rstrip("/") + "/chat/completions"

    extra_body = json.loads(args.extra_body) if args.extra_body else None

    meta = {
        "type": "run",
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "profile": args.profile,
        "model": args.model,
        "checkpoint_or_revision": args.revision,
        "quantization": args.quantization,
        "inference_host": args.inference_host,
        "runtime": args.runtime,
        "reasoning_effort": args.reasoning_effort,
        "suite": str(args.input),
        "suite_sha256": suite_hash,
        "solutions_sha256": solutions_hash,
        "prompt_template_sha256": prompt_hash,
        "grader_sha256": grader_hash,
        "n": len(tasks),
        "temperature": args.temperature,
        "top_p": args.top_p,
        "seed": args.seed,
        "max_tokens": args.max_tokens,
        "timeout": args.timeout,
        "endpoint": endpoint,
    }

    completed_ids: set[str] = set()
    existing_rows: list[dict[str, Any]] = []
    if args.resume and args.output.exists():
        lines = [json.loads(l) for l in args.output.read_text(encoding="utf-8").splitlines() if l.strip()]
        prev_meta = next((r for r in lines if r.get("type") == "run"), None)
        if not prev_meta:
            raise SystemExit("Cannot resume: missing run metadata header.")
        for key in ("suite_sha256", "prompt_template_sha256", "grader_sha256", "profile", "model", "max_tokens", "reasoning_effort"):
            if prev_meta.get(key) != meta.get(key):
                raise SystemExit(f"Cannot resume: mismatch on {key} ({prev_meta.get(key)} != {meta.get(key)})")
        for r in lines:
            if r.get("type") == "result" and r.get("outcome") != "infrastructure_error":
                completed_ids.add(r["id"])
                existing_rows.append(r)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    attempts_log_path = args.output.with_suffix(".attempts.jsonl")
    mode = "a" if (args.resume and args.output.exists()) else "w"
    results = list(existing_rows)

    with args.output.open(mode, encoding="utf-8") as out_f, attempts_log_path.open("a", encoding="utf-8") as att_f:
        if mode == "w":
            out_f.write(json.dumps(meta, ensure_ascii=False) + "\n")
            out_f.flush()

        for idx, task in enumerate(tasks, 1):
            if task["id"] in completed_ids:
                print(f"[{idx:02d}/{len(tasks):02d}] SKIP {task['id']} (already completed)", flush=True)
                continue

            payload = build_openai_payload(
                model=args.model,
                task_prompt=task["prompt"],
                temperature=args.temperature,
                top_p=args.top_p,
                seed=args.seed,
                max_tokens=args.max_tokens,
                extra_body=extra_body,
            )
            if args.save_sample_request and idx == 1:
                args.save_sample_request.parent.mkdir(parents=True, exist_ok=True)
                args.save_sample_request.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

            started = time.monotonic()
            resp_json, attempts = post_json_with_retry(endpoint, payload, args.timeout, max_retries=1)
            elapsed = round(time.monotonic() - started, 3)

            for att in attempts:
                att_f.write(json.dumps({"id": task["id"], "profile": args.profile, **att}, ensure_ascii=False) + "\n")
            att_f.flush()

            if resp_json is not None:
                choice = resp_json["choices"][0]
                raw_content = choice["message"]["content"]
                finish_reason = choice.get("finish_reason")
                usage = resp_json.get("usage", {})
                err_str = None
            else:
                raw_content = None
                finish_reason = None
                usage = {}
                err_str = attempts[-1].get("error", "Unknown transport error")

            scored = score_response(
                expected=task["expected"],
                raw_content=raw_content,
                finish_reason=finish_reason,
                usage=usage,
                max_tokens=args.max_tokens,
                error=err_str,
            )
            row = {
                "type": "result",
                "id": task["id"],
                "category": task["category"],
                "difficulty": task["difficulty"],
                "expected": task["expected"],
                **scored,
                "finish_reason": finish_reason,
                "elapsed_seconds": elapsed,
                "usage": usage,
                "attempts": attempts,
                "response": raw_content,
                "error": err_str,
            }
            out_f.write(json.dumps(row, ensure_ascii=False) + "\n")
            out_f.flush()
            results.append(row)
            print(
                f"[{idx:02d}/{len(tasks):02d}] {row['outcome']:21} {task['id']}: "
                f"ans={row['answer']!r} tok={usage.get('completion_tokens')} {elapsed}s",
                flush=True,
            )

    summary = aggregate_results(results, len(tasks))
    print("\nSummary:", json.dumps(summary, indent=2))


def cmd_replay(args: argparse.Namespace) -> None:
    res = replay_saved_run(args.input, args.raw, args.write_scored)
    print(json.dumps(res["summary"], indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="v0.2 eval runner and replayable scorer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run")
    run_p.add_argument("--profile", required=True)
    run_p.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    run_p.add_argument("--model", required=True)
    run_p.add_argument("--revision", default="unspecified")
    run_p.add_argument("--quantization", default="unspecified")
    run_p.add_argument("--inference-host", default="unspecified")
    run_p.add_argument("--runtime", default="unspecified")
    run_p.add_argument("--reasoning-effort", default="minimal")
    run_p.add_argument("--input", type=Path, required=True)
    run_p.add_argument("--solutions", type=Path, default=Path("evals/v0.2/solutions.md"))
    run_p.add_argument("--output", type=Path, required=True)
    run_p.add_argument("--save-sample-request", type=Path, default=None)
    run_p.add_argument("--max-tokens", type=int, default=1024)
    run_p.add_argument("--temperature", type=float, default=0.0)
    run_p.add_argument("--top-p", type=float, default=1.0)
    run_p.add_argument("--seed", type=int, default=20261123)
    run_p.add_argument("--timeout", type=int, default=180)
    run_p.add_argument("--extra-body", default=None)
    run_p.add_argument("--resume", action="store_true")
    run_p.set_defaults(func=cmd_run)

    rep_p = sub.add_parser("replay")
    rep_p.add_argument("--input", type=Path, required=True)
    rep_p.add_argument("--raw", type=Path, required=True)
    rep_p.add_argument("--write-scored", type=Path, default=None)
    rep_p.set_defaults(func=cmd_replay)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
