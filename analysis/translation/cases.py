"""Reference-input cases: original inputs and explicit synthetic domain coverage."""

from dataclasses import replace
from pathlib import Path
from gort import GortInput, read_input


def reference_cases():
    originals = Path(__file__).parent / "reference"
    redwood = read_input(originals / "gort_python_sample.in")[0]
    two = read_input(originals / "two_profiles_sample.in")
    yield "redwood_input", [redwood], "Original gort_python/gort.in; freshly recomputed reference"
    yield "two_profiles_input", two, "Original gort_model/model/gort.in; freshly recomputed reference"
    base = GortInput(0.02, 1.3, 8.0, 22.0, 0.1, 2.1, 3.0, 0.0, 0.43, 0.42, 0.35, 1)
    for pft in range(1, 17):
        yield f"pft_{pft:02d}", [replace(base, pft=pft)], "Synthetic PFT coverage"
    for angle in (15.0, 35.0, 60.0, 80.0):
        yield f"zenith_{int(angle)}", [replace(base, zenith=angle)], "Synthetic angular coverage"
    for name, parameters in [
        ("overlapping_bounds", dict(h1=8.0, h2=10.0, vert_radius=3.0)),
        ("ground_truncated", dict(h1=2.0, h2=7.0, vert_radius=5.0)),
        ("both_bounds_truncated", dict(h1=1.0, h2=2.0, vert_radius=4.0)),
        ("fractional_top", dict(h2=22.037)),
        ("rounding_threshold", dict(h2=22.00005)),
        ("zero_tree_density", dict(dens_tree=0.0)),
    ]:
        yield name, [replace(base, **parameters)], "Synthetic geometry/edge coverage"
    yield "two_mixed_grids", [base, replace(base, h1=16.0, h2=31.037, dz=0.25, pft=7)], "Synthetic interpolation"
    yield "three_profiles", [base, replace(base, h1=16.0, h2=31.037, dz=0.25, pft=7),
                             replace(base, h1=2.0, h2=7.0, dz=0.15, vert_radius=5.0, pft=12)], "Synthetic multilayer"
    yield "two_different_optics", [base, replace(base, rhol=0.31, rhos=0.18, taul=0.2)], "Synthetic optical averaging"
    yield "two_oblique", [replace(base, zenith=35.0), replace(base, zenith=35.0, h2=29.0, pft=7)], "Synthetic multilayer angle"
