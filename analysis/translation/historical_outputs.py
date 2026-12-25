"""Compare Allen's EXISTING (historical) Fortran GORT outputs with the Python solver.

Run:  python historical_outputs.py [--roots DIR ...]

Read-only scan of the legacy folders (default: Desktop .../Lidar Simulation and
.../Tree Segmentation). For every *.out written by the original main program:
  1. find its input: same folder/same stem, gort.in next to gort.out, or the mirrored
     input tree (OrigGORTOutput -> OrigGORTInput, Gort.out -> Gort.in, date folders
     with a trailing letter such as 2024_11_13a -> 2024_11_13);
  2. verify the pairing from the output header (level count, dz, G per profile and the
     "GORT input" echo of dens_tree, dens_foliage, radii, h1, h2). A file whose header
     does not match is reported as "header mismatch" and is NOT a translation result;
  3. run Python (single and double precision) and compare every printed number as text
     (the original program prints F10.6) and numerically.
Outputs: results/historical/files.csv, summary.json; figures/historical/*.png
(one page of waveform overlays per folder, plus summary.png).
No legacy file is modified.
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "gort-core/src"))
from contextlib import nullcontext  # noqa: E402
from gort import read_input, run_gort  # noqa: E402
import libm_emulation  # noqa: E402

import local_paths  # noqa: E402
DEFAULT_ROOTS = local_paths.LEGACY_ROOTS  # "legacy_roots" in local_config.json
OUT = HERE / "results/historical"
FIG = HERE / "figures/historical"
MIRROR = {"origgortoutput": "OrigGORTInput", "gort.out": "Gort.in"}
# Extra candidates (always confirmed against the output header before use):
# TEAK_GORT/Output -> TEAK_GORT/Input; scenario folder origLD30th was saved as origFD30th.
RENAMED = {"output": "Input", "origld30th": "origFD30th"}
ROUND = 5.1e-7  # F10.6 rounding
COLUMNS = ("height", "fp", "efp", "pgap", "dpdz", "wvfm")


# ---------------------------------------------------------------- parsing
def parse_output(path):
    """Original-driver output: header (count/dz, G, optional GORT input echo, gamma) + rows."""
    lines = path.read_text(errors="replace").splitlines()
    first = lines[0].split()
    count, dz = int(first[0]), float(first[1]) if len(first) > 1 else None
    body = lines[-count:]
    header = lines[1:len(lines) - count]
    labels = defaultdict(list)
    current = None
    for line in header:
        m = re.match(r"\s*(G:|GORT input:?|gamma:)(.*)$", line)
        if m:
            current = {"G:": "G", "gamma:": "gamma"}.get(m.group(1), "echo")
            rest = m.group(2)
        else:
            rest = line
        if current:
            labels[current] += [float(v) for v in re.findall(r"-?\d+\.\d+|-?\d+", rest)]
    width = len(body[0]) // 10 if body and len(body[0]) % 10 == 0 else None
    values, text = [], []
    for line in body:
        values.append([float(v) if "*" not in v else np.nan for v in line.split()])
        text.append([line[k * 10:(k + 1) * 10] for k in range(width)] if width else None)
    values = np.array(values, dtype=float)
    return dict(count=count, dz=dz, G=labels["G"], gamma=labels["gamma"], echo=labels["echo"],
                values=values, text=text if all(t is not None for t in text) else None)


def input_candidates(out_path):
    folder, stem = out_path.parent, out_path.stem
    yield folder / f"{stem}.in"
    if stem.lower() == "gort":
        yield folder / "gort.in"
    parts = list(out_path.parts)
    for renames in (MIRROR, {**MIRROR, **RENAMED}):
        mirrored = [renames.get(p.lower(), p) for p in parts]
        if mirrored != parts:
            base = Path(*mirrored).with_suffix(".in")
            yield base
            # 2024_11_13a -> 2024_11_13
            yield Path(*[re.sub(r"^(\d{4}_\d{2}_\d{2})[a-z]$", r"\1", p) for p in base.parts])


def header_matches(parsed, profiles):
    """Check the output header against an input file. Returns (ok, reason)."""
    if len(parsed["G"]) != len(profiles):
        return False, f"header has {len(parsed['G'])} G values, input has {len(profiles)} profiles"
    if parsed["dz"] is not None and abs(parsed["dz"] - profiles[0].dz) > 5.1e-5:
        return False, f"header dz {parsed['dz']} vs input {profiles[0].dz}"
    echo = parsed["echo"]
    if echo:
        expected = []
        for p in profiles:
            expected += [p.dens_tree, p.dens_foliage, p.horz_radius, p.vert_radius, p.h1, p.h2]
        if len(echo) != len(expected) or np.max(np.abs(np.array(echo) - expected)) > 5.1e-4:
            return False, "GORT input echo in header differs from the input file"
    return True, ""


def find_input(out_path, parsed):
    tried = []
    for cand in input_candidates(out_path):
        if cand in tried or not cand.exists():
            continue
        tried.append(cand)
        try:
            profiles = read_input(cand)
        except Exception as exc:  # unreadable input
            last = (cand, None, f"cannot read input: {exc}")
            continue
        ok, reason = header_matches(parsed, profiles)
        if ok:
            return cand, profiles, ""
        if len(parsed["G"]) == 1 and len(profiles) > 1:
            # Output from a single layer of what is now a multi-layer input file.
            for k, p in enumerate(profiles, 1):
                if header_matches(parsed, [p])[0]:
                    return cand, [p], f"matches profile {k} of {len(profiles)} in the input file"
        last = (cand, None, reason)
    if tried:
        return last
    return None, None, "no input file found"


# ---------------------------------------------------------------- comparison
def python_table(result, clumped=False):
    c = 1 if clumped else 0
    return np.column_stack((result.height_levels, result.fp, result.efp, result.pgap[:, c],
                            result.dpdz[:, c], result.wvfm[:, c])).astype(float)


VARIANTS = (("single", "single", nullcontext),
            ("single + glibc expf", "single", lambda: libm_emulation.linux_glibc_libm(fma=True)),
            ("double", "double", nullcontext))


def compare_file(parsed, profiles):
    stored = parsed["values"]
    best = None
    plain_single = None
    for label, precision, context in VARIANTS:
        try:
            with context():
                result = run_gort(profiles, precision=precision)
        except ValueError as exc:
            return dict(status="python rejects input", reason=str(exc))
        for clumped in (False, True):
            py = python_table(result, clumped)
            if stored.shape[1] != 6 or py.shape != stored.shape:
                cand = dict(status="grid differs", reason=f"Python {py.shape} vs file {stored.shape}",
                            precision=precision, clumped=clumped, result=result)
                best = best or cand
                continue
            mask = np.isfinite(stored)
            mask[~result.waveform_defined, 5] = False
            diff = np.abs(py - stored)[mask]
            identical = None
            if parsed["text"]:
                identical = sum(f"{py[i, j]:10.6f}" == parsed["text"][i][j]
                                for i in range(len(py)) for j in range(6) if mask[i, j])
            cand = dict(precision=label, clumped=clumped, result=result, compared=int(mask.sum()),
                        identical=identical, max_abs=float(diff.max()) if diff.size else 0.0,
                        last_row_only=bool(diff.size and np.abs(py - stored)[:-1][mask[:-1]].max() <= ROUND))
            if label == "single" and not clumped:
                plain_single = (identical, cand["max_abs"])
            score = (identical if identical is not None else 0, -cand["max_abs"])
            if best is None or "score" not in best or score > best["score"]:
                cand["score"] = score
                best = cand
    if "score" not in best:
        return best
    best["plain_single_identical"], best["plain_single_max_abs"] = plain_single or (None, None)
    if best["identical"] == best["compared"]:
        best["status"] = "identical text"
    elif best["max_abs"] <= ROUND:
        best["status"] = "within F10.6 rounding"
    elif best["last_row_only"]:
        best["status"] = "differs only in top row"
    else:
        best["status"] = "differs"
    return best


# ---------------------------------------------------------------- figures
def folder_figure(folder_label, entries, path):
    n = len(entries)
    cols = min(6, n)
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 4.0 * rows), squeeze=False)
    for ax in axes.flat[n:]:
        ax.axis("off")
    for ax, e in zip(axes.flat, entries):
        stored = e["parsed"]["values"]
        ax.plot(stored[:, 5], stored[:, 0], ".", color="tab:red", ms=2.5, label="stored Fortran .out")
        cmp = e["cmp"]
        if "result" in cmp:
            py = python_table(cmp["result"], cmp.get("clumped", False))
            ax.plot(py[:, 5], py[:, 0], "-", color="tab:blue", lw=1.1,
                    label=f"Python ({cmp['precision']})")
        ax.set_xscale("symlog", linthresh=1e-3)
        stat = cmp["status"]
        if cmp.get("identical") is not None:
            stat += f"\n{cmp['identical']}/{cmp['compared']} numbers identical"
        layers = f"{len(e['profiles'])} layer(s)" if e["profiles"] else "no verified input"
        if not e["profiles"] and cmp.get("reason"):
            stat += "\n" + cmp["reason"][:45]
        ax.set_title(f"{e['out'].stem}  ({layers})\n{stat}", fontsize=8,
                     color="darkgreen" if cmp["status"] in ("identical text", "within F10.6 rounding") else "darkred")
        ax.tick_params(labelsize=7)
    axes[0, 0].legend(fontsize=7, loc="upper right")
    axes[0, 0].set_ylabel("height (m)")
    fig.suptitle(f"{folder_label}\nstored Fortran waveform (red dots) vs Python on the verified paired input "
                 "(blue line); x = waveform (unclumped, as written by the original program), symlog", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def summary_figure(entries, path):
    statuses = Counter(e["cmp"]["status"] for e in entries)
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(15, 5.5))
    names = list(statuses)
    ax.barh(names, [statuses[s] for s in names],
            color=["tab:green" if s in ("identical text", "within F10.6 rounding") else "tab:gray" for s in names])
    for i, s in enumerate(names):
        ax.text(statuses[s], i, f" {statuses[s]}", va="center")
    ax.set_xlabel("number of stored .out files")
    ax.set_title("Existing Fortran outputs: pairing and agreement with Python")
    paired = [e["cmp"] for e in entries if "max_abs" in e["cmp"]]
    if paired:
        plain = [c["compared"] - (c.get("plain_single_identical") or 0) for c in paired]
        best = [c["compared"] - (c["identical"] or 0) for c in paired]
        top = max(max(plain), 1)
        bins = np.arange(-0.5, top + 1.5)
        bx.hist([plain, best], bins=bins, color=["tab:gray", "tab:green"],
                label=[f"Python single (correctly rounded expf): {sum(p == 0 for p in plain)} files fully identical",
                       f"Python single + glibc expf (Linux libm): {sum(b == 0 for b in best)} files fully identical"])
        bx.set_yscale("log")
        bx.set_xlabel("printed numbers per file that are NOT character-identical")
        bx.set_ylabel("files (log scale)"); bx.legend(fontsize=8)
        bx.set_title(f"{len(paired)} files with a verified input: "
                     f"{sum(c['compared'] for c in paired):,} printed numbers compared")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--roots", nargs="*", type=Path, default=DEFAULT_ROOTS)
    ap.add_argument("--no-figures", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    entries = []
    for root in args.roots:
        for out in sorted(p for p in root.rglob("*.out") if p.is_file()):
            e = dict(root=root, out=out, profiles=None)
            try:
                parsed = parse_output(out)
            except Exception as exc:
                e.update(parsed=None, inp=None, cmp=dict(status="not an original-driver output", reason=str(exc)[:120]))
                entries.append(e); continue
            e["parsed"] = parsed
            inp, profiles, reason = find_input(out, parsed)
            e["inp"] = inp
            if profiles is None:
                e["cmp"] = dict(status="header mismatch" if inp else "no input found", reason=reason)
            else:
                e["profiles"] = profiles
                e["cmp"] = compare_file(parsed, profiles)
                if reason:
                    e["cmp"]["reason"] = reason
            entries.append(e)
            print(f"{e['cmp']['status']:28s} {out}")
    with (OUT / "files.csv").open("w", newline="", encoding="utf-8") as s:
        w = csv.writer(s)
        w.writerow(["out_file", "input_file", "profiles", "status", "best_python_variant", "columns",
                    "identical_numbers", "compared_numbers", "max_abs",
                    "plain_single_identical", "plain_single_max_abs", "reason"])
        for e in entries:
            c = e["cmp"]
            w.writerow([e["out"], e.get("inp") or "", len(e["profiles"] or []), c["status"], c.get("precision", ""),
                        ("clumped" if c.get("clumped") else "unclumped") if "precision" in c else "",
                        c.get("identical", ""), c.get("compared", ""), c.get("max_abs", ""),
                        c.get("plain_single_identical", ""), c.get("plain_single_max_abs", ""), c.get("reason", "")])
    paired = [e for e in entries if "max_abs" in e["cmp"]]
    summary = dict(
        roots=[str(r) for r in args.roots], out_files=len(entries),
        status_counts=dict(Counter(e["cmp"]["status"] for e in entries)),
        verified_pairs=len(paired),
        precision_of_best_match=dict(Counter(e["cmp"]["precision"] for e in paired)),
        columns_of_best_match=dict(Counter("clumped" if e["cmp"]["clumped"] else "unclumped" for e in paired)),
        numbers_identical=f"{sum(e['cmp']['identical'] or 0 for e in paired)}/"
                          f"{sum(e['cmp']['compared'] for e in paired)}",
        numbers_identical_plain_single=f"{sum(e['cmp'].get('plain_single_identical') or 0 for e in paired)}/"
                                       f"{sum(e['cmp']['compared'] for e in paired)}",
        files_identical_plain_single=sum(e["cmp"].get("plain_single_identical") == e["cmp"]["compared"]
                                         for e in paired),
        max_abs_over_pairs=max((e["cmp"]["max_abs"] for e in paired), default=None))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if args.no_figures:
        return
    summary_figure(entries, FIG / "summary.png")
    by_folder = defaultdict(list)
    for e in entries:
        if e.get("parsed") is not None and e["parsed"]["values"].ndim == 2 and e["parsed"]["values"].shape[1] >= 6:
            by_folder[(e["root"], e["out"].parent)].append(e)
    for (root, folder), group in sorted(by_folder.items(), key=lambda kv: str(kv[0][1])):
        rel = folder.relative_to(root)
        label = f"{root.name} / {rel}"
        name = (root.name + "__" + "__".join(rel.parts)).replace(" ", "_") or root.name
        folder_figure(label, group, FIG / f"{name}.png")
    print("figures in", FIG)


if __name__ == "__main__":
    main()
