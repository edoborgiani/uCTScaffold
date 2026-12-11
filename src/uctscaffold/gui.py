"""Tkinter GUI: fill in parameters, press Run.

The analysis runs in a separate process: VTK off-screen rendering is only reliable
on a process's main thread (macOS in particular), the run can be stopped, and the
memory of a large volume is returned to the system when the run ends.
"""

from __future__ import annotations

import multiprocessing as mp
import os
import queue
import subprocess
import sys
import traceback
from pathlib import Path
from tkinter import BooleanVar, StringVar, Tk, filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from . import __version__
from .config import AXES, Config

# (key, label, kind, options, tooltip)
TABS = {
    "Input / Output": [
        ("input_path", "TIFF stack (folder or file)", "stack", None,
         "A folder of slices, or one multi-page TIFF."),
        ("voxel_spacing", "Voxel size z y x (mm)", "floats", None, "At full resolution."),
        ("downsample", "Downsample factor", "int", None, "Integer >= 1; 2 = 8x less memory."),
        ("output_dir", "Output folder", "dir", None, "Relative = inside the input folder. Empty = input folder."),
        ("output_name", "Output base name (optional)", "str", None, "Empty = input folder / file name."),
    ],
    "Segmentation": [
        ("threshold", "Threshold (optional)", "optfloat", None, "Empty = Otsu's method."),
        ("keep_largest_component", "Keep only the largest solid component", "bool", None, ""),
        ("closing_radius", "Closing radius (voxels)", "int", None, "Morphological closing; 0 = none."),
        ("smooth_sigma", "Smoothing sigma (voxels)", "float", None, "Gaussian, before surface extraction."),
    ],
    "Surface & roughness": [
        ("target_faces", "Target number of faces", "int", None, "Mesh decimation; 0 = none."),
        ("smooth_iterations", "Reference smoothing iterations", "int", None,
         "Laplacian smoothing of the roughness reference surface."),
        ("smooth_relaxation", "Reference smoothing relaxation", "float", None, ""),
    ],
    "Pa600": [
        ("patch_diameter_um", "Patch diameter (µm)", "float", None, "600 = Pa600."),
        ("n_seeds", "Number of patches sampled", "int", None, "Spread uniformly over the surface."),
        ("min_patch_points", "Min vertices per patch", "int", None, "Sparser patches are skipped."),
        ("build_axis", "Build (top-bottom) axis", "choice", AXES, "Mesh axes: Z = slice direction."),
        ("normal_threshold", "Top/bottom threshold", "float", None, "|n · build| above this = top/bottom."),
        ("random_seed", "Random seed", "int", None, "For balancing top/bottom/side."),
    ],
    "Export": [
        ("save_vtk", "Save VTK surface for ParaView", "bool", None, ""),
        ("save_figures", "Save figures (PNG)", "bool", None, ""),
        ("save_3d_views", "Include 3D views in the figures", "bool", None, "Slower; needs OpenGL."),
    ],
}


def _child(cfg_dict: dict, msgs) -> None:
    """Worker process: run the pipeline and report through `msgs`."""
    try:
        from .pipeline import run

        res = run(Config.from_dict(cfg_dict), log=lambda m: msgs.put(("log", m)),
                  progress=lambda p: msgs.put(("progress", p)))
        msgs.put(("done", {"summary": res.summary, "folder": str(res.outputs["report"].parent),
                           "seconds": res.seconds}))
    except Exception as exc:  # noqa: BLE001
        msgs.put(("log", traceback.format_exc()))
        msgs.put(("error", str(exc)))


def open_folder(path: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class App:
    def __init__(self, root: Tk):
        self.root = root
        root.title(f"uCTScaffold {__version__} – µCT surface & topology analysis")
        root.geometry("860x700")
        root.minsize(720, 540)
        self.vars: dict[str, tuple] = {}
        self.ctx = mp.get_context("spawn")
        self.msgs = None
        self.proc = None
        self.finished = False
        self.last_folder: str | None = None

        top = ttk.Frame(root, padding=8)
        top.pack(fill="both", expand=True)

        nb = ttk.Notebook(top)
        nb.pack(fill="x")
        for tab, items in TABS.items():
            frame = ttk.Frame(nb, padding=10)
            frame.columnconfigure(1, weight=1)
            nb.add(frame, text=tab)
            for row, item in enumerate(items):
                self._add_field(frame, row, *item)

        bar = ttk.Frame(top, padding=(0, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text="Load config…", command=self.load_config).pack(side="left")
        ttk.Button(bar, text="Save config…", command=self.save_config).pack(side="left", padx=4)
        ttk.Button(bar, text="Reset defaults", command=lambda: self.set_config(Config())).pack(side="left")
        self.open_btn = ttk.Button(bar, text="Open output folder", state="disabled",
                                   command=lambda: open_folder(self.last_folder))
        self.open_btn.pack(side="left", padx=4)
        self.run_btn = ttk.Button(bar, text="▶  Run", command=self.start)
        self.run_btn.pack(side="right")
        self.stop_btn = ttk.Button(bar, text="■  Stop", command=self.stop, state="disabled")
        self.stop_btn.pack(side="right", padx=4)

        self.progress = ttk.Progressbar(top, maximum=1.0)
        self.progress.pack(fill="x")
        self.log_box = ScrolledText(top, height=16, font=("Consolas", 9), state="disabled")
        self.log_box.pack(fill="both", expand=True, pady=(6, 0))

        self.set_config(Config())
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self._poll)

    # ---------------------------------------------------------------- fields
    def _add_field(self, parent, row, key, label, kind, opts, tip):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=3, padx=(0, 10))
        if kind == "bool":
            var = BooleanVar()
            ttk.Checkbutton(parent, variable=var).grid(row=row, column=1, sticky="w")
        else:
            var = StringVar()
            if kind == "choice":
                ttk.Combobox(parent, textvariable=var, values=list(opts), state="readonly", width=10).grid(
                    row=row, column=1, sticky="w")
            else:
                ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew")
            if kind in ("stack", "dir"):
                btns = ttk.Frame(parent)
                btns.grid(row=row, column=2, padx=(4, 0), sticky="w")
                ttk.Button(btns, text="Folder…", command=lambda v=var: self._browse(v, "dir")).pack(side="left")
                if kind == "stack":
                    ttk.Button(btns, text="File…", command=lambda v=var: self._browse(v, "file")).pack(side="left")
        if tip:
            ttk.Label(parent, text=tip, foreground="gray").grid(row=row, column=3, sticky="w", padx=(8, 0))
        self.vars[key] = (var, kind)

    @staticmethod
    def _browse(var, kind):
        if kind == "dir":
            path = filedialog.askdirectory()
        else:
            path = filedialog.askopenfilename(filetypes=[("TIFF", "*.tif *.tiff"), ("All files", "*.*")])
        if path:
            var.set(path)

    # --------------------------------------------------------------- config
    def set_config(self, cfg: Config):
        for key, value in cfg.to_dict().items():
            var, kind = self.vars[key]
            if kind == "bool":
                var.set(bool(value))
            elif kind == "floats":
                var.set(" ".join(f"{v:g}" for v in value))
            else:
                var.set("" if value is None else str(value))

    def get_config(self) -> Config:
        data = {}
        for key, (var, kind) in self.vars.items():
            raw = var.get()
            try:
                if kind == "bool":
                    data[key] = bool(raw)
                elif kind == "int":
                    data[key] = int(float(raw))
                elif kind == "float":
                    data[key] = float(raw)
                elif kind == "optfloat":
                    data[key] = float(raw) if raw.strip() else None
                elif kind == "floats":
                    data[key] = [float(v) for v in raw.replace(",", " ").split()]
                else:
                    data[key] = raw.strip() or None
            except ValueError:
                raise ValueError(f"Invalid value for '{key}': {raw!r}") from None
        data["input_path"] = data["input_path"] or ""
        return Config.from_dict(data)

    def load_config(self):
        path = filedialog.askopenfilename(filetypes=[("Config", "*.json")])
        if path:
            try:
                self.set_config(Config.load(path))
                self.log(f"Loaded config {path}")
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Load config", str(exc))

    def save_config(self):
        try:
            cfg = self.get_config()
        except ValueError as exc:
            messagebox.showerror("Save config", str(exc))
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Config", "*.json")])
        if path:
            cfg.save(path)
            self.log(f"Saved config {path}")

    # ------------------------------------------------------------------ run
    def log(self, text: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _running(self) -> bool:
        return self.proc is not None and self.proc.is_alive()

    def start(self):
        if self._running():
            return
        try:
            cfg = self.get_config()
            cfg.validate()
        except ValueError as exc:
            messagebox.showerror("Invalid parameters", str(exc))
            return
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.progress["value"] = 0
        self.log("=" * 70)
        self.finished = False
        self.msgs = self.ctx.Queue()
        self.proc = self.ctx.Process(target=_child, args=(cfg.to_dict(), self.msgs), daemon=True)
        self.proc.start()

    def stop(self):
        if self._running():
            self.proc.terminate()
            self.log("Stopped by the user.")
            self.finished = True
        self._idle()

    def close(self):
        if self._running():
            if not messagebox.askyesno("Quit", "An analysis is running. Stop it and quit?"):
                return
            self.proc.terminate()
        self.root.destroy()

    def _idle(self):
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")

    def _handle(self, kind, payload):
        if kind == "log":
            self.log(str(payload))
        elif kind == "progress":
            self.progress["value"] = payload
        elif kind == "done":
            self.finished = True
            self._idle()
            self.last_folder = payload["folder"]
            self.open_btn.configure(state="normal")
            s = payload["summary"]
            keys = ("Porosity (%)", "Sa — arithmetic mean roughness (µm)", "Strut thickness — median (µm)",
                    "Pore diameter — median (µm)", "Genus")
            messagebox.showinfo("Finished", "\n".join(f"{k}: {s[k]}" for k in keys)
                                + f"\n\nResults in {payload['folder']}")
        elif kind == "error":
            self.finished = True
            self._idle()
            messagebox.showerror("Analysis failed", str(payload))

    def _poll(self):
        if self.msgs is not None:
            try:
                while True:
                    self._handle(*self.msgs.get_nowait())
            except queue.Empty:
                pass
            if not self.finished and self.proc is not None and not self.proc.is_alive():
                self.finished = True
                self._idle()
                code = self.proc.exitcode
                self.log(f"The analysis process stopped unexpectedly (exit code {code}).")
                messagebox.showerror("Analysis failed", f"The analysis process stopped unexpectedly (exit code "
                                     f"{code}). This is usually a lack of memory: try a larger downsample factor.")
        self.root.after(100, self._poll)


def main():
    mp.freeze_support()
    root = Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
