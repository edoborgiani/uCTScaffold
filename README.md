# Surface Topography & Roughness Analysis from uCT Data

This repository provides a Jupyter notebook for characterising the surface properties of 3D structures from micro-CT (uCT) data. It computes topography, roughness, porosity, strut thickness, and topology from a TIFF image stack, and exports all results as CSV reports, figures, and a VTK file for ParaView visualisation.

## Features

- **Surface topography**: mean & Gaussian curvature, principal curvatures (k1, k2), and automatic surface classification (convex / concave / saddle / flat).
- **Surface roughness**: ISO 25178-like parameters (Sa, Sq, Ssk, Sku, Sdr) from Laplacian-smoothed reference surface, plus local roughness maps.
- **Pa600 roughness**: ISO 4288:1996-like patch roughness (600 um diameter), stratified by surface orientation (top / bottom / side).
- **Porosity & pore size**: connected-component analysis and distance transform on the pore phase.
- **Strut thickness**: distance transform on the solid phase combined with medial axis extraction.
- **Topology**: Euler characteristic and genus computation.
- **Surface geometry**: surface area, volume, and sphericity.
- **VTK export**: all per-vertex scalar fields exported for interactive visualisation in ParaView.

## Repository Structure

```text
.
├── uct_curvature_topology.ipynb   # Main analysis notebook
├── requirements.txt               # Python dependencies
├── README.md                      # This file
└── output/                        # Generated results (git-ignored)
    ├── surface_characterisation.vtk
    ├── surface_characterisation_report.csv
    ├── Pa600_summary.csv
    ├── Pa600_all_patches.csv
    ├── roughness_three_patches.png
    └── Pa600_analysis.png
```

> **Note:** The `output/` directory and input TIFF files are excluded from version control via `.gitignore` and exist only locally.

## Getting Started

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
> This is not needed on a standard desktop Linux installation.

## Usage

1. Place your uCT TIFF stack in a folder and set `TIFF_FOLDER` in Section 1 of the notebook.
2. Adjust the analysis parameters to match your data.
3. Run all cells in order: loading → segmentation → porosity → strut thickness → surface extraction → curvature → roughness → topology → export.

### Key parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `TIFF_FOLDER` | `path/to/tif_files/` | Directory containing the TIFF stack |
| `VOXEL_SPACING` | `(0.005, 0.005, 0.005)` | Voxel size in mm (z, y, x) |
| `DOWNSAMPLE` | `2` | Downsample factor to reduce memory usage |
| `TARGET_FACES` | `500,000` | Mesh decimation target |
| `SMOOTH_ITERATIONS` | `300` | Laplacian smoothing iterations for roughness reference |
| `PATCH_DIAMETER_UM` | `600` | Diameter of Pa600 evaluation patches (um) |

### ParaView visualisation

Open the VTK file and colour by any scalar field:

```bash
paraview output/surface_characterisation.vtk
```

Available fields: `Mean_Curvature`, `Gaussian_Curvature`, `k1`, `k2`, `Surface_Class`, `Local_Roughness`, `Signed_Height`, `Surface_Orientation`, `Pa600_um`.

## Requirements

See `requirements.txt` for the full list. Key dependencies:

- `numpy`, `scipy`, `scikit-image`, `matplotlib`, `pandas`
- `pyvista`, `tifffile`, `trimesh`

## Contributing

Contributions are welcome. Please open issues or pull requests for bug fixes, improvements, or new features.

## License

This project is licensed under the MIT License.

## Acknowledgments

- scikit-image, numpy, scipy, and matplotlib communities
- PyVista and Trimesh developers

---
For questions or support, please open an issue on GitHub.
