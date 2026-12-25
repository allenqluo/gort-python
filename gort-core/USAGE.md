# GORT in Python: user guide

This guide is for someone who has never used GORT before. It explains what the model does, what every input means, how to run it, and how to read the results.

---

## 1. What GORT does

GORT (Geometric Optical and Radiative Transfer, Wenge Ni-Meister) simulates the **lidar waveform** returned by a forest. You describe the forest statistically, not tree by tree:

* how many tree crowns there are per square metre
* how dense the leaves are inside a crown
* how big the crowns are (ellipsoids with a horizontal and a vertical radius)
* between which heights the crown centres lie

GORT then computes, for every height from the ground to the top of the canopy:

* how much foliage there is
* the probability that the laser passes through without hitting anything (gap probability)
* the simulated waveform, i.e. how much laser energy comes back from each height, including the ground return

This package (`gort`) is an exact Python translation of the original Fortran program (`gort_lidar.f90`). Given the same input it gives the same numbers; see section 10.

---

## 2. Installation (once)

You need Python 3.10 or newer, plus NumPy. Matplotlib is only needed for plotting and the GUI.

```sh
cd gort-python/gort-core
python -m pip install -e .
```

Check that it works:

```sh
python -c "import gort; print(gort.__version__)"
```

---

## 3. Quick start (2 minutes)

```python
from gort import GortInput, run_gort

forest = GortInput(
    dens_tree=0.0116,       # trees per m2 (0.0116 m-2 = 116 trees per hectare)
    dens_foliage=3.52,      # leaf area per crown volume (m2/m3)
    h1=10.8, h2=23.9,       # crown centres lie between 10.8 m and 23.9 m
    dz=0.1,                 # vertical resolution of the output (m)
    horz_radius=4.16,       # crown radius, horizontal (m)
    vert_radius=7.71,       # crown radius, vertical (m)
    zenith=0.0,             # 0 = laser pointing straight down (degrees)
    rhol=0.4291,            # leaf reflectance
    taul=0.4239,            # leaf transmittance (read but NOT used by GORT)
    rhos=0.35156,           # ground reflectance
    pft=1,                  # plant functional type 1 = temperate needleleaf evergreen
)

result = run_gort(forest)

print(result.height_levels[:5])   # heights in metres: 0.0, 0.1, 0.2, ...
print(result.wvfm[:5, 0])         # waveform at those heights
```

The same thing from an existing input file:

```python
from gort import read_input, run_gort, write_output

profiles = read_input("TEAK_002.in")
result = run_gort(profiles)
write_output("TEAK_002_python.out", result)
```

---

## 4. The input parameters

Each **profile** (one crown layer) has 12 values, always in this order:

| # | Name | Meaning | Unit | Typical values | Must be |
|---|------|---------|------|----------------|---------|
| 1 | `dens_tree` | Number of tree crowns per square metre of ground | trees/m² | 0.005 – 0.05 (multiply by 10,000 for trees per hectare) | ≥ 0 |
| 2 | `dens_foliage` | Leaf area inside one crown, per unit of crown volume | m²/m³ (m⁻¹) | 0.15 – 3.5 | > 0 |
| 3 | `h1` | Lowest height of a crown **centre** | m | 0.1 – 20 | > 0 and < `h2` |
| 4 | `h2` | Highest height of a crown **centre** | m | 7 – 35 | > `h1` |
| 5 | `dz` | Height step of the output (vertical resolution) | m | 0.1 | > 0 |
| 6 | `horz_radius` | Horizontal radius of a crown (half the crown width) | m | 0.5 – 5 | > 0 |
| 7 | `vert_radius` | Vertical radius of a crown (half the crown depth) | m | 2 – 16 | > 0 |
| 8 | `zenith` | Angle of the laser beam from vertical | degrees | 0 (nadir) | 0 ≤ zenith < 90 |
| 9 | `rhol` | Leaf reflectance at the laser wavelength | – | 0.43 | > 0 |
| 10 | `taul` | Leaf transmittance. **Not used in any calculation**; kept so old files still read | – | 0.42 | any |
| 11 | `rhos` | Ground (background) reflectance | – | 0.35 | > 0 |
| 12 | `pft` | Plant functional type (sets the leaf angle distribution, see below) | integer | 1 | 1 – 16 |

### What the crown parameters describe

Every crown is an ellipsoid. Its centre lies somewhere between `h1` and `h2`, uniformly spread. So:

* the **lowest foliage** is at `h1 − vert_radius` (cut off at the ground if negative)
* the **canopy top** is at `h2 + vert_radius`
* the output heights run from **0 (ground)** to **`h2 + vert_radius`** in steps of `dz`

Example: `h1 = 10.8`, `h2 = 23.9` and `vert_radius = 7.71` give foliage from 3.1 m to 31.6 m, with output rows at 0, 0.1, 0.2, … 31.5 and a last row at exactly 31.61 m (318 rows).

### Plant functional types (`pft`)

Only the leaf angle distribution depends on `pft`. It sets the leaf orientation factor `G`.

| pft | Type | | pft | Type |
|---|---|---|---|---|
| 1 | needleleaf evergreen, temperate tree | | 9 | broadleaf evergreen shrub |
| 2 | needleleaf evergreen, boreal tree | | 10 | broadleaf deciduous temperate shrub |
| 3 | needleleaf deciduous, boreal tree | | 11 | broadleaf deciduous boreal shrub |
| 4 | broadleaf evergreen, tropical tree | | 12 | C3 arctic grass |
| 5 | broadleaf evergreen, temperate tree | | 13 | C3 non-arctic grass |
| 6 | broadleaf deciduous, tropical tree | | 14 | C4 grass |
| 7 | broadleaf deciduous, temperate tree | | 15 | crop 1 (e.g. corn) |
| 8 | broadleaf deciduous, boreal tree | | 16 | crop 2 (e.g. wheat) |

There are only four leaf angle classes, so at any zenith angle types 1, 2, 3, 6 and 9 give the same `G`. So do 4 and 5; 7, 8, 10 and 11; and 12–16.

---

## 5. Several crown layers (multi-profile runs)

A forest often has more than one layer, for example tall overstory trees plus small understory trees. Give one profile per layer; GORT adds the layers' foliage together and computes one waveform.

```python
from gort import GortInput, run_gort

overstory  = GortInput(0.035, 0.686, 17.18, 31.75, 0.1, 4.11, 16.31, 0.0, 0.4291, 0.4239, 0.35156, 1)
understory = GortInput(0.035, 0.686,  0.13, 12.22, 0.1, 1.68,  4.12, 0.0, 0.4291, 0.4239, 0.35156, 1)

result = run_gort([overstory, understory])
```

Rules for combined layers:

* All layers must have the **same `zenith`**.
* The output runs from 0 to the highest canopy top of all layers. The height step is the smallest `dz` of all layers.
* `rhol` and `rhos` are averaged over the layers. This is a plain average, not weighted.
* `result.G` and `result.gamma` have one value per layer.

---

## 6. The `.in` file format

A `.in` file is plain text:

```
2
0.035	0.686	17.1753	31.7547	0.1	4.1125	16.31	0.00	0.4291	0.4239	0.35156	1
0.035	0.686	0.1271	12.2209	0.1	1.675	4.116	0.00	0.4291	0.4239	0.35156	1
```

* **Line 1:** the number of profiles (layers).
* **Then one line per profile:** the 12 values in the order of the table in section 4, separated by spaces or tabs. The last value (`pft`) is an integer.

Write one from Python:

```python
from gort import GortInput, write_input

layer = GortInput(0.0116, 3.52, 10.8, 23.9, 0.1, 4.16, 7.71, 0.0, 0.4291, 0.4239, 0.35156, 1)
write_input("my_forest.in", [layer])          # a list of profiles, one per layer
```

Read one back:

```python
from gort import read_input
profiles = read_input("my_forest.in")          # list of GortInput
print(profiles[0].h2)
```

Change one parameter of an existing profile:

```python
from dataclasses import replace
denser = replace(profiles[0], dens_foliage=5.0)
```

---

## 7. Running GORT

### From Python

```python
result = run_gort(profiles)                       # one GortInput or a list of them
result = run_gort(profiles, precision="single")   # reproduce old Fortran outputs exactly (section 10)
```

### From the command line

```sh
python -m gort my_forest.in my_forest.out
python -m gort my_forest.in my_forest.out --precision single
```

### With the GUI

The GUI runs GORT and compares the Python result with the original Fortran. Full instructions are in section 8.

```sh
python analysis/translation/gort_compare_gui.py
```

---

## 8. The comparison GUI

The GUI lets you type or load GORT inputs and run both the **original Fortran** and the **Python** version on them. It then shows how closely they agree, as numbers and as plots. It can also check `.out` files that the original Fortran produced earlier.

![The comparison GUI after running a two-cohort TEAK plot](docs/images/gui_teak_comparison.png)

*TEAK_013 (two cohorts) run in both Fortran builds and Python. Left: run summary. Middle: waveform, Python line with
Fortran markers on top. Right: each cohort's foliage profile and their sum. Bottom: agreement message, green = identical.*

**What it can do**

| Feature | Details |
|---|---|
| Enter your own inputs | Editable table, one row per crown layer (cohort), 12 GORT parameters with units. Add or remove layers. |
| Load and save `.in` files | **Load gort.in…** / **Save gort.in…**, same format as the original program. |
| Real examples | Multi-cohort TEAK plots (with their original Fortran outputs) and HARV plots in the **Example:** list. |
| Run Fortran and Python on the same input | Two builds: 64-bit (real8) vs Python double, and the Fortran as written (32-bit) vs Python single. |
| Python only, without the Fortran | If the Fortran source or gfortran is missing, a run shows the Python curves, and the message box says there is no Fortran comparison and why. |
| Check existing `.out` files | Compares stored outputs of the original program with Python, number by number (no Fortran needed). |
| Plots | Python vs Fortran overlay for waveform, gap probability, dP/dz, foliage profile or effective profile (unclumped or clumped), plus a cohort panel showing each layer's foliage profile and their sum. |
| Agreement message | Under the plot: how many values are identical and the largest difference, green when they agree, red when they differ. |
| Stays consistent | Editing a value, adding or removing a layer, or loading a new input clears the results of the old input and redraws the cohort panel. |

### Starting it

```sh
python analysis/translation/gort_compare_gui.py
```

Requirements:
* Python with NumPy and matplotlib.
* To run the Fortran: gfortran and the original Fortran source. **The Fortran source is not in the repository.** Put `gort_lidar.f90` (and `original_driver.f90`) in a folder, copy `analysis/translation/local_config.example.json` to `local_config.json` and set `fortran_dir` and `gfortran` there (or set the environment variables `GORT_FORTRAN_DIR` and `GORT_GFORTRAN`).
* **Without the Fortran** the GUI still works. **3. Run Fortran + Python** runs Python only and plots the Python curves (solid line = double, dashed = single). The message box, in orange, says *No Fortran comparison* and gives the reason, for example where the source was expected.

  ![Python-only run: orange message, no Fortran comparison](docs/images/gui_python_only.png)
* Checking existing `.out` files (**Compare existing gort.out…**) needs neither gfortran nor the Fortran source.

The window has four parts, from top to bottom: the input table, the build options, the run buttons, and the results (summary on the left, plots on the right).

### Step 1: enter the input profiles

The table at the top has **one row per crown layer**. Its 12 columns are the parameters of section 4, in the same order, with units in the headers. It starts with a real two-cohort TEAK plot (TEAK_013: an overstory and an understory, canopy top 45 m).

| Button | What it does |
|---|---|
| **Add profile** | Adds a row (a copy of the last row), for multi-layer runs |
| **Remove last** | Removes the bottom row (at least one row stays) |
| **Load gort.in…** | Fills the table from an existing `.in` file |
| **Save gort.in…** | Saves the table as a `.in` file |
| **Example:** drop-down | Loads a real input. TEAK_013, TEAK_010, TEAK_019 and TEAK_043 are multi-cohort TEAK plots (2–3 cohorts); copies of them and of their original Fortran outputs are in `analysis/translation/reference/examples/`. HARV_016, HARV_045 and HARV_037 are multi-cohort HARV plots (3–4 cohorts) from `analysis/translation/reference/harv_reconstructed/`. Their foliage density was rebuilt because it was missing from the local inputs, and there is no stored Fortran output for them, so use **3. Run Fortran + Python**. Also available: a redwood single layer and a two-layer case. |

**Entering your own values:** click any cell and type a new value. You can start from an example or a loaded file and change it, or build a canopy from scratch with **Add profile**. After you press Enter or click into another cell, the cohort panel redraws with the new profiles. Results from the previous inputs are cleared, and the message box says *Inputs changed since the last run*. Then press **3. Run Fortran + Python** to run both programs on your values. Use **Save gort.in…** to keep them.

All rows must have the same zenith. If a value is invalid, a message explains which profile is wrong and why (see section 11).

### Step 2: choose what to compare

| Setting | Meaning |
|---|---|
| **gfortran:** box and **…** | Path to the Fortran compiler. Use **…** to browse for it. |
| **real8 build vs Python double** | Compiles the Fortran in 64-bit precision and compares it with Python's default (double) mode |
| **default-real build vs Python single** | Compiles the Fortran exactly as written (32-bit, how the original executable was built) and compares it with Python `precision="single"` |
| **emulate MinGW tan()** | Advanced, Windows and real8 only. Imitates the Windows Fortran runtime's `tan` function to remove the last ~1e-16 differences. Normally leave it off. |

Tick at least one build. With both ticked you get two comparisons.

### Step 3: run

Press **3. Run Fortran + Python**. The status text next to the buttons shows progress:
* The first run of each build compiles the Fortran, which takes a few seconds. The compiled program is reused afterwards.
* When it finishes, the status reads **ALL PASS** or **DIFFERENCES ABOVE TOLERANCE**.

The program stays responsive while running.

### Step 4: read the results

**Summary (left panel).** For each build there is one block:

```
default_real Fortran vs Python single  PASS
  height_levels  exact       318/318  max|diff| 0.00e+00
  ...
  wvfm           exact       634/634  max|diff| 0.00e+00
```

* **exact a/b**: how many of the b values are bit-for-bit identical between Fortran and Python
* **max|diff|**: the largest difference
* **PASS**: all fields agree within the tolerance (rtol 1e-12 for double, 1e-5 for single)

What to expect:
* **default-real vs single:** 100% exact.
* **real8 vs double:** almost all exact. Any remaining differences are about 1e-16, caused by the Fortran runtime's maths library.

The last line shows the folder where the run's files were saved.

**Plots (right panel).** Choose what to plot with the two drop-downs next to **Plot:**
* **field**: waveform, gap probability, dP/dz, foliage profile or effective profile
* **column**: unclumped or clumped (only for gap probability, dP/dz and waveform; section 9)

The plot overlays Python (blue line) and the Fortran (orange circles = real8, green crosses = default real) against height. The waveform uses a log-like axis so that the small canopy returns and the large ground return are both visible.

**The cohort panel** (right of the main plot, same height axis) shows the foliage profile of each cohort in the input table on its own (coloured lines). The legend gives each cohort's crown-centre heights and trees per hectare. The dashed black line is all cohorts combined, which is the profile GORT uses. The panel shows as soon as an input is loaded, before any run.

**The message box under the plot** gives the agreement for the field and column being plotted, one line per comparison, for example:

```
waveform (wvfm) (unclumped):
Fortran default_real vs Python single: 448/448 identical (100.00%), 0 differ, max |diff| 0.0e+00
```

It is green when everything agrees and red when values differ. It updates when you change the field or column.

Use the matplotlib toolbar under the plot to zoom, pan or save the figure.

![HARV_016, four cohorts, foliage profile view](docs/images/gui_harv_foliage.png)

*HARV_016 (four cohorts) with **Plot:** set to the foliage profile. The cohort panel shows how the four layers add up to
the two-peaked profile; Fortran and Python agree on all 228 values.*

### Checking an existing `.out` file (no Fortran needed)

Press **Compare existing gort.out…** and pick a `.out` file made by the original program, for example from `Lidar Simulation/OrigGORTOutput/...` or `Tree Segmentation/Gort/Gort.out/...`.

* The GUI looks for the matching `.in` (same name; `OrigGORTOutput` → `OrigGORTInput`; `Gort.out` → `Gort.in`). It checks it against the `.out` header and loads it into the table.
* If an `.in` is found but does not match the `.out` (for example, it was regenerated later), the GUI asks whether to use the values currently in the table instead.
* If no `.in` is found at all, it compares against the values currently in the table. Enter the right values first in that case.

The summary then shows, for Python double, single and single + glibc `expf` (the Linux maths library of the old executable), how many printed numbers are identical. For old outputs, **single + glibc expf** should give, for example, `1445/1445`. The plot shows the stored values (red dots) against Python. The message box under it gives, for each Python variant, how many of the plotted values print identically to the file.

The `.out` file stores six decimals, so differences up to 5e-7 are only rounding.

![Checking the stored TEAK_043 output against Python](docs/images/gui_existing_out.png)

*The stored TEAK_043 output (red dots) against Python. Python single reproduces all 109 plotted waveform values as
printed; double differs only by rounding, because the old outputs were made with the 32-bit Fortran. The box is green
when any Python variant reproduces the file. The **Example:** box is empty because the input came from the file.*

### Files

Each run writes its `gort.in`, the Fortran output, logs and a `comparison_*.json` to:

```
analysis/translation/results/gui_runs/<date_time>/
```

Compiled Fortran programs are kept in `results/gui_runs/_build/`. The GUI never changes your original files.

### Problems

| Problem | Fix |
|---|---|
| Message box says "No Fortran comparison: the Fortran source is not installed" | Set `fortran_dir` in `analysis/translation/local_config.json` (see Starting it). Python results are still shown. |
| Message box says "No Fortran comparison: gfortran not found" | Set the correct gfortran path in the **gfortran:** box or in `local_config.json` |
| Antivirus warning when running | The GUI compiles and starts a small Fortran program. Add an antivirus exclusion for `analysis/translation/results/`. |
| "Invalid input" message | A value is missing, not a number, or outside its range (section 4) |
| A note about "debug print of fp(10)" | Harmless. The original Fortran has a debug print that fails for layers with fewer than 10 height levels; the comparison is rerun without that check. |

---

## 9. Understanding the results

`run_gort` returns a `GortResult`. Each output row is one height.

| Field | Shape | Meaning |
|-------|-------|---------|
| `height_levels` | (n,) | Height of each row, m. Row 0 is the ground. |
| `fp` | (n,) | Foliage profile: leaf area density × `G`, m²/m³ |
| `efp` | (n,) | Effective foliage profile: `fp` × clumping factor `gamma` |
| `pgap` | (n, 2) | Gap probability: chance that the laser gets from the top of the canopy down to this height without hitting a leaf (0–1) |
| `dpdz` | (n, 2) | Change of the gap probability with height. **Row 0** is the gap probability at the ground (the fraction of the beam reaching the ground). |
| `wvfm` | (n, 2) | Simulated lidar waveform. **Row 0** is the ground return (per metre); the other rows are the canopy return from each height. |
| `G` | (layers,) | Leaf orientation factor of each layer (from `pft` and `zenith`) |
| `gamma` | (layers,) | Clumping factor of each layer (< 1: leaves are bunched into crowns, so the canopy is more open than evenly spread leaves would be) |
| `waveform_defined` | (n,) | `False` where the waveform is undefined; see below |

**Column 0 or 1? (unclumped or clumped)** `pgap`, `dpdz` and `wvfm` have two columns. They differ only in how the leaves are assumed to be arranged when GORT works out how much laser light gets through:

* column **0 = unclumped**: the leaves are spread evenly through the canopy layer, like a uniform fog of foliage. The gap probability is computed from the foliage profile `fp`.
* column **1 = clumped**: in a real forest the leaves are bunched into tree crowns with open gaps between them, so for the same leaf area more light gets through. GORT describes this with the clumping factor `gamma` (one per layer, below 1 when leaves are bunched; it depends on crown size, tree density and foliage density). The gap probability is computed from the effective foliage profile `efp = gamma × fp`.

The clumped canopy is more open, so the clumped column sends more energy to the lower canopy and gives a stronger ground return.

The original Fortran program wrote **only column 0 (unclumped)** to its `.out` file. All existing `.out` files, and figures made from them, are therefore unclumped. In the GUI, **column** next to **Plot:** switches between the two; the default is unclumped.

**Undefined last value.** For a single-layer run, the original Fortran never computes the waveform at the top height. Python returns `NaN` there and sets `waveform_defined[-1] = False`. Multi-layer runs do compute it.

### Plot a waveform

```python
import matplotlib.pyplot as plt
from gort import read_input, run_gort

result = run_gort(read_input("my_forest.in"))
z = result.height_levels
plt.plot(result.wvfm[1:, 0], z[1:], label="canopy, unclumped")
plt.plot(result.wvfm[1:, 1], z[1:], label="canopy, clumped")
plt.xlabel("waveform"); plt.ylabel("height (m)"); plt.legend(); plt.show()
print("ground return:", result.wvfm[0])
```

### The `.out` file

`write_output` writes the same six columns as the original program: height, fp, efp, pgap, dpdz, wvfm (unclumped). It writes more digits than the original, and it puts `G` and `gamma` in the header.

---

## 10. Double or single precision?

| | `precision="double"` (default) | `precision="single"` |
|---|---|---|
| Arithmetic | 64-bit | 32-bit, like the original Fortran (`gfortran gort_lidar.f90 ...` with default settings) |
| Use for | new work | reproducing old `.out` files exactly |
| Agreement | same as the Fortran compiled in double precision (to ~1e-16) | identical to the original Fortran |

The two precisions differ by about one millionth, which is the rounding of 32-bit numbers. That difference has no scientific meaning.

### What "default real" and "real8" mean

Both are the **same Fortran code**; only the number of bytes used to store each decimal number differs.

* **Default real (32-bit, single precision, about 7 significant digits).** In Fortran a variable declared `real` gets 4 bytes unless told otherwise. GORT's source uses plain `real`, so a normal compile (`gfortran gort_lidar.f90 ...`) gives 32-bit arithmetic. **This is how the original executable was built.** Python equivalent: `precision="single"`.
* **real8 (64-bit, double precision, about 16 significant digits).** "real8" means an 8-byte real (the old spelling is `real*8`). It is the same, unedited source compiled with the gfortran flag `-fdefault-real-8`, which makes every `real` 8 bytes. It was never used for production runs; it is used here to check Python's double mode. Python equivalent: `precision="double"`.

### What settings the existing TEAK and HARV outputs were made with

* **TEAK** (`Tree Segmentation/Gort/Gort.out`, 237 files, all TEAK): **default real (32-bit), unclumped**, run with the Linux executable on the JPL server (GCC 8.5.0). Of the 211 outputs whose input is still on disk, 200 are reproduced exactly by `precision="single"`. The other 11 differ in the 6th decimal of a few numbers because of the Linux maths library (`expf`); with that emulated, they are identical too. None match the 64-bit build. The other 26 were made from inputs that were later rewritten.
* **HARV**: no HARV outputs are on the development PC (the HARV notebook read `Gort.out/2025_03_09` on the JPL server), so this could not be checked. They were most likely made with the same executable, so also 32-bit and unclumped. The local HARV inputs have foliage density `nan`; see `analysis/translation/reconstruct_harv_inputs.py`.
* **After GORT** the analysis notebooks (for example `TEAK_lidz_by_height.ipynb`) process the output further. The foliage curves are plotted as `fp × 2`. The waveforms are smoothed with a Gaussian (sigma = int(0.6/dz) + 1 levels) and extended 10 m below the ground. That is not part of GORT; `analysis/translation/paper_figures.py` repeats it.

**To reproduce an existing output:** use `precision="single"` and column 0 (`result.wvfm[:, 0]`, and so on). For new work, `precision="double"` is more accurate; the difference is only rounding.

Checked on 24 Dec 2026: the original program's existing `.out` files in `Lidar Simulation/OrigGORTOutput` and `Tree Segmentation/Gort/Gort.out` that have their `.in` on disk (725 files, 1.2 million numbers) were reproduced digit for digit with `precision="single"`. In 56 of them a few numbers differ in the 6th decimal place, because of the Linux maths library the old executable used.

---

## 11. Error messages

GORT stops with a clear message instead of producing nonsense.

| Message | Fix |
|---|---|
| `pft must be an integer from 1 to 16` | Use one of the types in section 4 |
| `dens_tree must be nonnegative and dens_foliage positive` | Foliage density 0 is not allowed (the clumping formula divides by it); tree density 0 is allowed (bare ground) |
| `Crown-center bounds must satisfy 0 < h1 < h2` | `h1` must be above 0 and below `h2` |
| `dz, crown radii, rhol and rhos must be positive` | Check for zeros or negatives |
| `zenith must satisfy 0 <= zenith < 90 degrees` | 90° (horizontal beam) is not allowed |
| `All profiles must have the same zenith angle` | Use one zenith for all layers |
| `Profile count does not match the input records` | The first line of the `.in` file must equal the number of profile lines |
| `Each profile requires 11 real values and one integer PFT` | A profile line has a missing or extra value |

---

## 12. Where things are

| What | Where |
|---|---|
| The Python package | `gort-core/src/gort/` |
| Technical notes (translation decisions, precision, legacy quirks) | `gort-core/README.md` |
| Comparison with the Fortran (scripts, figures, GUI) | `analysis/translation/` |
| Record of what was checked and the results | `analysis/translation/VERIFICATION_LOG.md` |
| Original Fortran source (not in the repository) | the folder set as `fortran_dir` in `analysis/translation/local_config.json` |
