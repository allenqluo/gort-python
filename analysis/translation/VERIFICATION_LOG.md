# GORT Python translation: verification log

Each entry records what was checked, how, and the outcome. Newest first.

## 24 December 2026 (part 2): differences removed and explained; historical outputs; GUI

Allen saw differences in the first set of figures and asked for them to be fixed. He also asked for a comparison with the results already in his folders and a GUI for feeding in data.

### What the visible differences were

| Difference in the part-1 figures | Size | Cause | Resolution |
| --- | --- | --- | --- |
| Python double vs real8 Fortran | ≤ 8e-15 | (a) NumPy's pairwise `np.sum` vs Fortran's sequential `sum(fp(i:N))`; (b) for combined profiles Python formed `2Σrhol/(3Σrhos)` while the Fortran averages first; (c) the platform `math.exp` / `math.tan` (Windows CRT) are not always correctly rounded | Solver now sums sequentially and follows the Fortran operation order; `exp`/`cos`/`tan` are correctly rounded (40-digit `decimal`) |
| Python double vs default-real Fortran | ≤ 4.8e-6 | Single vs double precision, not translation | New `run_gort(..., precision="single")` computes every operation in float32 in the Fortran's order |
| Python vs original program text | ≤ 5e-7 | The program prints six decimals (F10.6) | Compared as text: identical |

### Solver changes (`gort-core` 0.2.0a1)

* `precision="double"` (default, unchanged API) or `"single"`.
* Fortran operation order throughout: sequential tail sums, average-then-ratio for optical coefficients, and float32 rounding of every intermediate value in single mode.
* Correctly rounded `exp`/`cos`/`tan` make the results platform-independent.
* No equation, grid rule or policy changed. Tests: 10/10. The new test requires single mode to equal the default-real fixtures bit for bit, and double mode to agree with the real8 fixtures at rtol 1e-12 (previously 1e-9).

### Results after the changes

| Comparison | Exact values |
| --- | --- |
| 32 cases: default-real Fortran vs Python single | **100% in all 8 fields** (e.g. waveform 15,708/15,708) |
| 32 cases: real8 Fortran vs Python double | grid, G, gamma, fp, efp 100%; pgap 15,756/15,762; dpdz 15,750/15,762; wvfm 15,696/15,708 |
| 300 random cases: default-real vs single | **100% in all fields** (192,280/192,280 waveform values) |
| 300 random cases: real8 vs double | G 654/654, fp 100%, gamma 645/654, pgap 191,727/192,518; max diff 1.1e-15 |
| same with MinGW `tan` emulated | gamma 654/654, efp 100%, pgap 192,474/192,518 |
| original program (unchanged), both builds | 45,207/45,207 printed numbers identical in each |

**Attribution of the last real8 differences.** Each step was tested:
* Calling `msvcrt.dll` `tan` makes gamma match in 654/654 profiles. So gfortran/MinGW takes `tan` from msvcrt, which is sometimes 1 ulp from correct.
* For each remaining pgap mismatch, the exact exponential was computed to 60 digits. In all 44 random cases (and all 6 reference cases) the true value lies within 0.0004 ulp of halfway between two doubles. Python's value is correctly rounded (≤ 0.5000 ulp), and gfortran's `exp` rounds the other way (≤ 0.5004 ulp).

These differences cannot be removed without copying a particular C runtime's algorithm, and on them Python is the more accurate. dpdz and wvfm mismatches are those same pgap values propagated.

**New Fortran bug found (no effect on results).** `run_convolute_gort`, `convolute` and `interpolate_profile` contain debug prints of element 10 (`print *, tmp_fp(10)` etc.). In combined mode a profile with fewer than 10 height levels makes them read out of bounds. Random case `random_0049` has a 4.35 m layer at dz = 1 m, giving 6 levels. With `-fcheck=all` the program stops; otherwise it prints garbage and continues. Such cases are compared using `-fcheck=all,no-bounds`, and they agree exactly.

### Historical outputs (Allen's existing results)

`historical_outputs.py` scanned 789 `.out` files under `Desktop/Work/Scripts/Lidar Simulation` and `Tree Segmentation`, read-only. The pairing of each output with its input is verified from the output header. Results:

* **725 outputs with a verified input. Python reproduces 1,209,751 / 1,209,751 printed numbers character for character.**
  * 669 files: identical with plain `precision="single"`.
  * 56 files (1–4 numbers each, 93 in total): the 6th decimal differs. The historical executable `Lidar Simulation/model/gort_lidar` is a Linux binary (ELF x86-64, GCC 8.5.0, `expf@GLIBC_2.27`), built per `readme.run` with a plain `gfortran` (default real). glibc's `expf` has 0.502-ulp accuracy, so it occasionally rounds a float32 gap probability differently, and dpdz (÷ 2dz) and the waveform amplify that into the 6th decimal. A bit-faithful model of glibc `expf` (`libm_emulation.py`, from glibc `e_expf.c`) makes **all 56 identical**, with and without FMA.
  * Pairings that needed rules beyond the mirrored folder (all confirmed by the header): `TEAK_GORT/Output` → `Input`; `origLD30th` outputs ↔ `origFD30th` inputs; `2024_11_13a` outputs ↔ `2024_11_13` inputs. `gort_model/model/gort.out`, which the core notes had flagged as inconsistent with its `gort.in`, is exactly profile 1 of that two-profile input.
* 26 outputs whose header does not match the current input. These are mainly `Gort.out/2024_11_12` (single-layer results, while the `.in` files were rewritten on 13 Nov with 2–3 layers). They are not translation results.
* 36 outputs without any input on disk (`OrigGORTOutput/2024_06_19`).
* 2 `.out` files that are Linux executables (`a.out`, `gort_model/model/*.out`).

Figures: `figures/historical/summary.png` and one page per folder (96 pages). Each page shows the stored waveform (red dots) under the Python waveform (blue line) and the identical-number count per file.

### GUI

`gort_compare_gui.py` (Tkinter + matplotlib) with logic in `gui_backend.py`:
* Enter profiles in a table, load or save `gort.in`, or pick an example.
* Select the real8 and/or default-real build, plus optional MinGW `tan` emulation.
* Run Fortran and Python and view exact-match counts per field, with overlay and |Python − Fortran| plots for any field and column.
* *Compare existing gort.out...* finds and verifies the input of a historical output and compares double, single and single + glibc `expf`.

The back end was tested headlessly: the two original inputs in both builds, the out-of-bounds case, input validation, a historical file needing glibc (1445/1445 identical) and rejection of a rewritten input. The window itself was not opened by the agent, because opening it would act on Allen's desktop.

## 24 December 2026 (part 1): independent re-review, rerun, first figures

**Question.** Does `gort-core` reproduce the Fortran GORT (`reference/gort_lidar.f90`, SHA256 `a07c70dc…05e7fe`)? If not, fix it.

* **Line-by-line review** of every routine (`get_G`, `get_analytical_clump`, height grids and their 0.999 rounding rule, `get_foliage_profile` and `height_function1–4`, `T`, `dpdz`, waveform, `convolute`/`interpolate_profile`, optical averaging) found no equation, grid or branch error.
* **Clarified:** for combined profiles with different zenith angles, the Fortran continues with mixed angles, because `exit` only leaves the checking loop. Python rejects such input. Added to the package README.
* **Reruns** reproduced the 25 November record: 8/8 unit tests; real8 256/256 at rtol 1e-9 (max 8e-15); default real 256/256 at rtol 1e-4 (max 4.8e-6); original driver 31/31 at 5.1e-7.
* **First figures** were added in `figures/`. They showed the residual differences above, which were fixed in part 2.

### Operational note

Compiling the Fortran reference and launching fresh unsigned `.exe` files many times in a row was flagged once by the antivirus on this machine. Allen planned an exclusion for the results folder and later reported that the alerts had stopped. `make_figures.py`, `historical_outputs.py` and the unit tests do not launch executables.

## 2026-12-24: paper Fig. 11 / Fig. 12 rebuilt with Python GORT
- Source: JPL figs4paper_v5.pptx slides 13-14; code plot_combined / plot_combined_with_waveforms in
  Tree Segmentation/TEAK_lidz_by_height.ipynb. Script: paper_figures.py -> figures/paper/fig11_*, fig12_*.
- Green multi-cohort curve now from Python GORT (single) on Gort.in/2025_03_28 (23 TEAK plots); other layers from the
  notebook's saved 2025_03_29 run (fp/ and waveform/ rmse CSVs, tree_height_histogram.csv, TEAK_pgap_list.pkl).
- Fortran default real on the same 23 inputs: 57,196/57,196 values identical to Python (results/paper/fig11_12_fortran_check.csv).
- Not the exact paper run: the paper version read Gort.out/2025_03_31 (JPL server), whose inputs are not on this PC.
  Plots 002, 012, 019, 020, 044 differ (2025_03_29 used custom per-plot CD/H); the others match the paper's shapes.

## 2026-12-25: HARV inputs
- The 51 local HARV inputs (Tree Segmentation/Gort/Gort.in/2025_03_09) all have foliage density (column 2) = nan; 4 have
  no trees. No HARV Fortran outputs exist on this PC (the HARV notebook read Gort.out/2025_03_09 on the JPL server), so
  the historical scan contained no HARV.
- reconstruct_harv_inputs.py fills Fa = small_footprint_lidar_LAI / Li_dz_sum (the formula of the TEAK tables; LAI from
  HARV_smfp_LAI.csv, Li_dz_sum from output/2025_03_03) -> reference/harv_reconstructed (47 inputs, 1-4 cohorts).
  Not guaranteed equal to the server's HARV inputs.
- check_input_folder.py on them: default real Fortran vs Python single 81,318/81,318 identical; real8 vs double
  81,293/81,318 identical, max |diff| 5.6e-16 (Fortran runtime exp/tan rounding, as for TEAK).
  Per file: results/harv_reconstructed_check.csv.
