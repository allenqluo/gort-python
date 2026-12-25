# GORT core

**New user? Start with [USAGE.md](USAGE.md)**: what GORT does, every input parameter, how to run it and how to read the results.

A small NumPy translation of Wenge Ni-Meister's GORT lidar forward model. It contains the numerical solver and legacy file I/O, with no plotting, downloads, tree processing or analysis dependencies. The existing source attribution is retained in the separate Fortran reference snapshot. This local implementation has not been published or assigned a distribution license.

## Use

From this folder, in a Python environment with pip:

```sh
python -m pip install -e .
```

```python
from gort import read_input, run_gort, write_output

profiles = read_input("gort.in")
result = run_gort(profiles)                       # float64, = Fortran built with -fdefault-real-8
legacy = run_gort(profiles, precision="single")   # float32, = Fortran built as written (default real)
write_output("python_gort.out", result)

# Both numerical output columns are available through the API.
unclumped = result.pgap[:, 0]
clumped = result.pgap[:, 1]
```

Alternatively, after installation:

```sh
python -m gort gort.in python_gort.out [--precision single]
```

`GortInput` accepts the original 12 fields in their original order, or as named arguments. Units:
* tree density: m^-2
* foliage area density: m^-1
* radii, heights and spacing: metres
* zenith: degrees
* PFT: CLM indices 1–16

`run_gort` accepts one input or a sequence. A one-element sequence uses the single-profile equations, matching the original executable's dispatch.

`GortResult` exposes `height_levels`, `G`, `gamma`, `fp`, `efp`, `pgap`, `dpdz`, `wvfm`, `waveform_defined`, the computational `dz` and `precision`. Array shapes:
* `G` and `gamma` have one value per profile.
* The gap, derivative and waveform arrays have shape `(number_of_heights, 2)`, unclumped first.

Arrays use the working dtype: float64 for `"double"`, float32 for `"single"`. As in the Fortran, `fp` already includes `G`. The first `dpdz` value is the ground probability mass, unlike the canopy derivative values.

The six-column writer exports the unclumped column only, with G/gamma headers and higher text precision than the original driver. It is a compatible numerical selection, not a byte-identical reproduction of the original formatting or metadata headers.

## Which precision?

* `precision="single"` reproduces the Fortran exactly as it was used. The historical Linux executable `Lidar Simulation/model/gort_lidar` was built with a plain `gfortran gort_lidar.f90 gort_lidar_main.f90` (default `real` is 4 bytes). It is bit-for-bit identical to a freshly built default-real Fortran on all tested inputs. Python reproduces all 725 verified historical outputs found in the legacy folders character for character; see `../analysis/translation/VERIFICATION_LOG.md`.
* `precision="double"` (the default) gives the same equations with float64 rounding. Use it for new science. It agrees with `-fdefault-real-8` Fortran to about 1e-16.

Single and double results differ by about 1e-6 (waveform) because of float32 rounding. That difference is a property of the precision, not of the translation.

## Reference and fidelity

The chosen source is the existing `Lidar Simulation/model/gort_lidar.f90`, SHA256:

`a07c70dc2bd336f1dc93f0940258fc1b132aa6edd2d952dfc148e0d94905e7fe`

Preserved behavior includes:
* the source PI literal and PFT coefficients
* the piecewise crown equations
* height-grid rounding and nominal integration spacing
* combined-profile interpolation and endpoint extension
* unweighted averaging of optical coefficients
* ground treatment
* the waveform denominator's dependence on ground probability

`taul` remains an accepted input but is unused, as in the source. There is no smoothing, peak scaling, fitted shift or biomass calibration in this package.

**Operation order.** The arithmetic follows the Fortran's left-to-right order, so that results agree to the last bit and not merely to a tolerance:
* `sum(fp(i:N))` in the transmittance is added sequentially (NumPy's pairwise `np.sum` would differ in the last bits).
* For combined profiles, `rhol` and `rhos` are averaged first and the ratio is formed afterwards, as in `run_convolute_gort`.
* In single mode every intermediate value is rounded to float32.

**Maths library.** `exp`, `cos` and `tan` are correctly rounded:
* double: evaluated to 40 digits with the standard `decimal` module and rounded once
* single: evaluated in float64 and rounded to float32

This makes the results identical on every platform. Different Fortran runtimes round a few library calls differently by 1 ulp:
* the Windows MinGW `tan`
* glibc's `expf`
* rare halfway cases of gfortran's `exp`

These are the only residual differences found. The analysis folder can emulate those runtimes to demonstrate this; the solver does not depend on them.

Explicit policies where legacy behavior is undefined or unsuitable for a callable Python API:

- **Final single-profile waveform element.** The source does not assign it. Python returns NaN there, with `waveform_defined[-1] == False`, and does not invent an endpoint formula. The selected source *does* assign the final combined-profile element, which Python preserves.
- **Invalid or singular inputs** raise `ValueError` instead of terminating Python or reading invalid memory. The supported domain requires:
  * finite inputs
  * `dens_tree >= 0` and `dens_foliage > 0`
  * `0 < h1 < h2`
  * positive radii, dz, rhol and rhos
  * an integral PFT from 1 to 16
  * `0 <= zenith < 90`
- **Combined profiles must share a zenith angle.** The Fortran prints a warning for differing angles, but its `exit` only leaves the checking loop, so it continues. It then uses profile 1's angle for Pgap and each profile's own angle for G and gamma. Python rejects such input instead of reproducing that mixed result.
- **No new physical limit formulas** are substituted for zero foliage density or a 90-degree ray.
- **Each call is independent.** The Fortran executable historically starts a fresh process per input. Python does not carry initialized optical accumulators from previous calls; the Fortran `rhol_ave = 0` initializer implies SAVE. Regression tests check repeated calls.
- **Debug prints.** The Fortran's leftover `print *, ...fp(10)` debug statements read past the end of an array when a combined profile has fewer than 10 levels. With `-fcheck=all` the program stops; otherwise it prints garbage. The results are unaffected, and Python has no such prints.

## Verification

Run from this folder after installation:

```sh
python -m unittest discover -s tests -v
```

There are ten tests, all using independently compiled Fortran fixtures for 32 cases. Coverage includes:
* both clumping columns and all 16 PFTs
* oblique angles and intersecting crown bounds
* ground truncation, grid rounding and mixed spacings
* optical averaging, repeated calls and file I/O

`fixtures/*.npz` come from the real8 build; double mode must agree to rtol 1e-12. `fixtures/single/*.npz` come from the default-real build; single mode must agree **bit for bit**. Fixture provenance records the original source hash, inputs, output hashes, compiler and flags. Tests need only Python and NumPy; they do not require Fortran.

The independent reproduction scripts, figures, the comparison GUI and the comparison with historical outputs are outside this package, in `../analysis/translation/`. This verifies a translation. It is not independent ecological validation of GORT or a completed migration of the broader workflow.
