#!/usr/bin/env python3
"""Run the small JSONL eval suite against an OpenAI-compatible local endpoint."""

import argparse
import datetime as dt
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


def normalize(value):
    value = str(value).strip().casefold()
    value = re.sub(r"\s+", " ", value)
    return value.strip(" `\t\r\n.,;:")


def extract_answer(content):
    """Return (answer, parsed_json); tolerate a code-fenced JSON object."""
    text = content.strip()
    # Inkling's MLX server can expose its structured channel markers verbatim.
    # Score only the final text channel, not its preceding thinking channel.
    if "<|content_text|>" in text:
        text = text.rsplit("<|content_text|>", 1)[1]
    if "<|end_message|>" in text:
        text = text.split("<|end_message|>", 1)[0]
    text = text.replace("<|content_model_end_sampling|>", "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None, False
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None, False
    if not isinstance(data, dict) or "answer" not in data:
        return None, False
    return str(data["answer"]), True


def read_jsonl(path):
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit(f"Invalid JSON in {path}:{line_number}: {error}")
        for required in ("id", "category", "prompt", "expected"):
            if required not in row:
                raise SystemExit(f"Missing {required!r} in {path}:{line_number}")
        rows.append(row)
    return rows


def request_completion(url, payload, timeout):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:1234/v1")
    parser.add_argument("--model", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--context-length", type=int, default=8192)
    parser.add_argument("--seed", type=int, default=20261123)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--inference-host", default="unspecified")
    parser.add_argument("--runtime", default="unspecified")
    args = parser.parse_args()

    tasks = read_jsonl(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    endpoint = args.base_url.rstrip("/") + "/chat/completions"
    meta = {
        "type": "run",
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "model": args.model,
        "inference_host": args.inference_host,
        "runtime": args.runtime,
        "suite": str(args.input),
        "suite_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
        "n": len(tasks),
        "temperature": 0,
        "seed": args.seed,
        "max_tokens": args.max_tokens,
        "context_length": args.context_length,
        "context_length_enforced_by_endpoint": False,
        "endpoint": endpoint,
    }
    results = []
    with args.output.open("w", encoding="utf-8") as output:
        output.write(json.dumps(meta, ensure_ascii=False) + "\n")
        for index, task in enumerate(tasks, 1):
            user_prompt = (
                task["prompt"]
                + '\n\nReturn only a JSON object with one string field named "answer". '
                + "Do not include any text outside the JSON object. Keep the answer concise."
            )
            payload = {
                "model": args.model,
                "messages": [{"role": "user", "content": user_prompt}],
                "temperature": 0,
                "top_p": 1,
                "seed": args.seed,
                "max_tokens": args.max_tokens,
                "stream": False,
            }
            started = time.monotonic()
            try:
                response = request_completion(endpoint, payload, args.timeout)
                content = response["choices"][0]["message"]["content"]
                answer, valid_json = extract_answer(content)
                correct = valid_json and normalize(answer) in {
                    normalize(value) for value in task["expected"]
                }
                usage = response.get("usage", {})
                row = {
                    "type": "result",
                    "id": task["id"],
                    "category": task["category"],
                    "expected": task["expected"],
                    "answer": answer,
                    "valid_json": valid_json,
                    "correct": bool(correct),
                    "response": content,
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "usage": usage,
                }
            except (urllib.error.URLError, TimeoutError, KeyError, IndexError, TypeError, ValueError) as error:
                row = {
                    "type": "result",
                    "id": task["id"],
                    "category": task["category"],
                    "expected": task["expected"],
                    "valid_json": False,
                    "correct": False,
                    "error": str(error),
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                }
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            results.append(row)
            status = "OK" if row.get("correct") else "MISS"
            print(f"[{index:02d}/{len(tasks):02d}] {status:4} {task['id']}: {row.get('answer', row.get('error', ''))}", flush=True)

    correct = sum(bool(row.get("correct")) for row in results)
    valid = sum(bool(row.get("valid_json")) for row in results)
    categories = {}
    for row in results:
        stats = categories.setdefault(row["category"], {"correct": 0, "n": 0})
        stats["n"] += 1
        stats["correct"] += bool(row.get("correct"))
    print(f"\nExact-match: {correct}/{len(results)} ({100 * correct / max(1, len(results)):.1f}%)")
    print(f"Valid JSON:  {valid}/{len(results)} ({100 * valid / max(1, len(results)):.1f}%)")
    for category, stats in sorted(categories.items()):
        print(f"{category}: {stats['correct']}/{stats['n']}")
    print(f"Raw results: {args.output}")


if __name__ == "__main__":
    main()
