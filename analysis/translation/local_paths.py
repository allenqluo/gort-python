"""Machine-specific paths for the comparison GUI and verification scripts.

The original Fortran GORT is NOT part of this repository. Tell the scripts where it is, and where gfortran is,
in one of two ways (environment variables win):

1. local_config.json next to this file (not tracked by git), copied from local_config.example.json:
       {"fortran_dir": "D:/somewhere/gort_fortran", "gfortran": "C:/gcc/bin/gfortran.exe", ...}
2. environment variables GORT_FORTRAN_DIR, GORT_GFORTRAN, GORT_LEGACY_ROOTS (';'-separated), GORT_TREE_SEGMENTATION.

fortran_dir must contain gort_lidar.f90 (the module) and, for compare_legacy_driver.py, original_driver.f90.
Default fortran_dir: analysis/translation/reference/ (where they live on the original development machine).
"""
import json
import os
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
_CONFIG_FILE = HERE / "local_config.json"
_config = json.loads(_CONFIG_FILE.read_text(encoding="utf-8")) if _CONFIG_FILE.exists() else {}


def _get(key, env):
    return os.environ.get(env) or _config.get(key)


FORTRAN_DIR = Path(_get("fortran_dir", "GORT_FORTRAN_DIR") or HERE / "reference")
FORTRAN_SOURCE = FORTRAN_DIR / "gort_lidar.f90"
ORIGINAL_DRIVER = FORTRAN_DIR / "original_driver.f90"
GFORTRAN = _get("gfortran", "GORT_GFORTRAN") or shutil.which("gfortran") or "gfortran"

_roots = _get("legacy_roots", "GORT_LEGACY_ROOTS")
LEGACY_ROOTS = [Path(p) for p in (_roots.split(";") if isinstance(_roots, str) else (_roots or []))]
_ts = _get("tree_segmentation", "GORT_TREE_SEGMENTATION")
TREE_SEGMENTATION = Path(_ts) if _ts else None


def require_fortran(path=None):
    """Raise a clear error if the Fortran source is missing."""
    path = Path(path or FORTRAN_SOURCE)
    if not path.exists():
        raise FileNotFoundError(
            f"Fortran GORT source not found: {path}\n"
            "The original Fortran is not included in this repository. Put gort_lidar.f90 (and original_driver.f90) "
            "in a folder and set \"fortran_dir\" in analysis/translation/local_config.json "
            "(see local_config.example.json) or the GORT_FORTRAN_DIR environment variable.")
    return path
