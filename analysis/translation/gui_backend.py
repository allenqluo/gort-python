"""Back end of the comparison GUI: run the unchanged Fortran and the Python solver on
the same inputs and compare them. No GUI code here, so it can be tested headlessly.

Fortran executables are compiled once per build and cached under
results/gui_runs/_build/<build>/ (rebuilt when the source, driver or flags change).
Each comparison writes its gort.in / Fortran output / logs to results/gui_runs/<timestamp>/.
"""

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "gort-core/src"))
from gort import GortInput, read_input, run_gort, write_input  # noqa: E402
from compare_fortran import BUILDS, FIELDS, compare_fields, compiler_env, read_reference  # noqa: E402
from compare_legacy_driver import python_columns, read_legacy, f10_6  # noqa: E402
import libm_emulation  # noqa: E402

RUNS = HERE / "results/gui_runs"
import local_paths  # noqa: E402
SOURCE = local_paths.FORTRAN_SOURCE
DRIVER = HERE / "reference_driver.f90"
DEFAULT_COMPILER = local_paths.GFORTRAN
INPUT_FIELDS = ("dens_tree", "dens_foliage", "h1", "h2", "dz", "horz_radius", "vert_radius",
                "zenith", "rhol", "taul", "rhos", "pft")
# Real multi-cohort TEAK inputs (copied from Tree Segmentation/Gort/Gort.in/2024_11_13; their stored
# Fortran outputs from Gort.out/2024_11_13a are next to them and are reproduced exactly by Python).
EXAMPLES = {
    "TEAK_013: 2 cohorts, 45 m (Gort_100)": HERE / "reference/examples/TEAK_013.in",
    "TEAK_010: 2 cohorts, 39 m (Gort_100)": HERE / "reference/examples/TEAK_010.in",
    "TEAK_019: 3 cohorts, 37 m (Gort_100)": HERE / "reference/examples/TEAK_019.in",
    "TEAK_043: 2 cohorts, 11 m (Gort_400)": HERE / "reference/examples/TEAK_043.in",
    # HARV: Fa rebuilt (no Fortran .out on this PC), see reconstruct_harv_inputs.py
    "HARV_016: 4 cohorts (Gort_100, Fa rebuilt)": HERE / "reference/harv_reconstructed/Gort_100/HARV_016.in",
    "HARV_045: 4 cohorts (Gort_400, Fa rebuilt)": HERE / "reference/harv_reconstructed/Gort_400/HARV_045.in",
    "HARV_037: 3 cohorts (Gort_400, Fa rebuilt)": HERE / "reference/harv_reconstructed/Gort_400/HARV_037.in",
    "redwood single layer (gort_python/gort.in)": HERE / "reference/gort_python_sample.in",
    "two profiles (gort_model/gort.in)": HERE / "reference/two_profiles_sample.in",
}
DEFAULT_EXAMPLE = "TEAK_013: 2 cohorts, 45 m (Gort_100)"


@dataclass
class Comparison:
    build: str
    precision: str
    python: object
    fortran: dict
    rows: list
    workdir: Path
    note: str = ""
    emulated: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def passed(self):
        return all(r["passed"] for r in self.rows)

    def summary_lines(self):
        title = f"{self.build} Fortran vs Python {self.precision}" + (" (+MinGW tan)" if self.emulated else "")
        lines = [title + ("  PASS" if self.passed else "  FAIL")]
        for r in self.rows:
            exact = f"{r['exact']}/{r['n']}"
            mx = "shape mismatch" if r["max_abs"] is None else f"{r['max_abs']:.2e}"
            lines.append(f"  {r['field']:14s} exact {exact:>13s}  max|diff| {mx}")
        if self.note:
            lines.append("  note: " + self.note)
        return lines


def profiles_from_rows(rows):
    """rows: list of 12-item sequences (strings or numbers) -> validated GortInput list."""
    profiles = []
    for k, row in enumerate(rows, 1):
        if len(row) != 12:
            raise ValueError(f"profile {k}: expected 12 values, got {len(row)}")
        try:
            values = [float(v) for v in row[:11]] + [int(float(row[11]))]
        except ValueError as exc:
            raise ValueError(f"profile {k}: {exc}") from None
        p = GortInput(*values)
        try:
            p.validate()
        except ValueError as exc:
            raise ValueError(f"profile {k}: {exc}") from None
        profiles.append(p)
    if not profiles:
        raise ValueError("enter at least one profile")
    if len({p.zenith for p in profiles}) > 1:
        raise ValueError("all profiles must share one zenith angle")
    return profiles


def load_profiles(path):
    return read_input(path)


def ensure_executable(compiler, build, log=print, checks="-fcheck=all"):
    """Compile the validation driver + unchanged module once; reuse while unchanged."""
    extra = BUILDS[build][0]
    flags = ["-O0", checks, "-fbacktrace", *extra]
    local_paths.require_fortran(SOURCE)
    key = hashlib.sha256(SOURCE.read_bytes() + DRIVER.read_bytes() + " ".join(flags).encode()
                         + str(compiler).encode()).hexdigest()[:16]
    folder = RUNS / "_build" / build
    folder.mkdir(parents=True, exist_ok=True)
    stem = "reference" if checks == "-fcheck=all" else "reference_nobounds"
    exe = folder / (f"{stem}.exe" if os.name == "nt" else stem)
    stamp = folder / f"{stem}.key"
    if exe.exists() and stamp.exists() and stamp.read_text() == key:
        return exe
    if not Path(compiler).exists():
        raise FileNotFoundError(f"Fortran compiler not found: {compiler}")
    log(f"compiling {build} Fortran reference ({' '.join(flags)}) ...")
    cmd = [str(compiler), *flags, str(SOURCE), str(DRIVER), "-o", str(exe)]
    result = subprocess.run(cmd, cwd=folder, env=compiler_env(compiler), capture_output=True, text=True)
    (folder / f"{stem}_compile.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"compilation failed:\n{result.stderr[-2000:]}")
    stamp.write_text(key)
    return exe


def new_workdir():
    path = RUNS / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_fortran(profiles, build, compiler, workdir, log=print):
    exe = ensure_executable(compiler, build, log)
    inp, out = workdir / "gort.in", workdir / f"fortran_{build}.out"
    write_input(inp, profiles)
    env = compiler_env(compiler)
    run = subprocess.run([str(exe), str(inp), str(out)], cwd=workdir, env=env,
                         capture_output=True, text=True, timeout=300)
    (workdir / f"fortran_{build}.log").write_text(run.stdout + run.stderr, encoding="utf-8")
    note = ""
    if run.returncode and "Index '10' of dimension 1" in run.stdout + run.stderr:
        note = ("the Fortran's debug print of fp(10) is out of bounds for a profile with < 10 levels; "
                "rerun with -fcheck=all,no-bounds (prints only, results unaffected)")
        log("note: " + note)
        exe = ensure_executable(compiler, build, log, checks="-fcheck=all,no-bounds")
        run = subprocess.run([str(exe), str(inp), str(out)], cwd=workdir, env=env,
                             capture_output=True, text=True, timeout=300)
        (workdir / f"fortran_{build}_nobounds.log").write_text(run.stdout + run.stderr, encoding="utf-8")
    if run.returncode:
        tail = (run.stdout + run.stderr)[-1500:]
        raise RuntimeError(f"Fortran ({build}) exited with code {run.returncode}:\n{tail}")
    return read_reference(out), note


def fortran_available(compiler=DEFAULT_COMPILER):
    """(True, "") if the Fortran source and gfortran are present, else (False, reason for the user)."""
    import shutil
    if not SOURCE.exists():
        return False, (f"the Fortran source is not installed (expected {SOURCE}). Set \"fortran_dir\" in "
                       "analysis/translation/local_config.json")
    if not (Path(compiler).exists() or shutil.which(str(compiler))):
        return False, f"gfortran not found ({compiler}). Set the gfortran: box or \"gfortran\" in local_config.json"
    return True, ""


def run_python_only(profiles, precisions):
    """Python results only, {precision: GortResult}, for when the Fortran is unavailable."""
    return {p: run_gort(profiles, precision=p) for p in precisions}


def compare(profiles, build="real8", compiler=DEFAULT_COMPILER, emulate_mingw=False, workdir=None, log=print):
    """Run one Fortran build and the matching Python precision; return a Comparison."""
    extra, precision, rtol, atol = BUILDS[build]
    workdir = workdir or new_workdir()
    fortran, note = run_fortran(profiles, build, compiler, workdir, log)
    emulated = bool(emulate_mingw and build == "real8" and libm_emulation.available())
    if emulated:
        with libm_emulation.gfortran_mingw_libm():
            python = run_gort(profiles, precision=precision)
    else:
        python = run_gort(profiles, precision=precision)
    rows = compare_fields(python, fortran, rtol, atol)
    result = Comparison(build, precision, python, fortran, rows, workdir, note, emulated)
    (workdir / f"comparison_{build}.json").write_text(json.dumps(dict(
        build=build, python_precision=precision, emulated_mingw_tan=emulated, rtol=rtol, atol=atol,
        passed=result.passed, note=note, rows=rows), indent=2), encoding="utf-8")
    return result


def find_paired_input(out_path):
    """Locate and verify the input of an existing output (same rules as historical_outputs.py).

    Returns (input_path, profiles, note); profiles is None when no verified input exists.
    """
    import historical_outputs as hist
    parsed = hist.parse_output(Path(out_path))
    return hist.find_input(Path(out_path), parsed)


def compare_legacy_output(profiles, path):
    """Compare an existing six-column gort.out (original program) with Python.

    Tries double, single and single + glibc expf (the Linux maths library of the
    historical executable); reports how many printed numbers Python reproduces
    character for character.
    """
    from contextlib import nullcontext
    values, text = read_legacy(Path(path))
    report = {}
    variants = {"double": ("double", nullcontext), "single": ("single", nullcontext),
                "single + glibc expf": ("single", lambda: libm_emulation.linux_glibc_libm(fma=True))}
    for label, (precision, context) in variants.items():
        with context():
            result = run_gort(profiles, precision=precision)
        precision = label
        python = python_columns(result)
        if python.shape != values.shape:
            report[precision] = dict(shape=f"Python {python.shape} vs file {values.shape}", identical=0, compared=0,
                                     max_abs=None, result=result)
            continue
        mask = np.ones(python.shape, dtype=bool)
        mask[~result.waveform_defined, 5] = False
        identical = sum(f10_6(python[i, j]) == text[i][j] for i in range(len(text)) for j in range(6) if mask[i, j])
        report[precision] = dict(identical=int(identical), compared=int(mask.sum()),
                                 max_abs=float(np.max(np.abs(python[mask] - values[mask]))), result=result)
    return values, report
