"""Rebuild usable HARV GORT inputs from the local Gort.in/2025_03_09 files, whose foliage density (column 2, Fa) is nan.

Fa is filled as in the TEAK input tables: Fa = small_footprint_lidar_LAI / Li_dz_sum (checked on TEAK: 0.4096/3.1727 =
0.1291 = stored Fa), with LAI from HARV_smfp_LAI.csv and Li_dz_sum from output/2025_03_03/gort_input_values_<area>.csv.
All other columns are kept byte for byte. Plots without trees (all nan) are skipped.

These are for the Fortran-vs-Python check. They are NOT guaranteed to equal the inputs of the HARV runs on the JPL
server (Gort.out/2025_03_09), which are not on this PC.

    python reconstruct_harv_inputs.py      ->  reference/harv_reconstructed/Gort_100|Gort_400/HARV_xxx.in
"""
import csv
import math
from pathlib import Path

import local_paths

HERE = Path(__file__).resolve().parent
TS = local_paths.TREE_SEGMENTATION
SRC = TS / "Gort" / "Gort.in" / "2025_03_09"
OUT = HERE / "reference" / "harv_reconstructed"


def main():
    lai = {r["plotID"]: float(r["small_footprint_lidar_LAI"]) for r in csv.DictReader(open(TS / "HARV_smfp_LAI.csv"))
           if r["small_footprint_lidar_LAI"]}
    written = skipped = 0
    for area in ("100", "400"):
        li = {r["plot_id"]: float(r["Li_dz_sum"])
              for r in csv.DictReader(open(TS / "output" / "2025_03_03" / f"gort_input_values_{area}.csv"))}
        (OUT / f"Gort_{area}").mkdir(parents=True, exist_ok=True)
        for f in sorted((SRC / f"Gort_{area}").glob("HARV_*.in")):
            plot = f.stem
            lines = f.read_text().splitlines()
            if int(lines[0]) == 0 or plot not in lai or plot not in li or not li[plot]:
                print(f"skip {area} {plot} (no trees or no LAI / Li_dz_sum)")
                skipped += 1
                continue
            fa = lai[plot] / li[plot]
            assert math.isfinite(fa)
            new = [lines[0]]
            for ln in lines[1:]:
                cols = ln.split("\t")
                assert cols[2] == "nan", (f, ln)
                cols[2] = f"{fa:.4f}"
                new.append("\t".join(cols))
            (OUT / f"Gort_{area}" / f.name).write_text("\n".join(new) + "\n")
            written += 1
    print(f"written {written}, skipped {skipped} -> {OUT}")


if __name__ == "__main__":
    main()
