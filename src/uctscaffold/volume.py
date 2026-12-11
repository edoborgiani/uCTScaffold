"""Voxel-level steps: loading the TIFF stack, segmentation, porosity and strut thickness."""

from __future__ import annotations

import gc
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from .config import TIFF_SUFFIXES


def tiff_files(folder: str | Path) -> list[Path]:
    """TIFF slices of a folder, in name order."""
    return sorted(f for f in Path(folder).iterdir() if f.suffix.lower() in TIFF_SUFFIXES)


def load_stack(path: str | Path, downsample: int = 1) -> np.ndarray:
    """Volume (z, y, x) as float32, keeping every `downsample`-th voxel on each axis.

    `path` is a folder with one TIFF per slice, or a single multi-page TIFF. Only the
    kept slices are read, so a folder never needs the full-resolution volume in memory.
    """
    import tifffile

    d = max(1, int(downsample))
    p = Path(path)
    if p.is_dir():
        files = tiff_files(p)
        if not files:
            raise ValueError(f"No .tif/.tiff files in {p}")
        slices = [tifffile.imread(f)[::d, ::d].astype(np.float32) for f in files[::d]]
        shapes = {s.shape for s in slices}
        if len(shapes) > 1:
            raise ValueError(f"The slices have different sizes: {sorted(shapes)}")
        volume = np.stack(slices, axis=0)
    else:
        volume = tifffile.imread(p)
        if volume.ndim != 3:
            raise ValueError(f"{p.name} is not a 3D stack (shape {volume.shape}).")
        volume = volume[::d, ::d, ::d].astype(np.float32)
    return volume


@dataclass
class Segmentation:
    binary: np.ndarray
    """Solid phase after the closing."""
    smoothed: np.ndarray
    """Gaussian-smoothed solid phase, for the surface extraction."""
    threshold: float
    n_components: int


def segment(volume: np.ndarray, threshold: Optional[float] = None, keep_largest: bool = True,
            closing_radius: int = 2, smooth_sigma: float = 1.0) -> Segmentation:
    from scipy import ndimage
    from skimage import filters, morphology

    if threshold is None:
        threshold = float(filters.threshold_otsu(volume))
    binary = volume > threshold
    if not binary.any():
        raise ValueError(f"No voxel is above the threshold {threshold:g}.")

    labeled, n_components = ndimage.label(binary)
    if keep_largest and n_components > 1:
        sizes = np.bincount(labeled.ravel())
        sizes[0] = 0
        binary = labeled == sizes.argmax()
    del labeled
    gc.collect()

    if closing_radius > 0:
        binary = morphology.closing(binary, morphology.ball(closing_radius))
    smoothed = binary.astype(np.float32)
    if smooth_sigma > 0:
        smoothed = ndimage.gaussian_filter(smoothed, sigma=smooth_sigma)
    return Segmentation(binary, smoothed, float(threshold), int(n_components))


@dataclass
class Porosity:
    porosity: float
    pore_diameters: np.ndarray
    """Equivalent spherical diameter of each pore region (mm), tiny regions removed."""
    pore_volumes: np.ndarray
    radius_slice: Optional[np.ndarray] = None
    """Local pore radius (mm) on the middle axial slice, for the figure."""


def porosity(binary: np.ndarray, spacing, radius_slice: bool = True) -> Porosity:
    """Porosity, and the size of each connected pore region."""
    from scipy import ndimage

    pore_phase = ~binary
    mid = None
    if radius_slice:
        dist = ndimage.distance_transform_edt(pore_phase, sampling=spacing)
        mid = dist[dist.shape[0] // 2].copy()
        del dist
        gc.collect()

    labeled, n_pores = ndimage.label(pore_phase)
    del pore_phase
    sizes = np.bincount(labeled.ravel(), minlength=n_pores + 1)[1:]
    del labeled
    gc.collect()

    voxel_vol = float(np.prod(spacing))
    volumes = sizes * voxel_vol
    keep = volumes > 2 * voxel_vol
    volumes = volumes[keep]
    diameters = 2 * (3 * volumes / (4 * np.pi)) ** (1 / 3)
    return Porosity(float(1.0 - binary.mean()), diameters, volumes, mid)


def strut_thickness(binary: np.ndarray, spacing) -> np.ndarray:
    """Local strut thickness (mm): twice the distance to the pore phase, sampled on
    the medial axis (skeleton) of the solid."""
    from scipy import ndimage
    from skimage.morphology import skeletonize

    dist = ndimage.distance_transform_edt(binary, sampling=spacing)
    skeleton = skeletonize(binary)
    radii = dist[skeleton > 0]
    del dist, skeleton
    gc.collect()
    return 2 * radii
