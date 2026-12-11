"""Run configuration: every user-tunable parameter of the pipeline lives here."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import List, Optional

AXES = ("X", "Y", "Z")
TIFF_SUFFIXES = (".tif", ".tiff")


@dataclass
class Config:
    # ---- Input / output -------------------------------------------------
    input_path: str = ""
    """Folder with one TIFF per slice, or a single multi-page TIFF. Required."""
    output_dir: Optional[str] = "output"
    """Folder for results. A relative path is created inside the input folder (or,
    for a single TIFF file, inside the folder holding it). Empty -> that folder itself."""
    output_name: Optional[str] = None
    """Base name for output files. Empty -> name of the input folder / file."""
    voxel_spacing: List[float] = field(default_factory=lambda: [0.005, 0.005, 0.005])
    """Voxel size (z, y, x) in mm, at full resolution."""
    downsample: int = 2
    """Keep every n-th voxel along each axis (2 = 8x less memory). Integer >= 1."""

    # ---- Segmentation ---------------------------------------------------
    threshold: Optional[float] = None
    """Intensity threshold for the solid phase. Empty -> Otsu's method."""
    keep_largest_component: bool = True
    """Keep only the largest connected solid component."""
    closing_radius: int = 2
    """Radius (voxels) of the morphological closing. 0 = none."""
    smooth_sigma: float = 1.0
    """Gaussian smoothing (voxels) of the binary volume before surface extraction."""

    # ---- Surface mesh ---------------------------------------------------
    target_faces: int = 500_000
    """Decimate the surface to this many faces. 0 = no decimation."""
    smooth_iterations: int = 300
    """Laplacian smoothing iterations for the roughness reference surface."""
    smooth_relaxation: float = 0.01

    # ---- Pa600 roughness ------------------------------------------------
    patch_diameter_um: float = 600.0
    """Diameter of the Pa evaluation patches (µm)."""
    n_seeds: int = 500
    """Number of patch centres sampled uniformly over the surface."""
    min_patch_points: int = 50
    """Patches with fewer mesh vertices are skipped."""
    build_axis: str = "Y"
    """Build (top-bottom) direction of the surface mesh, after the X<->Z swap."""
    normal_threshold: float = 0.5
    """|normal . build axis| above this -> top/bottom surface; below -> side."""
    random_seed: int = 42
    """Seed for balancing the top/bottom/side groups."""

    # ---- Export ---------------------------------------------------------
    save_vtk: bool = True
    """Surface with every per-vertex field, for ParaView."""
    save_figures: bool = True
    """Histograms and plots (PNG)."""
    save_3d_views: bool = True
    """Rendered 3D views of the surface (PNG). Needs an OpenGL context."""

    # ------------------------------------------------------------------
    def validate(self) -> None:
        errors = []
        if not self.input_path:
            errors.append("input_path is required.")
        else:
            p = Path(self.input_path)
            if p.is_dir():
                if not any(f.suffix.lower() in TIFF_SUFFIXES for f in p.iterdir()):
                    errors.append(f"No .tif/.tiff files in folder: {p}")
            elif not p.is_file():
                errors.append(f"Input not found: {p}")
        if len(self.voxel_spacing) != 3 or any(float(s) <= 0 for s in self.voxel_spacing):
            errors.append("voxel_spacing must be three positive values (z, y, x) in mm.")
        if int(self.downsample) < 1:
            errors.append("downsample must be >= 1.")
        if self.closing_radius < 0:
            errors.append("closing_radius must be >= 0.")
        if self.smooth_sigma < 0:
            errors.append("smooth_sigma must be >= 0.")
        if self.target_faces < 0:
            errors.append("target_faces must be >= 0.")
        if self.smooth_iterations < 1:
            errors.append("smooth_iterations must be >= 1.")
        if self.patch_diameter_um <= 0:
            errors.append("patch_diameter_um must be > 0.")
        if self.n_seeds < 1:
            errors.append("n_seeds must be >= 1.")
        if self.build_axis.upper() not in AXES:
            errors.append(f"build_axis must be one of {AXES}.")
        if not (0.0 < self.normal_threshold < 1.0):
            errors.append("normal_threshold must be between 0 and 1.")
        if errors:
            raise ValueError("Invalid configuration:\n  - " + "\n  - ".join(errors))

    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown configuration keys: {sorted(unknown)}")
        cfg = cls(**data)
        # Treat empty strings as "not set".
        for name in ("output_dir", "output_name", "threshold"):
            if getattr(cfg, name) == "":
                setattr(cfg, name, None)
        cfg.build_axis = cfg.build_axis.upper()
        cfg.voxel_spacing = [float(s) for s in cfg.voxel_spacing]
        return cfg

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
