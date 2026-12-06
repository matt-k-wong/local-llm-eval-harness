# Inkling 2 Mini v0.2 Solutions & Item Design

Every item below was checked against a worked solution or deterministic Python oracle prior to model exposure.

## Development Set (12 items)

### `msr-dev-m1` (`multi_step_reasoning`, `medium`)
- **Expected:** `80`
- **Skill / Tier / Trap:** Relative-motion rate problem (2 steps). Trap: forgetting the 45-minute (60 km) head start of Train A before 09:00, or reporting minutes since 08:15 (125) instead of minutes after 09:00.
- **Worked solution:** Train A travels $80 \times 0.75 = 60\text{ km}$ from 08:15 to 09:00. Remaining distance at 09:00 is $300 - 60 = 240\text{ km}$. Combined closing speed is $80 + 100 = 180\text{ km/h}$. Time after 09:00 is $240 / 180 = 4/3\text{ hours} = 80\text{ minutes}$.

### `msr-dev-m2` (`multi_step_reasoning`, `medium`)
- **Expected:** `9`
- **Skill / Tier / Trap:** Inclusion-exclusion with complement (2 steps). Trap: subtracting 40 instead of $40 - 7 = 33$ ($24 + 18 - 40 = 2$).
- **Worked solution:** People speaking at least one language: $40 - 7 = 33$. Both: $24 + 18 - 33 = 9$.

### `msr-dev-h1` (`multi_step_reasoning`, `hard`)
- **Expected:** `2/7`
- **Skill / Tier / Trap:** Hypergeometric / combinatorics without replacement (multi-step). Trap: computing with replacement or forgetting to divide by $\binom{9}{3}$.
- **Worked solution:** Total 3-marble draws: $\binom{9}{3} = 84$. Draws with 1 red, 1 blue, 1 green: $4 \times 3 \times 2 = 24$. Probability: $24 / 84 = 2/7$.

### `msr-dev-h2` (`multi_step_reasoning`, `hard`)
- **Expected:** `ben`
- **Skill / Tier / Trap:** Constraint-satisfaction seating puzzle. Trap: failing to eliminate `(Ada, Ben)` in `(1,2)` via the `Dan < Cleo` constraint.
- **Worked solution:** `(Ada, Ben)` must be `(1,2)`, `(2,3)`, or `(3,4)`. `(2,3)` leaves no seat in `{2,3}` for Cleo. `(1,2)` forces Cleo=3 and Dan=4, violating `Dan < Cleo`. `(3,4)` forces Cleo=2 and Dan=1, satisfying all constraints. Seat 4 is Ben.

### `prg-dev-m1` (`programming_reasoning`, `medium`)
- **Expected:** `2 1 2`
- **Skill / Tier / Trap:** Python mutable default argument aliasing. Trap: assuming `a` has length 1 after `c = f(3)`.
- **Worked solution:** `a` and `c` reference the same default list `[1, 3]`, while `b` uses a fresh `[2]`. Lengths are `2 1 2`.

### `prg-dev-m2` (`programming_reasoning`, `medium`)
- **Expected:** `10`
- **Skill / Tier / Trap:** Loop control flow (`continue` vs `break`). Trap: including `i=5` before `break` (giving 35) or including even `i`.
- **Worked solution:** `i=1` adds $1$; `i=2` continues; `i=3` adds $9$ (total $10$); `i=4` continues; `i=5` breaks.

### `prg-dev-h1` (`programming_reasoning`, `hard`)
- **Expected:** `0, -2`
- **Skill / Tier / Trap:** Kadane's algorithm variant with empty-input branch and all-negative array. Trap: returning `0` for `[-5, -2, -8]` or failing to track `cur = max(x, cur + x)`.
- **Worked solution:** `g([])` hits `if not nums: return 0`. For `[-5, -2, -8]`, `cur` takes `-5, -2, -8` and `best` reaches `-2`.

### `prg-dev-h2` (`programming_reasoning`, `hard`)
- **Expected:** `9`
- **Skill / Tier / Trap:** Memoized recursion call-count trace. Trap: miscounting cache-hit calls (which still return `1`) vs uncached calls.
- **Worked solution:** Uncached calls: `5 -> (4, 3)`, `4 -> (3, 2)`, `3 -> (2, 1)`, `2 -> (1, 0)`. Total calls: `5, 4, 3, 2, 1, 0` (6 uncached) plus cache hits `1` (from `3`), `2` (from `4`), `3` (from `5`) = 9 calls total.

### `ins-dev-m1` (`instruction_following`, `medium`)
- **Expected:** `no`
- **Skill / Tier / Trap:** Policy branching on item category + condition. Trap: applying the 30-day clothing window without checking the tags-attached requirement.
- **Worked solution:** Clothing within 30 days requires tags attached; tags were removed, so return is not allowed (`no`).

### `ins-dev-m2` (`instruction_following`, `medium`)
- **Expected:** `delta|alpha|bravo|charlie`
- **Skill / Tier / Trap:** Multi-constraint list filtering, casefolding, order-preserving deduplication, and `|` joining. Trap: sorting alphabetically or keeping 4-letter `ECHO`.
- **Worked solution:** Words $\ge 5$ letters: `delta`, `Alpha`, `bravo`, `Charlie`, `alpha`. Lowercase & dedup in order: `delta|alpha|bravo|charlie`.

### `ins-dev-h1` (`instruction_following`, `hard`)
- **Expected:** `5432`
- **Skill / Tier / Trap:** Sequential string transform pipeline. Trap: wrong step order or 1-based instead of 0-based even indexing.
- **Worked solution:** `a1-b2-c3-d4` -> `a1b2c3d4` -> `a2b3c4d5` -> `5d4c3b2a` -> indices 0,2,4,6 -> `5432`.

### `ins-dev-h2` (`instruction_following`, `hard`)
- **Expected:** `ord-3, ord-1, ord-4`
- **Skill / Tier / Trap:** Multi-field filter (`status == paid` and `amount >= 50`) + two-key sort (`amount` desc, `id` asc). Trap: including `ORD-2` (`refunded`) or `ORD-5` (`49`), or reversing tie-break order.
- **Worked solution:** Qualifying: `ORD-3` (85), `ORD-1` (50), `ORD-4` (50) -> `ORD-3, ORD-1, ORD-4`.

---

## Holdout Set (24 items)

### `msr-hold-m1` (`multi_step_reasoning`, `medium`)
- **Expected:** `9/2` or `4.5`
- **Skill / Tier / Trap:** Combined work-rate with partial interval. Trap: reporting remaining time (`3.5`) instead of total time (`4.5`).
- **Worked solution:** First hour: $1/6 + 1/4 = 5/12$. Remaining $7/12$ at $1/6\text{ per h}$ takes $3.5\text{ h}$. Total: $1 + 3.5 = 4.5 = 9/2$.

### `msr-hold-m2` (`multi_step_reasoning`, `medium`)
- **Expected:** `220` (or `$220`)
- **Skill / Tier / Trap:** Sequential percentage changes. Trap: adding $+25\% - 20\% + 10\% = +15\%$.
- **Worked solution:** $200 \times 1.25 = 250$; $250 \times 0.80 = 200$; $200 \times 1.10 = 220$.

### `msr-hold-m3` (`multi_step_reasoning`, `medium`)
- **Expected:** `maya`
- **Skill / Tier / Trap:** Truth-teller / liar deduction. Trap: assuming Noah can tell the truth.
- **Worked solution:** Noah truthful implies Liam lies while Maya lies, making Liam's statement ("Maya is a liar") true—contradiction. Thus Noah lies, so Maya tells the truth, and Liam lies.

### `msr-hold-m4` (`multi_step_reasoning`, `medium`)
- **Expected:** `7`
- **Skill / Tier / Trap:** Pigeonhole principle with distractor color (gray). Trap: forgetting gray socks or counting 1 gray sock instead of all 4.
- **Worked solution:** Worst case: 4 gray + 1 black + 1 white = 6 socks with no black or white pair. The 7th sock guarantees a black or white pair.

### `msr-hold-h1` (`multi_step_reasoning`, `hard`)
- **Expected:** `3/4`
- **Skill / Tier / Trap:** Bayes' theorem with without-replacement draws. Trap: computing with-replacement probabilities ($9/16$ vs $4/16$, giving $9/13$).
- **Worked solution:** $P(GG \mid X) = \binom{3}{2}/\binom{4}{2} = 3/6 = 1/2$. $P(GG \mid Y) = \binom{2}{2}/\binom{4}{2} = 1/6$. With equal priors, $P(X \mid GG) = \frac{1/2}{1/2 + 1/6} = 3/4$.

### `msr-hold-h2` (`multi_step_reasoning`, `hard`)
- **Expected:** `p`
- **Skill / Tier / Trap:** Multi-constraint scheduling puzzle. Trap: placing `S` at slot 1 or missing "exactly one talk between S and T".
- **Worked solution:** $T=5$ and 1 talk between $S$ and $T$ forces $S=3$. $P \notin \{1,5\}$ and $S < P$ forces $P=4$. Remaining slots $\{1,2\}$ take $(Q,R)=(1,2)$. Slot 4 is `P`.

### `msr-hold-h3` (`multi_step_reasoning`, `hard`)
- **Expected:** `53`
- **Skill / Tier / Trap:** Chinese Remainder Theorem. Trap: miscomputing modular inverses.
- **Worked solution:** $53 = 17\cdot 3 + 2$, $53 = 10\cdot 5 + 3$, $53 = 7\cdot 7 + 4$, and $\text{lcm}(3,5,7)=105$, so $53$ is the smallest positive solution.

### `msr-hold-h4` (`multi_step_reasoning`, `hard`)
- **Expected:** `91/36`
- **Skill / Tier / Trap:** Truncated geometric expectation. Trap: using untruncated $E = 6$ or misweighting the 3rd-roll probability ($25/216$ instead of $25/36$).
- **Worked solution:** $E = 1(1/6) + 2(5/36) + 3(25/36) = (6 + 10 + 75)/36 = 91/36$.

### `prg-hold-m1` (`programming_reasoning`, `medium`)
- **Expected:** `15 102`
- **Skill / Tier / Trap:** Python slice copy vs reference aliasing. Trap: thinking `b[0] = 99` mutates `a` or `c.append(5)` does not mutate `a`.
- **Worked solution:** `b` is a slice `[2, 3]`, mutated to `[99, 3]` (sum 102). `c` aliases `a`, so `a` becomes `[1, 2, 3, 4, 5]` (sum 15).

### `prg-hold-m2` (`programming_reasoning`, `medium`)
- **Expected:** `6`
- **Skill / Tier / Trap:** Bitwise parity & right-shift loop trace. Trap: off-by-one on `x=1 -> 0`.
- **Worked solution:** `13 -> 12 -> 6 -> 3 -> 2 -> 1 -> 0` (6 steps).

### `prg-hold-m3` (`programming_reasoning`, `medium`)
- **Expected:** `-1`
- **Skill / Tier / Trap:** `dict.setdefault` grouping + signed subtraction. Trap: wrong sign (`1` instead of `-1`).
- **Worked solution:** `groups["a"] = [3, 3]` (sum 6), `groups["b"] = [3, 4]` (sum 7). `6 - 7 = -1`.

### `prg-hold-m4` (`programming_reasoning`, `medium`)
- **Expected:** `ac true`
- **Skill / Tier / Trap:** Short-circuit evaluation and `and`/`or` precedence. Trap: evaluating `B` or failing to include `True`.
- **Worked solution:** `check("A", False)` short-circuits `and`, skipping `B`; `False or check("C", True)` evaluates `C` and yields `True`.

### `prg-hold-h1` (`programming_reasoning`, `hard`)
- **Expected:** `-7`
- **Skill / Tier / Trap:** AST evaluation with short-circuit zero-multiplication avoiding an invalid `"/"` / division-by-zero subtree. Trap: eagerly evaluating `("/", 1, 0)`.
- **Worked solution:** Left child of `*` is `2 + (-2) = 0`, so `*` returns `0` without evaluating `("/", 1, 0)`. Right child of `-` is `3 + 4 = 7`. Result: `0 - 7 = -7`.

### `prg-hold-h2` (`programming_reasoning`, `hard`)
- **Expected:** `1, 0`
- **Skill / Tier / Trap:** Half-open `[lo, hi)` binary search lower-bound with duplicates and empty-array edge case. Trap: returning `3` (last `4`) or `-1` for empty array.
- **Worked solution:** First index $\ge 4$ in `[2, 4, 4, 4, 7, 9]` is `1`. On `[]`, `lo = hi = 0`, returns `0`.

### `prg-hold-h3` (`programming_reasoning`, `hard`)
- **Expected:** `2 18`
- **Skill / Tier / Trap:** Stateful generator consumption across `zip` and `list`. Trap: assuming `gen` resets for `second`, or off-by-one on `zip` consumption.
- **Worked solution:** `zip(gen, range(2))` consumes `0, 2` (2 pairs). Remaining `4, 6, 8` sum to `18`.

### `prg-hold-h4` (`programming_reasoning`, `hard`)
- **Expected:** `5`
- **Skill / Tier / Trap:** Unbounded coin-change combinations DP (order-independent). Trap: counting permutations instead of combinations.
- **Worked solution:** Combinations of `{1, 2, 5}` summing to 6: `5+1`, `2+2+2`, `2+2+1+1`, `2+1+1+1+1`, `1*6` = `5`.

### `ins-hold-m1` (`instruction_following`, `medium`)
- **Expected:** `8` (or `$8`)
- **Skill / Tier / Trap:** Two-rule shipping policy with membership exception. Trap: waiving base shipping for Gold members or charging the $12 heavy surcharge.
- **Worked solution:** Order is $45 (<$50), so base shipping is $8. Weight > 5 kg surcharge ($12) is waived for Gold members. Total: $8.

### `ins-hold-m2` (`instruction_following`, `medium`)
- **Expected:** `clara;david`
- **Skill / Tier / Trap:** Boundary `>= 3`, department filter, uppercase, sort, `;` delimiter. Trap: excluding `David` (`years=3`) or including `Alice` (`years=2`).
- **Worked solution:** `eng` with `years >= 3`: `Clara` (4), `David` (3) -> `CLARA;DAVID`.

### `ins-hold-m3` (`instruction_following`, `medium`)
- **Expected:** `jump lazy`
- **Skill / Tier / Trap:** Dual word filter (even length AND no `o`) + order preservation. Trap: keeping `over` or `dogs` (both length 4, contain `o`).
- **Worked solution:** 4-letter words: `jump`, `over`, `lazy`, `dogs`. Without `o`: `jump lazy`.

### `ins-hold-m4` (`instruction_following`, `medium`)
- **Expected:** `env=prod&region=us-west&retries=3`
- **Skill / Tier / Trap:** Type filter (exclude booleans), alphabetical key sort, `key=value` with `&`. Trap: including `dry_run=false` or preserving input order.
- **Worked solution:** Non-boolean keys sorted: `env`, `region`, `retries` -> `env=prod&region=us-west&retries=3`.

### `ins-hold-h1` (`instruction_following`, `hard`)
- **Expected:** `10,8,6,16`
- **Skill / Tier / Trap:** Sequential list transform pipeline with 0-based odd indexing. Trap: no-spaces constraint or 1-based indexing.
- **Worked solution:** `[3,8,1,6,4]` -> `[8,6,4]` -> `[8,6,4,10]` -> `[10,4,6,8]` -> multiply indices 1,3 by 2 -> `10,8,6,16`.

### `ins-hold-h2` (`instruction_following`, `hard`)
- **Expected:** `0` (or `$0`)
- **Skill / Tier / Trap:** Multi-cutoff cancellation policy with promo exception and 2-hour grace window. Trap: applying the 50% tier (48h before check-in) and missing the non-refundable promo exception.
- **Worked solution:** 48h before check-in falls in 24–71h, but non-refundable promo canceled >2h after booking receives `0%` -> `$0`.

### `ins-hold-h3` (`instruction_following`, `hard`)
- **Expected:** `plqw-56`
- **Skill / Tier / Trap:** Caesar shift + original-position checksum. Trap: summing shifted positions instead of original positions.
- **Worked solution:** `M(13), I(9), N(14), T(20)` sum = `56`. Shifted +3: `16(P), 12(L), 17(Q), 23(W)` -> `PLQW-56`.

### `ins-hold-h4` (`instruction_following`, `hard`)
- **Expected:** `600`
- **Skill / Tier / Trap:** Three-condition log filter (`POST`, `200..299`, `/api/` prefix) + sum. Trap: including `GET`, `/auth/token`, or `400`.
- **Worked solution:** Matching rows: `POST /api/login 201 180`, `POST /api/orders 204 0`, `POST /api/reports 200 420`. Total: `180 + 0 + 420 = 600`.
