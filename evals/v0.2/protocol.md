# Inkling 2 Mini Evaluation Protocol — v0.2

## 1. Research Questions

1. **Primary question:** How well does Inkling 2 Mini (`mlx-community/Inkling-2-Mini-4bit` on MacBook Pro M1 Max) complete a 24-item held-out suite across multi-step reasoning, programming reasoning, and instruction following under a fixed 1,024-token completion budget and `reasoning_effort=minimal`?
2. **Comparison question:** Which tasks do Inkling 2 Mini and a comparator model (Claude Opus 4.6, if an authorized endpoint and spend limit are available) each get right on the exact same inputs?

## 2. Pre-Exposure Predictions

1. **Lower accuracy on hard items:** Hard items combine multiple steps, constraints, or boundary conditions and will show lower accuracy than medium items.
2. **Format failures on multi-constraint items:** Items with several formatting constraints (exact delimiters, field counts, ordering) will produce occasional `invalid_final_format` outcomes.
3. **Cap exhaustion like the first pass:** Multi-step or branchy reasoning items will occasionally exhaust the 1,024-token completion cap without emitting a final answer (`output_limit_no_final`).

## 3. Scope and Item Allocation

- **Modality:** Text only, single turn, no tools.
- **Skill areas (3):**
  1. `multi_step_reasoning` — arithmetic/combinatorics/probability/logic chains with traps or conditionals.
  2. `programming_reasoning` — pure function tracing, complexity/edge-case analysis, data structure behavior.
  3. `instruction_following` — synthetic policy application, exact string/list transforms, multi-constraint formatting.
- **Difficulty tiers (2):**
  - `medium`: at least two meaningful steps or constraints.
  - `hard`: combines several steps, constraints, or edge cases.
- **Total item bank:** 36 original items (6 per skill × difficulty cell):
  - **Development (`evals/v0.2/dev.jsonl`):** 12 items (2 per cell).
  - **Holdout (`evals/v0.2/holdout.jsonl`):** 24 items (4 per cell).
- **Ground truth:** Every item has a worked solution or deterministic oracle in `evals/v0.2/solutions.md` (never sent in model requests).

## 4. Scorer Contract and Outcomes

- **Request prompt:** `<task["prompt"]>\n\nReturn only a JSON object with one string field named "answer". Do not include any text outside the JSON object. Keep the answer concise.`
- **Adapter boundary:** Preserve the raw response string verbatim. Strip Inkling channel markers (`<|content_text|>`, `<|end_message|>`, `<|content_model_end_sampling|>`) and optional surrounding markdown code fences (` ```json ... ``` `) when extracting the final text channel.
- **JSON validity:** The extracted final text must parse as a JSON object (`dict`) with **exactly one key** `"answer"` whose value is a `str` (`len(data) == 1 and isinstance(data["answer"], str)`).
- **Normalization:** Casefold, collapse whitespace, strip leading/trailing whitespace and `` `.,;: ``. Item-specific normalization is only permitted when explicitly documented in `solutions.md`.
- **Outcome categories:**
  - `correct`: valid single-string-field `{"answer": ...}` JSON matching `expected`.
  - `wrong_answer`: valid single-string-field `{"answer": ...}` JSON not matching `expected`.
  - `invalid_final_format`: model finished normally (or emitted a final text channel) without a valid single-string-field `{"answer": ...}` JSON object (malformed JSON, extra fields, non-string `answer`, or reasoning-only without hitting `max_tokens`).
  - `output_limit_no_final`: generation stopped at `max_tokens` (`finish_reason == "length"` or completion tokens == `max_tokens` without a complete final JSON object). Note: a complete valid JSON answer returned at the limit is still graded as `correct` or `wrong_answer`.
  - `infrastructure_error`: transport/HTTP/timeout error remaining after 1 retry.
- **Primary metric:** `correct / planned_items`. Unresolved infrastructure errors are reported separately and affected scores are labeled incomplete.

## 5. Run Profiles and Budget

- **Reference profile (`inkling_ref_minimal_1024`):**
  - Model: `~/.lmstudio/models/mlx-community/Inkling-2-Mini-4bit` (4-bit quantization)
  - Host: MacBook Pro (`<lan-host>`, Apple M1 Max, 64 GB unified memory) via SSH port forward to `127.0.0.1:8080`
  - Runtime: MLX-LM `0.32.3.dev28+ge2b5bbd3b` (`mlx_lm.server`, `--decode-concurrency 1 --prompt-concurrency 1`)
  - Settings: `reasoning_effort="minimal"` (template numeric `0.1`), `temperature=0`, `top_p=1`, `seed=20261123`, `max_tokens=1024`, `timeout=180s`, 1 retry on transient transport error.
- **Tuning candidates (development only, one-change):**
  - `inkling_none_1024`: `reasoning_effort="none"` (template numeric `0.0`), `max_tokens=1024` (if verified on server).
  - `inkling_minimal_2048`: `reasoning_effort="minimal"`, `max_tokens=2048` (if verified on server).
- **Fixed selection rule:** A completed candidate qualifies if `correct >= ref.correct` and `output_limit_no_final <= ref.output_limit_no_final`. Rank qualifying profiles (including reference) by: (1) most `correct`, (2) fewest `output_limit_no_final`, (3) lowest median latency. Keep reference on ties.
- **Time budget:** Up to 45 minutes elapsed host time for the dev tuning sweep, and up to 45 minutes per holdout profile.

## 6. Endpoint Inventory

| Endpoint | Status | Details / Blocker |
|---|---|---|
| **Inkling 2 Mini (MLX-LM)** | Available | MacBook Pro (`<lan-host>`, M1 Max, 64 GB), checkpoint `~/.lmstudio/models/mlx-community/Inkling-2-Mini-4bit`, MLX-LM `0.32.3.dev28+ge2b5bbd3b` in `~/.cache/inkling2mini-eval/.venv`. `chat_template.jinja` defines `effort_map` including `"none": 0.0` and `"minimal": 0.1`. |
| **Claude Opus 4.6 (Comparator)** | Blocked | No `ANTHROPIC_API_KEY` or authorized HTTP API endpoint with a configured spend limit is present in this environment. (`TRUSTEDROUTER_API_KEY` is set without a configured base URL/endpoint; `claude` CLI is logged in via `claude.ai` team subscription rather than a parameterized API endpoint with spend limit.) Paired comparison will remain pending unless an authorized endpoint is provided; Inkling runs will proceed to completion. |
