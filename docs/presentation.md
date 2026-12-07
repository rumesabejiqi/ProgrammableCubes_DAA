# 10-minute presentation: slides and speaker notes

Nine slides plus a live demo. The ready-made deck, with these notes as speaker notes, is
[Programmable_Cubes_presentation.pptx](Programmable_Cubes_presentation.pptx) (a title slide plus the 9 slides).
The same deck in Albanian, with Albanian speaker notes:
[Programmable_Cubes_prezantimi_shqip.pptx](Programmable_Cubes_prezantimi_shqip.pptx). Each slide names the figure to show (all in `results/`) and what to say.
Times add up to 10 minutes. Every number here comes from the phase documents.

**Before the talk:** open `results/phase9/viewer_ISS.html` and `viewer_JWST.html` in two browser tabs.
They need no internet and no Python. Optional backup:
`.\.venv\Scripts\python.exe -m src.main run --algorithm maple --problem ISS --seed 6` (about 10 s).

---

## Slide 1 – The problem (1:00)

**Show:** `results/phase9/ISS_start_result_target.png`

> ESA's Advanced Concepts Team asked: can a swarm of small cubes rebuild itself into a spacecraft? Each cube
> moves only by pivoting around an edge of a neighbour, and the whole structure must stay connected at every
> step. We get a start shape and a target shape: the ISS with 148 cubes, the James Webb telescope with 643,
> the Enterprise with 1,472. Each cube has a type and must end on a target cell of its own type.

---

## Slide 2 – The score and why it is hard (1:00)

**Show:** the score formula and the search-space numbers.

* F = 0.9·C/N + 0.1·(1 − L/L_max): mostly placement, a little brevity.
* 10^17,690 possible command sequences for ISS alone; about 219 legal moves at every step.

> We used ESA's own simulator and evaluator, unchanged, for every result. Exhaustive search is impossible:
> even a search to the minimum depth would visit about 10^559 states on ISS. We make no claim that the problem
> is NP-hard; we only show that exact search is out of reach.

---

## Slide 3 – Three results we proved (1:30)

**Show:** the three statements.

1. A cube may move ⇔ it is not an **articulation point** of the contact graph → **Tarjan**, O(N) for all cubes.
2. If only one cube moves, its legal moves form a graph on cells → **BFS** gives its exact shortest path.
3. The score equals maximising Φ = w·C − L, with w = 9·L_max/N ≈ 365 on ISS → a cube is worth placing only if its
   path is shorter than w commands.

> These three facts turn one huge search into many small exact ones. We also proved a lower bound: any perfect
> ISS assembly needs at least 239 commands (Hungarian assignment of cubes to target cells).

---

## Slide 4 – Baselines and why they fail (1:00)

**Show:** `results/phase8/figures/convergence.png`

> A random walk does nothing useful. Greedy picks the single best command each time. It stops at about 63 of
> 148 cubes, because most single commands do not change the score, so it sees a flat landscape.

---

## Slide 5 – MAPLE, our algorithm (1:30)

**Show:** the neighbourhood order PLACE → RELAY → EVICT → LOOKAHEAD → PEEL.

> MAPLE thinks in whole cube journeys, not single commands. PLACE moves a cube along its BFS-shortest path
> to a free cell of its type. When nothing can be placed, it escalates to a bigger move: RELAY lets a placed
> cube make room for another, EVICT removes wrong cubes, LOOKAHEAD and PEEL clear blockers. This is
> variable neighbourhood descent; GRASP restarts add randomness. We proved that it always terminates, that C
> never decreases, and that every command it outputs is legal. Caches with a proved locality rule made it 12×
> faster with byte-identical results.

---

## Slide 6 – Live demo (1:00)

**Show:** `viewer_ISS.html`, press Play at 60 commands/s, then jump to the end.

> This replays our best ISS solution command by command. It was checked against ESA's simulator before it was
> drawn. At the end: 148 of 148 cubes correct, 526 commands, fitness −0.9886.

If time allows, switch to `viewer_JWST.html`, colour mode "status": the orange cells are the ones left empty.
`results/phase11/figures/viewer_JWST.html` shows the Phase 11 solution of the same problem.

---

## Slide 7 – Results (1:30)

**Show:** `results/phase8/figures/compare_final_fitness.png` and this table.

| Mean fitness | Random walk | Greedy | MAPLE |
|---|---:|---:|---:|
| ISS (30 seeds) | −0.013 | −0.307 | **−0.938** |
| JWST (10 seeds) | −0.006 | −0.238 | **−0.769** |
| Enterprise (3 seeds) | −0.004 | −0.133 | **−0.870** |

> MAPLE beats greedy in every single run (Mann–Whitney p = 3·10⁻¹¹ on ISS). Best ISS solution: all 148 cubes,
> −0.9886, only 0.0024 from the best leaderboard score. Run time grows about like N² in practice. These are the
> Phase 8 numbers; the next slide shows the improvement.

---

## Slide 8 – Phase 11: fill the shape from the inside out (1:00)

**Show:** `results/phase11/figures/JWST_phase8_vs_phase11.png` (the deck shows layers z = 2–3 of it).

| Mean fitness, seeds not used for tuning | MAPLE (Phase 8) | MAPLE + inside-out (Phase 11) |
|---|---:|---:|
| ISS (30 seeds) | −0.938 | **−0.957** (p < 0.001) |
| JWST (6 seeds) | −0.772 | **−0.885** (+57 cubes per run, A12 = 1.00) |
| Enterprise (3 seeds, no limit) | −0.877 | **−0.903** (3 of 3 better; too few runs for a test) |

> We acted on that picture. Every target cell gets a depth: its distance from the surface of the shape, found
> with BFS. Among the cells a cube can reach within three commands of the nearest one, it now takes the
> deepest. Nothing else changes, so all proofs still hold, and with the option off it is exactly the old
> algorithm: we kept both versions, and all 41 baseline runs are byte-identical to Phase 8. Best JWST solution:
> 597 of 643 cubes, −0.8951, re-checked with ESA's code. Details: [Phase 11](phase11_fill_order.md).

---

## Slide 9 – Limits and what we learned (0:30)

**Show:** `results/phase11/figures/JWST_result_layers.png`

> No optimality guarantee. Even after Phase 11 we place at best 597 of 643 cubes on JWST. What is left is
> mostly chains of misplaced cubes: each one holds the structure together, so none of them may move. Moving
> whole chains, end first, would be the next step. Main lesson: proving a few structural facts about the
> problem (Tarjan, exact BFS, Φ), and then looking closely at the results, gave the jumps from greedy to
> MAPLE and from MAPLE to the inside-out order.

---

## Likely questions

| Question | Short answer |
|---|---|
| Is MAPLE optimal? | No. It is a heuristic. We compare against a proved lower bound and the leaderboard. |
| What is its complexity? | At most 3N macro-moves. Worst case O(N⁴) in theory; measured exponent about 1.96. |
| Why not a genetic algorithm? | Each command depends on all earlier ones, so crossover makes later commands illegal. |
| Why not A*? | No good admissible heuristic: the best one (assignment) costs O(N³) per node and is weak. |
| How do you know the results are correct? | ESA's own evaluator scored every result; the best three were re-checked in a fresh process with ESA's code only. |
| Did you change ESA's code? | No. It is an unmodified git submodule. |
| Did you tune on the test data? | The Phase 11 setting was chosen on JWST seeds 0–3 only. All Phase 11 comparisons use other seeds (ISS was never used for tuning). |
| Why keep the old version? | To show the gain is real: with the option off the code gives byte-identical Phase 8 results, so both versions are compared under the same rules. |
| Why is Enterprise limited to 900 s? | Time budget for 3 problems × 3 algorithms × several seeds; one uncut run reached 1,350 cubes in 863 s. |
