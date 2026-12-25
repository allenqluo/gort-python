"""Check the unchanged original main program and its six-column text outputs.

Builds the original program twice: real8 (-fdefault-real-8, compared with Python
precision="double") and as written (default real, compared with precision="single";
this is how a plain historical build behaves). Besides a numeric tolerance, each
value is formatted like the program's F10.6 output and compared as text, so a
pass means Python reproduces the file's characters, not just its numbers.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
import local_paths  # noqa: E402
sys.path.insert(0, str(PROJECT / "gort-core/src"))
from gort import run_gort, write_input  # noqa: E402
from cases import reference_cases  # noqa: E402
from compare_fortran import compiler_env  # noqa: E402

BUILDS = {"real8": (["-fdefault-real-8"], "double"), "default_real": ([], "single")}
TOLERANCE = 5.1e-7  # half of the last printed digit of F10.6, plus margin


def read_legacy(path):
    lines = path.read_text().splitlines()
    count = int(lines[0].split()[0])
    body = lines[-count:]
    values = np.array([[float(v) for v in line.split()] for line in body])
    if values.shape != (count, 6):
        raise ValueError(f"Unexpected legacy output shape: {values.shape}")
    text = [[line[k:k + 10] for k in range(0, 60, 10)] for line in body]
    return values, text


def python_columns(result):
    return np.column_stack((result.height_levels, result.fp, result.efp, result.pgap[:, 0],
                            result.dpdz[:, 0], result.wvfm[:, 0])).astype(float)


def f10_6(value):
    return f"{value:10.6f}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default=local_paths.GFORTRAN)
    args = parser.parse_args()
    compiler = Path(args.compiler).resolve()
    env = compiler_env(compiler)
    summary = dict(absolute_tolerance=TOLERANCE,
                   reason="Original F10.6 text output rounds to six decimal places", builds={})
    all_ok = True
    for build_name, (extra, precision) in BUILDS.items():
        build = HERE / "results/original_driver" / build_name
        build.mkdir(parents=True, exist_ok=True)
        exe = build / "original.exe"
        command = [str(compiler), "-O0", "-fcheck=all", *extra,
                   str(local_paths.require_fortran()), str(local_paths.require_fortran(local_paths.ORIGINAL_DRIVER)),
                   "-o", str(exe)]
        compiled = subprocess.run(command, cwd=build, env=env, capture_output=True, text=True)
        (build / "compile.log").write_text(compiled.stdout + compiled.stderr, encoding="utf-8")
        compiled.check_returncode()
        rows, skipped = [], []
        for name, inputs, _ in reference_cases():
            if len(inputs) > 2:
                skipped.append(dict(case=name, reason="Original driver header format supports at most two profiles"))
                continue
            case = build / name
            case.mkdir(exist_ok=True)
            write_input(case / "gort.in", inputs)
            run = subprocess.run([str(exe)], cwd=case, env=env, capture_output=True, text=True, timeout=30)
            (case / "run.log").write_text(run.stdout + run.stderr, encoding="utf-8")
            run.check_returncode()
            original, text = read_legacy(case / "gort.out")
            result = run_gort(inputs, precision=precision)
            python = python_columns(result)
            mask = np.ones(python.shape, dtype=bool)
            mask[~result.waveform_defined, 5] = False  # uninitialised memory in the original
            shape_ok = python.shape == original.shape
            passed = shape_ok and np.allclose(python[mask], original[mask], rtol=0, atol=TOLERANCE)
            text_equal = sum(f10_6(python[i, j]) == text[i][j]
                             for i in range(len(text)) for j in range(6) if mask[i, j]) if shape_ok else 0
            rows.append(dict(case=name, passed=bool(passed),
                             max_abs=float(np.max(np.abs(python[mask] - original[mask]))) if shape_ok else None,
                             text_identical=int(text_equal), text_compared=int(mask.sum()),
                             excluded_undefined_values=int((~mask).sum())))
            all_ok &= bool(passed)
        summary["builds"][build_name] = dict(
            flags=command[1:3 + len(extra)], python_precision=precision, cases=len(rows),
            passed=sum(r["passed"] for r in rows),
            text_identical=f"{sum(r['text_identical'] for r in rows)}/{sum(r['text_compared'] for r in rows)}",
            skipped=skipped, comparisons=rows)
    (HERE / "results/legacy_driver_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({b: {k: v for k, v in s.items() if k != "comparisons"}
                      for b, s in summary["builds"].items()}, indent=2))
    if not all_ok:
        raise SystemExit("Original-driver agreement failed")


if __name__ == "__main__":
    main()
