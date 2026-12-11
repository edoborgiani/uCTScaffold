"""Unit checks of the individual steps on shapes with known answers."""

import numpy as np
import pytest
import tifffile

from uctscaffold import surface, volume
from uctscaffold.config import Config

SPACING = (0.01, 0.01, 0.01)


def ball(n=40, r=14):
    z, y, x = np.indices((n, n, n)) - n / 2
    return (x ** 2 + y ** 2 + z ** 2 < r ** 2).astype(np.float32)


def torus(n=48, big=13, small=5):
    z, y, x = np.indices((n, n, n)) - n / 2
    return ((np.sqrt(x ** 2 + y ** 2) - big) ** 2 + z ** 2 < small ** 2).astype(np.float32)


def mesh_of(binary):
    from scipy import ndimage

    return surface.extract_mesh(ndimage.gaussian_filter(binary, 1.0), SPACING, log=lambda m: None)


def test_sphere_topology_geometry_and_orientation():
    mesh = mesh_of(ball())
    topo = surface.topology(mesh, np.zeros(mesh.n_points))
    assert (topo.euler, topo.genus) == (2, 0)

    geo = surface.geometry(mesh)
    r = 14 * SPACING[0]
    assert geo.volume == pytest.approx(4 / 3 * np.pi * r ** 3, rel=0.05)
    assert geo.sphericity == pytest.approx(1.0, abs=0.05)

    # normals point out of the solid, so a ball is convex (H > 0)
    outward = np.einsum("ij,ij->i", mesh.point_normals, mesh.points - np.array(mesh.center))
    assert (outward > 0).mean() > 0.99
    curv = surface.curvature(mesh)
    assert np.median(curv.mean) > 0
    # discrete curvature on a voxel surface is noisy: only check convex clearly dominates
    fr = curv.class_fractions()
    assert fr["Convex"] > 5 * fr["Concave"]


def test_torus_genus():
    mesh = mesh_of(torus())
    topo = surface.topology(mesh, np.zeros(mesh.n_points))
    assert (topo.euler, topo.genus) == (0, 1)


def test_roughness_of_smooth_sphere_is_small():
    mesh = mesh_of(ball())
    r = surface.roughness(mesh, iterations=50)
    assert r.Sa < 0.01 * 14 * SPACING[0]


def test_pa_orientation_on_sphere():
    mesh = mesh_of(ball(n=60, r=25))
    pa = surface.pa_roughness(mesh, diameter_um=100, n_seeds=300, min_points=10, build_axis="Z",
                              log=lambda m: None)
    top = pa.vertex_orientation == 1
    assert np.all(mesh.points[top, 2] > mesh.center[2])  # top = +Z side
    assert set(pa.region) == {"Top", "Bottom", "Side"}
    assert pa.n_balanced > 0 and len(pa.balanced["All"]) == 3 * pa.n_balanced


def test_load_stack_folder_and_file_agree(tmp_path):
    vol = (np.random.default_rng(1).random((9, 10, 11)) * 1000).astype(np.uint16)
    folder = tmp_path / "slices"
    folder.mkdir()
    for i, sl in enumerate(vol):
        tifffile.imwrite(folder / f"s{i:02d}.tif", sl)
    tifffile.imwrite(tmp_path / "all.tiff", vol)
    a = volume.load_stack(folder, 2)
    b = volume.load_stack(tmp_path / "all.tiff", 2)
    assert a.shape == (5, 5, 6)
    np.testing.assert_array_equal(a, vol[::2, ::2, ::2].astype(np.float32))
    np.testing.assert_array_equal(a, b)


def test_porosity_of_hollow_box():
    binary = np.ones((20, 20, 20), dtype=bool)
    binary[5:15, 5:15, 5:15] = False  # one closed 10^3 cavity
    por = volume.porosity(binary, (0.01,) * 3, radius_slice=False)
    assert por.porosity == pytest.approx(1000 / 8000)
    assert len(por.pore_diameters) == 1
    assert por.pore_volumes[0] == pytest.approx(1000 * 1e-6)


def test_config_roundtrip_and_validation(tmp_path):
    cfg = Config(input_path=str(tmp_path), threshold=12.5, build_axis="z")
    cfg.save(tmp_path / "c.json")
    back = Config.load(tmp_path / "c.json")
    assert back.threshold == 12.5 and back.build_axis == "Z"
    with pytest.raises(ValueError, match="Unknown configuration keys"):
        Config.from_dict({"nope": 1})
    with pytest.raises(ValueError, match="No .tif/.tiff files"):
        back.validate()
    with pytest.raises(ValueError, match="downsample"):
        Config.from_dict({**back.to_dict(), "downsample": 0}).validate()
