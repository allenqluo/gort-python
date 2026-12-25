"""Capture screenshots of the comparison GUI for the documentation (Windows).

Opens the GUI on screen for about a minute, drives it through its own methods (no simulated clicks or keys),
captures only the GUI window and closes it. Needs the Fortran (local_config.json) for the comparison shots.

    python make_gui_screenshots.py      -> gort-core/docs/images/gui_*.png
"""
import ctypes
import sys
import time
from pathlib import Path

try:                                   # physical pixels, so the window position matches the screen grab
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

from PIL import ImageGrab

import gort_compare_gui as g
import gui_backend as gb

OUT = Path(__file__).resolve().parents[1].parent / "gort-core" / "docs" / "images"


def settle(app, seconds=1.0):
    end = time.time() + seconds
    while time.time() < end:
        app.update(); time.sleep(0.03)


def wait_run(app, timeout=180):
    t0 = time.time()
    settle(app, 0.5)
    while "disabled" in app.run_button.state() and time.time() - t0 < timeout:
        app.update(); time.sleep(0.05)
    settle(app, 1.5)


def shot(app, name):
    app.lift(); app.attributes("-topmost", True); settle(app, 0.8)
    x, y = app.winfo_rootx(), app.winfo_rooty()
    w, h = app.winfo_width(), app.winfo_height()
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name)
    print("saved", OUT / name, img.size)
    app.attributes("-topmost", False)


def set_plot(app, field_label, column=0):
    app.plot_field.set(field_label)
    app.plot_column.current(column)
    app.redraw(); settle(app, 0.5)


def main():
    app = g.App()
    app.geometry("1500x950+40+20")
    settle(app, 2)
    fields = list(g.PLOT_FIELDS)
    wv = next(f for f in fields if "wvfm" in f)
    fp = next(f for f in fields if "(fp)" in f)

    # 1. TEAK_013 (default), both Fortran builds vs Python, waveform
    app.use_real8.set(True); app.use_single.set(True)
    app.run(); wait_run(app)
    set_plot(app, wv)
    shot(app, "gui_teak_comparison.png")

    # 2. HARV example, foliage profile view
    name = next(k for k in gb.EXAMPLES if k.startswith("HARV_016"))
    app.example.set(name)
    app.load_profiles(gb.load_profiles(gb.EXAMPLES[name])); settle(app)
    app.run(); wait_run(app)
    set_plot(app, fp)
    shot(app, "gui_harv_foliage.png")

    # 3. Python only (Fortran source treated as missing)
    real_source = gb.SOURCE
    gb.SOURCE = Path("C:/path/to/fortran/gort_lidar.f90")
    app.load_profiles(gb.load_profiles(gb.EXAMPLES[gb.DEFAULT_EXAMPLE])); app.example.set(gb.DEFAULT_EXAMPLE)
    app.run(); wait_run(app)
    set_plot(app, wv)
    shot(app, "gui_python_only.png")
    gb.SOURCE = real_source

    # 4. Check an existing .out (stored TEAK_043 output), no Fortran needed
    out = gb.EXAMPLES[next(k for k in gb.EXAMPLES if k.startswith("TEAK_043"))].with_suffix(".out")
    g.filedialog.askopenfilename = lambda **kw: str(out)
    app.compare_legacy(); settle(app, 1.5)
    set_plot(app, wv)
    shot(app, "gui_existing_out.png")

    app.destroy()


if __name__ == "__main__":
    sys.exit(main())
