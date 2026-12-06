#!/usr/bin/env python3
"""Fixture tests for eval_v02.py deterministic scorer and request builder."""

import json
import tempfile
from pathlib import Path

from eval_v02 import (
    aggregate_results,
    build_openai_payload,
    replay_saved_run,
    score_response,
)


def run_tests() -> None:
    # 1. Valid answer with Inkling channel markers
    res = score_response(
        expected=["42"],
        raw_content='<|message_model|><|content_thinking|>6*7=42<|end_message|><|message_model|><|content_text|>{"answer":"42"}<|end_message|>',
        finish_reason="stop",
        usage={"completion_tokens": 25},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "correct" and res["valid_json"] and res["answer"] == "42"

    # 2. Wrong answer
    res = score_response(
        expected=["42"],
        raw_content='<|content_text|>{"answer":"41"}<|end_message|>',
        finish_reason="stop",
        usage={"completion_tokens": 20},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "wrong_answer" and res["valid_json"] and not res["correct"]

    # 3. Malformed JSON
    res = score_response(
        expected=["42"],
        raw_content='<|content_text|>{"answer": 42<|end_message|>',
        finish_reason="stop",
        usage={"completion_tokens": 20},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "invalid_final_format" and not res["valid_json"]

    # 4. Extra fields (must be rejected!)
    res = score_response(
        expected=["42"],
        raw_content='<|content_text|>{"answer":"42","confidence":1.0}<|end_message|>',
        finish_reason="stop",
        usage={"completion_tokens": 20},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "invalid_final_format" and not res["valid_json"]

    # 5a. Reasoning-only response without hitting token cap -> invalid_final_format
    res = score_response(
        expected=["42"],
        raw_content="<|message_model|><|content_thinking|>thinking only...",
        finish_reason="stop",
        usage={"completion_tokens": 100},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "invalid_final_format"

    # 5b / 6. Truncated response at max_tokens without final JSON -> output_limit_no_final
    res = score_response(
        expected=["42"],
        raw_content="<|message_model|><|content_thinking|>still thinking...",
        finish_reason="length",
        usage={"completion_tokens": 1024},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "output_limit_no_final"

    # 6b. Complete answer returned AT the token limit still gets graded
    res = score_response(
        expected=["42"],
        raw_content='<|content_text|>{"answer":"42"}',
        finish_reason="length",
        usage={"completion_tokens": 1024},
        max_tokens=1024,
        error=None,
    )
    assert res["outcome"] == "correct"

    # 7. Timeout / infrastructure error
    res = score_response(
        expected=["42"],
        raw_content=None,
        finish_reason=None,
        usage=None,
        max_tokens=1024,
        error="TimeoutError: timed out",
    )
    assert res["outcome"] == "infrastructure_error"

    # 8. Captured request contains no answer key
    payload = build_openai_payload(
        model="test-model",
        task_prompt="What is 2+2?",
        temperature=0.0,
        top_p=1.0,
        seed=1,
        max_tokens=1024,
    )
    serialized = json.dumps(payload)
    assert "expected" not in serialized and "42" not in serialized

    # 9. Replay from saved JSONL without model call
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        suite = tmp / "suite.jsonl"
        raw = tmp / "raw.jsonl"
        suite.write_text(
            json.dumps({"id": "t1", "category": "math", "difficulty": "medium", "prompt": "2+2", "expected": ["4"]}) + "\n"
        )
        raw.write_text(
            json.dumps({"type": "run", "max_tokens": 1024}) + "\n"
            + json.dumps({
                "type": "result",
                "id": "t1",
                "category": "math",
                "difficulty": "medium",
                "expected": ["4"],
                "response": '<|content_text|>{"answer":"4"}<|end_message|>',
                "finish_reason": "stop",
                "usage": {"completion_tokens": 10},
                "elapsed_seconds": 1.2,
                "error": None,
            }) + "\n"
        )
        replayed = replay_saved_run(suite, raw)
        assert replayed["summary"]["outcomes"]["correct"] == 1
        assert replayed["summary"]["accuracy"] == 1.0

    print("ALL 9 FIXTURE TESTS PASSED")


if __name__ == "__main__":
    run_tests()
