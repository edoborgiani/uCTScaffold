"""Surface-level steps: mesh extraction, curvature, roughness, Pa600, topology, geometry.

All lengths are in mm unless the name says otherwise (e.g. `_um`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

import numpy as np

CLASS_LABELS = ("Flat", "Convex", "Concave", "Saddle")
REGIONS = ("Top", "Bottom", "Side")
Log = Callable[[str], None]


# --------------------------------------------------------------------- mesh
def extract_mesh(smoothed: np.ndarray, spacing, target_faces: int = 0, log: Log = print):
    """Iso-surface (0.5) of the smoothed solid phase as a PyVista mesh.

    The marching-cubes axes (z, y, x) are swapped to (x, y, z), so the slice axis
    of the stack becomes the mesh Z axis.
    """
    import pyvista as pv
    from skimage import measure

    verts, faces, _normals, _values = measure.marching_cubes(smoothed, level=0.5, spacing=tuple(spacing))
    log(f"  marching cubes: {len(verts):,} vertices, {len(faces):,} faces")
    # skimage winds the faces so normals point into the solid; swapping two axes
    # mirrors the mesh, so after the swap they point out of the solid (into the pores).
    # tests/test_units.py checks this on a ball.
    verts = verts[:, [2, 1, 0]]
    pv_faces = np.column_stack([np.full(len(faces), 3, dtype=np.int64), faces]).ravel()
    mesh = pv.PolyData(verts, pv_faces)
    mesh.compute_normals(inplace=True)

    if target_faces and mesh.n_cells > target_faces:
        mesh = mesh.decimate(1.0 - target_faces / mesh.n_cells)
        mesh.compute_normals(inplace=True)
        log(f"  decimated to {mesh.n_points:,} points, {mesh.n_cells:,} faces")
    return mesh


def triangles(mesh) -> np.ndarray:
    """(n_faces, 3) vertex indices of an all-triangle mesh."""
    return np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]


# ---------------------------------------------------------------- curvature
@dataclass
class Curvature:
    mean: np.ndarray
    gaussian: np.ndarray
    k1: np.ndarray
    k2: np.ndarray
    classes: np.ndarray
    """0 flat, 1 convex, 2 concave, 3 saddle."""

    def class_fractions(self) -> Dict[str, float]:
        n = max(len(self.classes), 1)
        return {label: float(np.sum(self.classes == i)) / n * 100 for i, label in enumerate(CLASS_LABELS)}


def curvature(mesh, flat_factor: float = 0.1) -> Curvature:
    """Mean, Gaussian and principal curvatures (1/mm), and a per-vertex class.

    A vertex is flat unless |H| or |K| exceeds `flat_factor` times their standard deviation.
    """
    h = np.asarray(mesh.curvature("mean"))
    k = np.asarray(mesh.curvature("gaussian"))
    disc = np.sqrt(np.clip(h ** 2 - k, 0, None))
    h_t, k_t = np.std(h) * flat_factor, np.std(k) * flat_factor
    classes = np.zeros(len(h), dtype=np.int32)
    classes[(h > h_t) & (k > k_t)] = 1
    classes[(h < -h_t) & (k > k_t)] = 2
    classes[k < -k_t] = 3
    return Curvature(h, k, h + disc, h - disc, classes)


# ---------------------------------------------------------------- roughness
@dataclass
class Roughness:
    heights: np.ndarray
    """Signed distance (mm) of each vertex from the smoothed reference surface, along the normal."""
    Sa: float
    Sq: float
    Ssk: float
    Sku: float
    Sdr: float


def roughness(mesh, iterations: int = 300, relaxation: float = 0.01) -> Roughness:
    """ISO 25178-like areal roughness against a Laplacian-smoothed reference surface."""
    ref = mesh.smooth(n_iter=iterations, relaxation_factor=relaxation)
    heights = np.sum((mesh.points - ref.points) * mesh.point_normals, axis=1)
    sa = float(np.mean(np.abs(heights)))
    sq = float(np.sqrt(np.mean(heights ** 2)))
    ssk = float(np.mean(heights ** 3) / sq ** 3) if sq > 0 else 0.0
    sku = float(np.mean(heights ** 4) / sq ** 4) if sq > 0 else 0.0
    sdr = float((mesh.area - ref.area) / ref.area)
    return Roughness(heights, sa, sq, ssk, sku, sdr)


def fit_plane(points: np.ndarray, normals: np.ndarray):
    """Least-squares plane through `points`: (centroid, unit normal oriented like `normals`)."""
    centroid = points.mean(axis=0)
    _, _, vt = np.linalg.svd(points - centroid)
    n = vt[-1]
    if np.dot(n, normals.mean(axis=0)) < 0:
        n = -n
    return centroid, n


def _surface_of(grid):
    """extract_surface with the algorithm the notebook used (PyVista's future default differs)."""
    try:
        return grid.extract_surface(algorithm="dataset_surface")
    except TypeError:  # PyVista without the `algorithm` keyword
        return grid.extract_surface()


@dataclass
class Patch:
    label: str
    seed_index: int
    mesh: object
    centroid: np.ndarray
    normal: np.ndarray
    deviation_um: np.ndarray
    Sa_um: float
    Sq_um: float


def representative_patches(mesh, curv: Curvature, log: Log = print) -> tuple[list[Patch], float]:
    """Three small patches (flat, most convex, most concave) with their plane-fit roughness.

    The patch radius is 10 % of the smallest bounding-box side. Returns (patches, radius).
    """
    b = mesh.bounds
    radius = min(b[1] - b[0], b[3] - b[2], b[5] - b[4]) * 0.10
    abs_h = np.abs(curv.mean)
    everywhere = np.ones(mesh.n_points, dtype=bool)
    candidates = [
        (("A — Flat", curv.classes == 0, abs_h, "min"), ("A — Low curvature", everywhere, abs_h, "min")),
        (("B — Convex", curv.classes == 1, curv.mean, "max"), ("B — High positive H", curv.mean > 0, curv.mean, "max")),
        (("C — Concave", curv.classes == 2, curv.mean, "min"), ("C — High negative H", curv.mean < 0, curv.mean, "min")),
    ]

    def seed(mask, metric, mode):
        pool = np.where(mask)[0]
        if len(pool) == 0:
            return None
        return int(pool[np.argmin(metric[pool])] if mode == "min" else pool[np.argmax(metric[pool])])

    patches = []
    for first, fallback in candidates:
        label, idx = first[0], seed(*first[1:])
        if idx is None:
            label, idx = fallback[0], seed(*fallback[1:])
            if idx is None:
                continue
            log(f"  no vertices for '{first[0]}', using '{label}'")
        inside = np.linalg.norm(mesh.points - mesh.points[idx], axis=1) < radius
        sub = _surface_of(mesh.extract_points(inside)).extract_largest()
        sub.compute_normals(inplace=True)
        centroid, normal = fit_plane(sub.points, sub.point_normals)
        dev_um = (sub.points - centroid) @ normal * 1000
        sub["Deviation_um"] = dev_um
        patches.append(Patch(label, idx, sub, centroid, normal, dev_um,
                             float(np.mean(np.abs(dev_um))), float(np.sqrt(np.mean(dev_um ** 2)))))
    return patches, float(radius)


# -------------------------------------------------------------------- Pa600
@dataclass
class PaResult:
    diameter_um: float
    pa_um: np.ndarray
    """Pa of every valid patch (µm)."""
    seeds: np.ndarray
    """(n, 3) patch centres."""
    normal_dot: np.ndarray
    """Patch normal . build direction."""
    region: np.ndarray
    """'Top' / 'Bottom' / 'Side' per patch."""
    balanced: Dict[str, np.ndarray] = field(default_factory=dict)
    """Pa values per region (and 'All'), subsampled to the size of the smallest region."""
    n_balanced: int = 0
    vertex_orientation: Optional[np.ndarray] = None
    """Per vertex: 0 side, 1 top, 2 bottom."""
    vertex_pa: Optional[np.ndarray] = None
    """Pa of the nearest patch centre, per vertex (NaN when farther than one diameter)."""


def pa_roughness(mesh, diameter_um: float = 600.0, n_seeds: int = 500, min_points: int = 50,
                 build_axis: str = "Y", normal_threshold: float = 0.5, random_seed: int = 42,
                 log: Log = print) -> PaResult:
    """Pa (ISO 4288-like) on patches of `diameter_um`, grouped by surface orientation.

    For each patch: take the vertices within the radius, remove the form with a plane
    fit, Pa = mean |deviation|. Patches are classified top / bottom / side from the
    plane normal and the build axis, then balanced to the size of the smallest group.
    """
    from scipy.spatial import cKDTree

    build = np.zeros(3)
    build["XYZ".index(build_axis.upper())] = 1.0
    radius = diameter_um / 2 / 1000
    points = mesh.points
    normals = mesh.point_normals

    ndot_v = normals @ build
    orientation = np.zeros(mesh.n_points, dtype=np.int32)
    orientation[ndot_v > normal_threshold] = 1
    orientation[ndot_v < -normal_threshold] = 2

    tree = cKDTree(points)
    step = max(1, mesh.n_points // n_seeds)
    pa, seeds, ndot = [], [], []
    for idx in range(0, mesh.n_points, step):
        nb = tree.query_ball_point(points[idx], radius)
        if len(nb) < min_points:
            continue
        pts = points[nb]
        centroid, n = fit_plane(pts, normals[nb])
        pa.append(np.mean(np.abs((pts - centroid) @ n)) * 1000)
        seeds.append(points[idx])
        ndot.append(np.dot(n, build))
    pa_arr = np.asarray(pa, dtype=float)
    seeds_arr = np.asarray(seeds, dtype=float).reshape(-1, 3)
    ndot_arr = np.asarray(ndot, dtype=float)

    region = np.full(len(pa_arr), "Side", dtype=object)
    region[ndot_arr > normal_threshold] = "Top"
    region[ndot_arr < -normal_threshold] = "Bottom"
    res = PaResult(diameter_um, pa_arr, seeds_arr, ndot_arr, region, vertex_orientation=orientation)
    log(f"  {len(pa_arr)} valid patches of {len(range(0, mesh.n_points, step))} sampled: "
        + ", ".join(f"{r.lower()} {np.sum(region == r)}" for r in REGIONS))
    if len(pa_arr) == 0:
        log(f"  WARNING: no patch has {min_points} vertices within {diameter_um:g} µm; "
            "Pa is not computed (structure too small, or mesh too coarse).")
        res.vertex_pa = np.full(mesh.n_points, np.nan)
        return res

    groups = {r: np.where(region == r)[0] for r in REGIONS}
    n_min = min(len(g) for g in groups.values())
    if n_min == 0:
        log("  WARNING: at least one of top / bottom / side has no patch; groups are not balanced.")
        chosen = groups
    else:
        rng = np.random.default_rng(random_seed)
        chosen = {r: rng.choice(groups[r], size=n_min, replace=False) for r in REGIONS}
    res.balanced = {r: pa_arr[chosen[r]] for r in REGIONS}
    res.balanced["All"] = np.concatenate([res.balanced[r] for r in REGIONS])
    res.n_balanced = int(n_min)

    dist, nearest = cKDTree(seeds_arr).query(points, k=1)
    vertex_pa = np.full(mesh.n_points, np.nan)
    near = dist < radius * 2
    vertex_pa[near] = pa_arr[nearest[near]]
    res.vertex_pa = vertex_pa
    return res


# ----------------------------------------------------------------- topology
@dataclass
class Topology:
    vertices: int
    edges: int
    faces: int
    euler: int
    genus: int
    gauss_bonnet_euler: float


def topology(mesh, gaussian: np.ndarray) -> Topology:
    """Euler characteristic V - E + F and genus (2 - χ) / 2 of the surface."""
    tri = triangles(mesh)
    edges = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    n_edges = len(np.unique(edges, axis=0))
    v, f = int(mesh.n_points), len(tri)
    chi = v - n_edges + f
    return Topology(v, n_edges, f, chi, (2 - chi) // 2, float(np.sum(gaussian) / (2 * np.pi)))


# ----------------------------------------------------------------- geometry
@dataclass
class Geometry:
    area: float
    """mm²"""
    volume: float
    """mm³ (enclosed, from the divergence theorem)"""
    sphericity: float
    bbox: tuple


def geometry(mesh) -> Geometry:
    tri = triangles(mesh)
    p = np.asarray(mesh.points, dtype=np.float64)
    a, b, c = p[tri[:, 0]], p[tri[:, 1]], p[tri[:, 2]]
    cross = np.cross(b - a, c - a)
    area = float(0.5 * np.linalg.norm(cross, axis=1).sum())
    volume = float(abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6))
    r_eq = (3 * volume / (4 * np.pi)) ** (1 / 3)
    sphericity = float(4 * np.pi * r_eq ** 2 / area) if area > 0 else float("nan")
    return Geometry(area, volume, sphericity, tuple(float(x) for x in np.ptp(p, axis=0)))
