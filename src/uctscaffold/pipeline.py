"""End-to-end µCT surface characterisation pipeline (port of uct_curvature_topology.ipynb)."""

from __future__ import annotations

import csv
import gc
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional

import numpy as np

from .config import Config

Log = Callable[[str], None]


def safe_print(text: str) -> None:
    """print, replacing the characters that the output's encoding does not have."""
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(text.encode(enc, errors="replace").decode(enc))


@dataclass
class Result:
    outputs: Dict[str, Path] = field(default_factory=dict)
    summary: Dict[str, object] = field(default_factory=dict)
    """The metrics written to <name>_report.csv."""
    seconds: float = 0.0


def output_base(cfg: Config) -> Path:
    """<output folder>/<base name>, creating the folder."""
    inp = Path(cfg.input_path)
    root = inp if inp.is_dir() else inp.parent
    out_dir = root / cfg.output_dir if cfg.output_dir else root  # an absolute output_dir overrides
    out_dir.mkdir(parents=True, exist_ok=True)
    name = cfg.output_name or (inp.name if inp.is_dir() else inp.name.split(".")[0])
    return out_dir / name


def _stats(values: np.ndarray, scale: float = 1.0, digits: int = 1):
    """(median, mean, std) * scale, rounded; NaN for an empty array."""
    if len(values) == 0:
        return float("nan"), float("nan"), float("nan")
    v = np.asarray(values) * scale
    return tuple(round(float(f(v)), digits) for f in (np.median, np.mean, np.std))


def _write_csv(path: Path, header, rows) -> Path:
    # utf-8-sig so Excel shows µ, χ and ² correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def run(cfg: Config, log: Log = safe_print, progress: Optional[Callable[[float], None]] = None) -> Result:
    """Run the full pipeline. `log` receives text messages, `progress` a value 0..1."""
    # Heavy imports are deferred so the GUI starts quickly.
    from . import figures, render_check, surface, volume

    step = progress or (lambda _p: None)
    t0 = time.time()
    cfg.validate()
    base = output_base(cfg)
    res = Result()
    out = res.outputs

    def stage(p: float, msg: str) -> None:
        step(p)
        log(f"[{time.time() - t0:7.1f}s] {msg}")

    def figure(key: str, make, *args, **kwargs) -> None:
        """Write one figure; a failure is logged, not fatal."""
        path = Path(f"{base}_{key}.png")
        try:
            out[key] = make(*args, path, **kwargs)
            log(f"  saved {path.name}")
        except Exception as exc:  # noqa: BLE001
            log(f"  WARNING: figure {path.name} not written: {exc}")

    plots, views = cfg.save_figures, cfg.save_figures and cfg.save_3d_views
    if views and not render_check.rendering_works():
        log("WARNING: 3D rendering does not work on this computer (no usable OpenGL); "
            "the 3D views are skipped.")
        views = False

    # 1. Load --------------------------------------------------------------
    stage(0.02, f"Loading {cfg.input_path}")
    vol = volume.load_stack(cfg.input_path, cfg.downsample)
    spacing = tuple(float(s) * cfg.downsample for s in cfg.voxel_spacing)
    log(f"  shape (z,y,x) = {vol.shape} ({vol.nbytes / 1e9:.2f} GB), spacing = {spacing} mm, "
        f"intensity range = [{vol.min():.0f}, {vol.max():.0f}]")
    if plots:
        figure("slices", figures.slices, vol)

    # 2. Segmentation --------------------------------------------------------
    stage(0.10, "Segmentation")
    seg = volume.segment(vol, cfg.threshold, cfg.keep_largest_component, cfg.closing_radius, cfg.smooth_sigma)
    del vol
    gc.collect()
    how = "Otsu" if cfg.threshold is None else "user"
    log(f"  threshold = {seg.threshold:.1f} ({how}), {seg.n_components} components"
        + (", kept the largest" if cfg.keep_largest_component else ""))
    log(f"  solid voxel fraction = {seg.binary.mean():.4f}")

    # 3. Porosity -------------------------------------------------------------
    stage(0.20, "Porosity and pore size")
    por = volume.porosity(seg.binary, spacing, radius_slice=plots)
    log(f"  porosity = {por.porosity * 100:.2f} %, {len(por.pore_diameters)} pores")
    if plots:
        figure("pores", figures.pores, por)

    # 4. Strut thickness -----------------------------------------------------
    stage(0.30, "Strut thickness")
    struts = volume.strut_thickness(seg.binary, spacing)
    del seg.binary
    gc.collect()
    med, mean, _ = _stats(struts, 1000)
    log(f"  strut thickness: median {med} µm, mean {mean} µm")
    if plots:
        figure("struts", figures.struts, struts)

    # 5. Surface mesh ----------------------------------------------------------
    stage(0.40, "Surface extraction")
    mesh = surface.extract_mesh(seg.smoothed, spacing, cfg.target_faces, log=log)
    del seg
    gc.collect()
    ext = np.ptp(mesh.points, axis=0)
    log(f"  extent X = {ext[0]:.2f}, Y = {ext[1]:.2f}, Z = {ext[2]:.2f} mm")

    # 6. Curvature ---------------------------------------------------------------
    stage(0.50, "Curvature and surface classification")
    curv = surface.curvature(mesh)
    for name, arr in (("Mean_Curvature", curv.mean), ("Gaussian_Curvature", curv.gaussian),
                      ("k1", curv.k1), ("k2", curv.k2), ("Surface_Class", curv.classes)):
        mesh[name] = arr
    log("  " + ", ".join(f"{k} {v:.1f} %" for k, v in curv.class_fractions().items()))
    if plots:
        figure("curvature", figures.curvature, curv)

    # 7. Roughness ----------------------------------------------------------------
    stage(0.60, "Surface roughness (ISO 25178-like)")
    rough = surface.roughness(mesh, cfg.smooth_iterations, cfg.smooth_relaxation)
    mesh["Local_Roughness"] = np.abs(rough.heights)
    mesh["Signed_Height"] = rough.heights
    log(f"  Sa = {rough.Sa * 1000:.3f} µm, Sq = {rough.Sq * 1000:.3f} µm, Ssk = {rough.Ssk:.3f}, "
        f"Sku = {rough.Sku:.3f}, Sdr = {rough.Sdr * 100:.4f} %")
    if plots:
        figure("roughness", figures.roughness, rough)
    if views:
        stage(0.65, "Representative roughness patches")
        patches, radius = surface.representative_patches(mesh, curv, log=log)
        for p in patches:
            log(f"  {p.label}: {p.mesh.n_points:,} points, Sa = {p.Sa_um:.2f} µm, Sq = {p.Sq_um:.2f} µm")
        figure("roughness_patches", figures.patches, mesh, patches, radius)

    # 8. Pa600 --------------------------------------------------------------------
    d = int(cfg.patch_diameter_um) if float(cfg.patch_diameter_um).is_integer() else cfg.patch_diameter_um
    stage(0.70, f"Pa{d} roughness by surface orientation")
    pa = surface.pa_roughness(mesh, cfg.patch_diameter_um, cfg.n_seeds, cfg.min_patch_points, cfg.build_axis,
                              cfg.normal_threshold, cfg.random_seed, log=log)
    mesh["Surface_Orientation"] = pa.vertex_orientation
    mesh[f"Pa{d}_um"] = pa.vertex_pa
    if pa.balanced:
        names = {"All": "All (balanced)" if pa.n_balanced else "All", "Top": "Top (upskin)",
                 "Bottom": "Bottom (downskin)", "Side": "Side walls"}
        rows = []
        for key in ("All", "Top", "Bottom", "Side"):
            v = pa.balanced[key]
            if len(v):
                rows.append([names[key], len(v)] + [round(float(f(v)), 3) for f in
                                                    (np.mean, np.std, np.median, np.min, np.max)])
                log(f"  {names[key]:<18s} {v.mean():7.2f} ± {v.std():.2f} µm (n = {len(v)})")
        out["pa_summary"] = _write_csv(
            Path(f"{base}_Pa{d}_summary.csv"),
            ["Region", "n"] + [f"Pa{d} {s} (µm)" for s in ("mean", "std", "median", "min", "max")], rows)
        order = np.argsort([("Top", "Bottom", "Side").index(r) for r in pa.region], kind="stable")
        out["pa_patches"] = _write_csv(
            Path(f"{base}_Pa{d}_patches.csv"),
            ["Patch_ID", "Region", f"Pa{d}_um", "Seed_X_mm", "Seed_Y_mm", "Seed_Z_mm", "Normal_dot_builddir"],
            [[i, pa.region[i], round(pa.pa_um[i], 3), *np.round(pa.seeds[i], 4), round(pa.normal_dot[i], 4)]
             for i in order])
        if plots:
            figure(f"Pa{d}", figures.pa, mesh, pa, render_3d=views)

    # 9. Topology & geometry --------------------------------------------------------
    stage(0.85, "Topology and geometry")
    topo = surface.topology(mesh, curv.gaussian)
    geo = surface.geometry(mesh)
    log(f"  V = {topo.vertices:,}, E = {topo.edges:,}, F = {topo.faces:,}, χ = {topo.euler}, "
        f"genus = {topo.genus}, Gauss-Bonnet χ ≈ {topo.gauss_bonnet_euler:.2f}")
    log(f"  area = {geo.area:.2f} mm², volume = {geo.volume:.2f} mm³, sphericity = {geo.sphericity:.4f}, "
        f"bounding box = {' × '.join(f'{x:.2f}' for x in geo.bbox)} mm")
    if views:
        figure("overview", figures.overview, mesh, curv, rough)

    # 10. Export ----------------------------------------------------------------------
    stage(0.95, "Export")
    if cfg.save_vtk:
        out["vtk"] = Path(f"{base}_surface.vtk")
        mesh.save(out["vtk"])
        log(f"  saved {out['vtk'].name} with {list(mesh.point_data.keys())}")

    pore_med, pore_mean, pore_std = _stats(por.pore_diameters, 1000)
    strut_med, strut_mean, strut_std = _stats(struts, 1000)
    res.summary = {
        "Sa — arithmetic mean roughness (µm)": round(rough.Sa * 1000, 3),
        "Sq — RMS roughness (µm)": round(rough.Sq * 1000, 3),
        "Ssk — skewness": round(rough.Ssk, 4),
        "Sku — kurtosis": round(rough.Sku, 4),
        "Sdr — developed interfacial area ratio (%)": round(rough.Sdr * 100, 4),
        "Porosity (%)": round(por.porosity * 100, 2),
        "Number of pores": len(por.pore_diameters),
        "Pore diameter — median (µm)": pore_med,
        "Pore diameter — mean (µm)": pore_mean,
        "Pore diameter — std (µm)": pore_std,
        "Strut thickness — median (µm)": strut_med,
        "Strut thickness — mean (µm)": strut_mean,
        "Strut thickness — std (µm)": strut_std,
        "Mean curvature H — mean": round(float(np.mean(curv.mean)), 4),
        "Mean curvature H — std": round(float(np.std(curv.mean)), 4),
        "Gaussian curvature K — mean": round(float(np.mean(curv.gaussian)), 4),
        "Gaussian curvature K — std": round(float(np.std(curv.gaussian)), 4),
        **{f"Surface fraction — {k} (%)": round(v, 2) for k, v in curv.class_fractions().items()},
        "Euler characteristic χ": topo.euler,
        "Genus": topo.genus,
        "Surface area (mm²)": round(geo.area, 2),
        "Volume (mm³)": round(geo.volume, 2),
        "Sphericity": round(geo.sphericity, 4),
    }
    out["report"] = _write_csv(Path(f"{base}_report.csv"), ["Metric", "Value"], res.summary.items())
    out["config"] = Path(f"{base}_config.json")
    cfg.save(out["config"])

    res.seconds = time.time() - t0
    step(1.0)
    log(f"Done in {res.seconds:.1f} s. Results in {base.parent}")
    for p in out.values():
        log(f"  {p.name}")
    return res
