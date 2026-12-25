"""Generate fresh Fortran outputs and compare the separately imported Python solver.

Run from anywhere: python compare_fortran.py --compiler /path/to/gfortran

Two Fortran builds of the unchanged module are compared with the matching Python mode:
  real8        (-fdefault-real-8)  vs  run_gort(..., precision="double")
  default_real (as written, real*4) vs  run_gort(..., precision="single")
A third, informational row set ("default_real_vs_double") measures the pure
precision effect of comparing float64 Python with the single-precision build.
Numerical analysis and reference artifacts stay outside the solver source package.
"""

import argparse
import csv
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "gort-core/src"))
from gort import run_gort, write_input  # noqa: E402
from cases import reference_cases  # noqa: E402
import libm_emulation  # noqa: E402

HERE = Path(__file__).resolve().parent
import local_paths  # noqa: E402
FIELDS = ("height_levels", "G", "gamma", "fp", "efp", "pgap", "dpdz", "wvfm")
# build name -> (extra compiler flags, matching Python precision, rtol, atol)
BUILDS = {"real8": (["-fdefault-real-8"], "double", 1e-12, 1e-14),
          "default_real": ([], "single", 1e-5, 1e-6)}
INFO_TOL = (1e-4, 1e-5)  # precision-effect study: float64 Python vs real*4 Fortran


def read_reference(path):
    with path.open() as stream:
        count, profiles = map(int, stream.readline().split())
        G = np.array(stream.readline().split(), dtype=float)
        gamma = np.array(stream.readline().split(), dtype=float)
        data = np.loadtxt(stream, ndmin=2)
    assert data.shape == (count, 9) and len(G) == len(gamma) == profiles
    return dict(height_levels=data[:, 0], G=G, gamma=gamma, fp=data[:, 1], efp=data[:, 2],
                pgap=data[:, 3:5], dpdz=data[:, 5:7], wvfm=data[:, 7:9])


def compare_fields(computed, reference, rtol, atol):
    """Per-field statistics; exact counts are the strongest evidence."""
    rows = []
    for field in FIELDS:
        left = np.asarray(getattr(computed, field), dtype=float)
        right = reference[field]
        if left.shape != right.shape:
            rows.append(dict(field=field, n=0, exact=0, max_abs=None, bias=None, rmse=None,
                             passed=False, note=f"shape {left.shape} vs {right.shape}"))
            continue
        finite = np.isfinite(left) & np.isfinite(right)
        same_nan = np.array_equal(np.isnan(left), np.isnan(right))
        delta = left[finite] - right[finite]
        passed = same_nan and bool(np.allclose(left, right, rtol=rtol, atol=atol, equal_nan=True))
        rows.append(dict(field=field, n=int(finite.sum()), exact=int((delta == 0).sum()),
                         max_abs=float(np.max(np.abs(delta))) if delta.size else 0.0,
                         bias=float(np.mean(delta)) if delta.size else 0.0,
                         rmse=float(np.sqrt(np.mean(delta ** 2))) if delta.size else 0.0,
                         passed=passed, note="" if same_nan else "NaN pattern differs"))
    return rows


def compile_reference(compiler, build, extra, env, checks="-fcheck=all", stem="reference"):
    """checks="-fcheck=all,no-bounds" builds a fallback for the source's debug prints of
    element 10 (out of bounds for profiles with < 10 levels in combined mode)."""
    exe = build / (f"{stem}.exe" if os.name == "nt" else stem)
    flags = ["-O0", checks, "-fbacktrace"] + extra
    command = [str(compiler), *flags, str(local_paths.require_fortran()),
               str(HERE / "reference_driver.f90"), "-o", str(exe)]
    result = subprocess.run(command, cwd=build, env=env, capture_output=True, text=True)
    (build / "compile.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    result.check_returncode()
    return exe, flags


def compiler_env(compiler):
    env = dict(os.environ)
    env["PATH"] = str(Path(compiler).parent) + os.pathsep + env.get("PATH", "")
    return env


def summarize(rows, fields=FIELDS):
    return dict(checks=len(rows), checks_passed=sum(r["passed"] for r in rows),
                field_max_abs={f: max((r["max_abs"] or 0.0) for r in rows if r["field"] == f) for f in fields},
                field_exact={f: f"{sum(r['exact'] for r in rows if r['field'] == f)}/"
                                f"{sum(r['n'] for r in rows if r['field'] == f)}" for f in fields})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default=local_paths.GFORTRAN)
    parser.add_argument("--write-fixtures", action="store_true",
                        help="Refresh core regression fixtures (real8 and default_real)")
    args = parser.parse_args()
    compiler = Path(args.compiler).resolve()
    env = compiler_env(compiler)
    source = local_paths.require_fortran()
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    expected = json.loads((HERE / "reference/source_manifest.json").read_text(encoding="utf-8"))
    assert source_hash == expected["module_sha256"], "Reference source changed"
    cases = list(reference_cases())
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    version = subprocess.run([str(compiler), "--version"], env=env, check=True,
                             capture_output=True, text=True).stdout.splitlines()[0]
    all_rows, failures, fixture_manifest, summary = [], [], [], {}
    fixture_dir = PROJECT / "gort-core/tests/fixtures"
    for build_name, (extra, precision, rtol, atol) in BUILDS.items():
        build = results / build_name
        build.mkdir(exist_ok=True)
        exe, flags = compile_reference(compiler, build, extra, env)
        matched, info, emul = [], [], []
        for name, inputs, origin in cases:
            input_path, output_path = build / f"{name}.in", build / f"{name}.out"
            write_input(input_path, inputs)
            run = subprocess.run([str(exe), str(input_path), str(output_path)], cwd=build,
                                 env=env, capture_output=True, text=True, timeout=30)
            (build / f"{name}.log").write_text(run.stdout + run.stderr, encoding="utf-8")
            run.check_returncode()
            reference = read_reference(output_path)
            for row in compare_fields(run_gort(inputs, precision=precision), reference, rtol, atol):
                row = dict(comparison=build_name, python_precision=precision, case=name, **row)
                all_rows.append(row); matched.append(row)
                if not row["passed"]:
                    failures.append(f"{build_name}/{name}/{row['field']}")
            if build_name == "real8" and libm_emulation.available():
                with libm_emulation.gfortran_mingw_libm():
                    emulated = run_gort(inputs)
                for row in compare_fields(emulated, reference, rtol, atol):
                    row = dict(comparison="real8_mingw_libm", python_precision="double", case=name, **row)
                    all_rows.append(row); emul.append(row)
            if build_name == "default_real":
                for row in compare_fields(run_gort(inputs), reference, *INFO_TOL):
                    row = dict(comparison="default_real_vs_double", python_precision="double",
                               case=name, **row)
                    all_rows.append(row); info.append(row)
            if args.write_fixtures:
                sub = fixture_dir if build_name == "real8" else fixture_dir / "single"
                sub.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(sub / f"{name}.npz", **reference)
                if build_name == "real8":
                    fixture_manifest.append(dict(
                        case=name, origin=origin, inputs=[asdict(p) for p in inputs],
                        source_sha256=source_hash,
                        input_sha256=hashlib.sha256(input_path.read_bytes()).hexdigest(),
                        output_sha256=hashlib.sha256(output_path.read_bytes()).hexdigest()))
        summary[build_name] = dict(compiler=version, flags=flags, python_precision=precision,
                                   cases=len(cases), comparison_rtol=rtol, comparison_atol=atol,
                                   **summarize(matched))
        if emul:
            summary["real8_mingw_libm"] = dict(
                note="informational: double Python with msvcrt tan() as in the gfortran/MinGW runtime",
                **summarize(emul))
        if info:
            summary["default_real_vs_double"] = dict(
                note="informational precision-effect study (float64 Python vs real*4 Fortran)",
                comparison_rtol=INFO_TOL[0], comparison_atol=INFO_TOL[1], **summarize(info))
    with (results / "comparison.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(all_rows[0]))
        writer.writeheader(); writer.writerows(all_rows)
    full = dict(source_sha256=source_hash, python=sys.version.split()[0], numpy=np.__version__,
                comparisons=summary, failures=failures,
                endpoint_policy="single-profile last waveform row is undefined; NaN in both implementations")
    (results / "summary.json").write_text(json.dumps(full, indent=2), encoding="utf-8")
    if args.write_fixtures and not failures:
        (fixture_dir / "manifest.json").write_text(json.dumps(dict(
            compiler=version, flags=summary["real8"]["flags"],
            single_flags=summary["default_real"]["flags"],
            note="fixtures/*.npz: real8 build; fixtures/single/*.npz: default_real build",
            cases=fixture_manifest), indent=2), encoding="utf-8")
    print(json.dumps(full, indent=2))
    if failures:
        raise SystemExit("Reference agreement failed; inspect comparison.csv")


if __name__ == "__main__":
    main()
