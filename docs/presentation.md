# 12-minute presentation: slides and speaker notes

Eleven slides plus a live demo. The ready-made deck, with these notes as speaker notes, is
[Programmable_Cubes_presentation.pptx](Programmable_Cubes_presentation.pptx) (a title slide plus the 11 slides).
The same deck in Albanian, with Albanian speaker notes:
[Programmable_Cubes_prezantimi_shqip.pptx](Programmable_Cubes_prezantimi_shqip.pptx). Each slide names the figure to show (all in `results/`) and what to say.
Times add up to about 12 minutes. Every number here comes from the phase documents.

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
> −0.9886, only 0.006 from the best fitness any perfect assembly can reach. Run time grows about like N² in practice. These are the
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

## Slide 9 – Phase 12: never close the last way in (1:15)

**Show:** layers z = 2–3 of `results/phase11/figures/JWST_result_layers.png` (top) and
`results/phase12/figures/JWST_result_layers.png` (bottom).

| Mean fitness, seeds not used for tuning | Phase 11 | Phase 12 |
|---|---:|---:|
| ISS (30 seeds) | −0.957 | **−0.981** (+3.2 cubes per run, p < 0.001) |
| JWST (12 held-out seeds) | −0.876 | **−0.929** (+27.5 cubes per run, 12 of 12 better) |
| Enterprise (3 seeds) | −0.903 | **−0.972** (+83 cubes per run, 3 of 3 better; too few runs for a test) |

> Why were the last cubes missing? We proved a small lemma about ESA's move rules: a cube can move into an empty
> cell h only if, for two perpendicular sides a and b, the cells h+a, h+b and h+a+b are free. We checked it on all
> 48 move patterns. After Phase 11, 32 of the 39 empty JWST cells had lost every such pair. Phase 12 first builds
> with a rule that never takes the last pair away from an empty cell, then without it. Then an endgame tries moves
> of several cubes at once, keeps one only if it adds a correct cube and improves the score, and otherwise undoes it
> exactly. The score never gets worse and the process stops (proved). With the new rule off, the construction is
> byte-identical to Phase 11. Details: [Phase 12](phase12_endgame.md).

---

## Slide 10 – Best solutions (0:30)

| Problem | Correct cubes | Commands | ESA fitness | Found by |
|---|---:|---:|---:|---|
| ISS | 148 / 148 | 526 | −0.98856 | Phase 8 |
| JWST | 624 / 643 | 3,119 | −0.94714 | Phase 12 |
| Enterprise | 1,458 / 1,472 | 6,967 | −0.97765 | Phase 12 |

> All re-checked in ESA's submission format with ESA's own code. JWST went from 543 to 597 to 624 cubes,
> Enterprise from 1,350 to 1,375 to 1,458. Every phase is kept with its own code, runs and submissions.

---

## Slide 11 – Limits and what we learned (0:30)

**Show:** `results/phase12/figures/JWST_result_layers.png`

> No optimality guarantee. After Phase 12 we place at best 624 of 643 cubes on JWST and 1,458 of 1,472 on
> Enterprise. The holes that are left sit in pockets that only open if many correct cubes move at once; our moves
> change one cube or a few. Planning groups of cubes together would be the next step. Main lesson: proving a few
> structural facts about the problem (Tarjan, exact BFS, Φ, the entry-pair lemma), and then looking closely at the
> results, gave every jump: from greedy to MAPLE, to the inside-out order, and to the entry-pair rule.

---

## Likely questions

| Question | Short answer |
|---|---|
| Is MAPLE optimal? | No. It is a heuristic. We compare against a proved lower bound. |
| What is its complexity? | At most 3N macro-moves. Worst case O(N⁴) in theory; measured exponent about 1.96. |
| Why not a genetic algorithm? | Each command depends on all earlier ones, so crossover makes later commands illegal. |
| Why not A*? | No good admissible heuristic: the best one (assignment) costs O(N³) per node and is weak. |
| How do you know the results are correct? | ESA's own evaluator scored every result; the best three were re-checked in a fresh process with ESA's code only. |
| Did you change ESA's code? | No. It is an unmodified git submodule. |
| Did you tune on the test data? | The Phase 11 setting was chosen on JWST seeds 0–3, the Phase 12 settings on JWST seeds 0–7. All comparisons use other seeds (ISS and Enterprise were never used for tuning). |
| Why keep the old version? | To show the gain is real: with the option off the code gives byte-identical Phase 8 results, so both versions are compared under the same rules. |
| Why is Enterprise limited to 900 s? | Time budget for 3 problems × 3 algorithms × several seeds; one uncut run reached 1,350 cubes in 863 s. |
