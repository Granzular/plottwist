$ErrorActionPreference = "Stop"
$python = ".venv/Scripts/python.exe"

$common = @(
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
    "--collect-all", "groq",
    "--add-data", "templates;templates",
    "--add-data", "static;static"
)

& $python -m PyInstaller @common --name plottwist-server desktop/prototypes/server.py

$pywebviewArgs = $common + @(
    "--collect-all", "webview",
    "--collect-all", "pythonnet",
    "--collect-all", "clr_loader"
)
& $python -m PyInstaller @pywebviewArgs --name plottwist-pywebview desktop/prototypes/pywebview_app.py

$triple = (rustc --print host-tuple).Trim()
$sidecarDir = "desktop/prototypes/tauri/src-tauri/binaries"
New-Item -ItemType Directory -Force -Path $sidecarDir | Out-Null
Copy-Item "dist/plottwist-server.exe" "$sidecarDir/plottwist-server-$triple.exe" -Force

Write-Host "Prototype binaries built:"
Get-Item "dist/plottwist-server.exe", "dist/plottwist-pywebview.exe" |
    Select-Object Name, Length
