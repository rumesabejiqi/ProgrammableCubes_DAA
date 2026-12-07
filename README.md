# Programmable Cubes – Intelligent Optimization of Modular Spacecraft Assembly

University project for **Design and Analysis of Algorithms**, built on ESA's
[SpOC 3: Programmable Cubes](https://optimize.esa.int/challenge/spoc-3-programmable-cubes/About)
challenge (GECCO 2024 Space Optimisation Competition).

Hundreds of small cubes must rebuild themselves into a spacecraft shape (ISS, James Webb Space Telescope,
USS Enterprise). They move only by pivoting around a neighbour, and the structure must stay connected at
every step. The goal: as many cubes in the right place as possible, with as few commands as possible.
All scoring uses **ESA's official simulator and evaluator, unmodified**.

![ISS: start, MAPLE result, target](results/phase9/ISS_start_result_target.png)

## Results

**MAPLE** (Macro-move Assembly with Path planning, Lookahead and Eviction) is the algorithm designed in
this project. Instead of choosing single commands, it plans whole cube journeys with exact shortest paths.
It comes in two versions, both kept with their own runs, submissions and figures:

* **MAPLE (Phase 8)**: the version evaluated in Phase 8.
* **MAPLE + inside-out fill order (Phase 11)**: the same algorithm, but each cube fills the *deepest* free
  cell it can reach first. One option, `depth_weight`; with it off, the algorithm is exactly the Phase 8 one.

### Phase 8: MAPLE against the baselines

| Mean ESA fitness (lower is better) | Random walk | Greedy | **MAPLE** |
|---|---:|---:|---:|
| ISS (30 seeds) | −0.013 | −0.307 | **−0.938** |
| JWST (10 seeds) | −0.006 | −0.238 | **−0.769** |
| Enterprise (3 seeds, 900 s limit) | −0.004 | −0.133 | **−0.870** |

### Phase 11: inside-out fill order

Measured on seeds that were **not** used to choose the setting (p: Mann–Whitney U with Holm correction;
A12: chance that a Phase 11 run beats a Phase 8 run). The Phase 8 column here is the Phase 8 algorithm re-run on
the same seeds; its runs are byte-identical to the stored Phase 8 runs (Enterprise without the 900 s limit).

| Mean ESA fitness (lower is better) | MAPLE (Phase 8) | **MAPLE + inside-out (Phase 11)** | Extra correct cubes per run | Test |
|---|---:|---:|---:|---|
| ISS (seeds 0–29) | −0.938 | **−0.957** | +2.4 | p < 0.001, A12 = 0.81 |
| JWST (seeds 4–9) | −0.772 | **−0.885** | **+57** | p = 0.01, A12 = 1.00 |
| Enterprise (seeds 0–2, no time limit) | −0.877 | **−0.903** | +30 | 3 of 3 better; too few runs for a test (p = 0.10) |

![JWST: Phase 8 vs Phase 11, layer by layer](results/phase11/figures/JWST_phase8_vs_phase11.png)

### Best solutions

Re-checked in ESA's submission format with ESA's code only:

| Problem | Phase 8: correct cubes, commands, fitness | Phase 11: correct cubes, commands, fitness | Bound for any perfect assembly | Best live leaderboard |
|---|---:|---:|---:|---:|
| ISS | **148 / 148**, 526, **−0.9886** | 148 / 148, 553, −0.9880 | −0.9948 | −0.991 |
| JWST | 543 / 643, 2,295, −0.7891 | **597 / 643**, 2,707, **−0.8951** | −0.9949 | −0.982 |
| Enterprise | 1,350 / 1,472, 5,545, −0.8846 | **1,375 / 1,472**, 5,828, **−0.9062** | −0.9968 | −0.986 |

These solutions were not submitted to the leaderboard. No optimality is claimed. Full statistics are in
[docs/phase8_experimental_evaluation.md](docs/phase8_experimental_evaluation.md) and
[docs/phase11_fill_order.md](docs/phase11_fill_order.md). Submission files: `results/phase8/submissions/`
and `results/phase11/submissions/`.

![ISS assembly by MAPLE](results/phase9/ISS_assembly.gif)

**Interactive 3D replay:** download and open [`results/phase9/viewer_ISS.html`](results/phase9/viewer_ISS.html)
(also `viewer_JWST.html`, `viewer_Enterprise.html`; Phase 11 versions in `results/phase11/figures/`) in any browser. It works offline: play, step, rotate,
and colour by cube type or by status against the target.

## How MAPLE works

1. **Which cubes may move?** A cube may detach exactly when it is not an articulation point of the contact
   graph, so Tarjan's algorithm finds all of them in O(N). *(proved)*
2. **Where can one cube go?** If only one detachable cube moves, its legal moves form a graph on cells.
   BFS finds its exact shortest command sequence. *(proved)*
3. **Is it worth it?** ESA's score is equivalent to maximising Φ = w·C − L with w = 9·L_max/N. One correct
   cube is worth 365 commands on ISS, so a placement pays off only if its path is shorter than that. *(proved)*
4. **Schedule.** Variable neighbourhood descent PLACE → RELAY → EVICT → LOOKAHEAD → PEEL: escalate to a
   bigger move only when the smaller ones find nothing. GRASP restarts add diversity.
5. **Speed.** Caches with proved local invalidation make it about 12× faster with byte-identical results.
6. **Fill order (Phase 11).** Each target cell gets its depth inside the shape (BFS from the surface). Among
   the goals a cube can reach within 3 commands of its nearest one, it takes the deepest. Only the choice
   changes, so every proof above still holds. *(proved)*

Worst case O(N⁴) in theory, about N^1.96 measured. Details and proofs:
[docs/phase10_algorithm_analysis.md](docs/phase10_algorithm_analysis.md).

## Setup (Windows, PowerShell)

ESA's code is a git submodule in `external/SpOC3`.

```powershell
git clone --recurse-submodules https://github.com/rumesabejiqi/ProgrammableCubes_DAA.git
cd ProgrammableCubes_DAA
py install 3.12
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If you cloned without `--recurse-submodules`, run `git submodule update --init --depth 1`.
On Linux or macOS use `python3.12 -m venv .venv` and `.venv/bin/python` instead.

## Quick start

```powershell
.\.venv\Scripts\python.exe -m src.main smoke --problem ISS
.\.venv\Scripts\python.exe -m src.main run --algorithm maple --problem ISS --seed 6
.\.venv\Scripts\python.exe -m src.main run --algorithm maple_inside_out --problem JWST --seed 5
.\.venv\Scripts\python.exe -m pytest -q
```

`run` prints C, L and ESA's fitness, and can save the solution with `--out solution.json`.
Algorithms: `random_walk`, `greedy`, `maple` (Phase 8), `maple_inside_out` (Phase 11). Problems: `ISS`, `JWST`, `Enterprise`.

## Reproducing every result

| Phase | Topic | Command | Notes |
|---|---|---|---|
| 2 | Problem analysis, lower bound | `python -m experiments.phase2_analysis` | [phase2](docs/phase2_problem_analysis.md) |
| 3 | Formal model, search space | `python -m experiments.phase3_search_space` | [phase3](docs/phase3_formal_model.md) |
| 4 | Baselines | `python -m experiments.phase4_baselines --problem ISS --seeds 10` | [phase4](docs/phase4_baselines.md) |
| 5 | MAPLE design, feasibility | `python -m experiments.phase5_feasibility` | [phase5](docs/phase5_algorithm_design.md) |
| 6 | MAPLE implementation | `python -m experiments.phase6_maple --problem ISS --seeds 10` | [phase6](docs/phase6_maple_implementation.md) |
| 7 | Optimization | `python -m experiments.phase7_optimization --problem ISS --seeds 10` | [phase7](docs/phase7_optimization.md) |
| 8 | Experimental evaluation | see below | [phase8](docs/phase8_experimental_evaluation.md) |
| 9 | Visualization | `python -m experiments.phase9_visualize --gif ISS JWST` | [phase9](docs/phase9_visualization.md) |
| 10 | Algorithm analysis, presentation | (documents) | [phase10](docs/phase10_algorithm_analysis.md), [talk](docs/presentation.md), [slides](docs/Programmable_Cubes_presentation.pptx), [slides (shqip)](docs/Programmable_Cubes_prezantimi_shqip.pptx) |
| 11 | Improved MAPLE: inside-out fill order | see [phase11](docs/phase11_fill_order.md) (about 2 hours) | [phase11](docs/phase11_fill_order.md) |

`python` here means `.\.venv\Scripts\python.exe`. Phase 8 takes several hours in total on a 4-core laptop:

```powershell
.\.venv\Scripts\python.exe -m experiments.phase8_evaluation run --experiment compare --problem ISS --seeds 30
.\.venv\Scripts\python.exe -m experiments.phase8_evaluation run --experiment ablation --problem ISS --seeds 30 --workers 4
.\.venv\Scripts\python.exe -m experiments.phase8_evaluation run --experiment sensitivity --problem ISS --seeds 30 --workers 4
.\.venv\Scripts\python.exe -m experiments.phase8_evaluation report
.\.venv\Scripts\python.exe -m experiments.phase8_revalidate
```

The raw runs are stored in `results/`, so reports and figures can be regenerated without re-running the
algorithms. All algorithms are deterministic for a given seed; run times depend on the machine.

## Project layout

```
external/SpOC3/          ESA's official code and data (git submodule, GPL-3.0, not modified)
src/core/                adapter to ESA's evaluator, chromosome format, legal moves, Tarjan, single-cube BFS planner
src/algorithms/          random_walk.py, greedy.py, maple.py
src/optimization/        safe post-processing (remove wasted commands, cut at the best prefix)
src/evaluation/          metrics: correct cubes, assignment lower bound
src/visualization/       3D views, replay checked against ESA, GIF animation, HTML viewer
src/main.py              command-line entry point (smoke, run)
experiments/             one reproducible script per phase
results/phase*/          stored runs, tables, figures, submission files
docs/                    one document per phase, with proofs and an Albanian summary
tests/                   unit tests; most check our code against ESA's
```

## Testing

`pytest` runs 58 tests (5 of them for the Phase 11 option). Most compare our code with ESA's own functions: legal moves, connectivity
(Tarjan vs ESA's BFS), move patterns (bitmask vs ESA on 20,000 windows), cached vs fresh results, and
replays vs ESA's final positions and fitness.

## Attribution and license

* The simulator, fitness function, move rules and datasets are by the **ESA Advanced Concepts Team**, from
  [esa/SpOC3](https://github.com/esa/SpOC3), licensed under GPL-3.0. They are included unmodified as a
  git submodule. Cube colours in the figures are ESA's.
* M. Bannach et al., *The Space Optimization Competition: Third Edition*, GECCO '24 Companion,
  pp. 21–22, 2024. [doi:10.1145/3638530.3664048](https://doi.org/10.1145/3638530.3664048)
* This project's code imports ESA's GPL-3.0 code and is therefore released under the
  **GNU General Public License v3.0** ([LICENSE](LICENSE)).
* The algorithms, proofs, experiments and visualizations in `src/`, `experiments/`, `docs/` and `results/`
  are this project's own work and are not endorsed by ESA.
