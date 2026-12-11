# Build the app into dist\uCTScaffold\ (run from the repository root).
#   powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

.\.venv\Scripts\python.exe -m PyInstaller packaging\uctscaffold.spec --noconfirm

Compress-Archive -Path dist\uCTScaffold -DestinationPath dist\uCTScaffold-windows.zip -Force
Write-Host "Built dist\uCTScaffold\uCTScaffold.exe and dist\uCTScaffold-windows.zip"
