# Submission

Submission Header: Problem 3 – Adversarial Market-Making Agent

Candidate Name: SABARISH SANDILYAN

Institution & Roll Identifier: VIT | 23BCE9236

GitHub Repository Link: https://github.com/eniyos/yubi-challenge-23BCE9236

Target Commit Hash: [SHA]

## 1. Problem Definition

A market maker posts a bid and an ask, earns the spread from uninformed flow, and loses when informed flow hits the side that is about to move. Quotes cannot use the next price. Inventory must stay inside a hard cap, the spread must not cross, and a fill id must not execute twice. A fixed one-tick quote warehouses inventory and realizes negative markout.

## 2. Solution Approach with usecase

`make run` rebuilds a 2000-step tape (seed 7), replays it once, and prints the agent against a one-tick baseline that shares the same cap.

The agent sees the current mid and its own past fills. Reservation price is below mid when long and above mid when short. Each side is one tick outside that, plus toxicity. A losing buy raises only buy-side toxicity, so the bid drops and the ask stays tight enough to reduce the position. Toxicity decays 20% per step. At inventory ±8 the adding side is pulled.

Widening both sides also blocks the reducing side. Side-specific toxicity gives up later buys and keeps selling. Average spread is 0.052 versus 0.020, with fewer fills.

## 3. User Interface Design

Command line only. `make run` prints the tape header and two metric rows. `make test` prints the unittest summary.

## 4. System Architecture & Technical Approach

The latent price is a Gaussian walk, shock standard deviation 0.03, tick 0.01. Each step prints the mid, then a taker. Informed takers trade toward the next mid. Other takers are coin-flips. Noise crosses only within two ticks of mid. Informed flow crosses only through the next mid. `quote(mid, tick)` takes nothing else.

State is inventory, cash, an EWMA of squared mid changes, and two toxicities. Quotes sit on the tick grid and are reset around mid if rounding would cross. Equity is `cash + inventory * mid`. One pass, constant state, Python 3.12 standard library. The sabuHFT crates under `src/` are not on this path.

## 5. Invariants, Concurrency & Edge Conditions

The replay is single-threaded. Tests and `sim.run` enforce bid < ask when both sides are live, spread at least one tick, `|inventory| ≤ 8`, unique fill ids, and cash equal to the signed fills. Equity matches `cash + inventory * last mid`. Markout is applied on the next call. The quote callable has no `informed` or future argument. A zero-size side does not fill, and a 50-lot taker cannot lift more than the quoted size. An adverse buy raises buy toxicity only and widens the spread. On the sample tape, equity is higher and mean absolute inventory is lower than the fixed-spread baseline.

## 6. Empirical Benchmarks & Performance Metrics

CPython 3.12, one core, seed 7, 2000 steps, 640 informed orders. Sharpe is the mean per-step equity change over its sample standard deviation. It is not annualized.

| Book | Equity | Sharpe | Fills | Mean \|q\| | Mean spread | Mean markout |
|---|---:|---:|---:|---:|---:|---:|
| Agent | -2.09 | -0.024 | 810 | 1.13 | 0.052 | -0.00099 |
| Fixed 1-tick | -12.83 | -0.045 | 1294 | 4.15 | 0.020 | -0.00437 |

Seeds 1–20: higher terminal equity on 18 tapes, lower mean absolute inventory on all 20. Seeds 15 and 20 lose where the tight book lands on the right side of the walk.

## 7. Trade-Off Analysis & Scalability Limits

Side-specific toxicity and one-lot size cut inventory and informed losses. They also skip noise trades, which is why seeds 15 and 20 lose. Variance is tracked and not put into the price, so one jump cannot pin the quote wide.

Ten times the length stays under a second. State does not grow with the tape. The limit is the adversary. A taker who slices inside the two-tick slack, or probes both sides to learn the rule, is not in this tape. The same `quote(mid, tick)` can sit on an L2 book when the opponent is a real order stream.

## 8. AI Assistance Audit Log

Cursor Grok 4.7 drafted the layout and this agent.

The first matcher filled every taker at any distance. A wide quote then showed equity +68 against a baseline of -12, because takers paid an unlimited spread. That was a simulator bug, not an edge. `sim._takes` now limits noise to two ticks and lets informed flow cross only through the next mid. A second draft put one toxicity number on both sides. The book stopped trading with noise and equity sat near -5 on every seed. Splitting toxicity by side restored the reducing-side quote. The 20-seed sweep checks that this is not a seed-7 fit.
