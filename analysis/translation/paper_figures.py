"""Rebuild paper Fig. 11 and Fig. 12 (TEAK, multi-cohort GORT vs individual-tree GORT vs small-footprint lidar,
with the field tree-height histogram) using the Python GORT for the multi-cohort curves.

Source of the figures: figs4paper_v5.pptx slides 13-14, made by plot_combined / plot_combined_with_waveforms in
Tree Segmentation/TEAK_lidz_by_height.ipynb. This script keeps the notebook's plotting code and data handling; the
only change is where the green multi-cohort curve comes from:

    notebook : Fortran GORT .out (Gort.out/2025_03_29, on the JPL server), fp*2 and gaussian-smoothed wvfm
    here     : Python GORT (gort.run_gort, precision="single" = the default-real Fortran, bit for bit) run on the
               same inputs, Tree Segmentation/Gort/Gort.in/2025_03_28/Gort_100|Gort_400/TEAK_xxx.in

The other layers are read from the notebook's own saved data for the 2025_03_29 run (all read-only):
    individual-tree GORT foliage : output/2025_03_29/fp/TEAK_xxx_fp_rmse.csv        (Height, Array1)
    individual-tree GORT waveform: output/2025_03_29/waveform/TEAK_xxx_waveform_rmse.csv (Height >= 0, Array1)
    small-footprint lidar        : object_data/TEAK_pgap_list.pkl (pargap.GapDS objects)
    tree-height histogram        : output/2025_03_29/tree_height_histogram.csv

It also runs the Fortran (default real) on every input and checks Python reproduces it exactly.

    python paper_figures.py            # figures + Fortran check
    python paper_figures.py --no-fortran
"""
import argparse
import csv
import pickle
import sys
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "gort-core" / "src"))
import gui_backend as gb  # noqa: E402
from gort import run_gort  # noqa: E402

import local_paths  # noqa: E402
TS = local_paths.TREE_SEGMENTATION or Path("Tree Segmentation")  # set "tree_segmentation" in local_config.json
GORT_IN = TS / "Gort" / "Gort.in" / "2025_03_28"
RUN = TS / "output" / "2025_03_29"
PGAP = TS / "object_data" / "TEAK_pgap_list.pkl"
FIG_DIR = HERE / "figures" / "paper"
RES_DIR = HERE / "results" / "paper"

PLOTS = ["TEAK_001", "TEAK_002", "TEAK_003", "TEAK_005", "TEAK_006", "TEAK_007", "TEAK_010", "TEAK_011",
         "TEAK_012", "TEAK_013", "TEAK_014", "TEAK_015", "TEAK_016", "TEAK_017", "TEAK_018", "TEAK_019",
         "TEAK_020", "TEAK_025", "TEAK_043", "TEAK_044", "TEAK_045", "TEAK_046", "TEAK_047"]


# ---------- data ----------
def gort_input(plot):
    for sub in ("Gort_100", "Gort_400"):
        p = GORT_IN / sub / f"{plot}.in"
        if p.exists():
            return p
    raise FileNotFoundError(plot)


def printed(a):
    """Values as the Fortran writes them to the .out (f10.6), which is what the notebook read."""
    return np.array([float(f"{v:10.6f}") for v in np.asarray(a, dtype=float)])


def python_multicohort(plot):
    """Multi-cohort GORT by Python: (height, fp, ext_height, smoothed waveform), processed as in the notebook."""
    res = run_gort(gb.load_profiles(gort_input(plot)), precision="single")
    ht = printed(res.height_levels)
    fp = printed(res.fp)
    wv = printed(np.asarray(res.wvfm)[:, 0])
    # process_out_file(): extend 10 m below ground, float32, gaussian sigma = int(0.6/dz)+1
    dz = float(gb.load_profiles(gort_input(plot))[0].dz)
    n_ext = int(10.0 / dz)
    h = np.zeros(len(ht) + n_ext, np.float32)
    w = np.zeros(len(ht) + n_ext, np.float32)
    h[:n_ext] = np.arange(n_ext) * dz - 10
    h[n_ext:], w[n_ext:] = ht, wv
    w = gaussian_filter(w, sigma=int(0.6 / dz) + 1, mode="nearest")
    return ht, fp * 2, h, w          # notebook: fp = fp * 2


def lidar(pgap_list, plot):
    g = next(o for o, pid in pgap_list if pid == plot)
    m = (g.height > 0.1) & ~np.isnan(g.foliageDensity)
    ht, fp, gap = g.height[m], g.foliageDensity[m], g.gap[m]
    # calc_smallfootprint_waveform + smooth_pgap_waveform (notebook)
    d = np.diff(ht, prepend=ht[0]); d[0] = d[1]
    wf = np.zeros_like(gap)
    for i in range(len(gap)):
        if i == 0:
            wf[i] = gap[i] / d[i]
        elif i == len(gap) - 1:
            wf[i] = (gap[i] - gap[i - 1]) / d[i]
        else:
            wf[i] = (gap[i + 1] - gap[i - 1]) / (d[i] + d[i - 1])
    sr = np.abs(np.diff(ht, prepend=ht[0])); sr[0] = sr[1]
    n_ext = int(10.0 / sr[0])
    ew = np.zeros(len(wf) + n_ext, np.float32); ew[n_ext:] = wf; ew[:n_ext] = np.arange(n_ext) * sr[0] - 10
    eh = np.zeros(len(ht) + n_ext, np.float32); eh[n_ext:] = ht; eh[:n_ext] = np.arange(n_ext) * sr[0] - 10
    return ht, fp, eh, gaussian_filter(ew, sigma=int(0.6 / sr[0]) + 1, mode="nearest")


def rmse_interp(a1, h1, a2, h2, shift=False):
    """calculate_rmse_interpolated() of the notebook, without the CSV side effect."""
    if shift:
        a1, h1 = a1[h1 >= 0], h1[h1 >= 0]
        a2, h2 = a2[h2 >= 0], h2[h2 >= 0]
    keep = h1 >= np.min(h2)
    return float(np.sqrt(np.mean((a1[keep] - np.interp(h1[keep], h2[::-1], a2[::-1])) ** 2)))


# ---------- figures (layout copied from plot_combined / plot_combined_with_waveforms) ----------
def figure(kind, pgap_list, hist, save):
    fig, axs = plt.subplots(4, 6, figsize=(48, 40 if kind == "fp" else 44))
    axs = axs.flatten()
    handles, labels = [], []
    rows = []
    def keep(line, label):
        if label not in labels:
            handles.append(line); labels.append(label)
    for i, plot in enumerate(PLOTS):
        ax = axs[i]
        ht, fp2, eh, ew = python_multicohort(plot)
        if kind == "fp":
            keep(ax.plot(fp2, ht, color="g", ls="--", lw=3)[0], "Multi-cohort GORT (Python)")
        else:
            keep(ax.plot(ew, eh, color="g", ls="-.", lw=3)[0], "Multi-cohort GORT (Python)")
        top = ax.twiny()
        s = hist[hist["plotID"] == plot]
        top.barh((s["bin_start"] + s["bin_end"]) / 2, s["count"], height=s["bin_end"] - s["bin_start"],
                 color="skyblue", alpha=0.5, zorder=2)
        top.set_xlim(0, 12); top.tick_params(axis="x", labelsize=36)
        it = pd.read_csv(RUN / kind / f"{plot}_{'fp' if kind == 'fp' else 'waveform'}_rmse.csv")
        lh, lfp, leh, lew = lidar(pgap_list, plot)
        if kind == "fp":
            keep(ax.plot(it["Array1"], it["Height"], color="b", lw=3)[0], "Indiv. Tree GORT")
            keep(ax.plot(lfp, lh, color="r", ls="--", lw=3)[0], "SMFP Lidar")
            r_it = rmse_interp(it["Array1"].to_numpy(), it["Height"].to_numpy(), lfp, lh)
            r_mc = rmse_interp(fp2, ht, lfp, lh)
            ax.set_xlim(0, 0.22); ax.set_xlabel("Foliage Density $m^2$/$m^3$", fontsize=36)
        else:
            keep(ax.plot(it["Array1"], it["Height"], color="b", ls="--", lw=3)[0], "Indiv. Tree GORT")
            keep(ax.plot(lew, leh, color="r", lw=3)[0], "SMFP Lidar")
            r_it = rmse_interp(it["Array1"].to_numpy(), it["Height"].to_numpy(), lew, leh, shift=True)
            r_mc = rmse_interp(ew, eh, lew, leh, shift=True)
            ax.set_xlim(0, 0.16); ax.set_xlabel("Waveform", fontsize=36)
        rows.append({"plot": plot, "kind": kind, "rmse_indiv_tree_vs_lidar": round(r_it, 4),
                     "rmse_multicohort_python_vs_lidar": round(r_mc, 4)})
        ax.plot([], [], " ", label="\n".join(textwrap.wrap(f"RMSE: {r_it:.2f}", width=20)))
        ax.set_ylim(0, 50); ax.set_title(plot, fontsize=36); ax.set_ylabel("Height (m)", fontsize=36)
        ax.grid(); ax.legend(loc="upper right", framealpha=0.5, fontsize=36)
        ax.tick_params(axis="x", rotation=45, labelsize=36); ax.tick_params(axis="y", labelsize=30)
    for j in range(len(PLOTS), 24):
        axs[j].axis("off")
    plt.subplots_adjust(left=0.1, right=0.98, top=0.93 if kind == "fp" else 0.94, bottom=0.1,
                        wspace=0.4 if kind == "fp" else 0.2, hspace=0.6)
    plt.suptitle("Height profile and FP combined" if kind == "fp" else "Waveform and Height Histogram Combined",
                 fontsize=48, y=1)
    fig.legend(handles=handles, labels=labels, loc="lower right", bbox_to_anchor=(0.99, 0.1), fontsize=36)
    fig.savefig(save, bbox_inches="tight", dpi=100)
    plt.close(fig)
    print("saved", save)
    return rows


def fortran_check():
    """Run the default-real Fortran on each input; Python single must match exactly (fp and waveform)."""
    out = []
    for plot in PLOTS:
        comp = gb.compare(gb.load_profiles(gort_input(plot)), "default_real", log=lambda s: None)
        row = {"plot": plot, "input": str(gort_input(plot))}
        total = same = 0
        for f in ("fp", "efp", "pgap", "dpdz", "wvfm"):
            py = np.asarray(getattr(comp.python, f), dtype=float)
            fo = np.asarray(comp.fortran[f], dtype=float)
            ok = np.isfinite(py) & np.isfinite(fo)
            total += int(ok.sum()); same += int((py[ok] == fo[ok]).sum())
        row.update(values=total, identical=same)
        out.append(row)
        print(f"  {plot}: {same}/{total} identical")
    return out


def main():
    global GORT_IN, RUN
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fortran", action="store_true")
    ap.add_argument("--gort-in", type=Path, default=GORT_IN, help="folder with Gort_100/ and Gort_400/ .in files")
    ap.add_argument("--run", type=Path, default=RUN, help="notebook output folder (fp/, waveform/, histogram csv)")
    a = ap.parse_args()
    GORT_IN, RUN = a.gort_in, a.run
    print(f"GORT inputs: {GORT_IN}\nnotebook run: {RUN}")
    FIG_DIR.mkdir(parents=True, exist_ok=True); RES_DIR.mkdir(parents=True, exist_ok=True)
    sys.path.append(str(TS))                      # pargap (class of the pickled lidar objects)
    with open(PGAP, "rb") as f:
        pgap_list = pickle.load(f)
    hist = pd.read_csv(RUN / "tree_height_histogram.csv")
    rows = figure("fp", pgap_list, hist, FIG_DIR / "fig11_TEAK_foliage_python_gort.png")
    rows += figure("waveform", pgap_list, hist, FIG_DIR / "fig12_TEAK_waveform_python_gort.png")
    pd.DataFrame(rows).to_csv(RES_DIR / "fig11_12_rmse.csv", index=False)
    if not a.no_fortran:
        chk = fortran_check()
        pd.DataFrame(chk).to_csv(RES_DIR / "fig11_12_fortran_check.csv", index=False)
        print(f"Fortran check: {sum(r['identical'] for r in chk)}/{sum(r['values'] for r in chk)} identical")


if __name__ == "__main__":
    main()
