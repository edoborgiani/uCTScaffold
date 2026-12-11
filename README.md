# uCTScaffold

Characterise the surface and the pore structure of porous 3D structures (e.g. additively manufactured scaffolds) from a micro-CT (µCT) TIFF stack: topography, roughness, porosity, pore size, strut thickness and topology. Results are exported as CSV reports, figures and a VTK file for ParaView.

It is available as:

- a **desktop app** for Windows, macOS and Linux (no Python needed): fill in the parameters and press **Run**.
- a **command-line tool** (`uCTScaffold-cli` or `uctscaffold`), driven by a JSON config file, for batch processing.
- a **Python package** (`import uctscaffold`).
- the original **Jupyter notebook** (`uct_curvature_topology.ipynb`), for step-by-step analysis.

The app and the notebook give the same results: on the same data, every metric of the report, every Pa value and every per-vertex field of the VTK file is identical.

## Features

- **Surface topography**: mean & Gaussian curvature, principal curvatures (k1, k2), and automatic surface classification (convex / concave / saddle / flat).
- **Surface roughness**: ISO 25178-like parameters (Sa, Sq, Ssk, Sku, Sdr) from a Laplacian-smoothed reference surface, plus local roughness maps.
- **Pa600 roughness**: ISO 4288:1996-like patch roughness (600 µm diameter), stratified by surface orientation (top / bottom / side).
- **Porosity & pore size**: connected-component analysis and distance transform on the pore phase.
- **Strut thickness**: distance transform on the solid phase combined with medial axis extraction.
- **Topology**: Euler characteristic and genus.
- **Surface geometry**: surface area, volume, and sphericity.
- **VTK export**: all per-vertex scalar fields, for interactive visualisation in ParaView.

## Pipeline

1. Load the TIFF stack (a folder of slices or one multi-page TIFF), keeping every `downsample`-th voxel.
2. Segment the solid with Otsu's threshold (or a given one), keep the largest component, close small gaps and smooth.
3. Porosity and pore size: label the pore phase, equivalent spherical diameter of each pore region.
4. Strut thickness: twice the distance to the pore phase, sampled on the medial axis of the solid.
5. Extract the surface (marching cubes) and decimate it. The X and Z axes are swapped, so the slice axis is the mesh Z axis.
6. Curvature: mean H, Gaussian K and principal curvatures; each vertex is classed flat / convex / concave / saddle from the signs of H and K.
7. Roughness: signed height of each vertex above a Laplacian-smoothed copy of the surface; Sa, Sq, Ssk, Sku, Sdr.
8. Pa600: on patches of 600 µm diameter spread over the surface, Pa = mean deviation from a fitted plane; patches are grouped by orientation to the build axis (top / bottom / side) and balanced to the same number per group.
9. Topology (χ = V − E + F, genus) and geometry (area, volume, sphericity).
10. Export the VTK surface, the CSV reports, the figures and the parameters used.

## Repository Structure

```text
.
├── uct_curvature_topology.ipynb   # The notebook
├── requirements.txt               # Notebook dependencies
├── pyproject.toml                 # Python package (app, CLI) and its dependencies
├── src/uctscaffold/
│   ├── config.py                  # All parameters, with defaults
│   ├── volume.py                  # Loading, segmentation, porosity, strut thickness
│   ├── surface.py                 # Mesh, curvature, roughness, Pa600, topology, geometry
│   ├── figures.py                 # Plots and 3D views
│   ├── pipeline.py                # The full analysis, and the CSV reports
│   ├── cli.py                     # Command line
│   └── gui.py                     # Desktop app
├── tests/                         # pytest, on synthetic scaffolds
├── examples/config_example.json   # Config file with the default values
├── packaging/                     # PyInstaller build of the desktop app
└── .github/workflows/build-app.yml  # Tests, and builds the app for each GitHub release
```

## Desktop App (no Python needed)

### Download and start

Download the file for your system from the [**Releases**](https://github.com/edoborgiani/local_uCT_scaffold_topology/releases) page (under *Assets*), unzip it and start the app:

| System | File | Start |
|---|---|---|
| Windows | `uCTScaffold-<version>-Windows.zip` | Unzip, open the `uCTScaffold` folder and double-click `uCTScaffold.exe`. If Windows shows *"Windows protected your PC"*, click **More info → Run anyway** (the app is not code-signed). |
| macOS (Apple Silicon) | `uCTScaffold-<version>-macOS-AppleSilicon.zip` | Unzip and move `uCTScaffold.app` to Applications. The first time, **right-click → Open → Open** (the app is not notarized). If macOS says the app *"is damaged"*, run `xattr -cr /Applications/uCTScaffold.app` in Terminal once. |
| Linux | `uCTScaffold-<version>-Linux.tar.gz` | `tar -xzf uCTScaffold-*-Linux.tar.gz`, then run `./uCTScaffold/uCTScaffold`. |

The first start takes a little longer while the app unpacks.

> **Managed PCs:** some institutional computers block unsigned programs outside `Program Files` through AppLocker or group policy. If Windows says the program "is blocked by group policy", ask IT to allow it, or install from source and run it with Python (see [Installing from source](#installing-from-source)).

### Use

1. On the **Input / Output** tab, choose the TIFF stack: **Folder…** for a folder of slices, **File…** for one multi-page TIFF. Set the **voxel size** (z, y, x, in mm, at full resolution) and the **downsample factor**.
2. Check the parameters on the other tabs (see [Parameters](#parameters)); the defaults are those of the notebook.
3. Press **▶ Run**. The log shows every step; **■ Stop** cancels the run.
4. When it finishes, the main metrics are shown, and **Open output folder** opens the results.

Use **Save config…** to keep a parameter set and **Load config…** to reuse it (also with the command line). Every run also writes `<name>_config.json` next to the results, recording the exact parameters used.

The distance transforms and the surface mesh need several times the memory of the (downsampled) volume. If the app reports that the analysis stopped unexpectedly, increase the downsample factor (going from 2 to 3 leaves 3.4× fewer voxels).

## Command line

```bash
uCTScaffold-cli init my_run.json --input path/to/tif_files   # write a config with defaults
uCTScaffold-cli run my_run.json                              # run it
uCTScaffold-cli run my_run.json --set downsample=4 --set "voxel_spacing=[0.01,0.01,0.01]"
```

On macOS the command-line tool is inside the app: `uCTScaffold.app/Contents/MacOS/uCTScaffold-cli`. From a Python install, use `uctscaffold` or `python -m uctscaffold` instead of `uCTScaffold-cli`.

## Python package

```python
from uctscaffold import Config, run

res = run(Config(input_path="path/to/tif_files", voxel_spacing=[0.005, 0.005, 0.005]))
print(res.summary["Porosity (%)"], res.outputs["report"])
```

## Parameters

| Key | Default | Meaning |
| --- | --- | --- |
| `input_path` | – | Folder with one TIFF per slice, or a multi-page TIFF (required) |
| `output_dir` | `output` | Results folder. A relative path is created inside the input folder (for a TIFF file: inside its folder); empty = that folder itself. |
| `output_name` | input name | Base name of the output files |
| `voxel_spacing` | `[0.005, 0.005, 0.005]` | Voxel size (z, y, x) in mm, at full resolution |
| `downsample` | 2 | Keep every n-th voxel along each axis (2 = 8× less memory) |
| `threshold` | none | Intensity threshold of the solid; empty = Otsu's method |
| `keep_largest_component` | true | Keep only the largest connected solid component |
| `closing_radius` | 2 | Morphological closing radius (voxels); 0 = none |
| `smooth_sigma` | 1.0 | Gaussian smoothing (voxels) before surface extraction |
| `target_faces` | 500000 | Decimate the surface to this many faces; 0 = no decimation |
| `smooth_iterations` | 300 | Laplacian smoothing iterations of the roughness reference surface |
| `smooth_relaxation` | 0.01 | Laplacian smoothing relaxation factor |
| `patch_diameter_um` | 600 | Diameter (µm) of the Pa patches (600 = Pa600) |
| `n_seeds` | 500 | Number of patches, spread uniformly over the surface |
| `min_patch_points` | 50 | Patches with fewer mesh vertices are skipped |
| `build_axis` | Y | Build (top–bottom) direction of the mesh; Z = slice direction of the stack |
| `normal_threshold` | 0.5 | \|normal · build axis\| above this = top / bottom surface (cos 60°) |
| `random_seed` | 42 | Seed for balancing the top / bottom / side groups |
| `save_vtk`, `save_figures`, `save_3d_views` | true | Write the VTK surface, the figures, and the 3D views in the figures |

## Outputs

All files are named `<name>_...`, in the output folder.

| File | Content |
| --- | --- |
| `_report.csv` | All metrics: Sa, Sq, Ssk, Sku, Sdr, porosity, pore diameter, strut thickness, curvature, surface classes, χ, genus, area, volume, sphericity |
| `_Pa600_summary.csv` | Pa600 mean, std, median, min, max for all / top / bottom / side (balanced groups) |
| `_Pa600_patches.csv` | Every patch: region, Pa600, centre (mm), normal · build axis |
| `_surface.vtk` | Surface with all per-vertex fields (see below) |
| `_config.json` | Parameters used for the run |
| `_slices.png`, `_pores.png`, `_struts.png`, `_curvature.png`, `_roughness.png` | Orthogonal slices, pore size, strut thickness, curvature and classes, roughness distributions |
| `_roughness_patches.png`, `_Pa600.png`, `_overview.png` | Three representative roughness patches, Pa600 by orientation and mapped on the surface, 3D views |

### ParaView visualisation

Open the VTK file and colour by any scalar field:

```bash
paraview output/<name>_surface.vtk
```

Available fields: `Mean_Curvature`, `Gaussian_Curvature`, `k1`, `k2`, `Surface_Class` (0 flat, 1 convex, 2 concave, 3 saddle), `Local_Roughness`, `Signed_Height`, `Surface_Orientation` (0 side, 1 top, 2 bottom), `Pa600_um`.

## Jupyter notebook

### macOS

1. **Clone the repository**

   ```bash
   git clone https://github.com/edoborgiani/local_uCT_scaffold_topology.git
   cd local_uCT_scaffold_topology
   ```

2. **Create a virtual environment** (recommended)

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

4. **Launch Jupyter**

   ```bash
   jupyter notebook
   ```

   Open `uct_curvature_topology.ipynb`.

> **Note (Apple Silicon — M1/M2/M3):** If step 3 fails with build errors for packages like `pyvista` or `trimesh`, use [Miniforge](https://github.com/conda-forge/miniforge) to create a conda environment instead:
>
> ```bash
> conda create -n uct-analysis python=3.10
> conda activate uct-analysis
> pip install -r requirements.txt
> ```
>
> Then proceed directly to step 4.

---

### Windows

1. **Clone the repository**

   ```powershell
   git clone https://github.com/edoborgiani/local_uCT_scaffold_topology.git
   cd local_uCT_scaffold_topology
   ```

2. **Create a virtual environment** (recommended)

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**

   ```powershell
   pip install -r requirements.txt
   ```

4. **Launch Jupyter**

   ```powershell
   jupyter notebook
   ```

   Open `uct_curvature_topology.ipynb`.

---

### Linux

1. **Clone the repository**

   ```bash
   git clone https://github.com/edoborgiani/local_uCT_scaffold_topology.git
   cd local_uCT_scaffold_topology
   ```

2. **Create a virtual environment** (recommended)

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

4. **Launch Jupyter**

   ```bash
   jupyter notebook
   ```

   Open `uct_curvature_topology.ipynb`.

> **Note (Headless servers only):** If you are running on a remote Linux server without a physical display (e.g. an HPC cluster accessed via SSH), PyVista's rendering backend will fail. Run the following commands **before step 4** to start a virtual framebuffer:
>
> ```bash
> sudo apt-get install libxcb-xinerama0 xvfb
> export DISPLAY=:99
> Xvfb :99 -screen 0 1024x768x24 &
> ```
>
> This is not needed on a standard desktop Linux installation. The app and the command line do not need it: without a display, they skip the 3D views and write everything else.

### Usage

1. Place your µCT TIFF stack in a folder and set `TIFF_FOLDER` in Section 1 of the notebook.
2. Adjust the analysis parameters to match your data (see [Parameters](#parameters); the notebook names are `VOXEL_SPACING`, `DOWNSAMPLE`, `CLOSING_RADIUS`, `SMOOTH_SIGMA`, `TARGET_FACES`, `SMOOTH_ITERATIONS`, `SMOOTH_RELAXATION`, `PATCH_DIAMETER_UM`, …).
3. Run all cells in order: loading → segmentation → porosity → strut thickness → surface extraction → curvature → roughness → topology → export.

## Installing from source

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS / Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m uctscaffold          # desktop app
python -m pytest               # tests
```

### Building the app

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1     # Windows
```

or, on any system, `pyinstaller packaging/uctscaffold.spec --noconfirm` in an environment with `pip install -e ".[dev]"`. The output is `dist/uCTScaffold/` (`dist/uCTScaffold.app` on macOS), holding the app `uCTScaffold` and the command-line tool `uCTScaffold-cli`.

### Publishing a new version (maintainers)

1. Update the version in `pyproject.toml` and `src/uctscaffold/__init__.py`.
2. Push a version tag (`git tag v1.0.0`, then `git push origin v1.0.0`), or create a release on GitHub (*Releases → Draft a new release*, with a new tag).

The **Build app** workflow (`.github/workflows/build-app.yml`) then runs the tests, builds the app on Windows, macOS and Linux, checks that each packaged command-line tool runs an analysis, and publishes the three archives on the release of that tag, creating the release if needed. To test a build without a release, run the workflow by hand from the *Actions* tab; the archives are then kept as workflow artifacts. On every push to `main` and every pull request, the workflow only runs the tests.

## Note on mechanical stiffness

Mechanical stiffness (Young's modulus, compressive strength) cannot be derived from µCT imaging: it requires direct mechanical testing. The geometric descriptors computed here (porosity, pore size, strut thickness, topology) are, however, the main structural determinants of the effective stiffness, and can be used in finite element models (see [uCT2FE](https://github.com/edoborgiani/uCT2FE)) or to relate structure to measured properties.

## Citation

Borgiani, E. (2026). uCTScaffold: surface topography, roughness and topology of porous structures from µCT.

## License

This project is licensed under the MIT License (see [LICENSE](LICENSE)).

## Acknowledgments

- scikit-image, numpy, scipy, and matplotlib communities
- PyVista and VTK developers
