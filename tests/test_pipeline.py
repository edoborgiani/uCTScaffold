"""End-to-end runs on a small synthetic scaffold (a cube with orthogonal channels)."""

import json

import numpy as np
import pytest
import tifffile

from uctscaffold import Config, run
from uctscaffold.cli import main as cli_main

SPACING = [0.02, 0.02, 0.02]  # mm


def make_scaffold(n=56, period=16, hole=8, margin=4, seed=0):
    """uint8 volume: a cube crossed by square channels along x, y and z, in air."""
    z, y, x = np.indices((n, n, n))
    inner = [(c - margin) % period for c in (z, y, x)]
    lo, hi = (period - hole) // 2, (period + hole) // 2
    in_hole = [(c >= lo) & (c < hi) for c in inner]
    channel = (in_hole[0] & in_hole[1]) | (in_hole[1] & in_hole[2]) | (in_hole[0] & in_hole[2])
    inside = np.all([(c >= margin) & (c < n - margin) for c in (z, y, x)], axis=0)
    solid = inside & ~channel
    rng = np.random.default_rng(seed)
    return np.where(solid, 200, 30).astype(np.uint8) + rng.integers(0, 20, solid.shape, dtype=np.uint8)


def make_stack(folder, **kwargs):
    """Write the synthetic scaffold as one TIFF per slice into `folder`."""
    from pathlib import Path

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    vol = make_scaffold(**kwargs)
    for i, sl in enumerate(vol):
        tifffile.imwrite(folder / f"slice_{i:04d}.tif", sl)
    return folder


def small_config(path, **kw):
    base = dict(input_path=str(path), voxel_spacing=SPACING, downsample=1, target_faces=0,
                smooth_iterations=30, patch_diameter_um=300, n_seeds=200, min_patch_points=20,
                save_3d_views=False)
    base.update(kw)
    return Config(**base)


def test_end_to_end(tmp_path):
    stack = make_stack(tmp_path / "scaffold")
    res = run(small_config(stack), log=lambda m: None)

    for p in res.outputs.values():
        assert p.is_file(), p
    for key in ("report", "config", "vtk", "pa_summary", "pa_patches", "slices", "pores", "struts",
                "curvature", "roughness", "Pa300"):
        assert key in res.outputs, key
    assert res.outputs["report"].parent == stack / "output"

    s = res.summary
    assert 30 < s["Porosity (%)"] < 80
    assert s["Genus"] > 0  # interconnected channels
    assert 0 < s["Sa — arithmetic mean roughness (µm)"] < 50
    assert 100 < s["Strut thickness — median (µm)"] < 300
    assert sum(s[f"Surface fraction — {c} (%)"] for c in ("Flat", "Convex", "Concave", "Saddle")) == pytest.approx(100, abs=0.1)

    import pyvista as pv

    mesh = pv.read(res.outputs["vtk"])
    for name in ("Mean_Curvature", "Gaussian_Curvature", "k1", "k2", "Surface_Class", "Local_Roughness",
                 "Signed_Height", "Surface_Orientation", "Pa300_um"):
        assert name in mesh.point_data, name
    assert json.loads(res.outputs["config"].read_text())["patch_diameter_um"] == 300


def test_multipage_tiff_and_3d_views(tmp_path):
    path = tmp_path / "scaffold.tif"
    tifffile.imwrite(path, make_scaffold())
    res = run(small_config(path, downsample=2, save_3d_views=True, output_dir="results", output_name="s"),
              log=lambda m: None)
    assert res.outputs["report"] == tmp_path / "results" / "s_report.csv"
    # 3D views need an OpenGL context; without one they are skipped, not fatal.
    assert res.outputs["report"].is_file()


def test_crash_of_the_3d_renderer_is_not_fatal(tmp_path, monkeypatch):
    """Without OpenGL, VTK can kill the process: only the 3D views may be lost."""
    import sys

    from uctscaffold import render_check

    monkeypatch.setattr(render_check, "_command", lambda: [sys.executable, "-c", "import os; os._exit(139)"])
    stack = make_stack(tmp_path / "s")
    lines = []
    res = run(small_config(stack, downsample=2, min_patch_points=10, save_3d_views=True), log=lines.append)
    assert any("3D views are skipped" in line for line in lines)
    assert "overview" not in res.outputs and "roughness_patches" not in res.outputs
    assert res.outputs["report"].is_file() and res.outputs["Pa300"].is_file()


def test_cli(tmp_path):
    stack = make_stack(tmp_path / "stack")
    cfg_path = tmp_path / "c.json"
    assert cli_main(["init", str(cfg_path), "--input", str(stack)]) == 0
    assert Config.load(cfg_path).input_path == str(stack)
    rc = cli_main(["run", str(cfg_path), "--set", "downsample=2", "--set", f"voxel_spacing={json.dumps(SPACING)}",
                   "--set", "save_figures=false", "--set", "patch_diameter_um=300", "--set", "min_patch_points=10"])
    assert rc == 0
    assert (stack / "output" / "stack_report.csv").is_file()
    assert not (stack / "output" / "stack_pores.png").exists()


@pytest.mark.parametrize("encoding", ["ascii", "cp1252"])
@pytest.mark.parametrize("how", ["cli", "api"])
def test_output_encoding_without_greek_letters(tmp_path, encoding, how):
    """The log has µ and χ; an output encoding without them must not stop the run."""
    import os
    import subprocess
    import sys

    cfg_path = tmp_path / "c.json"
    small_config(make_stack(tmp_path / "stack"), downsample=2, min_patch_points=10, save_figures=False).save(cfg_path)
    api = "import sys; from uctscaffold import Config, run; run(Config.load(sys.argv[1]))"
    cmd = ["-m", "uctscaffold", "run", str(cfg_path)] if how == "cli" else ["-c", api, str(cfg_path)]
    done = subprocess.run([sys.executable, *cmd], capture_output=True,
                          env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": encoding})
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert b"genus" in done.stdout
    if how == "cli":
        assert "χ" in done.stdout.decode("utf-8")


def test_cli_reports_errors(tmp_path, capsys):
    cfg_path = tmp_path / "c.json"
    Config(input_path=str(tmp_path / "missing")).save(cfg_path)
    assert cli_main(["run", str(cfg_path)]) == 1
    assert "Input not found" in capsys.readouterr().err
