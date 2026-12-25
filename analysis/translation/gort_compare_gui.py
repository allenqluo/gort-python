"""GORT Fortran-vs-Python comparison GUI.

Start:  python gort_compare_gui.py        (from any folder; needs numpy + matplotlib)

1. Enter one or more profiles in the table (12 GORT inputs each), or load a gort.in
   or an example. Combined profiles must share a zenith angle.
2. Choose the Fortran build(s): "real8" (-fdefault-real-8, compared with Python double)
   and/or "default real" (as written, compared with Python single precision).
3. Press "Run Fortran + Python". The unchanged Fortran module is compiled once per
   build (cached) and run; the Python solver runs on the same inputs.
4. Inspect the summary (exact-match counts, max differences) and the plots
   (overlay and |Python - Fortran| residual for any field and column).
"Compare existing gort.out..." checks an existing output of the original program (for
example the historical runs in OrigGORTOutput or Gort.out) against Python without
running Fortran. Its input is found and verified against the output header
automatically; the Linux maths library of the historical executable can be emulated.
Run files are written to results/gui_runs/<timestamp>/.
"""

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import traceback

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import numpy as np

import gui_backend as gb

HEADERS = ("dens_tree\n(m-2)", "dens_foliage\n(m-1)", "h1\n(m)", "h2\n(m)", "dz\n(m)", "horz_radius\n(m)",
           "vert_radius\n(m)", "zenith\n(deg)", "rhol", "taul\n(unused)", "rhos", "pft\n(1-16)")
DEFAULT_ROW = (0.02, 1.3, 8.0, 22.0, 0.1, 2.1, 3.0, 0.0, 0.43, 0.42, 0.35, 1)
PLOT_FIELDS = {"waveform (wvfm)": "wvfm", "gap probability (pgap)": "pgap", "dP/dz (dpdz)": "dpdz",
               "foliage profile (fp)": "fp", "effective profile (efp)": "efp"}
COLOURS = {"real8": "tab:orange", "default_real": "tab:green"}
TINY = 1e-18


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GORT: Fortran vs Python comparison")
        self.geometry("1400x900")
        self.rows = []
        self.results = {}
        self.legacy = None
        self.python_only = None      # ({precision: result}, reason) when the Fortran is not available
        self.messages = queue.Queue()
        self._build_widgets()
        # Start with a real multi-cohort TEAK input, not a synthetic single layer.
        try:
            self.load_profiles(gb.load_profiles(gb.EXAMPLES[gb.DEFAULT_EXAMPLE]))
            self.example.set(gb.DEFAULT_EXAMPLE)
        except Exception:
            self.add_row(DEFAULT_ROW)
        self.after(100, self._poll)

    # ---------- layout ----------
    def _build_widgets(self):
        top = ttk.LabelFrame(self, text="1. Input profiles (one row per profile)")
        top.pack(fill="x", padx=8, pady=4)
        self.table = ttk.Frame(top)
        self.table.pack(fill="x", padx=4, pady=2)
        for j, h in enumerate(HEADERS):
            ttk.Label(self.table, text=h, anchor="center", justify="center").grid(row=0, column=j + 1, padx=1)
        buttons = ttk.Frame(top)
        buttons.pack(fill="x", padx=4, pady=2)
        ttk.Button(buttons, text="Add profile", command=lambda: (self.add_row(self._last_row()), self.table_edited())).pack(side="left")
        ttk.Button(buttons, text="Remove last", command=self.remove_row).pack(side="left", padx=4)
        ttk.Button(buttons, text="Load gort.in...", command=self.load_file).pack(side="left")
        ttk.Button(buttons, text="Save gort.in...", command=self.save_file).pack(side="left", padx=4)
        ttk.Label(buttons, text="Example:").pack(side="left", padx=(16, 2))
        self.example = ttk.Combobox(buttons, values=list(gb.EXAMPLES), width=40, state="readonly")
        self.example.pack(side="left")
        self.example.bind("<<ComboboxSelected>>", lambda e: self.load_profiles(gb.load_profiles(
            gb.EXAMPLES[self.example.get()])))

        opts = ttk.LabelFrame(self, text="2. Fortran builds and options")
        opts.pack(fill="x", padx=8, pady=4)
        ttk.Label(opts, text="gfortran:").pack(side="left", padx=(4, 2))
        self.compiler = tk.StringVar(value=gb.DEFAULT_COMPILER)
        ttk.Entry(opts, textvariable=self.compiler, width=45).pack(side="left")
        ttk.Button(opts, text="...", width=3, command=self.pick_compiler).pack(side="left", padx=2)
        self.use_real8 = tk.BooleanVar(value=True)
        self.use_single = tk.BooleanVar(value=True)
        self.emulate = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="real8 build vs Python double", variable=self.use_real8).pack(side="left", padx=8)
        ttk.Checkbutton(opts, text="default-real build vs Python single",
                        variable=self.use_single).pack(side="left", padx=8)
        ttk.Checkbutton(opts, text="emulate MinGW tan() (Windows, real8 only)",
                        variable=self.emulate).pack(side="left", padx=8)

        run = ttk.Frame(self)
        run.pack(fill="x", padx=8, pady=4)
        self.run_button = ttk.Button(run, text="3. Run Fortran + Python", command=self.run)
        self.run_button.pack(side="left")
        ttk.Button(run, text="Compare existing gort.out...", command=self.compare_legacy).pack(side="left", padx=8)
        ttk.Label(run, text="Plot:").pack(side="left", padx=(24, 2))
        self.plot_field = ttk.Combobox(run, values=list(PLOT_FIELDS), state="readonly", width=24)
        self.plot_field.current(0)
        self.plot_field.pack(side="left")
        self.plot_column = ttk.Combobox(run, values=["unclumped", "clumped"], state="readonly", width=10)
        self.plot_column.current(0)
        self.plot_column.pack(side="left", padx=4)
        for box in (self.plot_field, self.plot_column):
            box.bind("<<ComboboxSelected>>", lambda e: self.redraw())
        self.status = tk.StringVar(value="ready")
        ttk.Label(run, textvariable=self.status, foreground="navy").pack(side="left", padx=16)

        bottom = ttk.PanedWindow(self, orient="horizontal")
        bottom.pack(fill="both", expand=True, padx=8, pady=4)
        left = ttk.Frame(bottom)
        self.summary = tk.Text(left, width=62, font=("Consolas", 9), wrap="none")
        self.summary.pack(fill="both", expand=True)
        bottom.add(left, weight=1)
        right = ttk.Frame(bottom)
        self.figure = Figure(figsize=(8, 6), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=right)
        NavigationToolbar2Tk(self.canvas, right).update()
        # Agreement message for the plotted field, directly under the figure.
        self.match_text = tk.StringVar(value="Run a comparison to see the agreement here.")
        self.match_label = tk.Label(right, textvariable=self.match_text, font=("Consolas", 10, "bold"),
                                    anchor="w", justify="left", relief="groove", padx=8, pady=6, bg="#f4f4f4")
        self.match_label.pack(side="bottom", fill="x")
        self.match_label.bind("<Configure>", lambda e: self.match_label.configure(wraplength=max(200, e.width - 20)))
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        bottom.add(right, weight=3)

    # ---------- table ----------
    def add_row(self, values):
        r = len(self.rows) + 1
        label = ttk.Label(self.table, text=f"#{r}")
        label.grid(row=r, column=0)
        entries = []
        for j, v in enumerate(values):
            e = ttk.Entry(self.table, width=12, justify="right")
            e.insert(0, str(v))
            e.grid(row=r, column=j + 1, padx=1, pady=1)
            e.bind("<Return>", lambda ev: self.table_edited())
            e.bind("<FocusOut>", lambda ev: self.table_edited())
            entries.append(e)
        self.rows.append((label, entries))

    def remove_row(self):
        if len(self.rows) > 1:
            label, entries = self.rows.pop()
            label.destroy()
            for e in entries:
                e.destroy()
            self.table_edited()

    def table_edited(self):
        """After a value is changed, or a profile added/removed: results of the old inputs no longer apply."""
        rows = self.read_rows()
        if rows == getattr(self, "_rows_shown", None):
            return
        self._rows_shown = rows
        had_results = bool(self.results) or self.legacy is not None or self.python_only is not None
        self.results, self.legacy, self.python_only = {}, None, None
        self.redraw()                     # cohort panel shows the edited profiles
        if had_results:
            self.match_text.set("Inputs changed since the last run: press 3. Run Fortran + Python.")
            self.match_label.configure(fg="black")
            self.status.set("inputs changed")

    def _last_row(self):
        return [e.get() for e in self.rows[-1][1]] if self.rows else DEFAULT_ROW

    def read_rows(self):
        return [[e.get().strip() for e in entries] for _, entries in self.rows]

    def load_profiles(self, profiles):
        while self.rows:
            label, entries = self.rows.pop()
            label.destroy()
            for e in entries:
                e.destroy()
        for p in profiles:
            self.add_row([getattr(p, f) for f in gb.INPUT_FIELDS])
        # New input: drop results of the previous input and show the new cohorts.
        self.results, self.legacy, self.python_only = {}, None, None
        self._rows_shown = self.read_rows()
        self.redraw()

    def load_file(self):
        path = filedialog.askopenfilename(title="Load gort.in", filetypes=[("GORT input", "*.in"), ("All", "*.*")])
        if path:
            try:
                self.load_profiles(gb.load_profiles(path))
                self.example.set("")
            except Exception as exc:
                messagebox.showerror("Cannot read input", str(exc))

    def save_file(self):
        try:
            profiles = gb.profiles_from_rows(self.read_rows())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc)); return
        path = filedialog.asksaveasfilename(title="Save gort.in", defaultextension=".in")
        if path:
            gb.write_input(path, profiles)

    def pick_compiler(self):
        path = filedialog.askopenfilename(title="gfortran executable")
        if path:
            self.compiler.set(path)

    # ---------- running ----------
    def run(self):
        try:
            profiles = gb.profiles_from_rows(self.read_rows())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc)); return
        builds = [b for b, on in (("real8", self.use_real8.get()), ("default_real", self.use_single.get())) if on]
        if not builds:
            messagebox.showerror("Nothing to run", "Select at least one Fortran build"); return
        self._rows_shown = self.read_rows()
        self.run_button.state(["disabled"])
        self.status.set("running ...")
        self.summary.delete("1.0", "end")
        self.legacy = self.python_only = None
        args = (profiles, builds, self.compiler.get(), self.emulate.get())
        threading.Thread(target=self._worker, args=args, daemon=True).start()

    def _worker(self, profiles, builds, compiler, emulate):
        log = lambda text: self.messages.put(("log", text))
        try:
            ok, reason = gb.fortran_available(compiler)
            if not ok:
                precisions = [{"real8": "double", "default_real": "single"}[b] for b in builds]
                log(f"No Fortran comparison: {reason}")
                log("Running Python only (" + ", ".join(precisions) + ") ...")
                self.messages.put(("python_only", (gb.run_python_only(profiles, precisions), reason)))
                return
            workdir = gb.new_workdir()
            results = {}
            for b in builds:
                log(f"running {b} ...")
                results[b] = gb.compare(profiles, b, compiler, emulate, workdir, log)
            self.messages.put(("done", (results, workdir)))
        except Exception as exc:
            self.messages.put(("error", f"{exc}\n\n{traceback.format_exc(limit=3)}"))

    def _poll(self):
        try:
            while True:
                kind, payload = self.messages.get_nowait()
                if kind == "log":
                    self.summary.insert("end", payload + "\n"); self.status.set(payload)
                elif kind == "error":
                    self.run_button.state(["!disabled"]); self.status.set("error")
                    messagebox.showerror("Run failed", payload)
                elif kind == "python_only":
                    self.run_button.state(["!disabled"])
                    self.results, self.legacy = {}, None
                    self.python_only = payload
                    self.summary.insert("end", "Python only: the Fortran was not run, so there is no comparison.\n")
                    self.status.set("Python only (no Fortran)")
                    self.redraw()
                elif kind == "done":
                    self.run_button.state(["!disabled"])
                    self.results, workdir = payload
                    self.show_summary(workdir)
                    self.redraw()
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def show_summary(self, workdir):
        lines = []
        for comp in self.results.values():
            lines += comp.summary_lines() + [""]
        ok = all(c.passed for c in self.results.values())
        lines.append("Exact = bit-for-bit identical values. Python single vs default-real Fortran is expected")
        lines.append("to be 100% exact; Python double vs real8 may differ by ~1e-16 (libm tan/exp rounding).")
        lines.append(f"files: {workdir}")
        self.summary.insert("end", "\n".join(lines) + "\n")
        self.status.set("ALL PASS" if ok else "DIFFERENCES ABOVE TOLERANCE - see summary")

    def compare_legacy(self):
        path = filedialog.askopenfilename(title="Existing output of the original program (six columns)",
                                          filetypes=[("GORT output", "*.out"), ("All", "*.*")])
        if not path:
            return
        source = "the profiles in the table"
        try:
            inp, found, note = gb.find_paired_input(path)
        except Exception:
            inp, found, note = None, None, ""
        if found:
            self.load_profiles(found)
            self.example.set("")
            source = f"{inp}" + (f" ({note})" if note else "") + " - verified against the output header"
        elif inp:
            if not messagebox.askyesno("Input does not match", f"{inp}\n{note}\n\nCompare with the profiles "
                                       "currently in the table instead?"):
                return
        try:
            profiles = gb.profiles_from_rows(self.read_rows())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc)); return
        self._rows_shown = self.read_rows()
        try:
            values, report = gb.compare_legacy_output(profiles, path)
        except Exception as exc:
            messagebox.showerror("Cannot compare", str(exc)); return
        self.results, self.python_only = {}, None
        self.legacy = (values, report)
        self.summary.delete("1.0", "end")
        lines = [f"Existing output: {path}", f"Input: {source}",
                 "(F10.6 text: numeric differences up to 5e-7 are rounding)", ""]
        for precision, r in report.items():
            if "shape" in r:
                lines.append(f"Python {precision}: grid differs ({r['shape']}): the file was produced from other inputs")
            else:
                lines.append(f"Python {precision}: {r['identical']}/{r['compared']} printed numbers identical, "
                             f"max|diff| {r['max_abs']:.2e}")
        self.summary.insert("end", "\n".join(lines) + "\n")
        self.status.set("compared existing output")
        self.redraw()

    # ---------- plotting ----------
    def redraw(self):
        """One full-width overlay; the agreement numbers go in the message line below it."""
        self.figure.clear()
        field = PLOT_FIELDS[self.plot_field.get()]
        col = self.plot_column.current()
        grid = self.figure.add_gridspec(1, 2, width_ratios=[3, 2])
        ax = self.figure.add_subplot(grid[0, 0])
        self._draw_cohorts(self.figure.add_subplot(grid[0, 1], sharey=ax))
        messages = []
        legacy_ok = None
        if self.legacy is not None:
            legacy_messages = self._draw_legacy(ax, field)
            legacy_ok = any(", 0 differ," in m or "within the file's" in m for m in legacy_messages)
            messages += legacy_messages
            messages.append("(Old outputs were made with the 32-bit Fortran: Python single, or single + glibc expf for "
                            "the Linux executable, is the expected match; double differs only by rounding.)")
        if self.python_only is not None:
            runs, reason = self.python_only
            for k, (prec, res) in enumerate(runs.items()):
                py = np.asarray(getattr(res, field), dtype=float)
                py = py[:, col] if py.ndim == 2 else py
                ax.plot(py, res.height_levels, color="tab:blue", lw=1.5, ls="-" if k == 0 else "--",
                        label=f"Python {prec}")
        for b, comp in self.results.items():
            py = np.asarray(getattr(comp.python, field), dtype=float)
            ref = comp.fortran[field]
            if py.ndim == 2:
                py, ref = py[:, col], ref[:, col]
            z_py, z_ref = comp.python.height_levels, comp.fortran["height_levels"]
            if b == "real8" or len(self.results) == 1:
                ax.plot(py, z_py, color="tab:blue", lw=1.5, label=f"Python {comp.precision}")
            step = max(1, len(z_ref) // 60)
            ax.plot(ref[::step], z_ref[::step], ls="none", marker="o" if b == "real8" else "x", ms=4, mfc="none",
                    color=COLOURS[b], label=f"Fortran {b}")
            messages.append(self._agreement(f"Fortran {b} vs Python {comp.precision}", py, ref))
        if field == "wvfm":
            ax.set_xscale("symlog", linthresh=1e-3)
        column = "" if field in ("fp", "efp") else f" ({self.plot_column.get()})"
        ax.set_xlabel(self.plot_field.get() + column); ax.set_ylabel("height (m)")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=9)
        self.figure.tight_layout()
        self.canvas.draw_idle()
        if self.python_only is not None:
            self.match_text.set("No Fortran comparison: " + self.python_only[1] + ".\nShowing the Python result only.")
            self.match_label.configure(fg="darkorange3")
        elif messages:
            self.match_text.set(f"{self.plot_field.get()}{column}:\n" + "\n".join(messages))
            ok = legacy_ok if legacy_ok is not None else all(", 0 differ," in m or "within the file's" in m
                                                              for m in messages)
            self.match_label.configure(fg="darkgreen" if ok else "darkred")
        else:
            self.match_text.set("Run a comparison to see the agreement here.")
            self.match_label.configure(fg="black")

    def _draw_cohorts(self, cx):
        """Foliage profile of each cohort on its own, and their combined total."""
        try:
            profiles = gb.profiles_from_rows(self.read_rows())
        except ValueError:
            cx.set_title("cohorts: invalid input", fontsize=9)
            return
        colours = matplotlib.colormaps["tab10"]
        for k, p in enumerate(profiles):
            single = gb.run_gort(p)
            cx.plot(single.fp, single.height_levels, color=colours(k % 10), lw=1.3,
                    label=f"cohort {k + 1}: centres {p.h1:.1f}-{p.h2:.1f} m, {p.dens_tree * 1e4:.0f} trees/ha")
        if len(profiles) > 1:
            total = gb.run_gort(profiles)
            cx.plot(total.fp, total.height_levels, color="black", lw=2, ls="--", label="all cohorts combined")
        cx.set_xlabel("foliage profile fp (G x leaf area density, m2/m3)")
        cx.set_title(f"{len(profiles)} cohort(s) in the input table", fontsize=10)
        cx.legend(fontsize=8, loc="upper right")
        cx.tick_params(labelleft=False)

    @staticmethod
    def _agreement(label, python, fortran, rounding=None):
        """'label: 896/896 identical (100.00%), 0 differ, max |diff| 0' for one plotted field."""
        if python.shape != fortran.shape:
            return f"{label}: different number of heights ({python.shape[0]} vs {fortran.shape[0]})"
        ok = np.isfinite(python) & np.isfinite(fortran)
        n = int(ok.sum())
        d = np.abs(python[ok] - fortran[ok])
        same = int((d == 0).sum())
        text = (f"{label}: {same}/{n} identical ({100 * same / max(n, 1):.2f}%), {n - same} differ, "
                f"max |diff| {d.max() if d.size else 0:.1e}")
        if rounding is not None and n - same and d.max() <= rounding:
            text += f"  (all within the file's 6-decimal rounding)"
        return text

    def _draw_legacy(self, ax, field):
        names = ["height_levels", "fp", "efp", "pgap", "dpdz", "wvfm"]
        values, report = self.legacy
        j = names.index(field)
        ax.plot(values[:, j], values[:, 0], "r.", ms=3, label="existing gort.out (unclumped)")
        messages = []
        for precision, r in report.items():
            res = r["result"]
            py = np.asarray(getattr(res, field), dtype=float)
            py = py[:, 0] if py.ndim == 2 else py
            ax.plot(py, res.height_levels, lw=1.2, label=f"Python {precision}")
            if py.shape == values[:, j].shape:
                printed = np.array([float(f"{v:10.6f}") if np.isfinite(v) else np.nan for v in py])
                messages.append(self._agreement(f"stored .out vs Python {precision} (as printed, 6 decimals)",
                                                printed, values[:, j]))
            else:
                messages.append(f"stored .out vs Python {precision}: different number of heights")
        return messages


if __name__ == "__main__":
    App().mainloop()
