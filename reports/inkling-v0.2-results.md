# Inkling 2 Mini Evaluation Results — v0.2

**Run date:** 2026-11-23  
**Target:** `mlx-community/Inkling-2-Mini-4bit` (4-bit quantization)  
**Inference host:** MacBook Pro (Apple M1 Max, 64 GB unified memory) accessed over local LAN (`<lan-host>`) via SSH port forward (`127.0.0.1:8080`)  
**Runtime:** MLX-LM `0.32.3.dev28+ge2b5bbd3b`, `--decode-concurrency 1 --prompt-concurrency 1`  
**Frozen manifest:** [`evals/v0.2/manifest.json`](../evals/v0.2/manifest.json)

---

## 1. Executive Summary

- **Holdout score (selected/reference profile `inkling_ref_minimal_1024`):** **22/24 (91.7%)**
  - `correct`: 22
  - `wrong_answer`: 2 (`msr-hold-m1`, `ins-hold-m4`)
  - `invalid_final_format`: 0
  - `output_limit_no_final`: 0
  - `infrastructure_error`: 0
  - **Planned / Completed:** 24 / 24 (complete)
- **Latency (holdout):** Median **12.008 s** overall (**10.124 s** on `medium`, **14.011 s** on `hard`); median completion tokens **248.0** (max **428** on `msr-hold-h4`).
- **Comparator (Claude Opus 4.6):** **Blocked / Pending.** No authorized Opus 4.6 HTTP API endpoint with a configured spend limit was available in the execution environment (`ANTHROPIC_API_KEY` unset; `TRUSTEDROUTER_API_KEY` set without a configured base URL; `claude` CLI authenticated via `claude.ai` team subscription rather than a parameterized API endpoint). All Inkling runs completed against the frozen holdout, and the frozen files (`evals/v0.2/holdout.jsonl`, `evals/v0.2/manifest.json`, `scripts/eval_v02.py`) remain ready for a paired comparator run.

---

## 2. Runtime Verification & Development Tuning Sweep

### 2.1 Runtime Verification (Node D.1)

- **Chat template check:** Rendering `chat_template.jinja` on the MacBook Pro confirmed `reasoning_effort="minimal"` emits `Thinking effort level: 0.1` and `reasoning_effort="none"` emits `Thinking effort level: 0`.
- **Low-cap server probes (`max_tokens=16`):**
  - `minimal` (`runs/v0.2/probes/lowcap_minimal_16.json`): `prompt_tokens=34`, `completion_tokens=16`, `finish_reason="length"`, `has_thinking=True`, `has_final_channel=False`.
  - `none` via `chat_template_kwargs` (`runs/v0.2/probes/lowcap_none_16.json`): `prompt_tokens=32` (reflecting `0` vs `0.1`), `completion_tokens=16`, `finish_reason="length"`, `has_thinking=True`, `has_final_channel=False`.
  - `none` at `max_tokens=128` (`runs/v0.2/probes/none_128.json`): `completion_tokens=128`, `finish_reason="length"`, `has_thinking=True`, `has_final_channel=False` — confirming that `reasoning_effort="none"` is applied by the template/server and still emits thinking tokens before the final channel.

### 2.2 Development Tuning Table (12 items, `evals/v0.2/dev.jsonl`)

| Profile | Reasoning Effort | Max Tokens | Correct | Cap Exits (No Final) | Invalid Format | Wrong Answer | Median Latency (s) | Median Tokens | Qualifies? |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **`inkling_ref_minimal_1024`** *(selected)* | `minimal` | 1,024 | **11/12** | **0** | 0 | 1 | **11.996** | 225.0 | **Yes (Reference)** |
| `inkling_none_1024` | `none` | 1,024 | 11/12 | 1 (`prg-dev-h2`) | 0 | 0 | 12.804 | 246.0 | No (more cap exits than ref) |
| `inkling_minimal_2048` | `minimal` | 2,048 | 11/12 | 0 | 0 | 1 | 12.494 | 225.0 | Yes (ties ref; slower median) |

- **Selection rule outcome:** `inkling_none_1024` was disqualified (1 cap exit > 0 in reference). `inkling_minimal_2048` tied `inkling_ref_minimal_1024` on `correct` (11) and `output_limit_no_final` (0), with slightly higher median latency (12.494 s vs 11.996 s). By the fixed rule ("keep the reference if it wins or ties"), **`inkling_ref_minimal_1024`** was selected for holdout. Because the selected profile is the reference profile, holdout reference and tuned results are identical.

### 2.3 Binary-Search Regression Probe (`code-trace-03` from v0.1)

Saved in `runs/v0.2/probes/binary_search_regression.jsonl` (excluded from dev selection and holdout scores):

| Profile | Outcome | Answer | Finish Reason | Completion Tokens | Latency (s) | Repeated Reasoning Loop? |
|---|---|---|---|---:|---:|---|
| `inkling_ref_minimal_1024` | `output_limit_no_final` | `None` | `length` | 1,024 | 63.434 | No (methodical case-checking, hit cap) |
| `inkling_none_1024` | `output_limit_no_final` | `None` | `length` | 1,024 | 47.915 | No (methodical recurrence `M(n)` checks, hit cap) |
| `inkling_minimal_2048` | `correct` | `"11"` | `stop` | 1,366 | 64.920 | No (completed cleanly at 1,366 tokens) |

### 2.4 Loop Inspection (Dev & Probes)

Across all cap exits (`prg-dev-h2` under `inkling_none_1024`, plus the two `1,024`-token binary-search probes) and the three longest completed dev responses (`prg-dev-h2` at 642 tokens, `ins-dev-h1` at 444–449 tokens, `msr-dev-h2` at 345–423 tokens), none exhibited degenerate infinite-repetition loops. Instead, cap exits resulted from verbose step-by-step trace expansion exceeding 1,024 tokens.

---

## 3. Holdout Results (24 items, `evals/v0.2/holdout.jsonl`)

### 3.1 Per-Cell Breakdown (`inkling_ref_minimal_1024`)

| Skill Area | Medium | Hard | Total |
|---|---:|---:|---:|
| `multi_step_reasoning` | 3/4 | 4/4 | **7/8** |
| `programming_reasoning` | 4/4 | 4/4 | **8/8** |
| `instruction_following` | 3/4 | 4/4 | **7/8** |
| **Overall** | **10/12 (83.3%)** | **12/12 (100.0%)** | **22/24 (91.7%)** |

### 3.2 Latency and Token Usage by Difficulty

| Split / Tier | Items | Median Latency (s) |
|---|---:|---:|
| Holdout Overall | 24 | **12.008** |
| Holdout `medium` | 12 | **10.124** |
| Holdout `hard` | 12 | **14.011** |

*(Observed over LAN SSH port forward to MacBook Pro M1 Max, 64 GB, `--decode-concurrency 1`.)*

### 3.3 Check Against Pre-Exposure Predictions

1. **Lower accuracy on hard items:** **Not observed** on holdout (`12/12` on `hard` vs `10/12` on `medium`; both misses were on `medium` items). On dev, the single miss (`prg-dev-h2`) was `hard` (`5/6` hard vs `6/6` medium).
2. **Occasional format failures on multi-constraint items:** **0 `invalid_final_format`** across all 24 holdout items and 36 dev runs; however, `msr-hold-m1` failed exact-match due to appending a unit (`"4.5 hours"`) inside a valid JSON `"answer"` field.
3. **Occasional cap exhaustion like the first pass:** **0 `output_limit_no_final`** on holdout under `inkling_ref_minimal_1024` (max 428 tokens), though cap exhaustion did occur on `prg-dev-h2` under `inkling_none_1024` (1,024 tokens) and on the `code-trace-03` binary-search regression probe (1,024 tokens).

---

## 4. Concrete Failure Examples

1. **Holdout `msr-hold-m1` (`wrong_answer`, 193 tokens, 10.36 s) — Unit inclusion despite numeric prompt:**  
   Inkling solved the rate problem accurately (`1 + (7/12)/(1/6) = 4.5`), then wrote in `<|content_thinking|>`: `JSON string value can be "4.5 hours" or "4.5". User asks how many total hours; give reduced fraction or decimal. ... Use "4.5 hours" maybe.` It emitted `{"answer":"4.5 hours"}`, which failed exact match against `["9/2", "4.5"]`.
2. **Holdout `ins-hold-m4` (`wrong_answer`, 199 tokens, 9.368 s) — Alphabetical sort error:**  
   After correctly filtering out boolean `dry_run`, Inkling wrote `Keys sorted alphabetically: env, retries, region` and emitted `{"answer":"env=prod&retries=3&region=us-west"}` instead of `env=prod&region=us-west&retries=3` (`reg...` precedes `ret...`).
3. **Dev `prg-dev-h2` (`wrong_answer` at 642 tokens under `minimal`; `output_limit_no_final` at 1,024 tokens under `none`) — Memoized recursion mis-trace:**  
   Under `minimal`, Inkling incorrectly assumed `count_calls(4)` and `count_calls(3)` were already in `memo` at the top level (`res = 1 + 1 + 1 = 3`, expected `9`). Under `none`, it expanded the recursion tree verbosely and exhausted the 1,024-token cap.

---

## 5. Comparator Status (Node G)

| Metric | Inkling 2 Mini (`inkling_ref_minimal_1024`) | Claude Opus 4.6 |
|---|---:|---:|
| Completed / Planned | 24 / 24 | 0 / 24 (Blocked) |
| Correct | 22 / 24 (91.7%) | Pending |
| Shared-correct / Inkling-only / Comparator-only / Shared-miss | — | Pending |

To complete the paired comparison once an authorized comparator endpoint is available, run `scripts/eval_v02.py run` against the frozen `evals/v0.2/holdout.jsonl` using the exact same prompt wrapper and scorer.

---

## 6. Design Retrospective

- **Item wording / unit sensitivity (`msr-hold-m1`):** Asking `"How many total hours...? Give a reduced fraction or decimal."` left room for the model to include `"hours"` in the string. Adding `"Give only the number (reduced fraction or decimal), with no units."` eliminates this ambiguity without changing the math. (Per the freeze policy, `msr-hold-m1` is retained as scored in v0.2.)
- **Real model failure (`ins-hold-m4`):** Even with explicit step-by-step thinking, Inkling 2 Mini misordered `retries` before `region` during alphabetical sorting, showing that short-prefix string sorting (`re...`) remains a genuine failure mode at `minimal` effort.
- **Threat to validity & follow-up experiment:** With `N=24` holdout items (4 per cell) and `reasoning_effort=minimal`, ceiling effects (`22/24`, `0` cap exits) limit sensitivity to token-budget differences that appeared on `code-trace-03` (which needed 1,366 tokens). A follow-up v0.3 suite with deeper multi-step traces (targeting 800–1,800 reasoning tokens) and a paired Opus 4.6 run would test whether the `1,024` vs `2,048` cap gap widens on longer tasks.
- **Attribution:** Protocol, 36-item bank, worked solutions, `eval_v02.py` runner/scorer, runtime probes, sweeps, and report authored and executed by the evaluation agent; three development items (`msr-dev-h1`, `prg-dev-h1`, `ins-dev-h1`) sent to the user for independent manual solving and grading prior to development output review.

---

## 7. Reproducibility & Artifacts

- **Protocol & Manifest:** [`evals/v0.2/protocol.md`](../evals/v0.2/protocol.md), [`evals/v0.2/manifest.json`](../evals/v0.2/manifest.json)
- **Suites & Solutions:** [`evals/v0.2/dev.jsonl`](../evals/v0.2/dev.jsonl), [`evals/v0.2/holdout.jsonl`](../evals/v0.2/holdout.jsonl), [`evals/v0.2/solutions.md`](../evals/v0.2/solutions.md)
- **Runner & Fixtures:** [`scripts/eval_v02.py`](../scripts/eval_v02.py), [`scripts/test_eval_v02.py`](../scripts/test_eval_v02.py)
- **Raw & Replayable Scored Runs:**
  - `runs/v0.2/holdout_inkling_ref_minimal_1024.jsonl` (and `.attempts.jsonl`)
  - `runs/v0.2/dev_inkling_ref_minimal_1024.jsonl`, `runs/v0.2/dev_inkling_none_1024.jsonl`, `runs/v0.2/dev_inkling_minimal_2048.jsonl`
  - `runs/v0.2/scored/` (replayable scored outputs and summaries)
  - `runs/v0.2/probes/` (runtime verification and binary-search regression probes)
- **First-pass artifacts preserved intact:** [`evals/high-level-v0.1.jsonl`](../evals/high-level-v0.1.jsonl), [`runs/inkling-2-mini-first-pass.jsonl`](../runs/inkling-2-mini-first-pass.jsonl), [`reports/first-pass.md`](first-pass.md)

**Replay the frozen holdout score without a model call:**

```sh
python3 scripts/eval_v02.py replay \
  --input evals/v0.2/holdout.jsonl \
  --raw runs/v0.2/holdout_inkling_ref_minimal_1024.jsonl \
  --write-scored runs/v0.2/scored/holdout_inkling_ref_minimal_1024.jsonl
```

**Rerun against a new OpenAI-compatible endpoint:**

```sh
python3 scripts/eval_v02.py run \
  --profile <profile_name> \
  --base-url <endpoint_base_url> \
  --model <model_id> \
  --max-tokens 1024 \
  --input evals/v0.2/holdout.jsonl \
  --output runs/v0.2/holdout_<profile_name>.jsonl
```
