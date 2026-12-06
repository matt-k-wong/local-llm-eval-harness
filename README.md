# local-llm-eval-harness

[![CI](https://github.com/matt-k-wong/local-llm-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/matt-k-wong/local-llm-eval-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A zero-dependency, OpenAI-compatible evaluation harness for **reproducible local and API LLM holdout evaluations**—keeping contamination-free prompt suites, deterministic graders, SHA-256 provenance metadata, raw JSONL generations, and paired model comparisons together.

## What's Inside

- **`evals/`** — Original, contamination-free prompt suites:
  - `high-level-v0.1.jsonl`: 26-item short-answer smoke suite.
  - `v0.2/`: Stratified **dev (12 items)** and **frozen holdout (24 items)** across *Multi-step reasoning*, *Programming reasoning*, and *Instruction following* (medium & hard), with SHA-256 manifest and protocol ([`evals/v0.2/protocol.md`](evals/v0.2/protocol.md)).
- **`scripts/`** — Standard-library Python 3 runner & deterministic grader:
  - [`scripts/eval_v02.py`](scripts/eval_v02.py): OpenAI-compatible `/v1/chat/completions` runner + strict JSON `{"answer": ...}` grader with SHA-256 suite/grader hashing.
  - [`scripts/run_local_eval.py`](scripts/run_local_eval.py): Lightweight v0.1 runner.
  - [`scripts/test_eval_v02.py`](scripts/test_eval_v02.py): Fixture test suite verifying grading, parsing, and scoring invariants.
- **`runs/`** — Raw per-question JSONL generations and scored outputs for every recorded run.
- **`reports/`** — Full analysis and caveats:
  - [`reports/qwen4-holdout.md`](reports/qwen4-holdout.md): Paired **Qwen4 MoE (NVFP4)** vs. **Inkling 2 Mini (4-bit)** holdout comparison.
  - [`reports/inkling-v0.2-results.md`](reports/inkling-v0.2-results.md): Inkling 2 Mini v0.2 reasoning-effort (`none` vs. `minimal`) and token-budget ablation.
  - [`reports/inkling-first-pass.md`](reports/inkling-first-pass.md): v0.1 smoke pass (25/26).

## Recorded Frozen Holdout Results (24 Items)

Both models were evaluated on the same Apple M1 Max (64 GB) against the frozen 24-item `evals/v0.2/holdout.jsonl` suite (`temperature=0`, `max_tokens=1024`, strict `{"answer": ...}` JSON grading):

| Model | Runtime / Quant | Holdout Score | Valid JSON | Median Latency | Report |
|---|---|---:|---:|---:|---|
| **Qwen4 MoE** (`qwen4:latest`) | Ollama 0.40.21 MLX, NVFP4 (`think=high`) | **23/24 (95.8%)** | 24/24 | 3.30 s | [`reports/qwen4-holdout.md`](reports/qwen4-holdout.md) |
| **Inkling 2 Mini** (Thinking Machines) | MLX-LM `0.32.3.dev28`, 4-bit (`effort=minimal`) | **22/24 (91.7%)** | 24/24 | — | [`reports/inkling-v0.2-results.md`](reports/inkling-v0.2-results.md) |

Paired contingency on the 24 frozen items: **21** both correct · **2** Qwen4 only · **1** Inkling only (`prg-hold-h3`, Python generator-consumption trap) · **0** both wrong.

> **Note:** This is a compact, original diagnostic holdout (24 items), not a broad general-capability benchmark. All raw generations, sampler settings (including observed `top_k=20` non-determinism at `temperature=0`), and hashes are preserved in `runs/`.

## Quick Start

Requires only **Python 3** (no external packages):

```sh
# Verify grader & scoring fixtures
python3 -B scripts/test_eval_v02.py

# Run against any OpenAI-compatible endpoint (local MLX-LM, Ollama, or API e.g. https://api.x.ai/v1)
python3 -B scripts/eval_v02.py --help
```

## License

MIT — see [LICENSE](LICENSE).
