# Python GORT solver project notes

Updated: 24 December 2026

## Pick up here

Allen has approved a new project at `H:/Work/Projects/GORT`. There will be two separate packages: a small Python GORT solver and a standalone workflow/analysis package that calls it. These notes concern the solver. The companion file is [GORT_WORKFLOW_PROJECT_NOTES.md](GORT_WORKFLOW_PROJECT_NOTES.md).

Current state: Allen requested starting the translation after the two-package notes were written. Initial implementation is in `gort-core/`, local distribution `gort-core`, import `gort`. Separate comparison scripts and results are in `analysis/translation/`. No public package registration or repository was created. The original desktop sources remain unchanged.

Validation completed 25 November: 32 cases, 256 field-group comparisons against the unchanged numerical module compiled with GNU Fortran 13.2.0 in real8; all pass at rtol 1e-9 / atol 1e-10. Largest waveform difference 7.994e-15. The default-real build also passes 256 checks at its separately recorded precision-study tolerances (rtol 1e-4 / atol 1e-5); maximum waveform difference 4.792e-6. The unchanged original main program passes 31 supported one-/two-profile cases at atol 5.1e-7 (six-decimal output). Three profiles are checked through the validation driver because of the original main program's header format. Eight unit tests pass, including the independently generated fixtures, repeated calls, I/O and invalid-domain checks. These establish scoped numerical translation agreement, not ecological validation or historical-binary identity.

Re-verification and exactness work, 24 December 2026 (details: `analysis/translation/VERIFICATION_LOG.md`):

* `gort-core` 0.2.0a1 adds `run_gort(..., precision="single")`. It computes in float32, as the historical executable did: a plain gfortran build on Linux, default real.
* Both precision modes follow the Fortran operation order: sequential sums, and averaging optical coefficients before the ratio. They use correctly rounded exp/cos/tan.
* No equation or policy changed.

Results:
* **Single mode vs fresh default-real Fortran:** bit-for-bit identical on 32 reference + 300 random cases.
* **Double mode vs real8 Fortran:** agrees at rtol 1e-12, with residual 1-ulp differences proven to come from the Fortran runtime's maths library (MinGW `tan`, `exp` halfway cases).
* **Unchanged original program:** 45,207/45,207 printed numbers identical in each build.
* **Existing historical outputs:** in the Desktop `Lidar Simulation` and `Tree Segmentation` folders, 725 outputs have a header-verified input, and Python reproduces all 1,209,751 printed numbers. 56 of those files need the glibc `expf` emulation (Linux libm) for their last digit.
* Unit tests: 10/10.

New Fortran bug found: the debug prints of `fp(10)` go out of bounds for combined profiles with fewer than 10 levels. Results are unaffected.

A comparison GUI is in `analysis/translation/gort_compare_gui.py`.

Numerical policies: float64 calculations; retain the single-profile undefined final waveform as NaN with a validity mask; calculate the combined-profile endpoint exactly as the selected source does; reject singular/invalid inputs explicitly. Do not add a new physical endpoint or zero-foliage limit formula without a separate decision. Read `gort-core/README.md` for API details and `analysis/translation/README.md` for reproduction commands and numerical evidence.

## Decisions from Allen

- The GORT package must be small and an accurate translation of the Fortran.
- Input analysis and comparisons with original GORT outputs must be separate from the solver.
- The broader package will perform the lidar simulation, Tree Segmentation workflow steps and analysis, and call the Python GORT package.
- Keep the existing desktop sources as the reference. Do not silently change equations, parameters or processing conventions while translating.

## Solver responsibility

Accept the existing GORT inputs and calculate the single-profile and combined-profile outputs. Return the height grid, leaf orientation factor `G`, analytical clumping factor `gamma`, foliage profile `fp`, effective profile `efp`, gap probability `pgap`, its derivative `dpdz` and modeled waveform `wvfm`.

The initial public interface supports direct numerical use through `GortInput`, `GortResult` and `run_gort`, without invoking an executable or requiring shared working-directory files. `read_input`, `write_input` and `write_output` provide compatibility with the legacy file selection; see the package README for the exact definitions. Data downloads, inventory filtering, tree reconstruction, plotting, comparisons and reports belong in the other package.

## Fortran sources inspected

All paths below are under `C:/Users/allen/Desktop/Work/Scripts/Lidar Simulation/`.

| Source | Finding |
| --- | --- |
| `model/gort_lidar.f90` | 929 lines; numerical module, including single-profile and combined-profile entry points. The current Python and IDL runners inspected name the `model/gort_lidar` executable. Candidate baseline; not yet established as the source of every historical output. |
| `model/gort_lidar_main.f90` | 81-line driver reading the input and writing the output; includes an additional `GORT input:` header line. |
| `gort_model/model/gort_lidar.f90` | 928-line alternative. Its combined-profile waveform loop stops before the final element. |
| `gort_python/model/gort_lidar.f90` | Same decoded lines as the preceding copy; byte hashes differ. This is still Fortran. |
| `gort_model/model/gort_lidar_main.f90` and `gort_python/model/gort_lidar_main.f90` | Identical 133-line drivers; their output headers omit the additional input line. |
| `model/gort_lidar_notworking.f90` | Separate experimental variant. Do not select it as the baseline because of its filename or proximity. |
| `gort_model/model/readme`, `readme.run`, `pfts.txt` | Input units, output descriptions, plant functional types and compilation instructions. Treat these as documentation to check against the actual code. |

SHA256 of `model/gort_lidar.f90` at inspection: `a07c70dc2bd336f1dc93f0940258fc1b132aa6edd2d952dfc148e0d94905e7fe`.

SHA256 of `gort_model/model/gort_lidar.f90`: `ee9393d6485334653e37d99d871fa7100379a597e1a7dbae3358cd1de281eb33`.

The directory named `gort_python` does not contain an established Python solver translation. Its inspected notebooks copy input files, invoke the compiled Fortran executable, read output and plot or smooth it.

## Input contract to preserve

The first input record gives the number of profiles. Each profile then supplies these fields in order:

1. `dens_tree`: crown count density, m^-2.
2. `dens_foliage`: foliage area per crown volume, m^-1.
3. `h1`, `h2`: lower and upper bounds of crown-center height, m.
4. `dz`: vertical grid spacing, m.
5. `horz_radius`, `vert_radius`: horizontal and vertical crown radii, m.
6. `zenith`: angle in degrees.
7. `rhol`, `taul`, `rhos`: leaf reflectance, leaf transmittance and background albedo.
8. `pft`: CLM plant functional type, indexed 1–16.

The module computes two columns for `pgap`, `dpdz` and `wvfm`: un-clumped and clumped. The inspected drivers normally write only column 1. Preserve that distinction; a file with six output columns does not expose every internal solver output.

## Translation issues requiring explicit treatment

- **Unassigned final waveform element.** All three inspected main module copies leave the final single-profile waveform element unassigned. The `model/` copy calculates the final combined-profile element; the other two combined-profile copies do not. Do not validate uninitialized memory as a scientific reference or silently replace it with a new physical rule.
- **Profile naming.** The returned `fp` is multiplied by `G` inside both entry points. Do not infer its numerical definition from the short label alone.
- **Height grids.** Preserve the ceiling/rounding rules, ground extension and final height. The final interval can differ from the nominal `dz`, while subsequent formulas still use the nominal spacing.
- **Combined profiles.** Preserve interpolation, profile summation, common zenith requirements and the code's arithmetic averaging of optical parameters. Do not replace these with an undocumented weighting scheme.
- **Optical inputs.** `taul` is read but is not used in the inspected solver calculations. Do not introduce a new transmittance contribution as part of a translation.
- **Edge cases.** Zero foliage density produces a singular expression in the clumping formula; grid spacing, optical denominators, PFT bounds and the accepted 90-degree zenith endpoint also require review. Distinguish faithful valid-domain behavior from any proposed correction or additional validation.
- **Precision.** Fortran declares default `real`; compiler options used for historical binaries are not established. Decide comparison tolerances from measured behavior, not an assumed bitwise match to Python doubles.
- **Repeated calls.** Inspect local initializations, pointer allocation and state before replacing one-executable-per-file runs with a repeatedly called Python function.

## Validation plan

1. Freeze the chosen Fortran source and driver, recording hashes and compiler options.
2. Establish genuine input/output pairs. Co-located files alone are insufficient. Done on 24 Dec 2026 with `historical_outputs.py`, which verifies each pairing from the output header. `gort_model/model/gort.out` turned out to be exactly profile 1 of its two-profile `gort.in`. 725 pairs were verified; 26 outputs come from inputs that were later rewritten, and 36 have no input on disk.
3. Generate fresh reference outputs where necessary. GNU Fortran 13.2.0 at `C:/Users/allen/gcc/bin/gfortran.exe` was used for the initial validation. Compiler flags and source hashes are recorded with the results and fixtures.
4. Check intermediate quantities and all defined output values for single profiles, multiple profiles, different PFTs, nonzero zenith and differing height grids. Check repeated calls as well as individual runs.
5. Keep deterministic regression checks with the solver; keep input diagnostics, scientific comparisons and figures in the separate analysis layer.
6. Document each discrepancy as a translation error, precision effect, source-variant difference or undefined legacy value before changing a calculation.

The initial comparison is complete for the cases recorded above. No agreement with every historical binary/output or independent scientific accuracy result is claimed.

## Next work

The initial reference is `model/gort_lidar.f90` and its original driver, preserved with hashes in the separate analysis folder. The historical input/output pairs in the two Desktop folders are verified and reproduced; use `precision="single"` to reproduce old results exactly. Next: connect a specific workflow case. Compare old variants explicitly where their provenance matters. Broader inventory/scene input diagnostics and lidar comparisons remain separate work; do not migrate every notebook or adopt site-specific defaults as part of the numerical port.
