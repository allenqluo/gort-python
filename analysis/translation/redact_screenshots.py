"""Black out local paths in the GUI screenshots (gfortran box, run folder, file paths in the summary).

Coordinates are for the 1500x950 window captured by make_gui_screenshots.py; check the images after rerunning that.

    python redact_screenshots.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

IMG = Path(__file__).resolve().parents[1].parent / "gort-core" / "docs" / "images"
GFORTRAN = (67, 166, 341, 182)          # text inside the gfortran: entry (table with 2 rows)
BOXES = {
    "gui_teak_comparison.png": [GFORTRAN, (52, 567, 507, 581)],                    # files: <run folder>
    "gui_harv_foliage.png": [(67, 212, 341, 228), (52, 613, 507, 627)],           # 4-row table shifts down 46 px
    "gui_python_only.png": [GFORTRAN],
    "gui_existing_out.png": [GFORTRAN, (130, 231, 507, 245), (55, 245, 507, 259)],  # Existing output: / Input:
}

for name, boxes in BOXES.items():
    p = IMG / name
    im = Image.open(p).convert("RGB")
    d = ImageDraw.Draw(im)
    for b in boxes:
        d.rectangle(b, fill="black")
    im.save(p)
    print("redacted", name, len(boxes), "box(es)")
