# GORT translation comparisons

This analysis is separate from the solver package. It compares the Python solver (`gort-core`) with the original Fortran in four ways:
1. Fresh Fortran builds on controlled and random inputs.
2. The unchanged original main program.
3. Existing historical outputs of the original program.
4. Real multi-cohort plots: 23 TEAK and 47 HARV inputs.

It applies no smoothing, fitted alignment or peak normalization. The dated record of what was checked and found is in [VERIFICATION_LOG.md](VERIFICATION_LOG.md).

## Sources

The Fortran is **not in the git repository**. On the development machine, `reference/gort_lidar.f90` is an unchanged byte-for-byte snapshot of the project's `Lidar Simulation/model/gort_lidar.f90`, and the original main program is `reference/original_driver.f90`. Elsewhere, point `fortran_dir` at your copy (below). `source_manifest.json` records the hashes, and `source_manifest.json` records the source paths and hashes. Two original input files are retained; the other inputs in `cases.py` are explicitly synthetic validation cases. These synthetic cases are single crown layers that vary one parameter at a time to exercise each code branch; they are not forest scenes.

`reference_driver.f90` is validation instrumentation, not a replacement scientific solver. It calls the unchanged module and exports all columns at full precision. For a single profile it marks the unassigned waveform endpoint as NaN instead of reading uninitialized memory.

## Scripts

Requirements: Python, NumPy, matplotlib (figures and GUI) and gfortran. Run from any folder; all paths are based on the script location.

**Fortran source and machine paths.** The Fortran (`gort_lidar.f90`, `original_driver.f90`) is not in the git repository. Copy `local_config.example.json` to `local_config.json` (ignored by git) and set `fortran_dir` (folder with both files), `gfortran`, `legacy_roots` (for `historical_outputs.py`) and `tree_segmentation` (for `paper_figures.py`). Environment variables `GORT_FORTRAN_DIR`, `GORT_GFORTRAN`, `GORT_LEGACY_ROOTS` (`;`-separated) and `GORT_TREE_SEGMENTATION` override the file. `--compiler` now defaults to the configured gfortran. The scripts check the source against the SHA256 in `reference/source_manifest.json`.

| Script | What it does | Writes |
| --- | --- | --- |
| `compare_fortran.py [--compiler path/to/gfortran] [--write-fixtures]` | Builds the module twice: real8 (`-fdefault-real-8`), compared with Python `precision="double"`, and default real (as written), compared with `precision="single"`. Runs the 32 cases in `cases.py`. Also reports the precision effect (default real vs Python double) and a run with emulated MinGW `tan`. `--write-fixtures` refreshes `gort-core/tests/fixtures` (and `fixtures/single`). | `results/{real8,default_real}/`, `results/comparison.csv`, `results/summary.json` |
| `compare_legacy_driver.py --compiler ...` | Builds the **unchanged original main program** both ways and compares its six-column F10.6 text with Python, value by value and as formatted text. | `results/original_driver/{real8,default_real}/<case>/`, `results/legacy_driver_summary.json` |
| `random_cases.py --compiler ... [--n 300 --seed 20261224]` | 300 random valid inputs (1–4 profiles, every PFT, zenith 0–75°, truncated crowns, mixed grids), compared with both builds. | `results/random_cases/` |
| `historical_outputs.py` | **Read-only** scan of every `*.out` under the `legacy_roots` folders (the project's `Lidar Simulation` and `Tree Segmentation`). It finds each output's input, verifies the pairing against the output header (level count, dz, G, `GORT input` echo), runs Python and compares every printed number. | `results/historical/files.csv`, `summary.json`; `figures/historical/` (one page per folder + `summary.png`) |
| `make_figures.py` | Figures from the existing outputs; compiles and runs nothing. | `figures/` |
| `check_input_folder.py <folder> [--out file.csv]` | Runs both Fortran builds and Python on **every `.in` file in a folder** and counts identical values per file and in total. | the CSV given with `--out` |
| `reconstruct_harv_inputs.py` | The local HARV inputs (`Gort.in/2025_03_09`) have foliage density = nan. This fills it as in the TEAK tables, Fa = lidar LAI / Li_dz_sum, and skips plots without trees. Only for the Fortran-vs-Python check; not necessarily the inputs of the HARV runs on the JPL server. | `reference/harv_reconstructed/Gort_100,Gort_400/` (47 inputs) |
| `paper_figures.py [--gort-in DIR --run DIR]` | Rebuilds paper Fig. 11 / Fig. 12 (TEAK foliage profiles and waveforms with tree-height histograms) with the multi-cohort curves from Python GORT, and checks those 23 inputs against the Fortran. | `figures/paper/`, `results/paper/` |
| `local_paths.py` | Reads `local_config.json` / environment variables: Fortran folder, gfortran, data folders. | — |
| `gort_compare_gui.py` | **GUI**: enter, edit or load profiles (TEAK and HARV examples), run Fortran and Python on them, and see the overlay plot, a per-cohort foliage panel and an agreement message (identical values, largest difference). Without the Fortran it runs Python only and says so. *Compare existing gort.out...* checks any historical output and finds and verifies its input automatically. See the [user guide, section 8](../../gort-core/USAGE.md#8-the-comparison-gui). | `results/gui_runs/<timestamp>/` (executables cached in `results/gui_runs/_build/`) |
| `gui_backend.py` | GUI logic without any GUI, so it can be tested and scripted. | — |
| `libm_emulation.py` | Optional models of two Fortran runtimes' maths libraries: MinGW `tan` (Windows) and glibc `expf` (Linux, used by the historical executable). They demonstrate that the residual last-bit differences come from those libraries. | — |

Antivirus note: the Fortran-running scripts compile and launch fresh unsigned executables many times. On the development machine this was flagged once (24 Dec 2026). Keep an antivirus exclusion for `results/` or expect alerts.

## Results (24 December 2026; GNU Fortran 13.2.0, Python 3.12.2, NumPy 1.26.4)

| Comparison | Result |
| --- | --- |
| 32 cases, default-real Fortran vs Python single | 256/256 checks; **every value bit-for-bit identical** |
| 32 cases, real8 Fortran vs Python double | 256/256 at rtol 1e-12. Grid, G, gamma, fp and efp exact. 99.9% of pgap/dpdz/wvfm exact (6, 12 and 12 values differ), max diff 5.6e-16 (gfortran `exp` halfway cases) |
| 300 random cases, default-real vs single | 2400/2400 checks; **every value bit-for-bit identical** |
| 300 random cases, real8 vs double | 2400/2400 at rtol 1e-12; max diff 1.1e-15. With MinGW `tan` emulated: G, gamma, fp and efp exact, and the remaining 44 pgap values are proven `exp` halfway cases where Python is the correctly rounded one |
| Original main program, both builds, 31 cases | 31/31; **45,207/45,207 printed numbers character-identical** in each build |
| 23 TEAK plots (paper Fig. 11/12 inputs, `Gort.in/2025_03_28`), default-real vs single | **57,196/57,196 values identical** |
| 47 HARV plots (`reference/harv_reconstructed`), default-real vs single | **81,318/81,318 values identical** |
| 47 HARV plots, real8 vs double | 81,293/81,318 identical; max diff 5.6e-16 (Fortran runtime `exp`/`tan` rounding) |
| **Historical outputs in the legacy folders** | 789 `.out` files. **725 have a verified input, and Python reproduces all 1,209,751 printed numbers character for character.** 669 files match with plain `precision="single"`. The other 56 contain 1–4 numbers per file that differ in the 6th decimal. The cause is glibc's `expf` in the historical Linux executable (ELF x86-64, GCC 8.5.0, `expf@GLIBC_2.27`), and with it emulated all 56 files are identical. 26 outputs were produced from inputs that were later rewritten (their headers do not match the current `.in`). 36 have no input on disk (`OrigGORTOutput/2024_06_19`), and 2 `.out` files are Linux executables. |

Machine-readable evidence is in the `results/` files listed above. Per-case `.in`, `.out` and logs retain the actual comparisons.

## Not covered

* Agreement with old source variants (for example `gort_model/model/gort_lidar.f90`) beyond the historical outputs that happen to be in the folders.
* Scientific accuracy of GORT against lidar.

`make_gui_screenshots.py` (Windows) opens the GUI for about a minute, drives it through its own methods and saves the documentation screenshots to `gort-core/docs/images/`.
