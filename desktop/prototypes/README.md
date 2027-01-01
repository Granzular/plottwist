# Desktop shell prototypes

Temporary Phase 1 prototypes only. They are not production runtime code and
must not be imported by the hosted application.

## Candidates

- **pywebview:** Python owns the native window and runs Django WSGI in a
  background thread in the same process.
- **Tauri v2:** Rust owns the native window and supervises the same Django WSGI
  server as a packaged Python sidecar.

Both use the same Django settings override, Python version, scientific
dependencies, route, and static assets. The public About page is the render
check because it does not create a session or mutate application data.

## Windows 10/11 requirements

- Python 3.13 and uv.
- Node.js 22.
- Rust stable and Microsoft C++ Build Tools.
- Microsoft Edge WebView2 Runtime.

## Local verification

From the repository root:

~~~powershell
uv sync --frozen --all-groups
uv pip install --python .venv/Scripts/python.exe -r desktop/prototypes/requirements.txt
npm install --no-save --no-package-lock
npm run build:css
npm run build:js
$env:PLOTTWIST_PROTOTYPE_DATA_DIR = Join-Path $env:TEMP "plottwist-shell-prototype"
uv run python -m unittest desktop.prototypes.test_server
.\desktop\prototypes\build_windows.ps1
uv run python desktop/prototypes/smoke_test_packaged_server.py dist/plottwist-server.exe
npm install --prefix desktop/prototypes/tauri
npm run icon --prefix desktop/prototypes/tauri
cargo test --manifest-path desktop/prototypes/tauri/src-tauri/Cargo.toml
npm run build --prefix desktop/prototypes/tauri
~~~

The pywebview executable is dist/plottwist-pywebview.exe. The Tauri NSIS
installer is below desktop/prototypes/tauri/src-tauri/target/release/bundle/nsis/.

The Tauri sidecar is the same packaged Django server executable used by the
pywebview build. pywebview runs WSGI in-process; Tauri supervises the server
as a child process.

## Limitations

- Frozen Python execution is not validated. The existing execution service
  launches a child Python process and needs a separate packaged-runtime design.
- The prototypes do not implement desktop accounts, central
  authentication, or remote AI endpoints.
- They do not provide an OS security sandbox for submitted Python.
- Both shells apply pending Django migrations to their per-user SQLite database before reporting readiness. CI runs source-level HTTP tests and smoke-tests the frozen Django server
  executable. Native-window rendering and clean installation still require a
  manual test on Windows.
- Record installer size, installed size, first-launch time, time to first page,
  process shutdown, and WebView2-missing behavior in docs/desktop-app.md.


## Tauri startup diagnostics and WebView2 prerequisite

The Tauri shell displays a startup window while the local server initializes. It validates the sidecar's loopback application and health URLs before navigating to Plottwist. Startup and sidecar errors are written to:

`%LOCALAPPDATA%\Plottwist\ShellPrototype\logs\desktop.log`

The NSIS installer checks for the Microsoft Edge WebView2 Evergreen Runtime before installing. The runtime is not bundled and is not downloaded silently. If it is missing, install the Evergreen Standalone Runtime from the official Microsoft WebView2 download page and rerun the Plottwist installer.

The prototype continues to use the same local application data directory for its SQLite database, artifacts, media, and diagnostics.
