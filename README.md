# local-llm-eval-harness

[![CI](https://github.com/matt-k-wong/local-llm-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/matt-k-wong/local-llm-eval-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A zero-dependency, OpenAI-compatible evaluation harness (Python 3 stdlib only) for **reproducible local and API LLM evaluations**—keeping contamination-free prompt suites, deterministic graders, SHA-256 provenance metadata, raw JSONL generations, paired statistical significance tests, and SVG comparison figures together.

## What's Inside

- **`evals/`** — Original, contamination-free evaluation suites:
  - `high-level-v0.1.jsonl`: 26-item short-answer smoke suite.
  - `v0.2/`: Stratified **dev (12 items)** and **frozen holdout (24 items)** across *Multi-step reasoning*, *Programming reasoning*, and *Instruction following* (medium & hard), with SHA-256 manifest and protocol ([`evals/v0.2/protocol.md`](evals/v0.2/protocol.md)).
  - `v0.3-agentic/`: 8-item **tool-calling & code-verification** spec ([`evals/v0.3-agentic/tasks.jsonl`](evals/v0.3-agentic/tasks.jsonl)) with 4 structured tool-call dispatch tasks (including multi-call and missing-parameter guardrail) and 4 Python bug-fix/unit-test verification tasks, plus isolated reference solutions ([`evals/v0.3-agentic/reference_solutions.json`](evals/v0.3-agentic/reference_solutions.json)).
- **`scripts/`** — Standard-library Python 3 runners, graders, statistical tools & tests:
  - [`scripts/eval_v02.py`](scripts/eval_v02.py): OpenAI-compatible `/v1/chat/completions` runner + strict JSON `{"answer": ...}` grader with SHA-256 suite/grader hashing and offline replay.
  - [`scripts/eval_agentic.py`](scripts/eval_agentic.py): Deterministic grader & OpenAI-compatible runner for `v0.3-agentic` (strict typed tool-call validation + isolated `python3 -I` subprocess unit-test execution).
  - [`scripts/compare_runs.py`](scripts/compare_runs.py): Paired statistical comparison for any two scored JSONL runs — paired contingency table, exact two-sided McNemar p-value (`math.comb`), deterministic paired bootstrap 95% CI, latency/token percentiles (median / p90), and `--markdown` output.
  - [`scripts/generate_figures.py`](scripts/generate_figures.py): Zero-dependency SVG figure generator driven directly from recorded JSONL runs.
  - [`scripts/test_eval_v02.py`](scripts/test_eval_v02.py) & [`scripts/test_harness.py`](scripts/test_harness.py): Fixture, statistical, agentic grader, and figure-sync test suites.
- **`runs/`** — Raw per-question JSONL generations and scored outputs for every recorded run.
- **`reports/`** — Full analysis and caveats:
  - [`reports/qwen4-holdout.md`](reports/qwen4-holdout.md): Paired **Qwen4 MoE (NVFP4)** vs. **Inkling 2 Mini (4-bit)** holdout comparison.
  - [`reports/inkling-v0.2-results.md`](reports/inkling-v0.2-results.md): Inkling 2 Mini v0.2 reasoning-effort (`none` vs. `minimal`) and token-budget ablation.
  - [`reports/inkling-first-pass.md`](reports/inkling-first-pass.md): v0.1 smoke pass (25/26).

## Recorded Frozen Holdout Results (24 Items)

![Frozen Holdout v0.2 comparison between Qwen4 MoE and Inkling 2 Mini](docs/figures/holdout-comparison.svg)

Both models were evaluated on the same Apple M1 Max (64 GB) against the frozen 24-item `evals/v0.2/holdout.jsonl` suite (`temperature=0`, `max_tokens=1024`, strict `{"answer": ...}` JSON grading). All metrics below are computed directly from the recorded JSONL files via `scripts/compare_runs.py`:

| Model | Runtime / Quant | Holdout Score | Valid JSON | Median / p90 Latency | Median / p90 Comp. Tokens | Report |
|---|---|---:|---:|---:|---:|---|
| **Qwen4 MoE** (`qwen4:latest`) | Ollama 0.40.21 MLX, NVFP4 (`think=high`) | **23/24 (95.8%)** | 24/24 | 3.30 s / 6.29 s | 137.0 / 273.8 | [`reports/qwen4-holdout.md`](reports/qwen4-holdout.md) |
| **Inkling 2 Mini** (Thinking Machines) | MLX-LM `0.32.3.dev28`, 4-bit (`effort=minimal`) | **22/24 (91.7%)** | 24/24 | 12.01 s / 17.02 s | 248.0 / 360.2 | [`reports/inkling-v0.2-results.md`](reports/inkling-v0.2-results.md) |

- **Paired contingency (24 frozen items):** **21** both correct · **2** Qwen4 only (`msr-hold-m1`, `ins-hold-m4`) · **1** Inkling only (`prg-hold-h3`, Python generator-consumption trap) · **0** both wrong.
- **Paired significance (Qwen4 − Inkling):** Accuracy delta `+4.17 pp` (95% paired bootstrap CI `[-8.33 pp, +16.67 pp]`, B=10,000, seed=20261206), exact two-sided McNemar `p = 1.0000`.

> **Note:** This is a compact, original diagnostic holdout (24 items), not a broad general-capability benchmark. All raw generations, sampler settings (including observed `top_k=20` non-determinism at `temperature=0`), and hashes are preserved in `runs/`.

## Quick Start

Requires only **Python 3** (zero external packages):

```sh
# 1. Verify v0.2 grader, statistical comparison, v0.3-agentic grader, and SVG figure sync
python3 -B scripts/test_eval_v02.py
python3 -B scripts/test_harness.py
python3 -B scripts/eval_agentic.py validate

# 2. Reproduce the paired statistical comparison on the recorded holdout runs
python3 -B scripts/compare_runs.py \
  runs/qwen4/holdout_qwen4_high_1024.jsonl \
  runs/inkling-2-mini/v0.2/scored/holdout_inkling_ref_minimal_1024.jsonl \
  --label-a "Qwen4 MoE (NVFP4)" \
  --label-b "Inkling 2 Mini (4-bit)" \
  --markdown

# 3. Regenerate the 800x360 SVG comparison figure from the recorded runs
python3 -B scripts/generate_figures.py

# 4. Run v0.2 or v0.3-agentic against any OpenAI-compatible endpoint (Ollama, MLX-LM, or API)
python3 -B scripts/eval_v02.py --help
python3 -B scripts/eval_agentic.py --help
```

## License

MIT — see [LICENSE](LICENSE).
