# Phase 10 – Algorithm Analysis (consolidated)

This document brings together the analysis spread over Phases 2–9 in one place, so the project can be read
as a whole. Nothing here is new data. Every number is taken from a phase document, which is linked, and every
proof is either given here or referenced.

Labels: **[official]** ESA's rules or code, **[proved]** proved in this project, **[verified]** checked by a
unit test against ESA's code, **[measured]** from stored runs, **[design]** our choice, **[not proved]** a
model or explanation we did not prove.

---

## 1. The problem in one paragraph

N cubes of K types sit on the integer lattice ℤ³ and form one connected structure. A command (i, m) asks
cube i to pivot around an edge of a neighbour: m ∈ {0,…,5}, where 0/1 rotate around z, 2/3 around x and
4/5 around y (even = counter-clockwise). A command is executed only if the rest of the structure stays
connected without cube i and one of ESA's 48 local move patterns allows it; otherwise it is ignored but
still counted **[official]**. A solution is a sequence of at most L_max commands. ESA scores the final
configuration by

  F = 0.9 · C/N + 0.1 · (1 − L/L_max),  f = −(F − F₀)/(1 − F₀)  (lower f is better),

with C = cubes standing on a target cell of their own type and L = number of commands
([Phase 3](phase3_formal_model.md)).

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| Cubes N / types K | 148 / 3 | 643 / 6 | 1,472 / 10 |
| Command budget L_max | 6,000 | 30,000 | 100,000 |
| Correct at the start C₀ | 22 | 143 | 336 |

---

## 2. How hard is it?

**Search space [measured, Phase 3 §7].** There are 10^17,690 possible chromosomes for ISS and
10^394,606 for Enterprise. A breadth-first search to the shortest possible solution depth would visit
about b^d = 10^559 nodes on ISS (b = 219 legal actions at the start, d ≥ 239 commands).

**Complexity class: no claim.** We know of no proof that this exact variant is NP-hard. Related work on
reconfiguring pivoting modules (Sung et al. 2015; Akitaya et al. 2021) studies close variants. We argue
intractability only from the size of the search space and do **not** claim a complexity class.

**Consequence [design].** Exact search is impossible even on the smallest instance. The project therefore
uses exact algorithms only where the structure makes a sub-problem small (one cube's path), and heuristics
for the whole.

---

## 3. Proved results the algorithms rely on

| # | Statement | Status | Where |
|---|---|---|---|
| L1 | In a connected structure, cube i is detachable ⇔ removing it leaves the face graph connected (or i has one neighbour). So the detachable cubes are exactly the non-articulation points | [proved], [verified] | [Phase 3](phase3_formal_model.md), [Phase 5 §2.1](phase5_algorithm_design.md) |
| L2 | If only one detachable cube moves, a command sequence for it is legal ⇔ every step passes the local pattern rule. So that cube's moves form a graph on cells, and BFS finds its shortest command sequence exactly | [proved], [verified] | [Phase 5 §2.2](phase5_algorithm_design.md) |
| T1 | With w = 9·L_max/N and Φ = w·C − L, f is a strictly decreasing affine function of Φ, so minimising f ⇔ maximising Φ. One correct cube is worth w = 365 / 420 / 611 commands | [proved], [verified] | [Phase 3 §4](phase3_formal_model.md) |
| T2 | Placing one more cube improves f only if it costs fewer than w extra commands. The objective is a weighted sum, not lexicographic | [proved] | [Phase 3 §5](phase3_formal_model.md) |
| T3 | Deleting illegal commands and truncating at the best prefix never make f worse; deleting a "move and move back" pair is safe once the cube is checked to be back in its old cell | [proved] (pair rule conditional, checked at runtime) | [Phase 3 §5](phase3_formal_model.md) |
| B | Any perfect assembly needs at least ⌈A/2⌉ commands, where A is the cheapest type-respecting assignment of cubes to target cells under the L1 distance (Hungarian algorithm). Bound: 239 / 1,070 / 2,246 commands, so f ≥ −0.9948 / −0.9949 / −0.9968 for any perfect assembly | [proved] | [Phase 2 §3](phase2_problem_analysis.md) |
| LOC | The legal moves of a cell depend only on the occupancy of cells within Chebyshev distance 2 | [proved] | [Phase 7 §2.2](phase7_optimization.md) |
| CACHE | A cached BFS result stays exact while no cube moves within distance 2 of the cells it discovered. The caches therefore give byte-identical results | [proved], [verified] | [Phase 7 §2.3](phase7_optimization.md) |
| SEAL | An empty cell whose six faces are all occupied can never be entered while those neighbours stay, because all 48 patterns need a second free face | [proved], [verified] | [Phase 7 §3.1](phase7_optimization.md) |
| λ | Every enclosure weight 0 < λ < 1 makes exactly the same choices (scores d − λ·n/6, with d an integer and 0 ≤ n ≤ 6) | [proved] | [Phase 8 §4](phase8_experimental_evaluation.md) |

---

## 4. The three algorithms

| | Random legal walk | Greedy descent | **MAPLE** (ours) |
|---|---|---|---|
| Paradigm | randomized sampling | greedy local search on single commands | VND over macro-moves + GRASP restarts |
| One step | 1 random legal command | best single command by (ΔC, Δ distance) | 1 macro: a BFS-shortest path that places, relays, evicts or relocates a cube |
| Stops when | L_max legal moves | local optimum or L_max | no neighbourhood finds a move, C = N, or L_max |
| Source | [Phase 4](phase4_baselines.md) | [Phase 4](phase4_baselines.md) | [Phases 5–7](phase5_algorithm_design.md) |

### 4.1 Correctness

* **Validity (all three) [proved].** Every command is executed by ESA's own simulator and only accepted
  commands are recorded. For MAPLE, L1 and L2 guarantee in advance that a planned path is accepted. The code
  stops with an error if one ever is not; this never happened. Every final result is re-scored by ESA's
  evaluator, and the three best solutions were re-checked in a fresh process with ESA's code only
  ([Phase 8 §6](phase8_experimental_evaluation.md)).
* **C never decreases (greedy, MAPLE) [proved].** For greedy, an accepted step needs ΔC ≥ 0. For MAPLE:
  PLACE raises C by 1, RELAY swaps a correct cube to another cell of its own type, and EVICT, LOOKAHEAD and
  PEEL only move cubes that are not correct, and never onto a target cell of another type.
* **Termination [proved].** For greedy, C never drops, and while C stays the same the distance measure
  strictly drops. For MAPLE, an escape macro (RELAY, LOOKAHEAD, PEEL) is kept only if a PLACE move exists
  afterwards, so there are at most N − C₀ escapes. There are at most N − C₀ placements and at most N
  evictions, so **at most 3N macros**. In every case L_max bounds the length as well
  ([Phase 7 §3.4](phase7_optimization.md)).
* **Optimality: none, for any of the three.** They are heuristics. Section 6 measures how far from the
  bound they end.

### 4.2 Time and space complexity

Symbols: N cubes, L commands, R = cells one cube's BFS explores (R = O(N), measured median 6–17),
T = trial cap of an escape neighbourhood (RELAY 40, PEEL 60, a constant), ℓ = length of a macro path.
One step of ESA's simulator costs O(N²) in the worst case, because of its connectivity BFS
([Phase 3 §8](phase3_formal_model.md)).

| | Random walk | Greedy | MAPLE |
|---|---|---|---|
| Work per step | O(N²) per draw; 1/p ≈ 4 draws per legal move (p ≈ 0.23 measured on ISS) | O(N³): N detachability checks of O(N²) each, then 6N candidates | Tarjan O(N) + PLACE O(N·R) ⊆ O(N²) + executing ℓ commands O(ℓ·N²) |
| Escape neighbourhoods | – | – | up to T trials, each executed, tested and undone: O(T·(ℓ·N² + N·R)) |
| Steps | L_max | ≤ L_max | ≤ 3N macros |
| **Total, worst case** | O(L_max · N²) | O(L_max · N³) | O(N · T · (ℓ·N² + N·R)), i.e. **O(N⁴)** for ℓ, R = O(N) |
| Total, simplified | | | **O(N³ + L·N²)** if macro paths are short (ℓ = O(1)), which they are in practice (4.3–5.6 commands per placed cube) |
| Space | O(N + L_max) | O(N + L) | O(N + L) + caches: O(cells expanded) + O(M·R) for M cached BFS results |

Speed-ups that do **not** change the result ([Phase 7](phase7_optimization.md)):

* **Tarjan's articulation points** instead of N separate connectivity checks: O(N) instead of O(N³) for all
  cubes. Measured 14–58× faster.
* **Bitmask move rules:** same Θ(1) per cell, a smaller constant.
* **Successor cache and PLACE-result cache**, with invalidation limited to cells within distance 2 (LOC,
  CACHE). On ISS this took the time from 18.0 s to 1.5 s with an identical chromosome; JWST got 26× faster.

### 4.3 Theory versus measurement [measured, Phase 8 §5]

Fitted exponent b in time ∝ N^b, from clean timing runs:

| | Worst-case bound | Measured b | Comment |
|---|---|---:|---|
| Random walk | O(L_max·N²) ≈ N^3.1 here (L_max grows like N^1.1) | 1.97 (2 points) | connectivity checks exit early, far below the O(N²) worst case |
| Greedy | O(L_max·N³) | 2.26 (2 points) | far below the worst case; per-call overhead likely dominates (not measured separately) |
| MAPLE | O(N⁴) worst, O(N³ + L·N²) with short paths | **1.96** (3 points) | BFS calls grow like N^1.70 (4,326 / 63,421 / 213,221 per run); the caches avoid most re-planning |

The worst-case bounds are far from tight on these instances. All three algorithms grow roughly
quadratically in practice. That is an observation from three problem sizes, not a proof.

---

## 5. Why MAPLE works: the key design idea

The single-command view (greedy) is myopic. Most commands do not change C, so greedy sees a flat landscape
and stops at about 63 of 148 ISS cubes ([Phase 4 §5](phase4_baselines.md)). Two proved facts let MAPLE
think in **whole cube journeys** instead:

1. **L1 + Tarjan** tell in O(N) which cubes may move at all.
2. **L2** makes "move this one cube to that cell" an exact shortest-path problem, solved by BFS in O(R).

The large problem is then decomposed into many small exact sub-problems (one cube's path each), combined
by a heuristic schedule. **T1/T2** decide which ones are worth doing: a placement is accepted only if it
costs fewer than w commands. The escape neighbourhoods (RELAY, PEEL) handle the cases where no single
cube can reach its goal on its own. The ablation shows RELAY is essential: without it MAPLE loses 6.3 cubes
on ISS and 51 on JWST ([Phase 8 §3](phase8_experimental_evaluation.md)).

---

## 6. Quality: how far from optimal? [measured]

There is no approximation guarantee. Empirically:

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| MAPLE mean f (seeds) | −0.938 (30) | −0.769 (10) | −0.870 (3, 900 s limit) |
| Greedy mean f | −0.307 | −0.238 | −0.133 |
| Random walk mean f | −0.013 | −0.006 | −0.004 |
| MAPLE best f (C / L) | **−0.9886** (148/148, 526) | −0.7891 (543/643, 2,295) | −0.8846 (1,350/1,472, 5,545) |
| Bound B for a perfect assembly | −0.9948 | −0.9949 | −0.9968 |
| Best live leaderboard | −0.991 | −0.982 | −0.986 |

MAPLE beats greedy on every seed of every problem (Vargha–Delaney A12 = 1.00; Mann–Whitney p = 3·10⁻¹¹ on
ISS). On ISS its best solution places every cube and is 0.0024 from the leaderboard. On JWST and
Enterprise the gap remains large. B is only a lower bound, so it measures the distance to the bound, not to the
true optimum.

**Where the remaining gap comes from [measured, Phase 9 §3].** The target cells MAPLE leaves empty are
interior cells (target cells on all six sides) 2.7–4.8× more often than chance in every stored run. On JWST,
the most solid shape, about 80% of them are. Cheap outer cells are filled first, and by the time the deep cells
are needed, the cubes that could fill them are stuck. About two thirds of the empty cells on ISS and Enterprise
are not interior. [Phase 11](phase11_fill_order.md) analyses the final states in detail and acts on this.

---

## 7. Algorithm-design techniques used

| Technique (course topic) | Where it is used |
|---|---|
| Problem modelling and reduction | the move rules become a state graph; f becomes the integer objective Φ (T1) |
| Lower bounds | assignment bound B via the Hungarian algorithm, O(n³) per type (Phase 2) |
| Graph search: BFS | exact shortest path of one cube (L2) |
| Graph search: DFS | Tarjan's articulation points, all detachable cubes in O(N) |
| Greedy algorithms | greedy baseline; MAPLE's cheapest-first placement |
| Local search and VND | PLACE → RELAY → EVICT → LOOKAHEAD → PEEL |
| Randomized algorithms | random walk; GRASP restricted candidate list (k = 3) with restarts |
| Memoization and caching | successor and BFS-result caches with proved local invalidation |
| Parallelism | independent GRASP starts in separate processes |
| Asymptotic and empirical analysis | worst-case bounds versus fitted exponents (section 4) |
| Statistical comparison | bootstrap confidence intervals, Mann–Whitney U, A12, Holm correction, exact expected best-of-R |

---

## 8. Limitations and future work

* **No complexity-class result** for the problem and **no approximation guarantee** for MAPLE.
* **Interior sealing** (section 6): order goals from the inside out. **Done in
  [Phase 11](phase11_fill_order.md)**: on JWST it places 57 more cubes per run (f −0.772 → −0.885 on held-out
  seeds). The remaining gap is mostly chains of cubes that cannot move without splitting the structure.
* **Command count:** on ISS MAPLE uses 526 commands for a perfect assembly; the bound is 239. A
  post-optimisation that shortens the sequence (e.g. re-planning macros with all others fixed) could close
  part of this gap.
* **Measurement limits:** scaling exponents come from 2–3 problem sizes; Phase 8 times were measured on
  battery power; Enterprise has only 3–4 runs ([Phase 8 §8](phase8_experimental_evaluation.md)).

---

## 9. Përmbledhje në shqip

* **Problemi:** N kube në një rrjetë 3D duhet të lëvizen me rrotullime rreth fqinjëve, që të formojnë një
  strukturë të dhënë. Struktura duhet të mbetet e lidhur gjatë gjithë kohës. Hapësira e kërkimit është
  shumë e madhe (10^17,690 sekuenca për ISS), prandaj kërkimi i plotë është i pamundur.
* **Rezultatet e provuara:** kubi mund të lëvizë ⇔ nuk është pikë artikulimi (Tarjan, O(N)); lëvizjet e një
  kubi të vetëm formojnë graf, kështu që BFS gjen rrugën më të shkurtër saktësisht; një kub i saktë vlen w
  komanda (365 për ISS); çdo zgjidhje e përsosur kërkon të paktën 239 / 1,070 / 2,246 komanda.
* **Kompleksiteti:** MAPLE bën më së shumti 3N makro-lëvizje. Rasti më i keq teorik është O(N⁴), por
  në praktikë koha rritet afërsisht si N² (eksponenti i matur 1.96).
* **Cilësia:** pa garanci optimaliteti. Në ISS zgjidhja më e mirë vendos të 148 kubet (f = −0.9886,
  0.0024 larg renditjes më të mirë). Në JWST dhe Enterprise mbetet hapësirë për përmirësim; shkaku kryesor
  në JWST janë qelizat e brendshme që mbyllen para se të mbushen.
