# gort-python

Python translation of the **GORT** (Geometric Optical and Radiative Transfer) lidar waveform model, with a GUI that
runs the original Fortran and the Python version side by side and compares them.

GORT computes, for a canopy described by one or more crown layers (cohorts), the foliage profile, gap probability,
dP/dz and the lidar waveform as a function of height.

> **📖 [User guide (gort-core/USAGE.md)](gort-core/USAGE.md): start here.** Installation, every input parameter, the
> `.in` format, running GORT from Python, the command line or the GUI, the outputs, clumped vs unclumped, single vs
> double precision (default real vs real8), and the settings your existing TEAK/HARV outputs were made with.

## What is here

| Part | What it does |
|---|---|
| [`gort-core/`](gort-core/README.md) | The Python package (`import gort`). Needs only NumPy. `precision="single"` reproduces the original Fortran bit for bit; `precision="double"` agrees with a 64-bit Fortran build to 1e-12. |
| [User guide](gort-core/USAGE.md) | **Start here.** What GORT does, every input parameter, the `.in` format, running it from Python, the command line or the GUI, and the outputs. |
| [`analysis/translation/gort_compare_gui.py`](gort-core/USAGE.md#8-the-comparison-gui) | The comparison GUI (see below). |
| [`analysis/translation/`](analysis/translation/README.md) | Verification scripts: Fortran vs Python on test cases, random cases, TEAK and HARV plots, and historical outputs of the original program. |
| [Verification log](analysis/translation/VERIFICATION_LOG.md) | Dated record of everything that was checked and the results. |

## Quick start

```sh
git clone https://github.com/allenqluo/gort-python.git
cd gort-python
python -m pip install -e gort-core
python -m unittest discover -s gort-core/tests        # 10 tests
```

```python
from gort import GortInput, run_gort

overstory = GortInput(dens_tree=0.0325, dens_foliage=0.4962, h1=10.7266, h2=30.7734, dz=0.1,
                      horz_radius=2.2708, vert_radius=13.8333, zenith=0.0,
                      rhol=0.4291, taul=0.4239, rhos=0.35156, pft=1)
understory = GortInput(dens_tree=0.0325, dens_foliage=0.4962, h1=1.8747, h2=11.7024, dz=0.1,
                       horz_radius=2.0071, vert_radius=4.5257, zenith=0.0,
                       rhol=0.4291, taul=0.4239, rhos=0.35156, pft=1)
result = run_gort([overstory, understory])          # a two-cohort TEAK plot
print(result.height_levels[:3], result.wvfm[:3])
```

## The comparison GUI

```sh
python analysis/translation/gort_compare_gui.py      # needs matplotlib
```

![GORT comparison GUI: two-cohort TEAK plot, Fortran and Python waveforms identical](gort-core/docs/images/gui_teak_comparison.png)

*A two-cohort TEAK plot run in both Fortran builds and Python: the waveforms overlap, the right panel shows the two
cohorts' foliage profiles and their sum, and the message box confirms 448/448 values identical.
[More screenshots in the user guide.](gort-core/USAGE.md#8-the-comparison-gui)*

* **Enter your own inputs** in an editable table (one row per cohort, 12 parameters with units), or load/save `.in` files.
* **Real examples:** multi-cohort TEAK plots with their original Fortran outputs, and HARV plots.
* **Run Fortran and Python** on the same input: 64-bit build vs Python double, and the Fortran as written (32-bit) vs Python single.
* **Without the Fortran** it runs Python only, plots the Python curves and says in the message box that there is no Fortran comparison and why.
* **Check existing `.out` files** of the original program against Python, number by number (no Fortran needed).
* **Plots:** Python vs Fortran for waveform, gap probability, dP/dz, foliage or effective profile, plus a panel with each cohort's foliage profile and their sum.
* **Agreement message** under the plot: identical values and largest difference (green = agree, red = differ).
* Editing the inputs clears results of the old inputs, so what is shown always belongs to what is in the table.

Details: [user guide, section 8](gort-core/USAGE.md#8-the-comparison-gui).

## The original Fortran is not included

The Python package, its tests, the GUI's Python-only mode and the check of existing `.out` files need no Fortran. To run
the Fortran comparisons, get `gort_lidar.f90` (and `original_driver.f90`) from the GORT authors, put them in a folder,
copy `analysis/translation/local_config.example.json` to `local_config.json` and set `fortran_dir` and `gfortran`.
The scripts that read the original project data folders (`historical_outputs.py`, `paper_figures.py`,
`reconstruct_harv_inputs.py`) also need `legacy_roots` / `tree_segmentation`.

## Verification summary

* Default-real Fortran vs Python single: bit-for-bit identical on 32 test cases, 300 random cases, 23 TEAK plots
  (57,196 values) and 47 HARV plots (81,318 values).
* Real8 Fortran vs Python double: within 1e-12; the few remaining ~1e-16 differences come from the Fortran runtime's
  `exp`/`tan` rounding.
* 725 historical outputs of the original program: all 1,209,751 printed numbers reproduced exactly.

## More

* [Core project notes](GORT_CORE_PROJECT_NOTES.md): reference decisions and numerical limitations.
* [Workflow project notes](GORT_WORKFLOW_PROJECT_NOTES.md): planned tree/lidar preparation, simulation and analysis (not implemented yet).
