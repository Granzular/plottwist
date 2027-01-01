$ErrorActionPreference = "Stop"
$python = ".venv/Scripts/python.exe"

$serverArgs = @(
    "--clean", "--noconfirm", "--onefile", "--paths", ".",
    "--collect-submodules", "desktop",
    "--collect-submodules", "config",
    "--collect-submodules", "core",
    "--collect-all", "django",
    "--collect-all", "whitenoise",
    "--collect-all", "allauth",
    "--collect-all", "numpy",
    "--collect-all", "scipy",
    "--collect-all", "matplotlib",
    "--add-data", "templates;templates",
    "--add-data", "static;static"
)

& $python -m PyInstaller @serverArgs --name plottwist-server desktop/prototypes/server.py

$triple = (rustc --print host-tuple).Trim()
$sidecarDir = "desktop/prototypes/tauri/src-tauri/binaries"
New-Item -ItemType Directory -Force -Path $sidecarDir | Out-Null
Copy-Item "dist/plottwist-server.exe" "$sidecarDir/plottwist-server-$triple.exe" -Force

Write-Host "Tauri Django sidecar built:"
Get-Item "dist/plottwist-server.exe" | Select-Object Name, Length
