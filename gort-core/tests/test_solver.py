"""Meaningful numerical regression checks from independently compiled Fortran."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from gort import GortInput, read_input, run_gort, write_input, write_output

FIXTURES = Path(__file__).parent / "fixtures"
BASE = GortInput(0.02, 1.3, 8, 22, 0.1, 2.1, 3, 0, 0.43, 0.42, 0.35, 1)


class FortranRegression(unittest.TestCase):
    def test_independent_fortran_outputs(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
        for case in manifest["cases"]:
            with self.subTest(case=case["case"]):
                result = run_gort([GortInput(**p) for p in case["inputs"]])
                with np.load(FIXTURES / (case["case"] + ".npz")) as reference:
                    for field in reference.files:
                        # Residual differences are libm rounding (<= a few ulp).
                        assert_allclose(getattr(result, field), reference[field],
                                        rtol=1e-12, atol=1e-14, equal_nan=True, err_msg=field)

    def test_single_precision_reproduces_default_real_fortran_exactly(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
        for case in manifest["cases"]:
            with self.subTest(case=case["case"]):
                result = run_gort([GortInput(**p) for p in case["inputs"]], precision="single")
                self.assertEqual(result.wvfm.dtype, np.float32)
                with np.load(FIXTURES / "single" / (case["case"] + ".npz")) as reference:
                    for field in reference.files:
                        # Bit-for-bit: float32 values are exactly representable in the fixtures.
                        assert_array_equal(getattr(result, field).astype(float), reference[field],
                                           err_msg=field)

    def test_unknown_precision_is_rejected(self):
        with self.assertRaises(ValueError):
            run_gort(BASE, precision="half")

    def test_single_endpoint_is_explicitly_undefined(self):
        result = run_gort(BASE)
        self.assertTrue(np.isnan(result.wvfm[-1]).all())
        self.assertFalse(result.waveform_defined[-1])
        self.assertTrue(result.waveform_defined[:-1].all())

    def test_combined_endpoint_is_defined(self):
        result = run_gort([BASE, replace(BASE, pft=7)])
        self.assertTrue(result.waveform_defined.all())
        self.assertTrue(np.isfinite(result.wvfm[-1]).all())

    def test_repeated_calls_do_not_change_the_result(self):
        inputs = [BASE, replace(BASE, pft=7, rhol=0.23)]
        first = run_gort(inputs)
        run_gort([replace(BASE, rhos=0.8), BASE])
        second = run_gort(inputs)
        for field in ("height_levels", "G", "gamma", "fp", "efp", "pgap", "dpdz", "wvfm"):
            assert_array_equal(getattr(first, field), getattr(second, field))

    def test_transmittance_parameter_is_unused_as_in_source(self):
        assert_array_equal(run_gort(BASE).wvfm, run_gort(replace(BASE, taul=0.1)).wvfm)

    def test_zero_tree_density_keeps_ground_mass(self):
        result = run_gort(replace(BASE, dens_tree=0))
        assert_array_equal(result.fp, 0)
        assert_array_equal(result.pgap, 1)
        assert_allclose(result.wvfm[0], 1 / BASE.dz)
        assert_array_equal(result.wvfm[1:-1], 0)

    def test_invalid_and_singular_inputs_are_rejected(self):
        for parameters in (dict(pft=0), dict(pft=17), dict(pft=1.5), dict(dz=0),
                           dict(dens_foliage=0), dict(zenith=90), dict(rhos=0),
                           dict(rhol=0), dict(h1=22), dict(horz_radius=-1), dict(h2=float("nan"))):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                run_gort(replace(BASE, **parameters))
        with self.assertRaises(ValueError):
            run_gort([])
        with self.assertRaises(ValueError):
            run_gort([BASE, replace(BASE, zenith=30)])

    def test_legacy_input_roundtrip_and_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            inputs = [BASE, replace(BASE, pft=7, dz=0.25)]
            write_input(path / "gort.in", inputs)
            self.assertEqual(read_input(path / "gort.in"), inputs)
            result = run_gort(inputs)
            write_output(path / "gort.out", result)
            output = np.loadtxt(path / "gort.out", skiprows=3)
            assert_allclose(output[:, 5], result.wvfm[:, 0], rtol=0, atol=0)
            (path / "bad.in").write_text("2\n" + (path / "gort.in").read_text().splitlines()[1])
            with self.assertRaises(ValueError):
                read_input(path / "bad.in")


if __name__ == "__main__":
    unittest.main()
