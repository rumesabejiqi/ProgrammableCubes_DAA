# Phase 4 – Baseline Algorithms

Baselines are the reference our own algorithm must beat. They also tell us *why* simple
methods fail, which guides the design in Phases 5–6.

All numbers below are real measurements from `experiments/phase4_baselines.py`
(`results/phase4/ISS_runs.json`, `ISS_summary.csv`), on ISS with seeds 0–9, Python 3.12.10,
on one Windows laptop. Every solution was re-scored by ESA's evaluator; a mismatch would
have stopped the experiment.

---

## 1. Shared infrastructure

| Component | File | Purpose | Cost |
|---|---|---|---|
| Incremental state | `src/core/state.py` | ESA's simulator plus a hash map *target cell → type*, keeping C up to date | O(1) per move for C (the official move itself is O(N²) worst case) |
| Distance index | `src/core/distance.py` | L1 distance to the nearest unfilled target cell of a type (one k-d tree per type) | query O(log n_t); rebuild O(N log N) when C changes |
| Post-processing | `src/optimization/postprocess.py` | Theorem 3: remove a → b → a pairs, cut at the best prefix | O(L) |
| Finalisation | `src/algorithms/base.py` | chromosome → **ESA evaluator** → must equal our predicted score | one official evaluation, O(N² + L·N²) |

**Why the reversal removal is safe without relying on P2.** We remove a pair only when the
recorded cells show the cube returned to its exact previous cell. The state after the pair then
equals the state before it, so every later move sees the same ensemble. A stack catches nested
pairs (a→b, c→d, d→c, b→a) in one pass.

---

## 2. Baseline 1 – Random legal walk

### Idea
Draw (cube, command) uniformly at random and keep it only if the official simulator accepts
it. This is rejection sampling: each accepted step is uniform over the legal moves of the
current state, without having to list them.

### Pseudocode
```
RANDOM-LEGAL-WALK(S0, max_steps, seed)
 1  S ← S0;  A ← []
 2  while |A| < max_steps
 3      c ← UniformInt(0, N−1);  m ← UniformInt(0, 5)
 4      if LEGAL(S, c, m)                       ▷ ESA's checks
 5          S ← T(S, (c, m));  append (c, m) to A
 6  return FINALIZE(A)                          ▷ reversals, best prefix, official check
```

### Complexity
Let p be the fraction of legal (cube, command) pairs. Measured on ISS: 6,000 accepted out of
26,599 draws on average, so **p ≈ 0.23**. Let B be the cost of one legality check, O(N²) in
the worst case because of the connectivity BFS (Phase 3).

| | Bound |
|---|---|
| Time, worst case | O((L_max / p) · N²) expected draws × check cost. If p can drop to 0 (a state with no legal move) the loop needs the time limit |
| Time, best case | O(L_max) if every draw is legal and every BFS exits immediately |
| Space | O(N + L_max): the ensemble plus the move history |

### Correctness
Every recorded move is legal by construction, so the chromosome contains no wasted command.
The best prefix is never worse than doing nothing (f ≤ 0), which a test checks.

---

## 3. Baseline 2 – Greedy best-improvement descent

### Idea
At each step, look at **all** legal moves and take the one with the best lexicographic key

  key = ( ΔC , −ΔD )

* ΔC ∈ {−1, 0, +1}: change in correctly placed cubes, which dominates (Phase 3, Theorem 1).
* ΔD: change in the moved cube's L1 distance to the nearest unfilled target cell of its type.
  This tie-breaker pulls cubes towards free target cells.

Ties are broken at random with the seed. Stop when no move has key > (0, 0).

### Pseudocode
```
GREEDY(S0, max_steps, seed)
 1  S ← S0;  A ← []
 2  while |A| < max_steps
 3      REFRESH-DISTANCE-INDEX(S)                ▷ only if C changed
 4      best ← argmax over (c, m) ∈ LEGAL-MOVES(S) of (ΔC(c, m), −ΔD(c, m))
 5      if key(best) ≤ (0, 0)
 6          break                                ▷ local optimum of the heuristic
 7      S ← T(S, best);  append best to A
 8  return FINALIZE(A)
```

### Complexity
Per step, LEGAL-MOVES runs N detachability checks (O(N²) each, worst case), then scores at
most 6N candidates at O(log N) each.

| | Bound |
|---|---|
| One step, worst case | O(N · N²) = **O(N³)** |
| One step, best case | O(N log N), when every BFS exits early |
| Total, worst case | O(L_max · N³) |
| Space | O(N + L) |

### Termination and correctness
* **Termination [proved].** C never decreases (key > (0,0) needs ΔC ≥ 0). While C stays
  constant, D strictly decreases, and D is a non-negative integer. So the number of steps is at
  most (N − C₀ + 1)·(D_max + 1), and in practice the budget L_max caps it as well.
* **Validity [by construction].** Only moves that ESA's simulator accepts are applied, and the
  final score is re-checked by ESA's evaluator.
* **Optimality: none.** Greedy is a local method; Section 5 shows exactly where it gets stuck.

---

## 4. Results on ISS (10 seeds each)

| Metric | Random legal walk | Greedy descent |
|---|---:|---:|
| **Best fitness** | −0.0289 | **−0.3459** |
| **Mean fitness** | −0.0112 | **−0.3206** |
| **Worst fitness** | 0.0000 | −0.2434 |
| Std. deviation | 0.0093 | 0.0328 |
| Mean / best correct cubes C (of 148, C₀ = 22) | 23.5 / 26 | 62.8 / 66 |
| Mean commands L, after post-processing | 33.5 | 146.4 |
| Mean commands before post-processing | 6,000 | 148.2 |
| Mean time per run | 2.27 s | 5.87 s |
| Mean candidate evaluations | 26,599 draws | 38,826 scored moves |
| Peak Python memory (seed 0, tracemalloc) | 2.33 MB | 0.38 MB |
| Valid solutions (checked by ESA's evaluator) | 10 / 10 | 10 / 10 |
| Stop reason | budget (10) | local optimum (10) |

Charts: `results/phase4/ISS_convergence.png`, `results/phase4/ISS_final_fitness.png`.

### Reading the results
* **Random walk gets worse over time.** C drifts *below* C₀ (see the convergence chart).
  There are many more ways to break a correct placement than to create one, so random motion
  increases disorder. Post-processing rescues it by keeping only the best early prefix
  (about 33 commands). Its fitness is essentially "do nothing".
* **Greedy works, then stops.** It places about 41 extra cubes in about 146 commands
  (≈ 3.6 commands per cube, far below w = 365). That is a very good exchange rate, but it stalls
  at 59–66 of 148.
* **Memory is not an issue** for either baseline: both use O(N + L) memory and under 3 MB of
  Python allocations. The random walk stores 6,000 history entries, greedy about 150. These
  figures exclude numba's internal buffers.
* **Time per greedy step** ≈ 5.87 s / 148 ≈ 40 ms, for ≈ 262 scored candidates per step.

---

## 5. Why greedy stops – diagnosis of the real stuck state

We captured the state at the moment greedy stopped (before post-processing) for seeds 0, 1, 2:

| Seed | Raw L | C | Misplaced | … can detach | … have a legal move | D | Best ΔD available | Unfilled target cells occupied by a wrong cube |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 159 | 66 | 82 | 40 | 37 | 186 | 0 | 20 |
| 1 | 161 | 66 | 82 | 42 | 34 | 194 | 0 | 19 |
| 2 | 138 | 59 | 89 | 40 | 38 | 216 | 0 | 21 |

Four separate reasons, each pointing to a design requirement:

1. **Plateau, not a hole.** The best available ΔD is exactly 0. Sideways moves exist, but greedy
   refuses them. → We need **multi-step lookahead or controlled sideways moves**
   (e.g. tabu search, simulated annealing, or path planning for one cube).
2. **Half the misplaced cubes cannot detach** (connectivity). They can only move after other
   cubes move first. → We need moves that **unblock** cubes, which a one-step score cannot see.
3. **About 20 target cells are occupied by a cube of the wrong type.** No ΔC = +1 move is possible
   there until that cube leaves. → We need an explicit **"evict" / type-sorting** operation.
4. **The L1 distance ignores obstacles.** Misplaced cubes are on average only about 2.3 cells from a free
   target cell, but the straight route is blocked. → We need a **path-aware** distance or a real
   path search over legal moves.

These four findings are the input to Phase 5 (algorithm research): the proposed method must
address all four, not just "search harder".

> **Shqip:** Greedy vendos rreth 41 kube shtesë shumë shpejt, por ngec. Arsyet: (1) nuk ka
> lëvizje që përmirëson menjëherë, por ka lëvizje "anash"; (2) gjysma e kubeve të gabuar janë
> të bllokuar nga lidhshmëria; (3) rreth 20 qeliza target janë të zëna nga kube të tipit të gabuar;
> (4) distanca L1 injoron pengesat. Algoritmi ynë duhet t'i zgjidhë të katërta.

---

## 6. How to reproduce

```powershell
.\.venv\Scripts\python.exe -m experiments.phase4_baselines --problem ISS --seeds 10
.\.venv\Scripts\python.exe -m src.main run --algorithm greedy --problem ISS --seed 0
```
