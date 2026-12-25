"""Randomized stress comparison: Python solver vs freshly compiled, unchanged Fortran.

Run from anywhere:  python random_cases.py --compiler /path/to/gfortran [--n 300] [--seed 20261224]

Complements the hand-picked cases in cases.py. Inputs are drawn over a broad valid
domain (1-4 profiles, all PFTs, zenith 0-75 deg, crowns truncated or not, fractional
tops, mixed grids, ~3% zero tree density) and rounded to float32-representable
values, so both Fortran builds read exactly the numbers Python uses.
Each build is compared with the matching Python precision (real8 <-> double,
default_real <-> single). Combined profiles share one zenith angle.
Outputs: results/random_cases/ (cases.json, Fortran outputs, comparison.csv, summary.json).
"""

import argparse
import csv
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
import local_paths  # noqa: E402
sys.path.insert(0, str(HERE.parents[1] / "gort-core/src"))
from gort import GortInput, run_gort, write_input  # noqa: E402
from compare_fortran import (BUILDS, FIELDS, compare_fields, compile_reference,  # noqa: E402
                             compiler_env, read_reference, summarize)
import libm_emulation  # noqa: E402

OUT = HERE / "results/random_cases"


def f32(x):
    return float(np.float32(x))


def random_profile(rng, zenith):
    h1 = rng.uniform(0.5, 30.0)
    return GortInput(
        dens_tree=f32(rng.uniform(0.0, 0.2) if rng.random() > 0.03 else 0.0),
        dens_foliage=f32(rng.uniform(0.05, 3.0)),
        h1=f32(h1),
        h2=f32(h1 + rng.uniform(0.1, 20.0)),
        dz=f32(rng.choice([0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.5, 1.0])),
        horz_radius=f32(rng.uniform(0.3, 8.0)),
        vert_radius=f32(rng.uniform(0.3, 8.0)),
        zenith=zenith,
        rhol=f32(rng.uniform(0.05, 0.6)),
        taul=f32(rng.uniform(0.0, 0.5)),
        rhos=f32(rng.uniform(0.05, 0.6)),
        pft=int(rng.integers(1, 17)),
    )


def random_cases(n, seed):
    rng = np.random.default_rng(seed)
    for k in range(n):
        n_profiles = int(rng.choice([1, 1, 2, 3, 4]))
        zenith = 0.0 if rng.random() < 0.3 else f32(rng.uniform(0.0, 75.0))
        yield f"random_{k:04d}", [random_profile(rng, zenith) for _ in range(n_profiles)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler", default=local_paths.GFORTRAN)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261224)
    args = ap.parse_args()
    compiler = Path(args.compiler).resolve()
    env = compiler_env(compiler)
    source_hash = hashlib.sha256(local_paths.require_fortran().read_bytes()).hexdigest()
    manifest = json.loads((HERE / "reference/source_manifest.json").read_text(encoding="utf-8"))
    assert source_hash == manifest["module_sha256"], "Reference source changed"

    cases = list(random_cases(args.n, args.seed))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cases.json").write_text(json.dumps(
        {name: [asdict(p) for p in inputs] for name, inputs in cases}, indent=1), encoding="utf-8")
    rows, summary = [], {}
    for build_name, (extra, precision, rtol, atol) in BUILDS.items():
        build = OUT / build_name
        build.mkdir(exist_ok=True)
        exe, flags = compile_reference(compiler, build, extra, env)  # compiled once per build
        fallback = None
        failures, matched, debug_print_bounds, emul = [], [], [], []
        for name, inputs in cases:
            inp, out = build / f"{name}.in", build / f"{name}.out"
            write_input(inp, inputs)
            run = subprocess.run([str(exe), str(inp), str(out)], cwd=build, env=env,
                                 capture_output=True, text=True, timeout=120)
            (build / f"{name}.log").write_text(run.stdout + run.stderr, encoding="utf-8")
            note = ""
            if run.returncode and "Index '10' of dimension 1" in run.stdout + run.stderr:
                # Legacy debug print of element 10; rerun with only bounds checking disabled.
                if fallback is None:
                    fallback, _ = compile_reference(compiler, build, extra, env,
                                                    checks="-fcheck=all,no-bounds", stem="reference_nobounds")
                debug_print_bounds.append(name)
                note = "Fortran debug print reads fp(10) out of bounds; compared using -fcheck=all,no-bounds"
                run = subprocess.run([str(fallback), str(inp), str(out)], cwd=build, env=env,
                                     capture_output=True, text=True, timeout=120)
                (build / f"{name}.nobounds.log").write_text(run.stdout + run.stderr, encoding="utf-8")
            if run.returncode:
                failures.append(f"{name}: Fortran exit {run.returncode}")
                continue
            reference = read_reference(out)
            if build_name == "real8" and libm_emulation.available():
                with libm_emulation.gfortran_mingw_libm():
                    emulated = run_gort(inputs)
                for row in compare_fields(emulated, reference, rtol, atol):
                    row = dict(comparison="real8_mingw_libm", python_precision="double", case=name,
                               profiles=len(inputs), **row)
                    rows.append(row); emul.append(row)
            for row in compare_fields(run_gort(inputs, precision=precision), reference, rtol, atol):
                row = dict(comparison=build_name, python_precision=precision, case=name,
                           profiles=len(inputs), **row)
                if note:
                    row["note"] = (row["note"] + "; " if row["note"] else "") + note
                rows.append(row); matched.append(row)
                if not row["passed"]:
                    failures.append(f"{name}/{row['field']} {row['note']}")
        summary[build_name] = dict(flags=flags, python_precision=precision, rtol=rtol, atol=atol,
                                   cases=len(cases), failures=failures,
                                   fortran_debug_print_out_of_bounds=debug_print_bounds,
                                   **summarize(matched))
        if emul:
            summary["real8_mingw_libm"] = dict(
                note="informational: double Python with msvcrt tan() as in the gfortran/MinGW runtime",
                **summarize(emul))
    with (OUT / "comparison.csv").open("w", newline="", encoding="utf-8") as s:
        w = csv.DictWriter(s, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    version = subprocess.run([str(compiler), "--version"], capture_output=True, text=True,
                             env=env).stdout.splitlines()[0]
    full = dict(seed=args.seed, n=args.n, compiler=version, source_sha256=source_hash,
                python=sys.version.split()[0], numpy=np.__version__,
                profile_count_histogram={k: sum(len(i) == k for _, i in cases) for k in range(1, 5)},
                **summary)
    (OUT / "summary.json").write_text(json.dumps(full, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in full.items()}, indent=2)[:6000])
    if any(summary[b].get("failures") for b in summary):
        raise SystemExit("Agreement failed; inspect results/random_cases/comparison.csv")


if __name__ == "__main__":
    main()
