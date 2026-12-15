# PyInstaller spec: builds the app with two executables sharing one runtime:
#   uCTScaffold      - windowed GUI
#   uCTScaffold-cli  - console version (uCTScaffold-cli run config.json)
#
# Build from the repository root (see build_exe.ps1):
#
#     pyinstaller packaging/uctscaffold.spec --noconfirm
#
# Output: dist/uCTScaffold/ (Windows, Linux) or dist/uCTScaffold.app (macOS; the
# CLI is in uCTScaffold.app/Contents/MacOS/).

import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
NAME = "uCTScaffold"

datas = collect_data_files("pyvista")
hiddenimports = collect_submodules(
    "pyvista", filter=lambda name: not any(s in name for s in ("trame", "jupyter", "ext.")))
hiddenimports += collect_submodules("uctscaffold")
# VTK imports these by name at run time and skips missing ones silently; array conversions then fail.
hiddenimports += collect_submodules("vtkmodules.numpy_interface") + collect_submodules("vtkmodules.util")
for dist in ("pyvista", "scikit-image", "tifffile", "imageio"):
    try:
        datas += copy_metadata(dist)
    except Exception as error:  # optional distribution not installed
        print(f"[spec] no metadata for {dist}: {error}")

# Notebook / test / web-rendering stacks are not used by the app.
excludes = ["IPython", "ipykernel", "ipywidgets", "jupyter", "jupyter_server", "notebook", "nbformat",
            "pytest", "trame", "trame_client", "trame_server", "trame_vtk", "trimesh", "pandas",
            "PyQt5", "PyQt6", "PySide2", "PySide6"]


def analysis(script):
    return Analysis(
        [os.path.join(SPECPATH, script)],
        pathex=[os.path.join(ROOT, "src")],
        datas=datas,
        hiddenimports=hiddenimports,
        excludes=excludes,
        noarchive=False,
    )


a_gui = analysis("launch_gui.py")
a_cli = analysis("launch_cli.py")

exe_gui = EXE(
    PYZ(a_gui.pure), a_gui.scripts, [], exclude_binaries=True,
    name=NAME, console=False, upx=False,
)
exe_cli = EXE(
    PYZ(a_cli.pure), a_cli.scripts, [], exclude_binaries=True,
    name=f"{NAME}-cli", console=True, upx=False,
)

# The GUI comes first: on macOS it becomes the main executable of the .app.
coll = COLLECT(
    exe_gui, a_gui.binaries, a_gui.datas,
    exe_cli, a_cli.binaries, a_cli.datas,
    name=NAME, upx=False,
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{NAME}.app",
        bundle_identifier="io.github.edoborgiani.uctscaffold",
        info_plist={
            "NSHighResolutionCapable": True,
            "CFBundleShortVersionString": os.environ.get("APP_VERSION", "1.0.0").lstrip("v"),
        },
    )
