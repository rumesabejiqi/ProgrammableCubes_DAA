"""Independent check of the submission files, using ONLY ESA's code (none of our adapter).

    .\\.venv\\Scripts\\python.exe -m experiments.phase8_revalidate
    (add --dir results/phase11/submissions to check the Phase 11 files)

For every results/phase8/submissions/<problem>.json (ESA's submission format from
Tutorial 4) this script, in a fresh process:
  1. checks the decision vector length against udp.get_nix() (= 2 * max_cmds + 1),
  2. checks every entry against udp.get_bounds(),
  3. checks that a -1 (end marker) occurs at an even index (a cube-ID slot),
  4. computes udp.fitness(x) with ESA's simulator and compares it with the stored value.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CHALLENGE = ROOT / "external" / "SpOC3" / "Challenge 3 Programmable Cubes"
SUBMISSIONS = ROOT / "results" / "phase8" / "submissions"


def check(path: Path) -> dict:
    entry = json.loads(path.read_text(encoding="utf-8"))[0]
    meta = json.loads((path.with_suffix(".meta.json")).read_text(encoding="utf-8"))
    x = np.array(entry["decisionVector"], dtype=np.int64)
    from programmable_cubes_UDP import programmable_cubes_UDP  # noqa: PLC0415  (ESA's module)

    udp = programmable_cubes_UDP(meta["problem"])
    lb, ub = (np.array(b) for b in udp.get_bounds())
    ends = np.flatnonzero(x[0::2] == -1)
    result = {
        "problem": meta["problem"],
        "length_ok": len(x) == udp.get_nix(),
        "bounds_ok": bool(np.all(x >= lb) and np.all(x <= ub)),
        "end_marker_ok": len(ends) > 0,
        "commands": int(ends[0]) if len(ends) else None,
    }
    fitness = float(udp.fitness(x)[0])
    result["official_fitness"] = fitness
    result["stored_fitness"] = meta["official_fitness"]
    result["fitness_matches"] = abs(fitness - meta["official_fitness"]) <= 1e-12
    result["ok"] = all(result[k] for k in ("length_ok", "bounds_ok", "end_marker_ok", "fitness_matches"))
    return result


def main() -> None:
    import argparse  # noqa: PLC0415

    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(SUBMISSIONS),
                    help="folder with <problem>.json and <problem>.meta.json (default: results/phase8/submissions)")
    folder = Path(ap.parse_args().dir)
    if not folder.is_absolute():
        folder = ROOT / folder
    files = sorted(p for p in folder.glob("*.json") if p.stem in ("ISS", "JWST", "Enterprise"))
    if not files:
        sys.exit("no submission files found; run the Phase 8 report first")
    sys.path.insert(0, str(CHALLENGE))
    os.chdir(CHALLENGE)  # ESA's UDP reads its data with relative paths
    results = [check(p) for p in files]
    for r in results:
        print(json.dumps(r))
    (folder / "revalidation.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    if not all(r["ok"] for r in results):
        sys.exit("REVALIDATION FAILED")
    print(f"all {len(results)} submission files valid")


if __name__ == "__main__":
    main()
