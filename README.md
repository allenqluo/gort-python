# GORT project

The small numerical package and the broader workflow/analysis remain separate.

- **[User guide](gort-core/USAGE.md): start here.** It explains what GORT does, every input parameter, the `.in` format, how to run it (Python, command line, GUI) and the outputs.
- [Solver package](gort-core/README.md): the initial Python translation, API, installation and tests.
- [Translation comparison analysis](analysis/translation/README.md): fresh original Fortran runs, precision comparisons and recorded evidence.
- [Verification log](analysis/translation/VERIFICATION_LOG.md): dated record of reviews, reruns, figures (`analysis/translation/figures/`), stress tests and the comparison with the historical outputs (`analysis/translation/figures/historical/`).
- Comparison GUI: `python analysis/translation/gort_compare_gui.py`. It runs Fortran and Python on the same inputs, or checks an existing `gort.out`.
- [Core project notes](GORT_CORE_PROJECT_NOTES.md): reference decisions and numerical limitations.
- [Workflow project notes](GORT_WORKFLOW_PROJECT_NOTES.md): planned tree/lidar preparation, simulation and scientific analysis. The broader package has not yet been implemented.

The original desktop sources remain the reference and have not been edited. The distribution name is `gort-core`, with Python import `gort` (not on PyPI).

**Not in this repository:** the original Fortran GORT (`gort_lidar.f90`, `original_driver.f90`), the generated `results/` and the 96 historical comparison pages. The Python package and its tests need none of these. To run the Fortran comparisons (GUI, `compare_fortran.py` and so on), copy `analysis/translation/local_config.example.json` to `local_config.json` and set `fortran_dir` and `gfortran`. The verification scripts that read the legacy data folders (`historical_outputs.py`, `paper_figures.py`) also need `legacy_roots` / `tree_segmentation`.

Install the package: `pip install -e gort-core`. Run the tests: `python -m unittest discover -s gort-core/tests`.
