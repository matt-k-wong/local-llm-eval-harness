# Inkling 2 Mini: first local evaluation

**Run date:** 2026-11-23  
**Target:** MacBook Pro, M1 Max, 64 GB unified memory  
**Runtime:** MLX-LM `0.32.3.dev28`, commit `e2b5bbd3`; `reasoning_effort=minimal`  
**Suite:** 26 original, short-answer prompts; temperature 0; max 1,024 completion tokens

## Readout

The headline published scores are close on two selected benchmark labels, but they do not establish that Inkling 2 Mini is broadly equivalent to Claude Opus 4.6. Inkling is a 26.4B-total-parameter MoE with 5.4B effective active parameters per token, rather than a 5.4B dense model. Thinking Machines reports an approximately 20 GB native checkpoint and support for Apple silicon with 32 GB or more of memory. ([model card](https://thinkingmachines.ai/model-card/inkling-2-mini/))

| Benchmark | Inkling 2 Mini | Claude Opus 4.6 | Headline gap |
|---|---:|---:|---:|
| GPQA Diamond | 86.6% | 91.3% | Inkling −4.7 percentage points |
| SWE-bench Verified | 79.2% (bash-only) | 80.8% | Inkling −1.6 percentage points |

Both Inkling figures are from Thinking Machines' model card. Anthropic reports Opus 4.6's GPQA result in its system card; its table averages five trials except where noted, and the SWE-bench result is averaged over 25 trials. These are vendor-reported results, not a controlled head-to-head, and the SWE setups differ. The narrow gap is notable; it should not be read as equal performance across open-ended coding, tool use, long-context work, or reliability. ([Thinking Machines model card](https://thinkingmachines.ai/model-card/inkling-2-mini/), [Anthropic Opus 4.6 system card](https://www-cdn.anthropic.com/0dd865075ad3132672ee0ab40b05a53f14cf5288.pdf), [Anthropic's evaluation notes](https://www.anthropic.com/news/claude-opus-4-6))

Thinking Machines' own card also calls out weaker factual recall than larger models, less reliable tool use, and repetitive reasoning loops. It specifically says minimal reasoning effort does not fully disable reasoning and recommends limiting output tokens and agent turns. The local run below hit exactly that kind of output-budget failure. ([model card limitations](https://thinkingmachines.ai/model-card/inkling-2-mini/))

## Local result

| Category | Score |
|---|---:|
| Arithmetic | 6/6 |
| Logic | 4/4 |
| Code tracing | 3/4 |
| Science | 5/5 |
| Instruction following | 4/4 |
| Knowledge | 1/1 |
| Short reasoning | 2/2 |
| **Overall** | **25/26 (96.2%)** |

Valid JSON was returned for 25/26 items. Mean latency was 8.44 seconds per item and median latency was 5.68 seconds. The one miss was `code-trace-03`: it used all 1,024 completion tokens and produced no final answer. The item asks for the maximum comparisons in binary search over 1,024 elements; accepted answer is 11. This is a real failure under the chosen token budget, though it does not tell us whether the model would answer correctly with a larger budget.

The suite is an original smoke test, not GPQA, SWE-bench, or another standardized benchmark. It is small, short, and mostly elementary, so 96.2% is not a broad capability estimate and cannot be compared with Opus. The run metadata records an 8,192-token context target, but the local MLX-LM endpoint did not enforce that value; prompts were short.

Raw prompts, accepted answers, outputs, latencies, and token counts are in [`evals/high-level-v0.1.jsonl`](../evals/high-level-v0.1.jsonl) and [`runs/inkling-2-mini-first-pass.jsonl`](../runs/inkling-2-mini-first-pass.jsonl). The suite SHA-256 is `ba6a85356f1c8127def3ee577933e5fa6c85b4d84503b5929a73d3943349435e`.

## Building the project-owned eval

Keep this 26-item set as a fast smoke/regression check. A useful next version should add more tasks per skill and difficulty tier, include tasks with mechanically verifiable outputs (especially code changes and multi-step tool use), separate held-out questions from the visible development set, and repeat runs where sampling or task variance matters. Record the model checkpoint, runtime commit, prompt version, reasoning setting, token budget, and evaluator version with every run.
