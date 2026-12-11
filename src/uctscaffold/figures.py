"""Figures: matplotlib plots and off-screen PyVista renders, written as PNG.

Matplotlib is used through `Figure` objects only (no pyplot state), so plots can be
made outside the main thread and without a display.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .surface import CLASS_LABELS, REGIONS

CLASS_COLORS = ["#bdbdbd", "#e74c3c", "#3498db", "#2ecc71"]
REGION_COLORS = {"Top": "#e74c3c", "Bottom": "#3498db", "Side": "#2ecc71", "All": "#888888"}
PATCH_COLORS = ["#e74c3c", "#2ecc71", "#3498db"]


def _figure(*size):
    from matplotlib.figure import Figure

    return Figure(figsize=size)


def _save(fig, path: Path, dpi: int = 150) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=dpi, bbox_inches="tight")
    return path


def _median_line(ax, values_um, color, label_unit="µm"):
    m = float(np.median(values_um))
    ax.axvline(m, color=color, ls="--", label=f"Median = {m:.0f} {label_unit}")
    ax.legend()


# ------------------------------------------------------------- 2D figures
def slices(volume, path: Path) -> Path:
    fig = _figure(15, 5)
    mid = [s // 2 for s in volume.shape]
    for i, (sl, title) in enumerate(zip(
            [volume[mid[0]], volume[:, mid[1], :], volume[:, :, mid[2]]],
            ["Axial (Z)", "Coronal (Y)", "Sagittal (X)"])):
        ax = fig.add_subplot(1, 3, i + 1)
        ax.imshow(sl, cmap="bone")
        ax.set_title(title)
        ax.axis("off")
    fig.suptitle("Orthogonal slices through the volume", fontsize=13)
    return _save(fig, path)


def pores(por, path: Path) -> Path:
    fig = _figure(13, 4.5)
    ax = fig.add_subplot(1, 2, 1)
    d_um = por.pore_diameters * 1000
    if len(d_um):
        ax.hist(d_um, bins=50, color="steelblue", edgecolor="white", alpha=0.85)
        _median_line(ax, d_um, "red")
    ax.set_xlabel("Equivalent pore diameter (µm)")
    ax.set_ylabel("Count")
    ax.set_title("Pore size distribution")
    if por.radius_slice is not None:
        ax2 = fig.add_subplot(1, 2, 2)
        im = ax2.imshow(por.radius_slice * 1000, cmap="inferno")
        ax2.set_title("Local pore radius — mid axial slice")
        ax2.axis("off")
        fig.colorbar(im, ax=ax2, label="Local radius (µm)")
    return _save(fig, path)


def struts(thickness_mm, path: Path) -> Path:
    fig = _figure(7, 4)
    ax = fig.add_subplot()
    t_um = thickness_mm * 1000
    if len(t_um):
        ax.hist(t_um, bins=50, color="coral", edgecolor="white", alpha=0.85)
        _median_line(ax, t_um, "darkred")
    ax.set_xlabel("Strut thickness (µm)")
    ax.set_ylabel("Count")
    ax.set_title("Strut thickness distribution (from medial axis)")
    return _save(fig, path)


def curvature(curv, path: Path) -> Path:
    fig = _figure(14, 9)
    for i, (name, arr) in enumerate([("Mean curvature", curv.mean), ("Gaussian curvature", curv.gaussian)]):
        ax = fig.add_subplot(2, 2, i + 1)
        lo, hi = np.percentile(arr, [2, 98])
        ax.hist(np.clip(arr, lo, hi), bins=100, color="steelblue", edgecolor="none", alpha=0.8)
        ax.axvline(0, color="k", ls="--", lw=0.8)
        ax.set_xlabel(f"{name} (1/mm)" if name.startswith("Mean") else f"{name} (1/mm²)")
        ax.set_ylabel("Vertex count")
        ax.set_title(f"{name} distribution (2–98th pctl)")

    ax = fig.add_subplot(2, 2, 3)
    fracs = list(curv.class_fractions().values())
    bars = ax.bar(CLASS_LABELS, fracs, color=CLASS_COLORS, edgecolor="white")
    ax.set_ylabel("Surface fraction (%)")
    ax.set_title("Surface topographic classification")
    for bar, f in zip(bars, fracs):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5, f"{f:.1f}%", ha="center")
    return _save(fig, path)


def roughness(rough, path: Path) -> Path:
    fig = _figure(13, 4.5)
    h_um = rough.heights * 1000
    ax = fig.add_subplot(1, 2, 1)
    ax.hist(h_um, bins=100, color="darkorange", edgecolor="none", alpha=0.8)
    ax.axvline(0, color="k", ls="--", lw=0.8)
    ax.set_xlabel("Signed height deviation (µm)")
    ax.set_ylabel("Vertex count")
    ax.set_title(f"Roughness height distribution — Sa = {rough.Sa * 1000:.2f} µm, Sq = {rough.Sq * 1000:.2f} µm")
    ax = fig.add_subplot(1, 2, 2)
    lo, hi = np.percentile(np.abs(h_um), [0, 98])
    ax.hist(np.clip(np.abs(h_um), lo, hi), bins=80, color="teal", edgecolor="none", alpha=0.8)
    ax.set_xlabel("|Height deviation| (µm)")
    ax.set_ylabel("Vertex count")
    ax.set_title("Local roughness magnitude (0–98th pctl)")
    return _save(fig, path)


def _pa_plots(fig, pa, rows: int):
    """Histogram and box plot of the balanced Pa values in the first row of `fig`."""
    d = int(pa.diameter_um)
    data = {k: v for k, v in pa.balanced.items() if len(v)}
    ax1 = fig.add_subplot(rows, 2, 1)
    bins = np.linspace(0, np.percentile(data["All"], 98) or 1, 40)
    for r in REGIONS:
        if r in data:
            ax1.hist(data[r], bins=bins, alpha=0.6, color=REGION_COLORS[r], edgecolor="white", label=r)
    ax1.axvline(data["All"].mean(), color="k", ls="--", lw=1.5, label=f"Mean = {data['All'].mean():.2f} µm")
    ax1.set_xlabel(f"Pa{d} (µm)")
    ax1.set_ylabel("Count")
    ax1.set_title(f"Pa{d} distribution by surface orientation", fontweight="bold")
    ax1.legend(fontsize=9)

    ax2 = fig.add_subplot(rows, 2, 2)
    keys = [k for k in (*REGIONS, "All") if k in data]
    bp = ax2.boxplot([data[k] for k in keys], patch_artist=True, widths=0.5)
    for box, k in zip(bp["boxes"], keys):
        box.set_facecolor(REGION_COLORS[k])
        box.set_alpha(0.6)
    ax2.set_xticks(range(1, len(keys) + 1), [f"{k}\n(n={len(data[k])})" for k in keys])
    ax2.set_ylabel(f"Pa{d} (µm)")
    ax2.set_title(f"Pa{d} by surface orientation", fontweight="bold")
    ax2.grid(True, axis="y", alpha=0.3)


# ------------------------------------------------------------- 3D renders
def _front_camera(mesh):
    b = mesh.bounds
    center = np.array(mesh.center)
    dist = max(b[1] - b[0], b[3] - b[2], b[5] - b[4]) * 2.5
    return [[center[0], center[1] - dist, center[2]], center.tolist(), [0, 0, 1]]


def _render(build, size):
    """Off-screen render: `build(plotter)` adds the scene, returns the image array."""
    import pyvista as pv

    pl = pv.Plotter(off_screen=True, window_size=size)
    try:
        build(pl)
        pl.set_background("white")
        return pl.screenshot(return_img=True)
    finally:
        pl.close()


def patches(mesh, patch_list, radius, path: Path) -> Path:
    """Overview of the three representative patches, and each patch seen from above."""
    import pyvista as pv

    def overview(pl):
        pl.add_mesh(mesh, color="#c8c8c8", smooth_shading=True, opacity=0.7)
        for p, color in zip(patch_list, PATCH_COLORS):
            seed = mesh.points[p.seed_index]
            pl.add_mesh(pv.Sphere(radius=radius, center=seed), color=color, opacity=0.45)
            pl.add_point_labels([seed], [p.label.split("—")[0].strip()], font_size=18, text_color=color,
                                shape=None, point_size=0)
        pl.camera_position = _front_camera(mesh)

    fig = _figure(18, 12)
    ax = fig.add_subplot(2, 1, 1)
    ax.imshow(_render(overview, (1600, 500)))
    ax.set_title("Surface overview — three ROI locations", fontsize=13, fontweight="bold")
    ax.axis("off")

    for i, (p, color) in enumerate(zip(patch_list, PATCH_COLORS)):
        lim = max(abs(np.percentile(p.deviation_um, 5)), abs(np.percentile(p.deviation_um, 95)), 0.1)
        diag = float(np.linalg.norm(np.ptp(p.mesh.points, axis=0)))
        side = np.cross(p.normal, [1, 0, 0])
        if np.linalg.norm(side) < 0.1:
            side = np.cross(p.normal, [0, 1, 0])
        forward = np.cross(p.normal, side / np.linalg.norm(side))
        forward /= np.linalg.norm(forward)
        cam = p.centroid + forward * diag * 2.0

        def view(pl, p=p, lim=lim, diag=diag, cam=cam):
            pl.add_mesh(p.mesh, scalars="Deviation_um", cmap="jet", clim=[-lim, lim], smooth_shading=True,
                        scalar_bar_args={"title": "Dev. (µm)", "n_labels": 5, "fmt": "%.2f",
                                         "position_x": 0.05, "width": 0.3})
            pl.add_mesh(pv.Plane(center=p.centroid, direction=p.normal, i_size=diag * 1.1, j_size=diag * 1.1,
                                 i_resolution=1, j_resolution=1), color="#d4c84d", opacity=0.5)
            pl.camera_position = [cam.tolist(), p.centroid.tolist(), p.normal.tolist()]

        ax = fig.add_subplot(2, 3, 4 + i)
        ax.imshow(_render(view, (600, 600)))
        ax.set_title(f"{p.label}\nSa={p.Sa_um:.2f} µm  Sq={p.Sq_um:.2f} µm", fontsize=10,
                     fontweight="bold", color=color)
        ax.axis("off")
    return _save(fig, path, dpi=300)


def pa(mesh, pa_res, path: Path, render_3d: bool = True) -> Path:
    """Pa histogram and box plot by orientation, and (optionally) Pa mapped on the surface."""
    d = int(pa_res.diameter_um)
    fig = _figure(18, 10 if render_3d else 5)
    _pa_plots(fig, pa_res, 2 if render_3d else 1)
    if render_3d:
        def view(pl):
            m = mesh.copy(deep=False)
            m["Pa"] = pa_res.vertex_pa
            pl.add_mesh(m, scalars="Pa", cmap="inferno", nan_opacity=0.15, smooth_shading=True,
                        clim=[0, np.percentile(pa_res.balanced["All"], 95) or 1],
                        scalar_bar_args={"title": f"Pa{d} (µm)", "n_labels": 6, "fmt": "%.1f"})
            pl.camera_position = _front_camera(mesh)

        ax = fig.add_subplot(2, 1, 2)
        ax.imshow(_render(view, (1600, 500)))
        ax.set_title(f"Pa{d} mapped on surface", fontsize=13, fontweight="bold")
        ax.axis("off")
    return _save(fig, path, dpi=300)


def overview(mesh, curv, rough, path: Path) -> Path:
    """Surface, mean curvature, local roughness and curvature class, side by side."""
    import pyvista as pv

    m = mesh.copy(deep=False)
    m["H"] = np.clip(curv.mean, *np.percentile(curv.mean, [2, 98]))
    local = np.abs(rough.heights)
    m["Roughness"] = np.clip(local, *np.percentile(local, [0, 98]))
    m["Class"] = curv.classes

    pl = pv.Plotter(shape=(2, 2), off_screen=True, window_size=(1600, 1400))
    try:
        for (r, c), kw, title in [
            ((0, 0), dict(color="ivory"), "Surface"),
            ((0, 1), dict(scalars="H", cmap="coolwarm"), "Mean curvature"),
            ((1, 0), dict(scalars="Roughness", cmap="inferno"), "Local roughness"),
            ((1, 1), dict(scalars="Class", cmap=CLASS_COLORS, clim=[0, 3]), "Flat / Convex / Concave / Saddle"),
        ]:
            pl.subplot(r, c)
            pl.add_mesh(m.copy(deep=False), smooth_shading=True, **kw)
            pl.add_text(title, font_size=10)
            pl.camera_position = "iso"
        pl.set_background("white")
        img = pl.screenshot(return_img=True)
    finally:
        pl.close()

    fig = _figure(16, 14)
    ax = fig.add_subplot()
    ax.imshow(img)
    ax.axis("off")
    return _save(fig, path)
