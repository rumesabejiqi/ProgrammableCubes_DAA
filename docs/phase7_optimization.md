# Phase 7 – Advanced Optimization of MAPLE

Labels: **[proved]**, **[verified]** (unit test against ESA's code), **[measured]**, **[design]**.
Results: `results/phase7/` (Python 3.12.10, one Windows laptop with 8 logical CPUs).
Every solution was re-scored by ESA's evaluator; a mismatch would have stopped the run.

Phase 7 has two goals:
1. **Speed:** the same decisions, computed faster (sections 1–2). Correctness must not change,
   so we prove the result stays identical and check it on every seed.
2. **Quality:** the three stuck mechanisms found in Phase 6 (section 3 of the Phase 6 notes),
   each with its own targeted fix (section 3).
Each change is a separate switch in `MapleParams`, so its effect is measured on its own (section 4).

---

## 1. Where the time went (profile, ISS seed 0, Phase 6 code)

`cProfile` on one MAPLE run (22.5 s in total):

| Function | Cumulative time | Share |
|---|---:|---:|
| `SingleCubePlanner.successors` (legal moves of the moving cube at one cell) | 20.7 s | 92% |
| … of which: building NumPy occupancy vectors + calling ESA's numba check, 6× per cell | most of it | |
| `place_candidates` (155 calls → 3,078 BFS searches) | almost all of the above | |

Two observations decide the remedies:
* Each call to the numba function is fast, but calling it from Python 6 times per cell
  (with a fresh NumPy array each time) is not. The *work* per cell is tiny: 24 set lookups.
* Most of the 3,078 searches repeat the previous iteration's search exactly, because a macro-move
  only changes the cells near its path.

---

## 2. Speed-ups that provably keep the same result

### 2.1 Bitmask move rules (`MoveRules`, `src/core/path_planner.py`)
ESA's rule for one rotation direction: walk through the direction's patterns in a fixed order;
pattern k applies if all its "must be occupied" window cells are occupied and all its "must be empty"
cells are empty. We store the 24-cell window occupancy as one integer `bits`, and each pattern as two
masks, so the test becomes

    bits & OCC_k == OCC_k   and   bits & EMPTY_k == 0

and the patterns are tried **in ESA's order**, so the first match is the same pattern ESA picks.
* **[verified]** `test_bitmask_rules_match_esa_pattern_check`: identical answer to ESA's
  `check_if_move_is_valid` on 20,000 random windows × 2 directions (4 occupancy densities).
* **[verified]** The old planner tests still pass: successors equal ESA's legal moves, and planned
  paths execute step by step in ESA's simulator.
* Complexity per cell is unchanged, Θ(1) (72 set lookups + at most 2 × 16 mask tests); only the constant drops.

### 2.2 Successor cache with local invalidation (`SuccessorCache`)
**Locality lemma [proved].** The successors of a cell c depend only on the occupancy of its three
24-cell windows. Every window cell differs from c by at most 2 in each coordinate, so it lies within
Chebyshev (L∞) distance 2 of c. Therefore, if no cube enters or leaves a cell within distance 2 of c,
the successors of c are unchanged.

* The cache stores the successor list of each cell for the current occupancy.
* After a cube moves from s to d, only the 2 × 125 cells within distance 2 of s or d are removed.
* Special case: while planning for cube i at cell p, cube i must be treated as absent. That only matters
  for cells within distance 2 of p (by the lemma), so those cells are computed fresh and not cached.
  All other cells see the same occupancy with or without cube i, so their cached value is correct.

### 2.3 PLACE-result cache (`MapleConstruction.place_cache`)
For each misplaced cube, the BFS result (best goal, path, score) is stored with the set of cells the BFS
discovered.

**Claim [proved].** The cached result is still exact if no cube moved within distance 2 of any discovered cell
and the cube itself did not move.
*Proof sketch.* The BFS is a deterministic function of: (a) the successors of the cells it expanded
(all discovered), which are unchanged by the locality lemma; (b) the goal test, i.e. the static target
type and the occupancy of discovered cells (distance 0); (c) the score of each goal, i.e. its occupied face
neighbours (distance 1) and the anti-sealing test (faces of faces, Manhattan 2, hence Chebyshev ≤ 2); (d) the
expansion cap, which counts the same expansions. Detachability, correctness and freezing are recomputed
every iteration outside the cache. ∎

After every executed or undone macro, MAPLE drops the moved cube's entry and every entry whose
discovered set meets the 125-cell neighbourhood of the source or destination.

* **[verified]** `test_caching_does_not_change_the_result`: byte-identical chromosomes with and
  without caches, with the Phase 6 neighbourhoods and with all Phase 7 additions.
* **[verified]** `test_successor_cache_matches_fresh_computation_along_a_walk`: after 40 random moves,
  cached successors equal a fresh computation for every tested cube and cell.

**Cost.** Invalidation per move: 250 dictionary deletions plus one disjointness test per cached
entry, i.e. O(250 + M·min(250, R)) for M cached entries with R discovered cells each.
Memory: O(cells ever expanded) for successors plus O(M·R) for the PLACE cache.

---

## 3. Quality fixes for the three stuck mechanisms (Phase 6, section 3)

All three are new switches in `MapleParams` (`anti_seal`, `use_relay`, `use_peel`), default on.
VND order after Phase 7: **PLACE → RELAY → EVICT → LOOKAHEAD → PEEL** (first non-empty one is used).

### 3.1 Anti-sealing rule (`_would_seal`)
A PLACE (or RELAY) goal g is skipped if, after filling g, some empty target cell next to g would have
all six faces occupied. **[proved + verified]** Such a cell can never be entered while its neighbours
stay, because every one of ESA's 48 patterns needs a second free face at the destination
(`test_entering_a_cell_needs_another_free_face`). Cost: 6 neighbours × 6 faces = 36 set lookups per goal, O(1).
`test_anti_seal_check` covers the three cases (last face closed, the moving cube frees a face, one face still open).

### 3.2 RELAY neighbourhood (`relay`)
For a type t that still has misplaced cubes, a **correct** cube of type t moves along a shortest path to
another free target cell of type t. C does not change (cubes of one type are interchangeable). The move is
kept only if a PLACE move exists afterwards; otherwise it is undone exactly (P2). This lets a well-placed
cube "pass on" a hard-to-reach cell: it fills the hard cell from its side, and the misplaced cube takes
the easier cell it left behind. Up to `relay_trials = 40` options per call, in random order.

### 3.3 PEEL neighbourhood (`relocation("peel", ...)`)
The same as LOOKAHEAD but with relocations of up to `peel_depth = 6` commands (LOOKAHEAD: 2) and
`peel_trials = 60`. The aim is the chains of misplaced cubes: moving a leaf of a chain further away
can turn the next cube into a leaf (detachable), which LOOKAHEAD's short moves rarely achieve.

### 3.4 Termination [proved]
Every RELAY, LOOKAHEAD or PEEL macro is kept only if a PLACE move exists afterwards, and the next
iteration then executes a PLACE (PLACE comes first in the VND order), which raises C by 1. C never
decreases (PLACE fills own-type cells; RELAY keeps C; LOOKAHEAD/PEEL/EVICT move only misplaced cubes and only
onto non-target cells). So there are at most N − C₀ such escape macros. EVICT moves only cubes that stand on a
target cell of another type, and no neighbourhood ever moves a cube onto a target cell of another type, so
there are at most N evictions. In any case the command budget L ≤ L_max bounds the run.

---

## 4. Results on ISS (10 seeds, cumulative configurations)

`experiments/phase7_optimization.py` → `results/phase7/ISS_ABCDEF.json`, `ISS_ABCDEF_summary.csv`, `ISS_ABCDEF.png`.
A–E each add one change; F is E without anti-sealing (leave-one-out check).

| Config | Change | Mean f | Best f | Worst f | Std | Mean C (of 148) | Mean L | Time / run | Sealed cells at end | Peak memory |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 6 | (measured in Phase 6) | −0.8929 | −0.9420 | −0.8567 | 0.0229 | 135.7 | 435.9 | 18.0 s | — | 0.52 MB |
| A | bitmask rules | −0.8929 | −0.9420 | −0.8567 | 0.0229 | 135.7 | 435.9 | **2.8 s** | 1.4 | 0.53 MB |
| B | + caches | −0.8929 | −0.9420 | −0.8567 | 0.0229 | 135.7 | 435.9 | **1.5 s** | 1.4 | 0.67 MB |
| C | + anti-sealing | −0.8657 | −0.8958 | −0.8409 | 0.0183 | 132.2 | 411.2 | 1.4 s | 0.0 | 0.65 MB |
| D | + relay | −0.9249 | −0.9489 | −0.8944 | 0.0181 | 139.9 | 497.0 | 2.8 s | 0.0 | 0.71 MB |
| **E** | **+ peeling (default)** | **−0.9372** | −0.9490 | **−0.9175** | **0.0105** | **141.5** | 516.1 | 3.4 s | 0.0 | 0.77 MB |
| F | E without anti-sealing | −0.9367 | **−0.9574** | −0.9247 | 0.0130 | 141.4 | 501.4 | 3.2 s | 1.5 | 0.81 MB |

Peak memory = Python heap peak (tracemalloc) for seed 0. Time = wall clock per run, one laptop.
All 60 solutions were valid (ESA's evaluator).

Two-sided Mann–Whitney U tests on the 10 fitness values per configuration **[measured]**:

| Comparison | U | p | Reading |
|---|---:|---:|---|
| A = B | — | — | **identical chromosomes on all 10 seeds** (`identical_to_A: true`), as proved in section 2 |
| C vs B (anti-sealing alone) | 86.5 | 0.0065 | anti-sealing **alone is worse** |
| D vs C (relay) | 1.0 | 0.00025 | relay is a clear improvement |
| E vs D (peeling) | 31.5 | 0.17 | not significant with 10 seeds; worst case and spread improve |
| E vs F (anti-sealing, with relay and peeling) | 47.0 | 0.85 | no measurable difference |
| E vs B (all quality fixes) | 93.0 | 0.0013 | significant improvement over Phase 6 decisions |

### What this shows
* **Speed [measured]:** bitmask rules 6.5× faster than Phase 6, caches another 1.8×, together **11.7×**
  (18.0 s → 1.5 s) with provably and verifiably identical results. BFS calls per run fall from 3,188 to 2,045.
  The caches cost about 0.14 MB.
* **Anti-sealing is not a win on its own.** It does remove sealed cells (1.4 → 0 per run), but skipping a goal that
  would seal a neighbour does not by itself fill that neighbour: if every reachable goal of a cube is a sealing one,
  the cube has no candidate and MAPLE stops earlier (1,102 PLACE macros instead of 1,137). The rule only imposes an
  order ("fill the inner cell first"), and something must then fill the inner cell.
* **RELAY is the main quality gain (+7.7 cubes over C).** 2,002 trial relays → 53 kept, i.e. about 5 per run, each
  followed by a PLACE.
* **PEEL adds +1.6 cubes on average** (not significant at n = 10) and makes MAPLE more reliable: the worst seed improves
  from −0.894 to −0.918, the standard deviation drops from 0.018 to 0.011. 703 trials → 5 kept peels in total.
* **With RELAY and PEEL present, anti-sealing makes no measurable difference** (E vs F, p = 0.85). F even has the best
  single run (144 cubes, f = −0.9574); E has the better worst case. **Decision [design]:** we keep it on by default,
  because it is free and removes a known failure mode, and leave the final verdict to the Phase 8 ablation
  (more seeds, and JWST, where sealing may matter more).
* **Cost per cube:** E needs 516.1 commands for 119.5 newly placed cubes = 4.32 per cube (Phase 6: 3.83). The extra
  cubes are the hard ones. Theorem 1 says one more cube is worth up to 365 commands on ISS, so this trade is very favourable.
* **Overall:** full MAPLE (E) is **5.3× faster** than Phase 6 (3.4 s vs 18.0 s) and places **5.8 more cubes** on average.
  Its *worst* seed (−0.9175) is better than Phase 6's *mean* (−0.8929).

### GRASP: sequential vs parallel (10 starts of E, seeds 0–9)

| | 1 process | 8 processes |
|---|---:|---:|
| Best start | 143 cubes, 518 commands, **f = −0.9490** | identical chromosome |
| Wall time | 35.8 s | 27.5 s (**1.3×**) |

`run_maple_multistart(workers=8)` uses a process pool; every start has its own seed, so the result is identical
(checked: `identical: true`). The speed-up is small on ISS because one start takes only about 3.4 s, while each
new Windows process must start Python, import ESA's module and load its compiled numba functions.
Parallelism only pays off when single starts are long (JWST, Enterprise). Phase 6's GRASP result was −0.942 in 180 s,
so Phase 7's GRASP is better *and* 6.5× faster.

For context: the best live leaderboard score for ISS is −0.991; our bound for a perfect assembly is −0.9948.

---

## 5. Scaling check: JWST (seed 0)

`results/phase7/JWST_BE.json`. One seed only: this shows the trend, not a statistical result (Phase 8).

| JWST, seed 0 | Phase 6 MAPLE | B (Phase 6 decisions + speed-ups) | **E (Phase 7 MAPLE)** |
|---|---:|---:|---:|
| Correct cubes (of 643; start 143) | 478 | 478 (identical solution) | **536** |
| Commands | 1,660 | 1,660 | 2,212 |
| Official fitness | −0.6621 | −0.6621 | **−0.7755** |
| Time | 852 s | **32.4 s (26×)** | 98.8 s |
| BFS calls | 47,106 | 22,627 | 67,880 |
| Macros PLACE / RELAY / EVICT / LOOKAHEAD / PEEL | 335 / – / 2 / 5 / – | 335 / 0 / 2 / 5 / 0 | 393 / 50 / 2 / 0 / 1 |
| Sealed target cells at the end | — | 2 | 0 |

**What this shows [measured].**
* The speed-up **grows with size**: 6.5–12× on ISS, **26×** on JWST, again with an identical solution. This is what the
  locality lemma predicts: a macro-move changes a fixed-size neighbourhood, so the share of cached work that stays
  valid grows as the structure gets larger.
* RELAY is used far more on JWST (50 macros vs about 5 per ISS run) and adds **58 cubes**. Anti-sealing skipped
  8,402 goals and the run ended with no sealed cell.
* JWST is still clearly harder: 107 cubes (17%) stay unplaced, against about 4% on ISS. The leaderboard best is −0.982.
  The remaining stuck states are the Phase 8 analysis target.
* With 99 s per run, a GRASP on JWST and a first Enterprise run (2.3× more cubes) are now practical. Before Phase 7
  one JWST run took 14 minutes.

---

## 6. Summary of Phase 7

| Technique | Type | Effect (ISS) | Guarantee |
|---|---|---|---|
| Bitmask move rules | speed | 6.5× | identical to ESA's check (tested on 40,000 windows) |
| Successor + PLACE caches, local invalidation | speed | 1.8× more | locality lemma; identical chromosomes (tested) |
| Anti-sealing | quality | alone −3.5 cubes; with relay/peel ±0 | O(1) per goal, no sealed cell created by PLACE/RELAY |
| RELAY | quality | +7.7 cubes | kept only if a PLACE follows; exact undo |
| PEEL | quality | +1.6 cubes, lower spread | same |
| Parallel GRASP | speed | 1.3× on ISS | identical result to sequential |

> **Shqip:** Në Fazën 7 e bëmë MAPLE rreth 12 herë më të shpejtë pa ndryshuar asnjë vendim (e vërtetuam
> matematikisht dhe e kontrolluam në çdo seed), dhe pastaj shtuam dy lëvizje të reja: RELAY (një kub i vendosur
> saktë i lëshon vendin një kubi tjetër të të njëjtit lloj) dhe PEEL (zhvendosje më të gjata për të çliruar
> zinxhirët). Mesatarisht vendosen 141.5 nga 148 kube (më parë 135.7), në 3.4 s në vend të 18 s.
> Rregulli kundër mbylljes së qelizave vetëm nuk ndihmoi; e raportojmë ndershëm dhe e testojmë sërish në Fazën 8.
