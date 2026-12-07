# Phase 6 – MAPLE: Implementation and First Results

Labels: **[proved]**, **[verified]** (unit test against ESA's simulator), **[measured]**, **[design]**.
All results: `results/phase6/` (ISS, seeds 0–9, Python 3.12.10, one Windows laptop).
Every solution was re-scored by ESA's evaluator; a mismatch would have stopped the run.

---

## 1. Where each part of the design lives

| Design element (Phase 5) | Code |
|---|---|
| Detachable cubes in O(N) (Tarjan) | `src/core/graph.py` → `detachable_mask` |
| Exact single-cube paths (Lemma 2) | `src/core/path_planner.py` → `goal_search` (BFS collecting all goals within *nearest + slack*) |
| PLACE / EVICT / LOOKAHEAD neighbourhoods, VND order | `src/algorithms/maple.py` → `MapleConstruction` |
| Enclosure-aware goal choice (MRV) | `score = path length − λ · occupied neighbours / 6` |
| Restricted candidate list (GRASP) | `rcl_size = k`, uniform choice with the seed |
| Freezing placed cubes (tabu) | `MapleConstruction.frozen` |
| LOOKAHEAD with real undo | `AssemblyState.undo_last` (opposite command; error if P2 ever failed) |
| Merge consecutive moves of one cube | `src/optimization/postprocess.py` → `merge_same_cube_runs` |
| GRASP multi-start | `run_maple_multistart` |
| Validation by ESA's evaluator | `src/algorithms/base.py` → `finalize` |

Defaults [design]: k = 3, slack = 1, λ = 1.0, W = 30 lookahead trials, lookahead depth 2,
BFS cap 5,000 expansions. Tuning these is Phase 7 work.

### Safety checks built into the code
* Every command of a macro is executed by ESA's simulator. If it is rejected, or the cube lands somewhere
  other than planned, MAPLE raises `Lemma 2 violated` instead of continuing. **It never happened.**
* Undo checks that the cube really returned. Merging replays the whole new sequence and checks every step.

### Tests (`tests/test_maple.py`, all passing)
Undo restores the exact state. Merging shortens a random detour and ends in the identical state.
MAPLE is reproducible per seed. C never decreases. k = 1 is deterministic (independent of the seed).
200 commands of MAPLE already beat greedy's best.

---

## 2. Results on ISS

| Metric | Random walk | Greedy | **MAPLE (k = 3)** | MAPLE deterministic (k = 1) |
|---|---:|---:|---:|---:|
| Runs | 10 | 10 | 10 | 1 |
| **Best fitness** | −0.0289 | −0.3459 | **−0.9420** | −0.8951 |
| **Mean fitness** | −0.0112 | −0.3206 | **−0.8929** | — |
| **Worst fitness** | 0.0000 | −0.2434 | **−0.8567** | — |
| Std. deviation | 0.0093 | 0.0328 | 0.0229 | — |
| Correct cubes, mean / best (of 148) | 23.5 / 26 | 62.8 / 66 | **135.7 / 142** | 136 |
| Commands L, mean | 33.5 | 146.4 | 435.9 | 444 |
| Time per run, mean | 2.3 s | 5.9 s | 18.0 s | 19.0 s |
| Peak Python memory (seed 0) | 2.33 MB | 0.38 MB | 0.52 MB | — |
| Valid (ESA evaluator) | 10/10 | 10/10 | 10/10 | 1/1 |

**GRASP (best of the 10 starts):** 142/148 cubes, 477 commands, **f = −0.9420**,
180 s in total for the 10 starts (run one after another).

For context: the best live leaderboard score is −0.991. Our proven bound for a perfect
assembly is −0.9948 (Phase 2).

Chart: `results/phase6/ISS_convergence.png`. MAPLE's curves rise about twice as steeply as greedy's
and keep going after greedy stops.

### Hypotheses from Phase 5

| | Hypothesis | Status |
|---|---|---|
| H1 | MAPLE places significantly more cubes than greedy | **Supported.** All 10 MAPLE runs beat all 10 greedy runs (worst MAPLE −0.857 vs best greedy −0.346). Exact two-sided Mann–Whitney U = 0, **p = 1.1 × 10⁻⁵** |
| H2 | Commands per placed cube ≈ measured path lengths (3–5) | **Supported.** 435.9 commands / 113.7 newly placed cubes = **3.83** commands per cube |
| H3 | GRASP restarts beat a single deterministic run | **Indicative only.** Best of 10 starts −0.942 vs deterministic −0.895. One GRASP run is not a sample, so Phase 8 repeats it |
| H4 | EVICT and LOOKAHEAD each contribute | **Open.** They are rarely used: 0.4 evictions and 2.4 lookahead macros per run on average (vs 113.7 PLACE). Phase 8 will measure their effect by switching them off |

Commands spent per neighbourhood (mean over 10 runs): PLACE 113.7 macros, EVICT 0.4, LOOKAHEAD 2.4.

---

## 3. Why MAPLE stops – diagnosis of the final state

`experiments/phase6_diagnose.py` (`results/phase6/ISS_stuck_diagnosis.json`), seeds 0–4:

| Seed | C | Unfilled target cells | … occupied by wrong type | … empty | … **sealed** (all 6 faces occupied) | Misplaced: articulation point | Misplaced: detachable but no path |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 134 | 14 | 5 | 9 | 2 | 9 | 5 |
| 1 | 133 | 15 | 5 | 10 | 1 | 9 | 6 |
| 2 | 136 | 12 | 3 | 9 | 1 | 7 | 5 |
| 3 | 137 | 11 | 2 | 9 | 2 | 7 | 4 |
| 4 | 137 | 11 | 2 | 9 | 1 | 7 | 4 |

Four mechanisms, each with a targeted remedy for Phase 7 **[design]**:

1. **Sealed cells (1–2 per run).** The enclosure risk from Phase 5 is real: a free target cell
   becomes completely surrounded. **[proved + verified]** For every one of ESA's 48 move patterns,
   some face neighbour of the destination (other than the cube's start) must be empty
   (`test_entering_a_cell_needs_another_free_face`). So no cube can enter a sealed cell while its
   six neighbours stay in place. When those neighbours are frozen correct cubes, that is forever.
   → **Anti-sealing rule:** never fill a goal if that would leave a neighbouring empty target cell
   with all six faces occupied. This is an O(1) check per goal.
2. **Misplaced cubes that are articulation points (7–9).** The leftover cubes outside the target
   form small chains. The inner cubes of a chain hold it together and cannot detach.
   → **Chain peeling:** relocate the chain's leaf cubes even when that gives no immediate gain,
   so the bridges become leaves.
3. **Detachable cubes with no path (4–6).** Every free cell of their type is unreachable for them,
   but a *correct* cube of the same type next to it might reach it.
   → **Relay move**, using interchangeability: correct cube j (type t) moves into the hard
   cell, and misplaced cube i (type t) takes j's old cell. C rises by 1 at the cost of unfreezing j once.
4. **Wrong-type cubes on target cells (2–5)** that are also articulation points or have no path.
   EVICT only works on detachable cubes. → Covered by 2 and 3.

> **Shqip:** MAPLE vendos mesatarisht 136 nga 148 kube (greedy vetëm 63). Ndalon sepse
> (1) disa qeliza mbyllen plotësisht nga kubet përreth, (2) kubet e mbetur formojnë zinxhirë
> ku kubet e mesit nuk mund të shkëputen, dhe (3) disa kube nuk kanë rrugë te qeliza e lirë.
> Për secilin shkak kemi një zgjidhje konkrete për Fazën 7.

---

## 4. Cost profile (where the time goes)

* About 116 iterations per run, each re-running Tarjan and one BFS **per movable misplaced cube**.
  That is about 3,200 BFS calls per run (`candidate_evaluations`).
* Most candidates do not change between iterations: a macro only touches the cells near its path.
  Re-planning everything is the main waste. → **Phase 7: cache BFS results and invalidate them locally.**
* The final official re-scoring is O(N² + L·N²) (Phase 3). Merging adds one replay.

## 5. Scaling check: JWST (one run, seed 0)

`results/phase6/solutions/JWST_maple_seed0.json`, 20-minute limit (not reached):

| | JWST, MAPLE seed 0 |
|---|---:|
| Correct cubes | 478 / 643 (start: 143) |
| Commands | 1,660 (4.96 per placed cube) |
| Official fitness | **−0.6621** (leaderboard best −0.982) |
| Stop reason | no candidate |
| Time | 852 s (14.2 min) |
| BFS calls | 47,106 |
| Macros: PLACE / EVICT / LOOKAHEAD | 335 / 2 / 5 |

**What this shows [measured].**
* **Quality drops with size:** 26% of the JWST cubes stay unplaced, against about 8% on ISS. The stuck
  mechanisms of section 3 matter more on a larger structure. The Phase 7 remedies
  (anti-sealing, chain peeling, relay moves) are therefore essential, not optional.
* **Runtime grows quickly:** 852 s for one construction, against 18 s on ISS, for 4.3× more cubes.
  That is about 47× the time. Each iteration re-plans every movable cube (about 137 BFS calls per iteration).
  Caching with local invalidation is the first Phase 7 task. Enterprise (2.3× larger again) is not
  practical before that.
* This is a single run (one seed). It shows the trend, not a statistical result.
