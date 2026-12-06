# Qwen4 holdout — 2026-12-04

Scored the frozen 24-item suite from the Inkling v0.2 eval. One generation per item. Raw rows are in `runs/holdout_qwen4_high_1024.jsonl`.

**23/24 (95.8%).** Every response was valid `{"answer": ...}` JSON. None hit the 1,024-token cap.

| Cell | Score |
|---|---:|
| Multi-step reasoning, medium | 4/4 |
| Multi-step reasoning, hard | 4/4 |
| Programming reasoning, medium | 4/4 |
| Programming reasoning, hard | 3/4 |
| Instruction following, medium | 4/4 |
| Instruction following, hard | 4/4 |
| **Overall** | **23/24** |

Median latency **3.304 s** (medium 2.685 s, hard 3.791 s). Median completion tokens **137**. Longest completion was 429 tokens (`msr-hold-h3`).

## Setup

- Host: spare MacBook Pro, M1 Max, 64 GB, Ollama **0.40.21**
- Model: `qwen4:latest`, digest `8669a5d169d3`, MLX runner, NVFP4, 35.9 GB on disk, architecture `qwen4_moe`
- Requested: `think=high` (the tag default), `temperature=0`, `top_p=1`, `seed=20261123`, `max_tokens=1024`
- The packaged sampler is still `temperature=1`, `top_p=0.95`, `top_k=20`. The request overrode temperature and top_p. Top-k was left at 20.
- Prompt wrapper and grader are the Inkling v0.2 ones. Thinking text stayed in the separate `reasoning` field, so the scorer saw only the final JSON.

## The miss

`prg-hold-h3` asked what this prints:

```python
gen = (x * 2 for x in range(5))
first = list(zip(gen, range(2)))
second = list(gen)
print(len(first), sum(second))
```

The generator yields `0, 2, 4, 6, 8`. `zip` with `range(2)` consumes the first two values, and the remainder `4 + 6 + 8` is 18. Expected **`2 18`**. Qwen4 answered **`2 8`**: the length of `first` is right, and the remaining sum is not. That is the generator-consumption trap this item was written for.

A repeat of the same request later answered `2 18`. The recorded score stays the first generation. With `top_k=20` still active, temperature 0 did not make this item stable.

## Same items, Inkling 2 Mini

Inkling’s reference profile (`reasoning_effort=minimal`, 1,024 tokens, same Mac) scored **22/24**. On this collection:

| | Count | Items |
|---|---:|---|
| Both correct | 21 | |
| Qwen4 only | 2 | `msr-hold-m1` (tank fill, `4.5`), `ins-hold-m4` (query string) |
| Inkling only | 1 | `prg-hold-h3` (`2 18` vs Qwen4’s `2 8`) |
| Both wrong | 0 | |

These are observed times on the same machine under different runners (Ollama MLX vs MLX-LM) and different thinking settings. The suite is 24 original short items, so the 4-point gap describes this set only.
