# Tauri desktop shell prototype

Temporary Phase 1 prototype. This is not production runtime code and must not
be imported by the hosted application.

## Selected shell

**Tauri v2** owns the Windows native window and supervises the packaged Django
WSGI server as a Python sidecar. There is one desktop shell implementation;
the earlier PyWebView comparison has been removed.

The Django server binds to 127.0.0.1 on a dynamic port. Tauri waits for its
readiness message, validates the application and health URLs, checks the health
endpoint, and only then navigates the WebView to `/workspace/`.

## Windows 10/11 requirements

- Python 3.13 and uv.
- Node.js 22.
- Rust stable and Microsoft C++ Build Tools.
- Microsoft Edge WebView2 Evergreen Runtime.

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

The Tauri NSIS installer is below
`desktop/prototypes/tauri/src-tauri/target/release/bundle/nsis/`.

## Startup presentation

- The Windows application icon is generated from the existing Plottwist emblem at
  `static/media/favicon.png`; the same emblem is shown beneath the startup animation.
- The startup canvas reuses the homepage hero animation source. Its first 3.5 seconds
  morph the graph-like form into the ribbon; the ribbon rotation continues afterward.
- The emblem fades in at the end of that first phase. After a deliberate hold, the
  canvas independently transitions into a low-opacity full-window background. The
  startup status content fades in after that transition; the emblem remains visible.
- The startup page signals completion to Tauri after the emblem, background, and
  status transitions finish. If the server is ready first, navigation waits for
  that signal; if the server takes longer, the signal is already queued and adds
  no further delay. A 12-second fallback prevents a missing UI event from hanging
  startup indefinitely.

## Runtime behavior

- The Django sidecar checks the migration graph before reporting readiness and
  invokes the migration runner only when the current app version has unapplied
  migrations. A normal subsequent launch does not rerun the migration command.
- SQLite, media, execution artifacts, and diagnostics are stored in the
  per-user application-data directory, outside the installation directory.
- Tauri supervises the sidecar process group and terminates it when the app
  exits.
- The NSIS installer checks for WebView2. The runtime is not bundled or
  silently downloaded; users without it must install the Evergreen Standalone
  Runtime and rerun the Plottwist installer.

## Limitations

- Frozen Python execution is not validated. The existing execution service
  launches a child Python process and needs a separate packaged-runtime design.
- The prototype does not implement desktop accounts, central authentication,
  or desktop-specific remote AI endpoints.
- The desktop bundle does not include the Groq SDK or provider credentials.
  Online AI features must use the central Plottwist HTTP service.
- It does not provide an OS security sandbox for submitted Python.
- CI covers source-level HTTP tests, the frozen Django server, Rust validation,
  and NSIS packaging. Native-window rendering, clean installation, upgrades,
  and process shutdown still require manual Windows verification.
- Record installer size, installed size, first-launch time, time to first page,
  upgrade behavior, process shutdown, and WebView2-missing behavior in
  `docs/desktop-app.md`.
