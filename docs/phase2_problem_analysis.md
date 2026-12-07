# Phase 2 – Problem Deep-Dive

All numbers below come from `experiments/phase2_analysis.py` run on the official ESA data
(`results/phase2/summary.json`). Statements marked **[official]** come from ESA's code or README;
statements marked **[ours]** are our own analysis.

## 1. The move rules, verified on tiny ensembles

Each example was worked out on paper from `CubeMoveset.py` and then confirmed by the official
simulator in `tests/test_moves.py`. Pictures show the x-y plane (x to the right, y up); `M` is the
cube we move.

### Traversal (rrëshqitje) – command 1, clockwise around z

```
before            after
 M .               . M
 A B               A B
```
`M` slides from the top of `A` to the top of `B`: displacement (+1, 0, 0), one axis changes.

### Pivot (rrotullim rreth tehut) – command 0, counter-clockwise around z

```
before            after
 . M .             . . .
 . A B             M A B
```
`M` rolls over `A`'s top-left edge: displacement (−1, −1, 0), two axes change.

### Connectivity rule (lidhshmëria) – **[official]**

```
A M C      M may not move at all: without it, A and C would be disconnected.
```
The official check runs a BFS from one neighbour of `M` and tests whether every other neighbour
is reachable without passing through `M`. A cube with exactly one neighbour is always allowed.

### Collision rule (përplasja) – **[official]**

```
 C C C       ceiling
 W M .       M is trapped between floor and ceiling:
 F F F       floor     every rotation in the x-y and y-z planes would sweep through a cube.
```
Only commands 4 and 5 (rotation in the x-z plane, out of the page) remain legal.

## 2. The three scenarios at the start

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| Cubes N / types K | 148 / 3 | 643 / 6 | 1472 / 10 |
| Command budget L_max | 6,000 | 30,000 | 100,000 |
| Target cells already correct, C₀ | 22 (14.9%) | 143 (22.2%) | 336 (22.8%) |
| Cells shared by start and target (any type) | 44 | 202 | 433 |
| Cubes blocked by connectivity | 86 (58%) | 375 (58%) | 828 (56%) |
| Cubes with at least one legal move | 56 (38%) | 255 (40%) | 587 (40%) |
| Legal moves (of 6N possible) | 219 of 888 | 785 of 3,858 | 1,891 of 8,832 |
| … of which traversal / pivot | 93 / 126 | 311 / 474 | 785 / 1,106 |
| Value of one correct cube, in commands | 365 | 420 | 611 |

Figures: `results/phase2/<Problem>_initial_vs_target.png` and
`results/phase2/<Problem>_target_overlap_at_start.png`.

**Shqip:** Në fillim, mbi gjysma e kubeve (56–58%) nuk mund të lëvizin fare, sepse e mbajnë
ansamblin të lidhur (articulation points). Vetëm rreth 25% e komandave të mundshme janë të ligjshme.

## 3. A provable lower bound on the number of commands – **[ours]**

**Claim.** Any chromosome that places *every* cube correctly needs at least
⌈ A / 2 ⌉ commands, where A is the minimum total L1 (Manhattan) distance of a type-respecting
assignment of start cubes to target cells.

**Proof.**
1. Each command moves exactly one cube, either by one unit along one axis (traversal, L1 = 1)
   or by one unit along two axes (pivot, L1 = 2) **[official: `diffs` in CubeMoveset.py]**.
   So one command reduces the total remaining L1 distance by at most 2.
2. In a perfect assembly, the cubes of type t end exactly on the target cells of type t, which is a
   bijection. The distance they must travel in total is at least the cheapest such bijection.
3. The cheapest bijection is an assignment problem, solved exactly with the Hungarian algorithm
   (`scipy.optimize.linear_sum_assignment`, O(n³)) separately for each type. ∎

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| A (min total L1) | 478 | 2,139 | 4,491 |
| Lower bound on commands | **239** | **1,070** | **2,246** |
| Best fitness any perfect solution can reach | −0.99480 | −0.99490 | −0.99677 |
| Best live leaderboard score | −0.991 | −0.982 | −0.986 |

**What this means.** The bound ignores connectivity and collisions, so real solutions need more
commands. If the leaderboard leaders placed every cube (our assumption, not published), their
scores correspond to roughly 390–440 commands on ISS, about 3,670–3,880 on JWST, and about
9,400–10,100 on Enterprise. That is about 1.7×, 3.5× and 4.3× the bound. The gap widens with N,
so detours forced by connectivity and blocking get more expensive as the structure grows.

## 4. Consequences for algorithm design – **[ours]**

1. **Placement dominates.** One correct cube is worth 365–611 commands. An algorithm must
   first place cubes correctly, and only then save commands.
2. **Only generate legal moves.** About 75% of all (cube, command) pairs are illegal, and each illegal one
   still costs a command **[official]**. `src/core/moves.py` lists only legal moves, so no
   chromosome we produce ever contains an illegal move.
3. **The neighbourhood is small.** A few hundred to a few thousand legal moves per state,
   so greedy or beam search over all legal moves is feasible per step.
4. **Re-computing everything after every move is too slow for large N.** Listing all legal moves
   takes about 1.6 s on Enterprise. Thousands of steps would take hours. Collision legality is local:
   a cube only looks at a 5×5 window, so after a move only nearby cubes can change.
   Connectivity is global: one move can free or block a distant cube. Phase 7 will exploit
   the local part and handle the global part carefully.
5. **Type-aware assignment is useful.** The Hungarian assignment that gives the lower bound also
   tells us which cube should go to which target cell. This is a natural first stage for the
   algorithm we will design.

Timing note: these are single measurements on one machine. The ISS timing (0.71 s) includes
one-time numba loading in that process, so it is not comparable with the others. We will
measure runtimes properly, over repeated runs, in Phase 7.
