# Phase 5 – Algorithm Research and Design

Labels: **[official]** ESA, **[proved]**, **[verified]** (tested on the official simulator),
**[measured]** (from our experiments), **[design]** (our decision).

The goal of this phase is to choose an architecture **from evidence**, not from a list of
fashionable methods. The evidence comes from Phase 4 (why greedy fails) and from new
prototypes measured here (`experiments/phase5_feasibility.py`, `results/phase5/feasibility.json`).

---

## 1. What the algorithm must handle

From Phases 2–4:

| # | Requirement | Evidence |
|---|---|---|
| R1 | Cross **plateaus**: useful progress needs several moves whose individual score change is 0 | Greedy stops with best ΔD = 0 on every seed **[measured]** |
| R2 | Handle **blocked cubes**: about 50% of misplaced cubes cannot detach | Phase 4 diagnosis **[measured]** |
| R3 | **Evict** wrong-type cubes from target cells | 19–21 such cells when greedy stops **[measured]** |
| R4 | Use **obstacle-aware** distances | L1 says about 2.3 cells, but the direct route is blocked **[measured]** |
| R5 | Placement first, commands second; stop when a cube costs more than w commands | Phase 3, Theorems 1–2 **[proved]** |
| R6 | Scale from N = 148 to N = 1,472 | search space 10^559 to 10^7,359 **[measured]** |
| R7 | Never emit illegal commands; every result is valid for ESA's evaluator | Phase 3, Theorem 3 **[proved]** |

---

## 2. New building blocks (prototyped and tested in this phase)

### 2.1 Detachability for all cubes in O(N) – Tarjan's articulation points

**Lemma 1 (Phase 3) [proved]:** cube i is detachable ⇔ removing it leaves the face graph
connected ⇔ i is **not an articulation point**.

Hopcroft–Tarjan finds all articulation points with one depth-first search in O(V + E). Every cube
has at most 6 face neighbours, so E ≤ 3N and the cost is **O(N)**. ESA's check costs O(N²) per cube in the
worst case, i.e. O(N³) for all cubes.

`src/core/graph.py`. **[verified]**: identical to ESA's check on ISS and JWST at the start
and along a 120-step random walk (`tests/test_planner.py`).

| Measured, all cubes | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| ESA's check, N times | 17.8 ms | 78.8 ms | 652 ms |
| Tarjan, once | 0.3 ms | 1.4 ms | 46 ms |
| Speed-up | 56× | 58× | 14× |

### 2.2 Exact single-cube shortest paths ("macro-moves")

**Lemma 2 [proved, then verified].** Suppose cube i is detachable in a valid state S, and
only i moves. Then a sequence of commands for i is accepted by ESA's simulator if and
only if every step satisfies the local pattern rule (Def. 7, Phase 3).

*Proof.* The rest of the ensemble, R = S − i, does not change while only i moves. i is detachable, so
R is connected (Lemma 1). After each legal step i is docked again, so the whole state is
connected, and Lemma 1 applies again with the same R: i remains detachable. The only remaining
condition is the pattern rule. That rule depends on 24 window cells, all within distance
2√2 < 3.5, so it is fully determined by the set of R's cells. ∎

So **the moves of one cube form a graph on cells**, and BFS finds a shortest sequence
of commands exactly. `src/core/path_planner.py` reuses ESA's numba function
`check_if_move_is_valid` and ESA's moveset tables.
**[verified]**: the planner's successors equal ESA's legal moves for every detachable ISS cube,
and planned paths run step by step in ESA's simulator.

Complexity: BFS over R reachable cells, each with ≤ 6 successors costing 24 hash lookups:
**O(R) time and space**. The moving cube must stay docked to the ensemble, so R = O(N).

### 2.3 Feasibility: do macro-moves solve R1, R4?

| State | C | Misplaced & detachable | … with a path to a free own-type target | Path length median / max | Path / lower bound (median) | BFS time (median) |
|---|---:|---:|---:|---:|---:|---:|
| ISS start | 22 | 55 | 50 | 3 / 7 | 1.12 | 0.5 ms |
| JWST start | 143 | 201 | 192 | 4 / 18 | 1.5 | 0.8 ms |
| Enterprise start | 336 | 500 | 455 | 3 / 62 | 1.5 | 0.5 ms |
| **ISS, greedy stuck, seed 0** | 66 | 40 | **37** | 4 / 8 | 2.0 | 1.4 ms |
| **ISS, greedy stuck, seed 1** | 66 | 42 | **34** | 3 / 8 | 1.5 | 0.6 ms |
| **ISS, greedy stuck, seed 2** | 59 | 40 | **38** | 4 / 9 | 1.5 | 1.0 ms |

("Lower bound" = ⌈L1/2⌉, the fewest commands that could cover that distance.)

**Conclusion [measured].** Where greedy stops, 81–95% of the movable misplaced cubes can
still be placed, each in about 4 commands. That is about 1% of the value of a cube (w = 365). Greedy
fails only because it looks **one** command ahead. A macro-move looks a whole path ahead, which
solves R1 and R4 directly.

R2 and R3 remain: about half the misplaced cubes are blocked (articulation points), and 19–21
target cells hold a wrong-type cube. Of those wrong-type cubes, 7–10 can detach immediately.

---

## 3. Candidate methods, judged against this problem

Notation: b = legal moves per state (219–1,891 at the start), d = solution depth (≥ 239–2,246
commands, Phase 2 lower bound), N = cubes, R = cells reachable by one cube, I = iterations,
P = population size, L = commands.

| Method | How it works (one line) | Time | Space | Fit for this problem |
|---|---|---|---|---|
| **Greedy (micro)** | take the best single command | O(L · N³) worst | O(N + L) | ✗ stops at about 63/148: plateaus (Phase 4) |
| **BFS (global)** | explore all states level by level | O(b^d) | O(b^d) | ✗ 10^559 nodes on ISS |
| **A\* (global)** | best-first with an admissible h | O(b^d) worst | O(b^d) | ✗ the best admissible h we have (assignment bound) costs O(N³) per node and is weak |
| **BFS (one cube)** | shortest path of one cube, others fixed | **O(R)** | O(R) | ✓ exact thanks to Lemma 2, sub-millisecond |
| **Beam search** | keep the W best partial sequences | O(d · W · b · eval) | O(W · N) | ◐ on micro-moves it inherits the myopic heuristic; useful at macro level with depth 2 |
| **Simulated annealing** | random moves, sometimes accept worse | O(I · eval) | O(N) | ✗ on plateaus it behaves like the random walk, which *loses* cubes (Phase 4) |
| **Genetic algorithm** | crossover/mutation of chromosomes | O(G · P · L · N²) | O(P · L) | ✗ commands depend on all earlier ones, so crossover makes later commands illegal (ESA's README hints at this dependency) |
| **Tabu search** | best move, forbid recent reversals | O(I · N³) | O(N + tabu) | ◐ crosses short plateaus, but blind to multi-step detours. We keep one tabu idea: **freeze placed cubes** |
| **VNS / VND** | escalate to larger neighbourhoods when stuck | depends on neighbourhoods | O(N) | ✓ matches R1–R3: one macro → evict → lookahead |
| **ALNS** | destroy/repair with adaptive operator weights | O(I · repair) | O(L) | ◐ "destroy" requires re-simulating the rest of the sequence. We keep the idea of **adaptive operator choice** for Phase 7 |
| **GRASP** | randomized greedy construction, many restarts | O(R_starts · construction) | O(N + L) | ✓ cheap diversity, independent runs, parallel by nature |

Notes:
* **No method above is globally optimal in practice.** Exact global search is infeasible
  (Phase 3, Section 7), so we claim no optimality for the result. Lemma 2 is exact only
  *within* one macro-move.
* We use the classic methods where the structure makes them strong: BFS inside a
  macro-move, a VND schedule of neighbourhoods, GRASP for diversity, and tabu-style freezing.
  This is a combination chosen to fit the problem, not a stack of every method.

---

## 4. Proposed algorithm: MAPLE

**M**acro-move **A**ssembly with **P**ath planning, **L**ookahead and **E**viction **[design]**

```
 ┌──────────── GRASP multi-start (seeds 1..R, independent → parallel) ────────────┐
 │                                                                               │
 │  S ← S0                                                                        │
 │  repeat                                                                       │
 │     D ← detachable cubes            (Tarjan, O(N))                              │
 │     K ← macro candidates:                                                     │
 │          N1  PLACE : misplaced i ∈ D → BFS to nearest free own-type cell       │
 │          N2  EVICT : wrong-type occupant i ∈ D → own-type cell, else parking   │
 │          N3  LOOKAHEAD: depth-2 macro pairs that open a new N1 move           │
 │     take the first non-empty neighbourhood (VND order N1 → N2 → N3)           │
 │     pick a macro from the restricted candidate list (k cheapest, random)      │
 │     apply it with ESA's simulator; placed cubes become frozen (tabu)          │
 │  until no candidate, or the cheapest placement costs ≥ w, or budget reached    │
 │  POSTPROCESS (Theorem 3 + merge consecutive macros of the same cube)          │
 │  validate with ESA's evaluator                                                │
 └──────────── keep the best Φ over all starts ──────────────────────────────────┘
```

### 4.1 Pseudocode

```
MAPLE(S0, R_starts, k, budget)
 1  best ← EMPTY-SOLUTION                                  ▷ f = 0
 2  for r ← 1 to R_starts                                  ▷ independent, run in parallel
 3      A ← CONSTRUCT(S0, seed = r, k, budget)
 4      A ← POSTPROCESS(A)                                 ▷ Theorem 3 + macro merging
 5      if Φ(A) > Φ(best) then best ← A
 6  VALIDATE(best)                                         ▷ ESA's udp.fitness must match Φ
 7  return best

CONSTRUCT(S, seed, k, budget)
 1  A ← [];  frozen ← { i : cube i is correct in S }
 2  while |A| < budget
 3      D ← NOT-ARTICULATION(G(S)) \ frozen                ▷ O(N)
 4      for N in (PLACE, EVICT, LOOKAHEAD)                 ▷ VND: first non-empty wins
 5          K ← CANDIDATES_N(S, D)
 6          if K ≠ ∅ then break
 7      if K = ∅ then return A                             ▷ no neighbourhood helps
 8      K ← the k candidates with the lowest SCORE
 9      (i, path) ← UniformChoice(K, seed)
10      if N = PLACE and |path| ≥ w then return A          ▷ Theorem 2: not worth it
11      for (cmd, cell) in path: S ← T(S, (i, cmd)); append (i, cmd) to A
12      if cube i is now correct then frozen ← frozen ∪ {i}
13  return A

CANDIDATES_PLACE(S, D)
 1  for each i ∈ D that is misplaced
 2      path ← BFS-ONE-CUBE(S, i, goal = free target cell of type τ(i))   ▷ Lemma 2, O(R)
 3      if path exists then yield (i, path)

SCORE(i, path) = |path| + λ · ENCLOSURE-RISK(goal cell)                     ▷ λ ≥ 0, tuned in Phase 7
```

* **EVICT** moves a detachable wrong-type cube that sits on a target cell. It goes to a free cell of
  its own type if possible (+1 cube *and* a freed cell), otherwise to the nearest non-target "parking" cell.
* **LOOKAHEAD** tries depth-2 macro pairs: move one detachable cube, then check whether a
  new PLACE move appears. This is a beam of width W at macro level, used only when N1 and N2 are empty.
* **ENCLOSURE-RISK**: filling a cell can wall in a neighbouring free target cell so no cube
  can reach it later. Following the "most constrained first" idea from constraint satisfaction, we
  prefer goal cells with *fewer* free neighbours. They are the most likely to become unreachable.
* **Freezing (tabu)**: correct cubes are never moved again in CONSTRUCT. This removes cycles and
  keeps C non-decreasing. *Risk:* a frozen cube might block a path; LOOKAHEAD is where we
  may lift this rule (Phase 6 will measure whether it matters).

### 4.2 Correctness

* **Validity [proved]:** each macro is planned for a detachable cube (Tarjan, equivalent to
  ESA's check by Lemma 1) and executed with ESA's own simulator. By Lemma 2 every command is accepted.
  If a command were ever rejected, the implementation stops with an error rather than continuing.
* **Monotone C during construction [proved]:** PLACE raises C by 1. EVICT to its own type raises C
  by 1. EVICT to parking and LOOKAHEAD moves leave C unchanged, because only non-correct cubes move.
* **Termination [proved]:** every iteration adds ≥ 1 command and the budget bounds the length.
* **Final result valid for ESA [verified at runtime]:** `finalize` re-scores with ESA's evaluator.
* **Optimality:** not claimed.

### 4.3 Complexity (theory; measured runtimes come in Phase 7)

Per CONSTRUCT iteration, with c = number of candidate cubes (≤ N) and R = BFS region (= O(N)):

| Part | Cost |
|---|---|
| Detachability (Tarjan) | O(N) |
| PLACE candidates | O(c · R) ⊆ O(N²) |
| EVICT candidates | O(c · R) ⊆ O(N²) |
| LOOKAHEAD (only when needed, width W) | O(W · c · R) ⊆ O(W · N²) |
| Executing a path of length ℓ in ESA's simulator | O(ℓ · N²) worst |

Iterations ≈ number of placements + evictions = O(N). One construction therefore costs
**O(N³ + L · N²) worst case** (the L·N² term is ESA's simulator), compared with O(L · N³) for micro-greedy.
In practice BFS regions are tiny (median 6–17 expanded cells **[measured]**), so the c·R term is
close to linear. GRASP multiplies this by R_starts, divided by the number of CPU cores when run in parallel.
Space: O(N + R + L).

Best case: every cube has a 1-command path. Then O(N) iterations with O(N) work each, O(N²).

### 4.4 Planned speed-ups (Phase 7)

1. **Candidate caching with locality:** a macro changes two cells. A cached BFS result can only change if
   its explored region came within 2 cells of them. Re-plan only those cubes.
2. **Incremental Tarjan:** recompute only when needed. It is already O(N).
3. **Parallel GRASP starts** (multiprocessing). The starts are independent, so this is justified.
4. **Adaptive parameters:** RCL size k and enclosure weight λ, ALNS-style weights for
   the escalation operators.

---

## 5. How it answers each requirement

| Requirement | MAPLE component |
|---|---|
| R1 plateaus | macro-moves (whole paths) **[measured: 81–95% of stuck cubes placeable]** |
| R2 blocked cubes | Tarjan each iteration: placing others turns blocked cubes into leaves; LOOKAHEAD when nothing is detachable |
| R3 wrong-type occupants | EVICT neighbourhood |
| R4 obstacle-aware distance | BFS path length *is* the obstacle-aware distance |
| R5 objective | lexicographic: PLACE before cost; the w threshold stops unprofitable placements |
| R6 scale | O(N) detachability, sub-ms BFS, caching, parallel starts |
| R7 validity | Lemma 2 + ESA simulator + final ESA evaluation |

## 6. Risks we will measure, not assume

* Construction may still stall when no detachable cube has a path and LOOKAHEAD finds nothing.
* Filling order may enclose free target cells (enclosure); λ and LOOKAHEAD target this.
* Freezing placed cubes may block paths.
* Enterprise runtime: 45 of 500 movable cubes need long BFS (up to 62 steps); caching matters there.

## 7. Hypotheses for the experiments (fixed before implementation)

* **H1:** MAPLE places significantly more cubes than greedy on ISS (10 seeds each).
* **H2:** MAPLE's commands per placed cube stays close to the measured path lengths (about 3–5).
* **H3:** GRASP restarts (R > 1) improve the best result over a single deterministic run (k = 1).
* **H4:** Each escalation level (EVICT, LOOKAHEAD) contributes. Tested by ablation: turn each off.

> **Shqip, shkurt:** Algoritmi ynë (MAPLE) nuk lëviz kubet hap pas hapi si greedy. Për çdo
> kub planifikon një rrugë të plotë (BFS) deri te një qelizë e lirë e tipit të tij. Provuam
> matematikisht dhe me teste që kjo rrugë është gjithmonë e ligjshme. Kur nuk ka më rrugë,
> provon "dëbim" (evict) dhe shikim përpara me dy hapa, dhe e përsërit gjithçka me fara (seeds)
> të ndryshme.
