"""Check that 3D rendering works, without risking the analysis.

Without a usable OpenGL driver (virtual machines, CI, some remote desktops) VTK may
crash the whole process instead of raising an exception. A tiny scene is therefore
rendered in a separate process first: if that one fails, the 3D views are skipped.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

FLAG = "--check-3d"
"""Argument that makes the packaged executables run `render_test` (see packaging/)."""


def render_test() -> None:
    """Render a small scene off-screen. Runs in the child process; may crash it."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetErrorMode(0x0003)  # no Windows error dialog on a crash
    import pyvista as pv

    pl = pv.Plotter(off_screen=True, window_size=(64, 64))
    pl.add_mesh(pv.Sphere(), smooth_shading=True)
    pl.screenshot(return_img=True)
    pl.close()


def _command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, FLAG]
    return [sys.executable, "-m", "uctscaffold.render_check"]


def rendering_works(timeout: float = 180) -> bool:
    """True if a separate process can render a 3D scene."""
    env = dict(os.environ)
    if not getattr(sys, "frozen", False):
        src = str(Path(__file__).resolve().parent.parent)
        env["PYTHONPATH"] = os.pathsep.join(p for p in (src, env.get("PYTHONPATH")) if p)
    try:
        done = subprocess.run(
            _command(), env=env, timeout=timeout, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


if __name__ == "__main__":
    render_test()
