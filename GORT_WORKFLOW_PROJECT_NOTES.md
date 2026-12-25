# GORT workflow and analysis package project notes

Updated: 25 November 2026

## Pick up here

Allen approved `H:/Work/Projects/GORT` as the new project location. The intended architecture is a small Python GORT solver plus a separate standalone package for the broader workflow and analysis. These notes concern the latter; solver details are in [GORT_CORE_PROJECT_NOTES.md](GORT_CORE_PROJECT_NOTES.md).

Current state: the notes were written first, then Allen authorized starting the solver translation. The initial small solver now lives in `gort-core/` and its independent numerical comparisons in `analysis/translation/`. No broader workflow implementation or migration has started. The workflow package name and its data/cache/report layout remain open. Existing desktop files remain unchanged; reference source/input copies are identified by provenance.

## Decisions from Allen

- The broader package should cover the existing Lidar Simulation and Tree Segmentation steps, analysis and related processing.
- It should call the separate Python GORT package rather than duplicate its numerical implementation.
- Analysis of the inputs and comparisons against original GORT outputs are separate responsibilities from the small solver.
- Preserve existing Fortran, notebooks, datasets and original outputs as references during migration.

## Sources inspected

The source root is `C:/Users/allen/Desktop/Work/Scripts/`.

| Folder | Existing role and useful entry points |
| --- | --- |
| `newgort/` | An existing Python package for NEON preparation and tree filtering. `newgort/download_processing.py` concatenates vegetation records and obtains subplot locations; `tree_metrics.py` filters inventories and selects plot types; `utils.py` handles configuration and plot shapes. It is not the Fortran solver translated into Python. |
| `Tree Segmentation/` | Inventory processing, crown allometry, tree/plot objects, height groups, GORT parameter generation, explicit crown profiles and comparisons with small-footprint lidar. Key notebooks: `tree_metrics_updated.ipynb`, `Gort_input_generation.ipynb`, `Gort_input_generation_local_cutoffs.ipynb`, `TEAK_lidz_by_height.ipynb`, `HARV_lidz_by_height.ipynb`, `HARV_forest_param.ipynb`. |
| `small footprint/` | LAS coverage, CRS inspection, footprint/plot clipping, orthophotos and ICESat-2-related workflows. `clip_las.py` and `test_library.ipynb` provide reusable entry points. |
| `Lidar Simulation/` | Redwood and French Guiana simulated-tree inputs, circle/footprint geometry, partial crowns, leaf/branch scenarios, height-resolved profiles, legacy Fortran execution and output comparison. Key notebooks: `lidar_modeling_multi_input_multi_group.ipynb`, `lidar_leaf_area_byheight_multi.ipynb`, `lidar_sim_csv_output_multi.ipynb`, `output_GORT.ipynb`, `output_GORT_local.ipynb`. |

The inspected top-level Tree Segmentation notebooks chiefly characterize trees from inventories and crown assumptions. The search did not identify a point-cloud individual-tree segmentation engine there. Do not claim that such an engine has been located, and do not invent one from the folder name.

The inspected simulation notebooks load pre-existing MATLAB tree scenes such as `rw_alltreeinfo.mat` and `fg_alltreeinfo.mat`. That workflow must be distinguished from generating new 3D scenes. The extent to which scene generation should move into the new package is an open decision.

## Intended workflow boundaries

1. **Input preparation:** load inventories and plot definitions; handle dates, repeated individuals, vegetation status and plot/subplot selection; ingest supported lidar or simulated-tree data.
2. **Tree and crown characterization:** preserve measured dimensions; record any fitted or adopted allometry; calculate crown centers, radii and volumes; apply explicit height groups and plot parameters.
3. **Footprint support:** locate trees relative to plots or circular footprints; account for partial crowns and footprint area; maintain CRS and vertical-height conventions.
4. **GORT parameter construction:** derive tree density, foliage area density, crown-center bounds, radii and optical/PFT inputs; export legacy inputs when needed.
5. **Forward modeling:** call the Python solver for the traditional statistical GORT calculation. Keep the explicit tree/crown profile method identified as a separate method.
6. **Pulse processing:** apply documented pulse broadening, ground extension and normalization separately from the raw solver response.
7. **Analysis and comparisons:** inspect inputs, compare Python with Fortran, compare statistical GORT with explicit crowns and lidar-derived reference profiles, and produce figures/tables with source identities.

These are responsibilities to migrate and verify, not a claim that all are implemented or that the existing notebooks already provide one unified pipeline.

## Keep the methods distinct

- **Traditional GORT:** the Fortran analytical model describes statistical crown-center distributions and combined profiles. The small Python solver is its translation.
- **Explicit crown profiles:** the TEAK/HARV and simulated-scene notebooks calculate height-resolved crown contributions from individual trees and foliage-density assumptions. Their gap and pseudo-waveform calculations are not automatically equivalent to the traditional GORT waveform formula.
- **Small-footprint lidar:** `Tree Segmentation/pargap.py` derives gap, foliage and pseudo-waveform quantities from classified returns. Preserve it as an observation-derived comparator with explicit assumptions.
- **Smoothed waveforms:** IDL `gsmooth.pro`/`gaussf.pro` and the Python notebooks use different kernels or boundary choices in places. Some Python routines also reduce high peaks by a factor such as 0.95. Such changes must be configured and reported, not hidden inside a general smoothing operation.

## Input analysis to build separately

- Plot and group counts; filters applied and excluded records; repeated individual/date handling.
- Measured versus inferred crown dimensions and allometric coefficients.
- Crown depth/height ratios, crown-center distributions, footprint membership and partial-crown weights.
- Tree density, total crown volume, foliage density and the consistency of leaf area with LAI times footprint area.
- Height cutoffs, below/above-cutoff parameter choices and group support.
- Optical inputs, zenith, PFT and height spacing, including values hard-coded in old notebooks.
- Leaf-only versus leaf-plus-branch scenarios. The synthetic examples include reduced foliage/branch-density experiments; do not treat these as interchangeable baseline inputs.

In the inspected inputs, the relationship `Fa = LAI * plot_area / total_crown_volume` is used in several workflows. Check which crown volume, partial-crown weights and leaf/branch definition each implementation uses before consolidating it.

## Comparison analysis to build separately

Keep two explicit questions:

1. **Translation agreement:** does Python reproduce the defined numerical outputs of the selected Fortran source for identical inputs?
2. **Scientific agreement:** how do traditional GORT, explicit tree profiles and lidar-derived profiles compare under stated inputs and spatial support?

For translation comparisons, record the input/source hashes, Fortran compiler settings, Python version, method, height grid and output field. Report signed bias, RMSE, maximum absolute difference, finite/nonfinite counts and endpoint exclusions. Do not report an uninitialized Fortran element as a meaningful model discrepancy.

For scientific comparisons, show vertical profile overlays and residuals, and scatterplots where the compared quantities and samples support them. State alignment, interpolation, smoothing, normalization, plot/footprint area and leaf/branch assumptions. Keep raw and smoothed comparisons separate. Do not optimize height shifts or scale peaks silently to improve agreement.

There are many candidate legacy files: a local inventory found 608 `.in` and 238 `.out` files under Tree Segmentation, and 1,075 `.in` and 552 `.out` under Lidar Simulation. These counts include historical variants and duplicates and do not establish matched cases. Build a source manifest and verified pairing rather than pooling all files.

## Migration cautions

- `newgort/setup.py` declares no dependencies even though its modules import multiple libraries; packaging needs an actual dependency audit.
- Existing notebooks repeat function definitions and contain site-specific constants, paths and experiments. Choose the relevant method explicitly before extracting code.
- Plot types labeled 100/400 need verification against the actual spatial area used in each workflow; labels alone are insufficient.
- Preserve measured data; do not globally apply the TEAK crown allometry or site-specific PFT/optical values to other forests.
- Separate geometry, model calculations, reference matching and plotting so each can be checked independently.
- Shared `gort.in`/`gort.out`, shell commands and working-directory changes in legacy runners are operational patterns to replace with calls to the Python solver, not part of the GORT equations.

## Next work and open decisions

1. Initial numerical translation and controlled reference checks are complete; see the core notes (32 module-level cases, 31 original-driver cases, eight unit tests). This does not yet validate the historical file pairings or migrate scientific input analysis.
2. Select one existing end-to-end case for migration, retaining its source input and outputs. Candidate domains include TEAK/HARV and the Redwood/French Guiana simulation examples; no case has yet been selected.
3. Agree the package names and the workflow's input, cache, result and report layout before creating implementation outputs.
4. Migrate input preparation and diagnostics for that case, then connect the solver and independent comparison analysis.
5. Expand to other sites and scenarios only after the first case is reproducible and discrepancies are explained.

No site validation, end-to-end workflow completion or new scientific simulation result is claimed at this stage. Numerical translation agreement is limited to the controlled cases documented in the core notes and separate comparison analysis.
