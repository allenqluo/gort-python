"""Run the Fortran and Python GORT on every .in file in a folder (recursively) and count identical values.

    python check_input_folder.py "<folder with .in files>" [--builds default_real real8] [--out results/folder_check.csv]

default_real Fortran is compared with Python precision="single" (must be identical); real8 with "double"
(identical except rare last-bit differences from the Fortran runtime's exp/tan, see VERIFICATION_LOG.md).
Needs the Fortran source and gfortran (local_config.json).
"""
import argparse
import csv
from pathlib import Path

import numpy as np

import gui_backend as gb

FIELDS = ("fp", "efp", "pgap", "dpdz", "wvfm")


def check(path, build):
    comp = gb.compare(gb.load_profiles(path), build, log=lambda s: None)
    total = same = 0
    worst = 0.0
    for f in FIELDS:
        py = np.asarray(getattr(comp.python, f), dtype=float)
        fo = np.asarray(comp.fortran[f], dtype=float)
        ok = np.isfinite(py) & np.isfinite(fo)
        d = np.abs(py[ok] - fo[ok])
        total += d.size; same += int((d == 0).sum())
        if d.size:
            worst = max(worst, float(d.max()))
    return total, same, worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--builds", nargs="+", default=["default_real", "real8"])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    files = sorted(a.folder.rglob("*.in"))
    rows = []
    for p in files:
        row = {"input": str(p.relative_to(a.folder)), "cohorts": len(gb.load_profiles(p))}
        for b in a.builds:
            n, s, w = check(p, b)
            row.update({f"{b}_values": n, f"{b}_identical": s, f"{b}_max_abs_diff": w})
        rows.append(row)
        print("  ".join(f"{k}={v}" for k, v in row.items()))
    for b in a.builds:
        n = sum(r[f"{b}_values"] for r in rows); s = sum(r[f"{b}_identical"] for r in rows)
        w = max(r[f"{b}_max_abs_diff"] for r in rows)
        print(f"TOTAL {b} Fortran vs Python {'single' if b == 'default_real' else 'double'}: "
              f"{s}/{n} identical, max |diff| {w:.1e}  ({len(rows)} inputs)")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        print("saved", a.out)


if __name__ == "__main__":
    main()
