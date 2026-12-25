"""Figures comparing the Python solver with existing Fortran outputs.

Run from anywhere AFTER compare_fortran.py / compare_legacy_driver.py / random_cases.py:
    python make_figures.py

Reads only existing Fortran output files; it compiles and runs nothing.
Each Fortran build is compared with the matching Python mode:
  real8 build        <-> run_gort(..., precision="double")
  default_real build <-> run_gort(..., precision="single")
Writes PNGs to figures/ (overwritten each run):
  exactness_summary.png     share of values that are bit-for-bit identical, per field
  overview_key_cases.png    waveform overlays for representative single/combined cases
  cases/<case>.png          per-case profile overlays + residuals (all 32 cases)
  error_heatmap.png         max |Python - Fortran| per case and field
  scatter_all_fields.png    Fortran vs Python for every defined value
  legacy_driver.png         unchanged original main program (F10.6 text) vs Python
  random_cases.png          randomized stress test summary
"""

import csv
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "gort-core/src"))
from gort import run_gort  # noqa: E402
from cases import reference_cases  # noqa: E402
from compare_fortran import FIELDS, read_reference  # noqa: E402
from compare_legacy_driver import read_legacy  # noqa: E402

RESULTS = HERE / "results"
FIGURES = HERE / "figures"
TINY = 1e-18  # floor so exact zeros can be drawn on log axes
BUILDS = {"real8": dict(precision="double", color="tab:orange", marker="o",
                        label="Fortran real8 vs Python double"),
          "default_real": dict(precision="single", color="tab:green", marker="x",
                               label="Fortran default real vs Python single")}
COMPARISON_LABELS = {"real8": "real8 Fortran vs Python double",
                     "real8_mingw_libm": "real8 vs Python double + MinGW tan()",
                     "default_real": "default-real Fortran vs Python single",
                     "default_real_vs_double": "default-real Fortran vs Python double\n(precision effect, informational)"}


def read_rows(path):
    return list(csv.DictReader(path.open(encoding="utf-8")))


def load_case(name, inputs):
    py = {b: run_gort(inputs, precision=s["precision"]) for b, s in BUILDS.items()}
    py["double_vs_single_ref"] = py["real8"]
    refs = {b: read_reference(RESULTS / b / f"{name}.out") for b in BUILDS
            if (RESULTS / b / f"{name}.out").exists()}
    return py, refs


def column(arr, col):
    a = np.asarray(arr, dtype=float)
    return a if col is None else a[:, col]


def case_figure(name, inputs, py, refs):
    panels = [("fp", None, "fp (G x foliage)"), ("efp", None, "efp (gamma x fp)"),
              ("pgap", 0, "Pgap unclumped"), ("pgap", 1, "Pgap clumped"),
              ("wvfm", 0, "waveform unclumped"), ("wvfm", 1, "waveform clumped")]
    fig, axes = plt.subplots(2, len(panels), figsize=(20, 8.5), sharey=True)
    base = py["real8"]
    z = base.height_levels
    step = max(1, len(z) // 60)
    for k, (field, col, title) in enumerate(panels):
        ax, rx = axes[0, k], axes[1, k]
        ax.plot(column(getattr(base, field), col), z, "-", color="tab:blue", lw=1.6, label="Python (gort)")
        for b, st in BUILDS.items():
            if b not in refs:
                continue
            ref_vals = column(refs[b][field], col)
            ax.plot(ref_vals[::step], refs[b]["height_levels"][::step], ls="none", ms=4, mfc="none",
                    marker=st["marker"], color=st["color"], label=st["label"].split(" vs")[0])
            mine = column(getattr(py[b], field), col)
            if mine.shape == ref_vals.shape:
                d = np.abs(mine - ref_vals)
                rx.semilogx(np.maximum(d, TINY), z, color=st["color"], lw=1.2, label=st["label"])
        if "default_real" in refs:  # what an unmatched comparison would show
            d = np.abs(column(getattr(base, field), col) - column(refs["default_real"][field], col))
            rx.semilogx(np.maximum(d, TINY), z, color="0.6", lw=0.8, ls=":",
                        label="precision effect: default real vs Python double")
        if field == "wvfm":  # ground bin is O(1/dz); keep canopy bins visible
            ax.set_xscale("symlog", linthresh=1e-3)
        ax.set_title(title, fontsize=10)
        rx.set_xlabel("|Python - Fortran|")
        rx.set_xlim(TINY / 2, 1e-3)
    axes[0, 0].set_ylabel("height (m)"); axes[1, 0].set_ylabel("height (m)")
    axes[0, 0].legend(fontsize=7, loc="upper right")
    axes[1, 0].legend(fontsize=7, loc="upper right")
    fig.suptitle(f"{name}: {len(inputs)} profile(s)   G={np.round(base.G, 5)}  gamma={np.round(base.gamma, 5)}\n"
                 f"Residual at the {TINY:g} floor = bit-for-bit identical. Single-profile top waveform row is "
                 f"undefined in the Fortran and omitted.", fontsize=10)
    fig.tight_layout()
    return fig


def overview(selected):
    fig, axes = plt.subplots(1, len(selected), figsize=(4 * len(selected), 6))
    for ax, (name, inputs, py, refs) in zip(axes, selected):
        base = py["real8"]
        z = base.height_levels
        ax.plot(base.wvfm[:, 0], z, color="tab:blue", lw=2, label="Python unclumped")
        ax.plot(base.wvfm[:, 1], z, color="tab:purple", lw=2, label="Python clumped")
        for b, st in BUILDS.items():
            if b in refs:
                step = max(1, len(z) // 50)
                for c in (0, 1):
                    ax.plot(refs[b]["wvfm"][::step, c], refs[b]["height_levels"][::step], ls="none",
                            marker=st["marker"], ms=4, mfc="none", color=st["color"],
                            label=st["label"].split(" vs")[0] if c == 0 else None)
        ax.set_xscale("symlog", linthresh=1e-3)
        ax.set_title(f"{name}\n({len(inputs)} profile(s))", fontsize=10)
        ax.set_xlabel("waveform (canopy bins; ground bin per metre)")
    axes[0].set_ylabel("height (m)")
    axes[0].legend(fontsize=8)
    fig.suptitle("Modelled waveform: Python solver vs freshly compiled, unchanged Fortran (markers subsampled)")
    fig.tight_layout()
    return fig


def exactness_summary():
    sets = [("32 reference cases", RESULTS / "comparison.csv"),
            ("300 random cases", RESULTS / "random_cases/comparison.csv")]
    sets = [(t, p) for t, p in sets if p.exists()]
    fig, axes = plt.subplots(1, len(sets), figsize=(8 * len(sets), 6.5), squeeze=False)
    for ax, (title, path) in zip(axes[0], sets):
        rows = read_rows(path)
        comps = [c for c in COMPARISON_LABELS if any(r["comparison"] == c for r in rows)]
        width = 0.8 / len(comps)
        for j, comp in enumerate(comps):
            share = []
            for f in FIELDS:
                sel = [r for r in rows if r["comparison"] == comp and r["field"] == f]
                n = sum(int(r["n"]) for r in sel)
                share.append(100 * sum(int(r["exact"]) for r in sel) / n if n else np.nan)
            pos = np.arange(len(FIELDS)) + (j - (len(comps) - 1) / 2) * width
            colour = {"real8": "tab:orange", "real8_mingw_libm": "tab:red", "default_real": "tab:green",
                      "default_real_vs_double": "0.7"}[comp]
            ax.bar(pos, share, width, color=colour, label=COMPARISON_LABELS[comp])
        ax.set_xticks(range(len(FIELDS)), FIELDS, rotation=30)
        ax.set_ylim(0, 105); ax.set_ylabel("% of values bit-for-bit identical")
        ax.set_title(title)
        ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    fig.suptitle("Exact agreement with the Fortran. Single precision: 100% everywhere. Double: all differences "
                 "are 1-ulp libm (tan/exp) rounding")
    fig.tight_layout()
    return fig


def heatmap():
    rows = read_rows(RESULTS / "comparison.csv")
    cases = list(dict.fromkeys(r["case"] for r in rows))
    comps = ["real8", "default_real", "default_real_vs_double"]
    fig, axes = plt.subplots(1, len(comps), figsize=(20, 11))
    for ax, comp in zip(axes, comps):
        m = np.full((len(cases), len(FIELDS)), np.nan)
        for r in rows:
            if r["comparison"] == comp and r["max_abs"] not in ("", "None"):
                m[cases.index(r["case"]), FIELDS.index(r["field"])] = max(float(r["max_abs"]), TINY)
        im = ax.imshow(np.log10(m), aspect="auto", cmap="viridis", vmin=-18, vmax=-4)
        ax.set_xticks(range(len(FIELDS)), FIELDS, rotation=45, ha="right")
        ax.set_yticks(range(len(cases)), cases if ax is axes[0] else [], fontsize=8)
        ax.set_title(COMPARISON_LABELS[comp], fontsize=10)
        fig.colorbar(im, ax=ax, label="log10 max |Python - Fortran|  (-18 = exact)", shrink=0.8)
    fig.tight_layout()
    return fig


def scatter(loaded):
    fig, axes = plt.subplots(2, 4, figsize=(18, 9))
    for row, (b, st) in enumerate(BUILDS.items()):
        for col, field in enumerate(("fp", "pgap", "dpdz", "wvfm")):
            ax = axes[row, col]
            a_all, b_all = [], []
            for _, _, py, refs in loaded:
                mine = np.asarray(getattr(py[b], field), dtype=float)
                if b in refs and refs[b][field].shape == mine.shape:
                    a, r = np.ravel(mine), np.ravel(refs[b][field])
                    ok = np.isfinite(a) & np.isfinite(r)
                    a_all.append(a[ok]); b_all.append(r[ok])
            a, r = np.concatenate(a_all), np.concatenate(b_all)
            ax.plot(r, a, ".", ms=2, color=st["color"], alpha=0.5)
            lo, hi = min(a.min(), r.min()), max(a.max(), r.max())
            ax.plot([lo, hi], [lo, hi], "k-", lw=0.7)
            ax.set_title(f"{field} ({st['label']})\nn={a.size}, exact {int((a == r).sum())}, "
                         f"max|diff|={np.abs(a - r).max():.1e}", fontsize=8)
            ax.set_xlabel("Fortran"); ax.set_ylabel("Python")
    fig.suptitle("Every defined value in all 32 reference cases (both clumping columns)")
    fig.tight_layout()
    return fig


def legacy():
    summary = json.loads((RESULTS / "legacy_driver_summary.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(1, 3, figsize=(19, 6.5), gridspec_kw=dict(width_ratios=[1.2, 1.2, 1]))
    for ax, (b, s) in zip(axes[:2], summary["builds"].items()):
        comps = s["comparisons"]
        share = [100 * c["text_identical"] / c["text_compared"] for c in comps]
        ax.barh([c["case"] for c in comps], share, color=BUILDS[b]["color"])
        ax.set_xlim(0, 100); ax.tick_params(axis="y", labelsize=7)
        ax.set_xlabel("% of printed F10.6 numbers character-identical")
        ax.set_title(f"original program, {b} build vs Python {s['python_precision']}\n"
                     f"{s['passed']}/{s['cases']} cases pass; text identical {s['text_identical']}", fontsize=9)
    name = "redwood_input"
    inputs = next(i for n, i, _ in reference_cases() if n == name)
    py = run_gort(inputs, precision="single")
    orig, _ = read_legacy(RESULTS / "original_driver/default_real" / name / "gort.out")
    bx = axes[2]
    bx.plot(py.wvfm[:-1, 0], py.height_levels[:-1], color="tab:blue", lw=2, label="Python (single)")
    bx.plot(orig[:-1, 5], orig[:-1, 0], "r.", ms=3, label="original gort.out (default real)")
    bx.set_xscale("symlog", linthresh=1e-3)
    bx.set_title(f"{name}: waveform column", fontsize=10)
    bx.set_xlabel("waveform"); bx.set_ylabel("height (m)"); bx.legend(fontsize=8)
    fig.suptitle("Numeric differences up to 5e-7 are only the six-decimal text rounding; formatted identically, "
                 "every value matches")
    fig.tight_layout()
    return fig


def random_summary():
    path = RESULTS / "random_cases/comparison.csv"
    if not path.exists():
        return None
    rows = read_rows(path)
    summary = json.loads((RESULTS / "random_cases/summary.json").read_text(encoding="utf-8"))
    comps = [c for c in ("real8", "real8_mingw_libm", "default_real") if c in summary]
    fig, axes = plt.subplots(1, len(comps), figsize=(7 * len(comps), 5.5))
    for ax, comp in zip(np.atleast_1d(axes), comps):
        data = [[max(float(r["max_abs"]), TINY) for r in rows
                 if r["comparison"] == comp and r["field"] == f and r["max_abs"] not in ("", "None")]
                for f in FIELDS]
        ax.boxplot([np.log10(d) for d in data], labels=FIELDS)
        ax.set_ylim(-18.5, -4)
        s = summary[comp]
        ax.set_title(f"{COMPARISON_LABELS[comp]}\n{s['checks_passed']}/{s['checks']} checks pass", fontsize=9)
        ax.set_ylabel("log10 max |Python - Fortran| per case  (-18 = exact)")
        ax.tick_params(axis="x", rotation=45)
    fig.suptitle(f"Randomized stress test: {summary['n']} cases, seed {summary['seed']}, profiles per case "
                 f"{summary['profile_count_histogram']}")
    fig.tight_layout()
    return fig


def main():
    (FIGURES / "cases").mkdir(parents=True, exist_ok=True)
    loaded = []
    for name, inputs, _ in reference_cases():
        py, refs = load_case(name, inputs)
        loaded.append((name, inputs, py, refs))
        fig = case_figure(name, inputs, py, refs)
        fig.savefig(FIGURES / "cases" / f"{name}.png", dpi=110); plt.close(fig)
    key = ("redwood_input", "two_profiles_input", "three_profiles", "zenith_60", "overlapping_bounds")
    figs = {"exactness_summary": exactness_summary(),
            "overview_key_cases": overview([c for c in loaded if c[0] in key]),
            "error_heatmap": heatmap(), "scatter_all_fields": scatter(loaded), "legacy_driver": legacy(),
            "random_cases": random_summary()}
    for name, fig in figs.items():
        if fig is not None:
            fig.savefig(FIGURES / f"{name}.png", dpi=120); plt.close(fig)
            print("wrote", FIGURES / f"{name}.png")
    print("wrote", len(loaded), "per-case figures to", FIGURES / "cases")


if __name__ == "__main__":
    main()
