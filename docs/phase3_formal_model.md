# Phase 3 – Formal Mathematical Model

Labels used throughout:
**[official]** = taken from ESA's code or README (`external/SpOC3`).
**[proved]** = proved here.
**[verified]** = checked by a unit test on the official simulator (not a proof).
**[design]** = our own decision for the algorithms, not part of the challenge.

---

## 0. Notation

| Symbol | Meaning | ISS / JWST / Enterprise |
|---|---|---|
| N | number of cubes | 148 / 643 / 1472 |
| K | number of cube types | 3 / 6 / 10 |
| n_t | number of cubes of type t | e.g. ISS: 66, 22, 60 |
| L_max | command budget | 6,000 / 30,000 / 100,000 |
| τ(i) | type of cube i (fixed) | `Initial_Cube_Types.npy` |
| p_i ∈ ℤ³ | position of cube i | |
| α = 0.1, β = 0.9 | fitness weights **[official]** | |
| F₀ | fitness offset **[official]** | 0.2338 / 0.3002 / 0.3054 |

---

## 1. State

**Definition 1 (state).** A state is a vector of cube positions
S = (p₀, p₁, …, p_{N−1}) ∈ (ℤ³)^N.

**Definition 2 (face graph).** G(S) has one vertex per cube and an edge {i, j} whenever
‖p_i − p_j‖₁ = 1, i.e. the cubes share a face. The official code tests Euclidean distance = 1,
which is the same thing on the integer lattice **[official]**.

**Definition 3 (valid state).** S is valid if
1. no two cubes share a cell: p_i ≠ p_j for i ≠ j, and
2. G(S) is connected.

The initial state S₀ (`Initial_Config.npy`) is valid **[verified, Phase 2]**.

**Target.** The target is a set of cells T ⊂ ℤ³ with |T| = N and a required type θ(c) for each
cell c ∈ T (`Target_Config.npy`, `Target_Cube_Types.npy`). Let T_t = {c ∈ T : θ(c) = t}.
For every type, |T_t| = n_t **[verified, Phase 1]**.

Cubes of the same type are interchangeable **[official]**: only the *set* of positions of each type
matters for the score, not which cube is where.

> **Shqip:** Gjendja është lista e pozicioneve të të gjithë kubeve. Ajo është e vlefshme nëse dy kube
> nuk zënë të njëjtën qelizë dhe të gjithë kubet janë të lidhur me njëri-tjetrin përmes faqeve.

---

## 2. Actions and transition function

**Definition 4 (action).** An action is a pair a = (i, m) with i ∈ {0, …, N−1} and m ∈ {0, …, 5}.
axis(m) = ⌊m/2⌋ (0 = around z, 1 = around x, 2 = around y), dir(m) = m mod 2 (0 = ccw, 1 = cw)
**[official]**.

**Definition 5 (detachability).** Cube i is detachable in S if it has exactly one neighbour, or if all
its neighbours are still connected to each other in G(S) − i **[official: `check_connectivity_of_cubes`]**.

**Lemma 1 [proved].** If G(S) is connected, then i is detachable ⇔ G(S) − i is connected,
or deg(i) = 1.

*Proof.* (⇐) is immediate. (⇒) Take any cube v ≠ i. A shortest path from v to i in G(S)
reaches i through one of its neighbours u, and the part of the path before u avoids i. So every v
is connected to some neighbour of i in G(S) − i. If all neighbours are in one component, so is
every v. ∎
*(The official check is also tested against an independent graph check on every ISS cube.
**[verified]**, P4 in `tests/test_model_properties.py`.)*

**Definition 6 (local window).** For the plane normal to axis(m), take the 24 cells around p_i in a
5 × 5 square, centre excluded. The occupancy vector o ∈ {0,1}²⁴ marks which of them are occupied
**[official: `scan_surrounding`]**.

**Definition 7 (move patterns).** For each direction d there is an ordered list of 8 patterns. Each
pattern k specifies cells that must be occupied (Occ_k), cells that must be empty (Emp_k) and a
displacement δ_k. Four patterns per direction are straight (‖δ‖₁ = 1, "traversal"); four are
diagonal (‖δ‖₁ = 2, "pivot") **[official: `CubeMoveset.py`]**.

**Definition 8 (legality and transition).**
a = (i, m) is legal in S ⇔ i is detachable and some pattern k of direction dir(m) has
o[Occ_k] all 1 and o[Emp_k] all 0. The first such k in the official order is used.

  T(S, a) = S with p_i replaced by p_i + δ_k   if a is legal,
  T(S, a) = S                                  otherwise (no-op).

**An illegal action is not rejected. It is skipped, but it still counts as a command [official].**

### Properties of the transition function

| | Property | Status |
|---|---|---|
| P1 | A legal action maps a valid state to a valid state | **[verified]** on 550 random legal moves (400 ISS, 150 JWST); the unit test replays the first 200 ISS moves. The README says this is by design **[official]** |
| P2 | Reversibility: if (i, m) moves cube i from p to p′, then (i, m ⊕ 1) moves it back from p′ to p | Connectivity part **[proved]**: G − i is the same graph before and after. Pattern part **[verified]** on the same 550 moves, with no counter-example. The code comment claims all moves are reversible **[official]** |
| P3 | Each legal action changes exactly one position by ‖δ‖₁ ∈ {1, 2} | **[proved]** from the displacement table in `CubeMoveset.py` |
| P4 | Lemma 1 | **[proved]** and **[verified]** |

**Consequence of P2.** The state graph, with valid states as nodes and legal actions as edges, is
*undirected*. Any move can be undone with exactly one command. Search algorithms can therefore
backtrack, and a move immediately followed by its reverse is pure waste (see Theorem 3).

> **Shqip:** Një komandë është (kubi, komanda 0–5). Ajo është e ligjshme vetëm nëse kubi mund të
> shkëputet pa e ndarë ansamblin dhe nëse rruga e rrotullimit është e lirë. Komanda e paligjshme
> nuk bën asgjë, por numërohet. Çdo lëvizje mund të kthehet mbrapsht me komandën e kundërt.

---

## 3. Decision variables

**Official encoding [official].**
x ∈ ({−1, …, N−1} × {0, …, 5})^{L_max} × {−1}, a vector of 2·L_max + 1 integers:

  x = [c₁, m₁, c₂, m₂, …, −1].

Evaluation stops at the first −1. The number of commands is L(x) = ⌊(index of first −1)/2⌋.

**Equivalent form [proved].** x is fully described by the action sequence
A = (a₁, …, a_L), with L ≤ L_max. The evaluator performs the rollout

  S_k = T(S_{k−1}, a_k), k = 1, …, L, and the final state is S_L.

Our code works with A and converts it to x only at the end (`src/core/chromosome.py`).

---

## 4. Objective function

**Correct cubes [official].**

  C(S) = Σ_t | T_t ∩ { p_i : τ(i) = t } |

That is, the number of target cells occupied by a cube of the required type.

**Official fitness [official].**

  F(x) = β · C(S_L)/N + α · (1 − L(x)/L_max),  f(x) = −(F(x) − F₀)/(1 − F₀).

f is minimised. f(empty chromosome) = 0, the theoretical best is −1, and the worst is
F₀/(1 − F₀).

**Theorem 1 (equivalent integer-like objective) [proved].** Let w = 9 · L_max / N and
Φ(x) = w · C(S_L) − L(x). Then

  F = (0.1 / L_max) · Φ + 0.1, so f = −[(0.1/L_max)/(1 − F₀)] · Φ − (0.1 − F₀)/(1 − F₀).

f is a strictly decreasing affine function of Φ, so **minimising f ⇔ maximising Φ**.

*Proof.* 0.9·C/N + 0.1 − 0.1·L/L_max = (0.1/L_max)(9·L_max·C/N − L) + 0.1. ∎
**[verified]** P5 on 150 random (C, L) pairs.

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| w (commands one correct cube is worth) | 364.86 | 419.91 | 611.41 |

Φ is easier to reason about: **each correct cube earns w points, each command costs 1 point.**

---

## 5. The two objectives and how the evaluator balances them

The task has two goals: maximise C (placement) and minimise L (commands). The official evaluator
does not treat them as a true multi-objective problem. It **combines them with a fixed weighted
sum**, which is Φ. In multi-objective terms:

* A solution x **Pareto-dominates** y if C(x) ≥ C(y) and L(x) ≤ L(y), with at least one strict.
* The weighted sum always selects a Pareto-optimal point, but only one of the *supported* points
  (the points on the convex hull of the front).

**Theorem 2 (not lexicographic) [proved].** Placing one more cube improves the score only if it
costs fewer than w extra commands. *Proof.* ΔΦ = w·ΔC − ΔL > 0 with ΔC = 1 ⇔ ΔL < w. ∎
For example, on ISS a cube that needs 400 extra commands to place should be left unplaced.
Since w < L_max, this can actually happen.

**Theorem 3 (three safe improvements).** For any action sequence A:
1. **[proved]** Deleting an illegal action never changes the final state and raises Φ by 1.
   (*Careful:* deleting it is safe because an illegal action is a no-op. The later actions see the
   same state.)
2. **[conditional on P2]** Deleting a pair (i, m), (i, m ⊕ 1) that are consecutive *and* both
   legal returns the same final state and raises Φ by 2. In practice we keep this safe by checking
   that the cube really returned to its old cell before deleting the pair.
3. **[proved]** Truncating A at the best prefix k* = argmax_k Φ(A₁..A_k) never lowers Φ.

These give a cheap, always-safe **post-processing** step for any algorithm **[design]**.

> **Shqip:** Dy qëllime (sa më shumë kube të sakta dhe sa më pak komanda) bashkohen në një
> numër të vetëm: Φ = w·C − L. Një kub i saktë vlen w komanda (ISS: ~365). Prandaj nuk ia vlen
> të vendosim një kub që kushton më shumë se w komanda shtesë.

---

## 6. Constraints (summary)

| Constraint | Type | How it is enforced |
|---|---|---|
| Cells are not shared; ensemble stays connected | hard | the simulator turns violating actions into no-ops **[official]** |
| No collision while rotating; cube must dock on arrival | hard | move patterns (Def. 7) **[official]** |
| L(x) ≤ L_max | hard | chromosome length (bounds) **[official]** |
| Cube index in [0, N−1], command in [0, 5], ends with −1 | format | `OfficialEvaluator.validate` |
| Only legal actions in our sequences | **[design]** | we only generate actions from `legal_moves` |

---

## 7. Search space

Sizes computed by `experiments/phase3_search_space.py` (`results/phase3/search_space.json`):

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| Possible chromosomes, Σ_{L ≤ L_max} (6N)^L | 10^17,690 | 10^107,591 | 10^394,606 |
| Ways to place the types on the target shape alone, N!/∏ n_t! | 10^62.7 | 10^237.8 | 10^404.1 |
| … of which score C = N | 1 | 1 | 1 |
| Legal actions at the start (branching factor b) | 219 | 785 | 1,891 |
| Lower bound on commands, d (Phase 2) | 239 | 1,070 | 2,246 |
| Tree nodes for exhaustive search to depth d, ≈ b^d | 10^559 | 10^3,098 | 10^7,359 |

**Conclusion.** Exhaustive search (BFS/DFS over action sequences) is impossible on all three
problems, even for ISS. Exact optimisation is out of reach. We need **heuristic and metaheuristic**
methods that exploit the problem structure.

We do not know of a hardness proof (e.g. NP-hardness) for this exact variant. Related literature
studies reconfiguration by pivoting modules (Sung et al. 2015; Akitaya et al. 2021, both cited in
ESA's README). We therefore make **no complexity-class claim**. We argue intractability only from the
size of the search space above.

---

## 8. Complexity of the official evaluator (from reading the code)

Parameters: N cubes, L commands, s = size of a cube's "surrounding" list. s ≤ 178, the number
of lattice cells at distance < 3.5, so s = O(1).

| Operation | Official function | Worst case | Why |
|---|---|---|---|
| Build ensemble | `reset` | O(N²) | distance from every cube to every cube |
| Detachability check | `check_connectivity_of_cubes` | O(N²) | BFS; each "x not in queue" scans a list, O(N). Exits early once all neighbours are found |
| Collision/pattern check | `scan_surrounding`, `check_if_move_is_valid` | O(s) = O(1) | 24-cell window, 16 fixed patterns |
| Update after a move | `get_surrounding_cubes`, `update_ensemble` | O(N + s²) = O(N) | distances to all cubes, local list updates |
| One command, total | `apply_single_update_step` | O(N²) | dominated by the connectivity BFS |
| Score | `fitness_function` | O(Σ_t n_t²) ⊆ O(N²) | Python list membership per type |
| **Evaluate a chromosome** | `udp.fitness` | **O(N² + L·N²)** | |

Best case for one command: an illegal command on a cube whose neighbours are found
immediately. The BFS stops after a few steps, so the cost is O(1) plus O(N) only if the move is applied.
These are worst-case bounds from the code structure. Measured runtimes come in Phase 7.

**Design consequence [design].** One full evaluation of an Enterprise chromosome with
L ≈ 10⁴ commands is expensive. Inside the search we will **never re-evaluate from scratch**.
We apply moves incrementally on one simulator and keep C up to date with a counter: each move
changes the contribution of one cube only, so the update is O(1) with a hash set. The official
`udp.fitness` is called only to confirm final results.

---

## 9. Termination criteria

**Official [official].** Evaluation stops at the first −1 or after L_max commands.

**Our algorithms [design]** stop when the first of these happens:
1. C = N (everything placed). Then only shortening the sequence can help.
2. The command budget L_max is reached.
3. No legal action, or no sequence of actions within the search horizon, improves Φ.
4. A wall-clock or evaluation limit is reached (needed for fair experimental comparisons).

---

## 10. The problem in one sentence

**Find an action sequence A, with |A| ≤ L_max, through an implicit undirected graph of valid
cube configurations, starting from S₀, that maximises Φ(A) = w · C(S_|A|) − |A|.**

> **Shqip, në një fjali:** Kërkojmë një varg komandash të ligjshme që, duke filluar nga forma
> fillestare, vendos sa më shumë kube në vendin e duhur sipas tipit, duke përdorur sa më pak
> komanda, ku çdo kub i saktë vlen w komanda.

---

## References

* ESA Advanced Concepts Team, *SpOC3 repository*, https://github.com/esa/SpOC3 (GPL-3.0).
* M. Bannach et al., *The Space Optimization Competition: Third Edition*, GECCO '24 Companion,
  pp. 21–22, 2024. doi:10.1145/3638530.3664048
* C. Sung, J. Bern, J. Romanishin, D. Rus, *Reconfiguration planning for pivoting cube modular
  robots*, IEEE ICRA 2015. doi:10.1109/ICRA.2015.7139451
* H. A. Akitaya, E. M. Arkin, M. Damian et al., *Universal Reconfiguration of Facet-Connected Modular Robots by Pivots:
  The O(1) Musketeers*, Algorithmica 83, 2021. doi:10.1007/s00453-020-00784-6
