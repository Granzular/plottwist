# Plottwist Desktop Application

**Status:** Tauri selected; shell reliability and desktop runtime implementation in progress  
**Working branch:** `feat/desktop-app-foundation`  
**Baseline:** `main` at the start of this work  
**Product boundary:** Desktop is a packaged local application; the hosted web application remains independently deployable and responsive for mobile browsers.

## Purpose

Provide a self-contained desktop application that runs the existing Plottwist interface in an embedded WebView and hosts the existing Django application and scientific Python runtime locally.

The desktop application must not require the user to open an ordinary browser or depend on the hosted Plottwist site for its core workflow.

## Product scope

### Required offline capabilities

- Local application startup and shutdown, with a dedicated application window.
- Local profiles/accounts that are independent of central online accounts.
- MATLAB-to-Python translation using the native transpiler when its supported coverage is sufficient.
- Python execution using the existing isolated child-process workflow.
- DSP Labs and their browser-side WebAssembly processing.
- Plot rendering, workspace persistence, and supported PNG/PDF/DOCX/Python/MATLAB exports.
- Local settings and data that survive application upgrades and restarts.

### Online-dependent capabilities currently present

The existing application has two principal online-dependent product capabilities:

1. **Groq MATLAB-to-Python translation.** The workspace currently supports the Groq translation engine. The native engine is local and is the offline path; it is not an online feature.
2. **DSP AI assistant.** This includes the standalone DSP question/solution endpoint and the workspace assistant, which persists conversation messages against a saved workspace. Both call the configured Groq-backed assistant service.

The desktop application adds a third online-facing capability: **signing into an existing central Plottwist account** to authorize access to those services. This is an account integration, not a third AI/product service.

Other hosted account mechanisms include email-based registration/verification, password sign-in and reset, username/email/password management, account deletion, and optional Google sign-in. These are hosted account-management flows, not additional desktop online product capabilities. Desktop must not reproduce them as local-account requirements.

One central online account may be connected to multiple local accounts. Each local account manages its own connection. Loss of connectivity or online sign-out must not disable offline translation, execution, Labs, local workspaces, or exports.

The desktop application must not contain Groq credentials, Django production secrets, or other private server credentials. Online requests must be authenticated through the central service.

### Explicit exclusions

- Android application packaging.
- Replacing or splitting the existing Django frontend into a second frontend.
- Electron.
- Making the hosted web application depend on desktop components.
- Treating the local Django service as a publicly exposed network server.
- Claiming complete operating-system sandboxing for user-submitted Python.

## Existing implementation to reuse

The current repository already provides:

- Django project and the existing `core` application.
- Server-rendered templates, Tailwind CSS, and vanilla JavaScript.
- Independent translation, execution, export, and workflow services.
- A separate child process for Python execution.
- DSP Labs using browser-side C/WebAssembly and JavaScript.
- A custom Django user model, account flows, workspace models, and assistant conversation models.
- A `uv` project/package scaffold under `src/plottwist/`.

The `src/plottwist/__init__.py` entry point is currently only a placeholder. The `plottwist` console script in `pyproject.toml` points to it. It is a natural launcher entry point, but it must not be expanded until the desktop shell and lifecycle design are selected.

The existing hosted settings are not suitable as-is for an installed desktop application: they require an environment-provided Django secret, default the SQLite database to the repository directory, and place execution artifacts under the project directory. Desktop configuration must move mutable state to the operating system's per-user application-data directory without changing hosted defaults.

## Target architecture

The intended runtime boundary is:

1. **Desktop shell:** owns the native window, embedded WebView, WebView profile/data directory, application lifecycle, and shutdown.
2. **Local Django service:** serves the existing templates and application endpoints on loopback only, using a dynamically selected local port and a per-installation secret.
3. **Local data:** SQLite database, local profile data, workspace records, assistant history, settings, and private execution artifacts reside in the user's application-data directory, not beside the executable.
4. **Scientific runtime:** uses the existing Python environment and existing execution child-process boundary. It must not run submitted code inside the Django request process.
5. **Central services:** online-only assistant and account authentication remain remote. The local application stores only the credentials/tokens required by an explicitly designed secure authentication flow; it must not embed shared service secrets.

The local HTTP service must bind only to loopback. Startup must wait for a successful readiness check before navigating the WebView. Shutdown must stop accepting requests and terminate the local server cleanly. The WebView must use an application-owned profile directory and must not expose an unrestricted JavaScript bridge to page content.

## Account and data separation

There are two distinct identities:

- **Local profile:** created and authenticated on the device; available without internet; owns local workspaces and local data.
- **Central Plottwist account:** authenticated online; authorizes central services such as AI assistance.

These identities must not be conflated. A local account must not require email verification or online sign-in merely to be created or used offline. Local accounts are username-only. Creating or selecting a local account requires no password, email address, email verification, or internet connection. Usernames identify local accounts; they are not credentials and must not be presented as proof of identity.

Desktop adds an online-account sign-in capability that the hosted web application's account UI does not need: after entering a local account, the user may sign into their existing central Plottwist account from desktop. This online sign-in is optional, separate from local account selection, and must not replace the active local Django user or transfer local workspace ownership. Signing out of the online account must leave the local account and its offline capabilities intact.

Local workspaces and assistant history must remain available offline. An AI request may be sent only when connectivity and valid central authentication are available. Each local profile manages its own optional central-account connection; the same central account may be connected to multiple local profiles. Switching local profiles must never expose another profile's local data.

**Security limitation:** username-only local accounts provide application-level account organization and data scoping, not identity verification or protection against someone with access to the same Windows user account or filesystem. Users who need OS-enforced privacy should use separate Windows user accounts. The application must still enforce active-account scoping in backend queries, routing, and UI to prevent accidental cross-account data access.

**Replacement boundary:** replace the desktop account model and account-specific views/templates as a coherent unit. Do not rewrite workspace, Labs, translation, execution, plotting, or export features merely to accommodate the new account implementation. Preserve the application-facing authenticated-user contract where practical (for example, a stable user ID, username, and authenticated request identity), and adapt only the narrow ownership integration points that genuinely depend on hosted-account-specific fields or behavior. The hosted website's account model and flows remain unchanged.

No cloud synchronization is implied by central-account linking. Sync, backup, and cross-device workspace transfer are outside the initial scope unless separately specified.

## Packaging and distribution constraints

- Initial installer/download target: below 100 MB.
- Installed size may exceed the download size.
- The Python scientific runtime (Python, NumPy, SciPy, Matplotlib and their native libraries) is likely to dominate the package size.
- The embedded WebView should use the operating system's supported runtime where practical rather than bundling a second browser engine.
- The download target is a constraint to measure, not a reason to omit offline dependencies or silently download runtime components after installation.
- Record actual clean-build installer size, installed size, first-launch time, and disk footprint for every release candidate.

The below-100-MB download target is not yet verified. A complete offline installer and a sub-100-MB download may conflict; the packaging prototype must measure this rather than promise it.

## Architecture decisions and open questions

### Settled

- Dedicated desktop application window with an embedded WebView.
- Existing Django frontend and backend are reused.
- Local Django/Python runtime provides offline capabilities.
- Local profile identity and central online identity remain separate.
- Windows is the first target. macOS/Linux are deferred. Tauri v2 is the selected shell.
- No Electron and no Android target.
- Desktop implementation is independent of the ongoing native transpiler expansion and later package extraction.

### Shell/framework selection

**Decision (2027-01-01): Tauri v2 is selected.** Both prototypes were manually exercised to the current shell scope, and the user-observed installer-size difference was approximately 1 MB. That difference is not material enough to justify maintaining two shells. Continue with Tauri v2 and its packaged Django sidecar. PyWebView remains historical comparison work, not a supported product candidate.

The selection does not mean the Tauri prototype has passed final acceptance. Earlier startup-window and black-screen investigations are documented in the progress log; the current startup sequence still requires verification in a freshly rebuilt installed Windows application.

- **Python + pywebview:** direct fit with the Python/Django runtime and a relatively small shell; native WebView availability and packaging behavior must be validated per target OS.
- **Tauri + system WebView:** small native shell and strong lifecycle integration, but requires a separately packaged Python runtime/sidecar and Rust build toolchain.
- **PySide6 + Qt WebEngine:** mature Python integration, but Qt/WebEngine distribution size is a significant risk against the download target.

Do not introduce multiple shells or commit to a framework based only on theoretical installer size. Compare a minimal window, WebView rendering, Django startup/readiness/shutdown, application-data paths, and clean installer size on the intended OS.

### Decisions still required

- First supported desktop operating system(s).
- Local username uniqueness/normalization, profile switching, rename, and deletion behavior.
- The central-account sign-in protocol/API and secure token storage, refresh, expiry, and revocation behavior. The existing hosted website uses Django browser sessions; whether those can authorize the local desktop service has not been established.
- Upgrade and migration policy for the local SQLite database.
- Whether local workspaces need import/export or backup in the first release.

## Implementation sequence

1. **Foundation and architecture validation**
   - Inspect the existing package scaffold, Django settings, account flows, data models, execution service, static assets, and build configuration.
   - Create and compare minimal embedded-WebView/runtime prototypes.
   - Select the shell based on lifecycle correctness, platform support, and measured package size.
2. **Desktop process lifecycle**
   - Implement the launcher, per-user application-data paths, local configuration, server startup/readiness, loopback binding, WebView profile, and deterministic shutdown.
   - Add tests for startup failure, port collision, readiness timeout, and shutdown.
3. **Local-mode Django configuration**
   - Add a separate desktop settings configuration without changing hosted defaults.
   - Move SQLite, execution artifacts, caches, and other mutable data to the user-data directory.
   - Verify migrations and static asset serving from an installed build.
4. **Offline product behavior**
   - Replace the desktop account model and account-specific views/templates with a minimal username-only local account system.
   - Integrate local account selection/session handling with the existing application-facing user contract and workspace ownership. Do not add password or email fields; do not alter hosted account flows.
   - Integrate native translation when available, existing execution, Labs, figures, and exports.
   - Verify all core workflows with network access disabled.
5. **Central online services**
   - Implement desktop sign-in to an existing central Plottwist account without replacing the active local account/session.
   - Establish the supported central authentication/API protocol and secure token storage, refresh, expiry, and revocation behavior.
   - Authorize Groq translation and both assistant entry points through the central service; verify offline error handling, online sign-out, local account switching, and profile isolation.
6. **Packaging and release**
   - Build clean installers, measure size and startup performance, test upgrades/uninstall/data retention, and document supported platforms and limitations.

## Verification requirements

A feature is not complete because it works in the development checkout. Verify from a clean packaged build.

- No external browser opens.
- No local server listens on a non-loopback interface.
- The application waits for server readiness and reports useful startup errors.
- Closing the window stops the local service and child processes.
- Local data is outside the installation directory and survives upgrades.
- Multiple local profiles cannot read each other's workspaces or assistant history.
- Core workflows function with the network disconnected.
- Online-only features fail clearly without connectivity and recover after reconnection.
- Python execution retains its existing child-process boundary and documented security limitations.
- Static assets, migrations, exports, and WebAssembly Labs work in the installed build.
- Record OS/version, architecture, installer size, installed size, startup time, and test results.

## Progress log

### 2026-12-31 — Foundation started

- Confirmed Windows-only first release (Windows 10/11); macOS/Linux are deferred.
- Settled desktop account architecture: completely replace the desktop account model and account-specific views/templates with a minimal username-only local account system. No password, email address, email verification, OTP, social login, or internet requirement.
- The desktop account layer is intentionally smaller than the hosted account system. Strip unused hosted account features rather than adding desktop-specific patches to the existing account flows.
- Preserve the rest of the application. Maintain the authenticated-user/application ownership contract where practical and change only necessary integration points; hosted account behavior remains untouched.
- Username-only accounts provide local account organization and data scoping, not identity verification or OS-level privacy. Separate Windows user accounts are required for protection from other users of the same Windows account.
- Central Plottwist account remains optional and separate. Desktop must add an explicit sign-in flow for an existing online account; this does not replace local account identity.
- Repository review identified two principal online-dependent product capabilities: Groq MATLAB translation and the DSP AI assistant (standalone and workspace-persisted entry points). Native translation is local/offline.
- Hosted account features such as email registration/verification, password management, account deletion, and Google sign-in are not desktop local-account requirements.
- Offline operation must remain independent of central-account connectivity.

- Confirmed repository: `Granzular/plottwist`.
- Confirmed default branch: `main`.
- Created isolated branch: `feat/desktop-app-foundation`.
- Inspected the root project configuration, Django settings, account/workspace models, execution view, package entry point, and project development guidance.
- Confirmed `src/plottwist/__init__.py` is a placeholder and the existing console entry point is not yet a desktop launcher.
- Confirmed hosted settings currently place SQLite and execution artifacts relative to the checkout; desktop mode requires a separate settings/data-path strategy.
- No desktop runtime, shell, replacement local account implementation, or installer has been implemented yet.
- Framework and initial target operating system remain open pending the first prototype comparison.

## Desktop workflow isolation

Desktop and hosted application workflows are independently managed. Sharing an AI provider or domain service does not mean sharing the surrounding application workflow, persistence, ownership, or history.

- The hosted application retains its existing request flows and central persistence.
- Desktop owns local workspace state, assistant history, and other local application state in its local database.
- Desktop calls central AI capabilities directly. The local Django backend is not a proxy for remote AI requests.
- A desktop remote AI request must not create, append to, or otherwise mutate hosted workspace conversations or standalone assistant history.
- Desktop assistant requests send the prompt and any required conversation context to a central generation service. The central service generates and returns the answer; the desktop saves both messages locally.
- Desktop workspace assistant requests must not assume local workspace IDs exist centrally. Any context needed for generation is supplied explicitly by the desktop.
- Local and remote translation are separate execution paths behind the same application-facing translation contract. Higher application layers must not need provider-specific knowledge.
- Reuse existing central service logic only where it can be separated reliably from hosted workflow side effects. Refactor a shared service boundary when that is safe. If the existing endpoint cannot be forked reliably, add a desktop-specific endpoint rather than risking hosted behavior.
- Prefer preserving the hosted request flow unchanged. Any shared-service refactor must have regression coverage for the hosted path.

## Phase 1 — Shell prototype comparison

**Status:** Inspection and candidate research started; runnable prototypes and measurements are pending.

### Candidates

The comparison is limited to two candidates for the first Windows prototype:

1. **Python + pywebview.** A Python desktop process owns the window and runs the local Django WSGI application. pywebview uses the Windows WebView2 engine and can be frozen with PyInstaller. Its advantage is a direct fit with the existing Python runtime and a single-process option. The prototype must verify clean shutdown, WebView2 availability, and the packaging footprint.
2. **Tauri v2 + Python sidecar.** A small Rust/Tauri shell owns the window and supervises a separately packaged Python/Django sidecar. Tauri's documented sidecar mechanism supports Python API servers packaged with PyInstaller. Its advantage is a native shell and explicit process supervision; its costs include the Rust/C++ build toolchain and an additional integration boundary.

PySide6/Qt WebEngine is not part of this first comparison because its bundled browser-engine footprint is a poor initial fit for the download-size constraint. It can be reconsidered only if both selected candidates fail a required capability.

### Fair comparison rules

Both prototypes must use the same Django application entry point, Python version, scientific dependencies, local data-path policy, and test page. Do not compare a minimal mock server in one candidate against the full Plottwist runtime in the other.

For the Tauri candidate, the Python server is a packaged sidecar. For pywebview, first test the simplest in-process WSGI arrangement; if it cannot provide reliable lifecycle isolation, test a supervised server process and record that added cost separately.

The prototypes must not modify core/, hosted account flows, hosted settings, or the production UI. Use prototype-only configuration and temporary/per-user data paths.

### Required prototype checks

- Build and launch on clean Windows 10/11 environments.
- Confirm the application opens an embedded WebView and does not launch an external browser.
- Start the local Django application on loopback only, using an available dynamic port.
- Do not navigate until a real readiness check succeeds.
- Confirm the existing Plottwist page and its static assets render.
- Confirm startup failure, occupied-port handling, readiness timeout, and deterministic shutdown.
- Confirm closing the window terminates the local server and any child processes.
- Confirm mutable files are written outside the installation directory.
- Confirm the system WebView2 runtime requirement and behavior when it is absent.
- Build a clean installer and record compressed installer size, installed size, first-launch time, and startup time to first rendered page.
- Record development prerequisites, build complexity, dependency count, and any maintenance or security concerns.

### Selection criteria

Lifecycle correctness, safe process management, and compatibility with the existing Django/Python application are hard requirements. Among candidates that pass those requirements, compare:

1. Clean installer size and installed footprint.
2. Startup time and memory usage.
3. WebView2 availability and recovery behavior.
4. Build reproducibility and maintenance burden.
5. Ability to keep the local server private and the native shell's privileges narrow.

The below-100-MB download target remains a measured constraint, not an assumed outcome. Windows 10/11 commonly includes the WebView2 runtime, but the prototype must verify actual behavior on a clean supported Windows installation. Do not silently rely on an online runtime download if the product requirement is offline installation.

### Current findings

- The existing package entry point src/plottwist/__init__.py is a placeholder, so no desktop lifecycle code needs to be preserved.
- The existing pyproject.toml already defines the plottwist console entry point and the project uses Python 3.13 with uv.
- The hosted Django settings currently require DJANGO_SECRET_KEY, use a checkout-relative SQLite path, and place execution artifacts below the project directory. Prototype configuration must override these paths without changing hosted defaults.
- pywebview documentation describes a native window using the operating system's web engine and supports freezing with PyInstaller. On Windows its Chromium renderer depends on WebView2.
- Tauri v2 documents Python API servers packaged with PyInstaller as a supported sidecar use case. Windows development requires the Rust toolchain, Microsoft C++ Build Tools, and WebView2.
- Both candidates therefore depend on the same Windows WebView2 platform component. The meaningful comparison is primarily Python in-process integration versus a native shell supervising a Python sidecar, not browser-engine quality.

### Phase 1 deliverables

- Two runnable Windows prototypes using the same Plottwist Django runtime.
- A repeatable Windows build/test workflow.
- A comparison report containing actual measurements and known limitations.
- A documented shell selection decision before Phase 2 begins.

The shell decision is recorded above. Remaining Tauri acceptance checks must pass before the desktop foundation is considered complete.

## Progress log

### 2026-12-31 — Desktop workflow isolation and Phase 1

- Settled the workflow isolation rule: desktop and hosted workflows own separate application state, persistence, ownership, and assistant history.
- Central AI services provide generation/translation capabilities; desktop calls them directly and saves its own assistant history locally.
- Existing central endpoints may be reused only when hosted persistence and other side effects can be separated reliably. Otherwise, create desktop-specific endpoints.
- Confirmed the Phase 1 comparison candidates: Python + pywebview and Tauri v2 + Python sidecar. PySide6/Qt WebEngine is deferred from the first comparison due to its bundled engine size risk.
- Inspected the actual package entry point, project configuration, Django settings, WSGI entry point, application URLs, and project development guidance.
- Confirmed the public /about/ route is suitable as a low-side-effect page-rendering check; the workspace route creates a session and is not an appropriate first health check.
- Reviewed current official pywebview and Tauri documentation for Windows WebView2 use, PyInstaller freezing, and Python sidecar support.
- Prototype source and a Windows build workflow are now committed under desktop/prototypes/ and .github/workflows/desktop-shell-prototypes.yml. The first Windows CI attempt exposed an overly strict case-sensitive assertion in the About-page smoke test; the assertion was corrected. The subsequent build is pending. No shell has been selected.


### 2026-12-31 — Phase 1 prototype implementation

- Added a prototype-only Django settings override that redirects the SQLite database, media, and execution artifacts to a per-user prototype data directory. Hosted settings remain unchanged.
- Added a shared WSGI server that binds to 127.0.0.1 on a dynamic port and exposes a readiness endpoint.
- Added a pywebview prototype that runs Django in a background thread in the Python desktop process and shuts the server down when the window closes.
- Added a Tauri v2 prototype that launches the same packaged Django server as a Python sidecar, waits for its readiness message, then creates the WebView window. A startup watchdog and exit-time child-process cleanup are included.
- Added HTTP smoke tests for the existing About page and static CSS.
- Added a Windows PowerShell build script and a manually dispatchable/push-triggered GitHub Actions workflow. The workflow builds the Python executables and Tauri NSIS installer and uploads the resulting installers as a short-lived artifact.
- Added ignore rules for generated Tauri build outputs and sidecar binaries.
- The first CI run failed only because the About page uses a lowercase wordmark while the test expected uppercase text. The test was made case-insensitive. The follow-up Windows workflow is queued; packaging and Rust compilation have not yet been verified.
- The prototype intentionally does not validate the existing execution child-process path in a frozen build. That path requires a separately designed packaged Python runtime and is outside the shell-only comparison.
- Native-window rendering, missing-WebView2 behavior, installed footprint, first-launch time, and shutdown behavior still require a successful Windows build and manual desktop verification.


### 2026-12-31 — First Windows packaging measurements

- The Windows shell-prototype workflow completed successfully on commit `34c65a9b972b9720b0b3063f1bd502c460d095a0`.
- The pywebview standalone executable measured **134,991,999 bytes** (about **128.7 MiB**).
- The Tauri NSIS installer measured **130.27 MiB**. Its packaged Django server sidecar measured **134,830,778 bytes** before installer compression.
- The uploaded GitHub Actions artifact was **270,189,198 bytes** (about **257.6 MiB**) because the workflow placed both candidate deliverables in one artifact ZIP. This is not the size of one executable: it combines the pywebview executable and the Tauri installer.
- The measured Tauri installer is still above the initial below-100-MB download target. The current PyInstaller configuration uses broad `--collect-all` directives for Django, allauth, NumPy, SciPy, Matplotlib, Groq, and the shell packages. Build logs show unnecessary test-module collection and optional backend hooks; the current package is not size-optimized.
- The prototype's desktop client must not contain Groq SDK/provider code or credentials. Remove Groq from desktop packaging when the actual desktop HTTP service boundary is implemented; do not ship it merely because the hosted project currently depends on it.
- The CI workflow now uploads the pywebview executable, Tauri installer, and size report as separate artifacts so each candidate can be downloaded and assessed independently. This changes artifact organization, not the underlying binary sizes.
- Framework selection remains open. No production packaging decision has been made from this prototype build.


## 2026-12-31 — First packaged runtime failure

Manual Windows testing found that the PyWebView executable crashed before
opening its window:

`ModuleNotFoundError: No module named 'whitenoise'`

The cause is the PyInstaller build configuration. Django's
`MIDDLEWARE` setting names `whitenoise.middleware.WhiteNoiseMiddleware` as
a string, so PyInstaller's static import analysis does not reliably discover
that runtime import. The Tauri sidecar uses the same frozen Django server
build, so it is affected by the same missing module. Its supervisor exits
when the sidecar terminates before reporting readiness; this is the leading
explanation for the Tauri launch failure, pending a rebuilt installer test.

### Corrective changes

- Added explicit collection of the `whitenoise` package to the shared
  PyInstaller configuration. This covers both the middleware import and
  WhiteNoise's storage backend.
- Added a CI smoke test that launches the actual frozen server executable,
  waits for its JSON readiness message, requests the About page over loopback,
  and terminates the process.
- Added the packaged-server smoke test to the local build instructions.
- Source-level Django server tests alone are insufficient for frozen builds;
  the packaged executable is now tested before the Tauri installer is built.

### Current verification status

- Confirmed from the traceback: PyWebView fails during Django middleware
  initialization because WhiteNoise is absent from the frozen executable.
- Confirmed from the shared build configuration: Tauri uses that same
  executable as its sidecar.
- Fix committed to the working branch; the next Windows CI run must pass the
  frozen-server smoke test before either rebuilt artifact is considered ready.
- Native window rendering and the rebuilt Tauri install/launch still require
  manual verification on Windows.


### 2027-01-01 — Packaged startup and database initialization corrections

Manual testing confirmed that the PyWebView shell can open after the WhiteNoise packaging correction, but the local database remained uninitialized. Inspection found that the shared server started WSGI without invoking Django migrations.

- Added a shared database initialization step that runs `django.setup()` and `migrate --noinput` before WSGI is created. Both PyWebView and the Tauri sidecar use this path, so migrations complete before either shell can report readiness.
- Added a server test that verifies the `django_migrations` table contains applied migrations.
- Hardened Tauri sidecar output handling: stdout is buffered until complete newline-delimited JSON messages are available. The previous implementation attempted to parse each OS output chunk independently and could miss a valid readiness message split across chunks.
- Tauri now continues monitoring the sidecar after readiness and logs premature termination/window-creation failures instead of silently dropping the event receiver.
- Scope remains the shell prototype. This does not yet implement the final desktop account model, production database upgrade policy, or packaged Python execution runtime.

Verification pending: Windows CI must pass the migration test and frozen-server smoke test; the rebuilt Tauri installer must then be manually launched on Windows. The earlier Tauri install remains a failed build for acceptance purposes.


## Phase 1 — Desktop shell audit and corrective implementation

**Audit date:** 2027-01-01  
**Scope:** Windows prototype startup, sidecar lifecycle, local database initialization, packaged static assets, diagnostics, installer prerequisites, and the CI regression found during the audit.

### Findings and corrections

| Area | Finding | Correction |
|---|---|---|
| Startup visibility | The Tauri configuration declared no initial window. The HTML splash was never displayed, and a window appeared only after sidecar readiness. | Tauri now creates the startup window immediately and navigates that same window to the local Plottwist page only after health verification. |
| Startup progress | Migrations ran before readiness without a user-visible state. A fixed 25-second watchdog exited the application. | The sidecar emits a startup event before migrations. The splash reports startup state, and a three-minute watchdog reports a recoverable error instead of silently terminating the app. |
| Sidecar startup | Spawn errors propagated out of setup and could terminate the shell. | Sidecar lookup and spawn failures are caught and shown in the startup window. |
| Readiness | The shell trusted the URL in the ready message and did not use the supplied health URL. | Both URLs are validated as explicit loopback HTTP URLs with expected paths and the same dynamic port. The health endpoint is checked before navigation. |
| Process events | Process errors were ignored. Premature termination caused an automatic exit. | Stdout, stderr, process errors, termination, malformed output, and channel closure are recorded and surfaced. Unexpected server exit after startup displays a blocking in-app failure message. |
| Diagnostics | Only eprintln was used, which is not useful to users launching a GUI installer. | Tauri writes a persistent log to the local application data directory at Plottwist/ShellPrototype/logs/desktop.log. Startup failures show the log path and provide a copy action. |
| Shutdown | Killing the direct PyInstaller sidecar did not guarantee termination of its child process tree. | Tauri launches the sidecar in a Windows Job Object using set_process_group(true) and enables kill-on-drop. The child is explicitly killed on application exit. |
| SQLite lifecycle | Migration setup left a connection open; Windows refused to remove the test database. | Migration connections are closed in a finally block. Tests use one isolated database for the class and close Django connections before deleting it. |
| Migration behavior | Only a migration-table count was checked. | Tests verify migrations are applied and re-running initialization is idempotent. |
| Packaged static files | The frozen-server smoke test checked only the About page. | The packaged executable smoke test now checks the health endpoint, About page, CSS, and the built workspace JavaScript. |
| Workspace engine regression | The CI browser test found that enabling the native-transpiler switch did not update the form action. The handler was a separately loaded static script, and the test workflow did not rebuild the workspace bundle from its source. The failed run did not capture enough browser network detail to establish which delivery path caused the missing update. | Engine selection is now initialized and handled in the workspace JavaScript entry point. Both CI workflows build the workspace bundle before tests/package smoke checks. The redundant standalone script include and file are removed. |
| WebView2 prerequisite | The NSIS installer skipped runtime installation without checking whether WebView2 existed. | A pre-install NSIS hook checks the documented machine/user WebView2 registry entries and stops with installation instructions if no runtime is registered. It does not silently download or bundle the runtime. |

### Decisions

- The shell comparison has concluded: Tauri v2 is the selected and only active desktop shell.
- Keep the local Django server bound to 127.0.0.1 on a dynamic port. The shell validates this boundary before navigation.
- Keep mutable application data and diagnostics under the per-user local application data directory, outside the installation directory.
- Keep the Tauri installer independent of an online WebView2 download. WebView2 remains an explicit Windows prerequisite; the installer now fails early with instructions if it is missing. A fully offline bundled WebView2 runtime would materially increase installer size and has not been selected.
- Do not change hosted account flows, workspace ownership, production settings, or the final desktop account model in this shell correction.
- Tauri v2 is the selected shell, based on the user's manual comparison. This does not waive installed-build acceptance.

### Verification added

- Windows source-level HTTP tests cover loopback health, About rendering, static CSS and workspace JavaScript, applied migrations, and migration idempotency.
- The frozen-server smoke test covers readiness, health, About rendering, CSS, and the built workspace bundle.
- Rust unit tests cover acceptance of the expected loopback URLs and rejection of external hosts, unexpected paths, and non-HTTP URLs.
- The Windows workflow builds frontend assets before freezing the Django server, runs Rust unit tests, and builds the NSIS installer.
- The Django browser test continues to assert that the native-transpiler switch updates the run URL. It is not weakened or skipped.

### Remaining acceptance work and limitations

- CI compilation and automated tests do not verify native WebView rendering, the actual installed NSIS experience, or process-tree termination on a user's Windows installation. Those still require a clean Windows 10/11 installed-build test.
- The WebView2 pre-install check is a registry-based prerequisite check using Microsoft's documented Evergreen Runtime registration keys. The runtime is not bundled; users without it must install it separately.
- The three-minute startup watchdog reports a problem but does not kill a server that may still be initializing. A later valid readiness event can still complete startup.
- The shell prototype still does not implement local desktop accounts, the final execution runtime, central account linking, or desktop-specific remote AI endpoints.
- No shell has been selected. No production release is authorized by this audit.

### Progress

- [x] Inspect the current startup and shutdown implementation.
- [x] Correct database connection cleanup and migration test isolation.
- [x] Add visible Tauri startup window and progress/error states.
- [x] Validate sidecar URLs and health before navigation.
- [x] Add persistent logs and process-tree shutdown.
- [x] Add WebView2 installer prerequisite check.
- [x] Correct the native-transpiler browser regression at its bundle boundary.
- [x] Expand packaged runtime and Rust URL validation tests.
- [ ] Pass the updated Windows and Django CI workflows.
- [ ] Manually verify the rebuilt installed Tauri application on Windows 10/11.

### Correction to the earlier parser diagnosis

The earlier progress entry suggested that Tauri's output chunking could split the JSON readiness line and that the parser correction might explain the launch failure. Tauri's shell plugin emits line-delimited stdout events; the available evidence did not establish that the prior parser was the cause. The defensive buffering remains, but the black-screen root cause was not proven by that parser change.


## 2027-01-01 — Tauri shell selected

- Selected Tauri v2 with the packaged Django sidecar as the sole desktop shell direction.
- Both candidates worked to the current prototype scope; the observed installer-size difference was approximately 1 MB and was not considered a meaningful reason to retain two implementations.
- PyWebView is no longer an active candidate. Keep its prototype only as historical comparison evidence until the build workflow and documentation are simplified.
- The user clarified that the apparent second window is a black window alongside the usable Plottwist window; closing either closes the other. The Tauri configuration declares only one WebView window, and Rust navigates that same `main` window from the bundled startup page to the local Django page. The two visible windows are therefore not two configured Tauri WebView windows.
- The Rust entry point did not declare the Windows GUI subsystem for release builds. Without `#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]`, the Tauri executable can retain a console window in addition to its native WebView window. This is the likely source of the black companion window.
- Added the standard Windows subsystem attribute to the Tauri Rust entry point. Tauri's shell plugin already launches Windows sidecars with `CREATE_NO_WINDOW` while piping stdin/stdout/stderr, so the Django sidecar's JSON readiness protocol remains intact. Do not switch the PyInstaller server to windowed mode: its stdout readiness messages are part of the current supervisor contract.
- The rebuilt release must confirm that only the native Plottwist window is visible. Source inspection supports this diagnosis, but the fix is not considered manually verified until a fresh Windows installer is built and launched.
- Shell acceptance remains blocked on fresh Windows CI and manual verification of the rebuilt installed Tauri application.


## 2027-01-01 — Tauri companion console window and first-run behavior

### Window correction

- Added the Windows GUI-subsystem attribute to the Tauri release entry point so release builds do not create a separate console window.
- The configured Tauri app has exactly one WebView window. Startup content and the Django application are loaded sequentially in that same window.
- The sidecar is launched by Tauri's shell plugin, which uses Windows `CREATE_NO_WINDOW` and redirects its standard streams. This preserves the newline-delimited JSON startup/readiness messages consumed by Rust.
- Do not add PyInstaller `--windowed` / `--noconsole` to the Django sidecar unless its readiness and diagnostic IPC is deliberately moved away from stdout/stderr.
- Verification pending: rebuild the NSIS installer and confirm that startup shows one native window, the application loads in it, and closing the window terminates the sidecar.

### First-run and repeat-launch guarantees

- The per-user data directory and SQLite database are persistent application data. Normal startup must never delete, recreate, or reset them.
- Django migrations are checked at each launch so upgrades can apply newly introduced migrations. Django's migration recorder ensures already-applied migrations are not run again; only unapplied migrations execute. Repeating the migration command is an idempotent schema-upgrade check, not a database reset.
- First-launch initialization must therefore be safe across restarts and interrupted launches. Existing local profiles, workspaces, settings, artifacts, and other persisted user data must remain intact.
- Do not add a startup cleanup that removes the database, migration history, local profile data, or user artifacts. Any future one-time data bootstrap must have an explicit persisted completion marker or a naturally idempotent operation, and must be covered by restart tests.
- Current automated coverage verifies migration application and that a second initialization does not reapply already-recorded migrations. Full persistence acceptance still requires a Windows installed-build restart test with data created before closing and checked after reopening.


## 2027-01-01 — Tauri-only build and application updates

### Shell scope cleanup

- Tauri v2 is the sole desktop shell. The PyWebView entry point, dependency, executable build, and CI artifact have been removed.
- The Windows build script now packages only the Django sidecar required by Tauri and copies it into Tauri's target-triple sidecar directory.
- The desktop packaging dependencies no longer include PyWebView.
- The Tauri CI workflow now runs the server checks, frozen-sidecar smoke test, Rust tests, and NSIS installer build once. It uploads one Tauri installer artifact and its size measurement.
- Removed Groq from the frozen desktop server package. Desktop AI/translation requests must use the central Plottwist HTTP API; provider SDKs and credentials do not belong in the desktop bundle.
- Earlier PyWebView measurements and observations in the dated history are retained as historical evidence, not as a supported build path.

### Updating an installed app

- The current prototype has no automatic in-app updater. Updates are distributed as a new Tauri NSIS installer.
- The expected manual update path is to close Plottwist, run the newer installer over the existing installation, and launch the application again.
- Application data is stored under the per-user LocalAppData directory, separately from the installation directory. The installer must not remove that data during an upgrade.
- Startup runs Django migrations so only unapplied schema changes are applied. It must not reset the database or recreate local user data.
- **Upgrade preservation is not yet accepted:** test an installed prior build containing a local profile and workspace, install the newer build over it, then verify the same profile and workspace remain accessible.
- Automatic updates are out of current scope. They require Tauri updater configuration, signed update artifacts, a secure published update manifest, and an end-to-end update test.

### Current direction

- Continue implementation and validation on the Tauri-only path.
- Keep Windows as the first packaging target.
- Do not reintroduce PyWebView or maintain parallel desktop shell implementations.
- Do not claim that manual upgrades preserve user data until the installed-build upgrade test passes.


### Tauri-only Windows build result — 2027-01-01

- GitHub Actions run [#42](https://github.com/Granzular/plottwist/actions/runs/53123263537) completed successfully on commit `5c1fb0e6e405d2818a766774ca5052b65e7d9cfb`.
- The Windows job passed the Django server tests, PyInstaller sidecar build, frozen-server smoke test, Tauri Rust tests, NSIS installer build, and artifact uploads.
- The produced NSIS installer measured **135,188,010 bytes (about 128.9 MiB)**. The build remains above the original 100 MB download target.
- The installer artifact is available from the workflow run for 14 days. This is a CI build artifact, not a signed public release.
- The separate Django test workflow was cancelled before dependency installation and did not run. Its suite is not verified by this run.
- Manual Windows installation, the single-window startup fix, installed-app upgrade/data preservation, and process shutdown remain unverified.


## 2027-01-01 — Desktop startup branding, destination, and repeat-launch optimization

### Implemented on `feat/desktop-app-foundation`

- Replaced the temporary geometric Tauri icon with the existing Plottwist emblem sourced from `static/media/favicon.png`. The generated Tauri icon set uses that mark; no new logo was invented.
- Added the same emblem beneath the desktop startup animation. It fades in at the boundary between the homepage animation's two phases.
- Reused the actual homepage hero animation implementation in the Tauri startup page. The first phase is the 3.5-second graph-to-ribbon morph; the second phase continues the ribbon rotation.
- Kept the emblem reveal and the animation's transition to a background as separate events. The emblem begins appearing at 3.5 seconds; the background transition starts at 5.2 seconds; startup status content appears after that transition. The emblem remains visible over the final background composition.
- The startup shell holds its intro sequence only when the server becomes ready sooner than the intro. A slow first launch does not receive an additional fixed delay after readiness.
- Changed the sidecar's application URL and Rust validation to open `/workspace/`. `/about/` remains available for the existing server smoke test, but is no longer the desktop landing destination.
- Changed database startup initialization to inspect the migration graph and invoke the migration runner only when unapplied migrations exist. Existing SQLite data and migration history are retained. The test suite now asserts that a current database does not invoke the migration runner on a subsequent initialization.

### Scope and decisions

- Keep Django as a Tauri-managed sidecar. No Windows service is introduced.
- First launch still performs required initial database migrations. Later launches perform a pending-migration check; they do not repeat the migration runner when the database is current.
- The homepage animation is reused from its source file, not approximated or re-created. Its 3.5-second morph and continuing ribbon phase remain unchanged.
- The app icon and startup emblem use the existing favicon emblem asset. The startup status copy is a separate element and fades in only after the background transition.

### Verification and remaining work

- [ ] Run the Windows Tauri workflow after these changes; it builds the frozen server, runs server tests, runs Rust URL validation tests, generates the app icon set, and builds the NSIS installer.
- [ ] Inspect the generated Windows icon at taskbar, Start menu, and installer sizes. The SVG embeds the repository's existing raster emblem; verify the generated icon is crisp at small sizes.
- [ ] Manually verify the full startup timing and composition on Windows, including the interval between emblem reveal and background transition.
- [ ] Confirm the startup screen waits for the intro only when server readiness arrives early, and opens the workspace immediately after readiness when startup takes longer.
- [ ] Confirm subsequent installed launches are faster with a real persisted database. Migration-plan checks and Django initialization still have a cost; this change removes unnecessary migration-runner execution but does not claim to eliminate all startup overhead.
- [ ] Confirm workspace rendering, data preservation, process shutdown, and installed-app upgrade behavior in the Windows installer.

### Current limitations

- Startup timings are explicit presentation timings derived from the homepage animation's 3.5-second first phase. They still require visual review against the live homepage and installed WebView.
- No startup performance benchmark has yet been recorded for a clean first launch versus a subsequent launch.
- The shell remains a prototype. These changes do not implement the final desktop account model, packaged Python execution runtime, central account linking, or desktop-specific remote AI endpoints.


- Startup navigation is synchronized with the UI's intro-complete event; a 12-second fallback avoids an indefinite wait if the event is unavailable.


### CI update — 2027-01-01 (PR #58)

- Tauri workflow run [#65](https://github.com/Granzular/plottwist/actions/runs/53146318648): Django desktop-server tests passed; the frozen sidecar built successfully; the packaged-server smoke test passed for the workspace/About routes and static assets; Tauri icon generation passed. Rust validation and NSIS packaging were still running at the time of this update.
- Django test workflow [#1815](https://github.com/Granzular/plottwist/actions/runs/53146318622) completed with 265 of 266 tests passing. The remaining failure is the separate browser test `WorkspaceBrowserTests.test_workspace_selection_downloads_and_responsive_layout`: after toggling the native-transpiler checkbox, the form action did not contain `engine=native`. This workspace-engine browser failure is outside the desktop-startup changes and was not modified in this pass. It remains a separate merge blocker to diagnose.
- The workflow run was started before the later explicit `bundle.icon` path list was added to `tauri.conf.json`; the icon-generation step itself passed using the same Plottwist emblem source. The latest configuration still needs a current-head packaging check.


## 2027-01-01 — Synchronize startup reveal with animation progress

### Implemented

- Added a one-shot `plottwist:hero-morph-complete` DOM event to the homepage hero animation. It fires when the animation's elapsed time reaches the actual 3.5-second morph boundary, rather than when a separate startup-page timer reaches 3.5 seconds.
- The same animation source is used by the desktop startup page with only its canvas/container selectors adapted. The desktop copy was refreshed from the updated homepage source.
- The startup page now listens for the morph-complete event before revealing the Plottwist emblem. The background transition begins 1.7 seconds after that event; the startup status copy begins 3.3 seconds after it.
- Tauri navigation remains gated on the later intro-complete event, emitted after the status-copy fade. The existing 12-second fallback remains as protection against a missing UI event.
- Reduced-motion mode dispatches the morph-complete event immediately so the startup handoff cannot stall when the animation is intentionally paused.

### Verification

- [x] Confirmed the desktop animation file matches the homepage animation source after adapting only the two expected selectors.
- [x] Confirmed the emblem is no longer controlled by an independent 3.5-second timer.
- [x] Confirmed the event is emitted from the animation's elapsed-time phase boundary and in reduced-motion mode.
- [x] Confirmed the startup sequence still emits the Tauri intro-complete event after the status fade.
- [ ] Run the Windows Tauri build and Django workflow on this updated commit.
- [ ] Visually verify timing under normal load, CPU load, and reduced-motion settings in the installed Windows app.

### Scope

This corrects synchronization between the actual animation and the emblem/background/text sequence. It does not change the animation geometry, duration, ribbon behavior, startup content, workspace destination, or server startup lifecycle. The separate native-transpiler browser-test failure and Chromium CI environment failures remain open and are not altered by this fix.

## 2027-01-01 — Restore native-transpiler toggle isolation

### Implementation

- Restored `static/js/workspace-engine.js` as a dedicated page script and restored its template include.
- Removed the native-engine URL-toggle handler from the large CodeMirror/workspace bundle. The dedicated script retains the previous behavior: Groq remains the default, and enabling the checkbox adds `engine=native` to the run form action; disabling it removes the parameter.
- This reverses an unnecessary consolidation that left the browser test observing a checked checkbox without the corresponding form-action update. No translation backend behavior or workspace UI was changed.

### Verification status

- The previous current-head Django workflow reached 266 tests and failed only the native-transpiler browser assertion. The earlier Chromium startup and temporary-profile cleanup errors did not recur on that run.
- The fix is committed to this branch. A fresh CI run is required to verify the restored script and the current Tauri installer build.
- The Windows installed-app visual sequence, icon sharpness, persisted-data restart, and upgrade behavior still require manual Windows acceptance.

### Scope and direction

This is a narrowly scoped restoration of the established script boundary. Keep the native engine toggle independent from the CodeMirror editor bundle unless a future change demonstrates a need to consolidate them and includes browser coverage for the resulting event behavior.


## 2027-01-01 — Correct desktop startup branding and direct animation handoff

### Current implementation (supersedes the earlier emblem-based startup description)

- Removed the Plottwist emblem image from the startup page. The startup wordmark is plain lowercase text, not an SVG/raster logo or animated canvas element.
- Added a large, bold, static `plottwist` heading using the public website's Georgia / Times New Roman serif wordmark family, the existing accent colour, and a larger desktop heading size.
- The wordmark is a separate sibling of the animation viewport and the existing `.startup-copy` section. It is not part of the animation layer and has no opacity, transform, or position animation.
- Its vertical position is calculated from the existing startup-copy element's rendered top edge. This places it above the existing heading/content without inserting it into that section or changing the existing `.startup-copy` layout rules. Resize and content-size changes recalculate its position.
- Preserved the existing startup-copy markup, text, bottom positioning, width, typography, and reveal behavior.
- The animation viewport now fills the startup window from the first frame. The morph-complete handoff does not change the canvas dimensions, viewport position, scale, or geometry.
- At the 3.5-second morph boundary, the animation switches directly from the stronger initial stroke treatment to the quieter background treatment. No delayed second phase, canvas movement, scaling, or fade transition is used for the handoff.
- Increased initial line thickness and brightness while retaining the homepage animation's graph/ribbon geometry, easing, 3.5-second morph, and continuing ribbon rotation.
- The UI still emits `plottwist-startup-intro-complete` after the normal startup content is revealed. The Tauri navigation gate and Django sidecar lifecycle are not changed.

### Scope and decisions

- Changed only `desktop/prototypes/tauri/ui/index.html`, `desktop/prototypes/tauri/ui/hero-animation.js`, and this documentation entry.
- The homepage's `static/js/hero-animation.js` and hosted application styles were not modified.
- No change to sidecar launch, migration checks, readiness validation, persistent data paths, health checks, or the `/workspace/` destination.
- The older progress entry describing an emblem reveal followed by a delayed background transition is historical and is superseded by this section.

### Verification and limitations

- [x] Inspected the current branch versions of the startup HTML, desktop animation, homepage animation, website CSS, and desktop architecture documentation before editing.
- [x] Confirmed the existing startup-copy block and its CSS rules were retained.
- [x] Confirmed the startup wordmark is separate from both the animation canvas and startup-copy section.
- [x] Confirmed the animation viewport is full-window from initialization and has no CSS handoff transition.
- [x] Confirmed the desktop animation retains the homepage geometry and morph timing while applying a stronger initial stroke treatment.
- [x] Confirmed the reduced-motion path still dispatches the morph-complete event so the startup sequence cannot wait indefinitely for animation frames.
- [ ] Run the Tauri Windows workflow against the updated branch.
- [ ] Launch the rebuilt installed application on Windows 10/11 and verify wordmark placement, direct handoff, reduced-motion behavior, startup error state, and workspace navigation.
- [ ] Confirm the startup intro event still coordinates correctly with slow and fast Django readiness in the installed build.

The code has been updated on the feature branch, but no installed Windows WebView visual or interactive verification has been performed in this change. Do not mark desktop startup acceptance complete until the remaining checks pass.


## 2027-01-02 — Startup implementation follow-up

- Corrected the Rust startup-gate comment to describe the current morph handoff and normal content reveal. The previous comment still referred to the superseded emblem reveal.
- The startup UI keeps the plain-text static wordmark separate from both the canvas and the original startup-copy section. Its position is derived from the rendered startup-copy top edge, so error-state content growth and window resizing do not require changing the original copy layout.
- The animation viewport remains full-window from initialization. The handoff changes drawing treatment only; the canvas is not moved, resized, scaled, or faded.
- The native-transpiler form controller now synchronizes the form action on checkbox `click`, `input`, and `change` events while retaining Groq as the default. The click handler covers the activation path exercised by the native DevTools browser test; input/change remain for keyboard and assistive-technology interaction.
- Current-head CI runs for the Windows Tauri installer, Django tests, and parser proof of concept were started after the controller correction. Their results are pending; do not infer success from an in-progress run.
- The actual homepage animation source was inspected alongside the desktop adaptation. The desktop copy retains the homepage's 3.5-second easing and rotation progression, with a stronger initial stroke treatment and the existing subdued background values after handoff.
- No installed Windows WebView visual verification has been completed in this follow-up. The wordmark's computed placement, the complete startup sequence, reduced-motion behavior, startup errors, slow/fast server readiness, and workspace navigation remain part of installed-build acceptance.


## 2027-01-02 — First-run startup copy and optional data removal

### Implemented

- The startup status labels and visual presentation are unchanged.
- The `Starting Plottwist` state has no explanatory message.
- Before Django initialization begins, the sidecar checks whether the persistent `prototype.sqlite3` file exists. Only when it does not yet exist does the first-run launch emit `Initializing the local database.` under `Preparing local application`.
- Subsequent launches emit an empty message for `Preparing local application`; the existing migration-state check still runs, and the checking and ready messages remain unchanged. The status event is emitted at the same point in startup as before, so this copy change does not delay the startup sequence.
- The startup HTML's initial message is empty so it cannot briefly show stale first-run copy before the sidecar reports its state.
- Pinned the Tauri CLI to 2.11.4, whose NSIS uninstaller includes the standard, unchecked-by-default `Delete app data` checkbox.
- The NSIS post-uninstall hook maps that checkbox to the desktop sidecar's actual data directory, `%LOCALAPPDATA%\Plottwist\ShellPrototype`. Data is removed only when the user checks the option and the uninstaller is not running in update mode.
- The data-removal hook runs after the uninstaller's running-process check and normal uninstall operations. The installer's replace-existing route does not invoke the uninstall data-removal path.

### Decisions and scope

- No startup animation, canvas, logo/wordmark, layout, styling, transition, timing, or status label was changed.
- Normal uninstall preserves application data. Deletion is an explicit user choice on the uninstaller confirmation page.
- The uninstaller owns the data-removal decision. The installer continues to choose between replacing the current installation and invoking the uninstaller first.
- The persistent data location is unchanged.

### Verification and limitations

- Added unit coverage for the exact first-launch message and the empty subsequent-launch message, using the persistent SQLite database file as the launch-state signal.
- [ ] Run desktop-server unit tests and Rust tests.
- [ ] Run the Windows Tauri workflow and inspect the generated NSIS script to confirm the checkbox state is wired to the custom data path.
- [ ] On Windows, test a clean first launch, close/reopen, and confirm the database message appears only on first initialization while all other startup copy remains unchanged.
- [ ] Test normal uninstall with the checkbox clear and confirm the SQLite database, workspaces, artifacts, and logs remain.
- [ ] Test uninstall with the checkbox selected and confirm only the Plottwist sidecar data directory is removed.
- [ ] Test the installer's replace-existing path and confirm it preserves all application data.
- [ ] Test uninstall-first during installation, including both checkbox states.
- Native Windows installer/uninstaller interaction has not yet been executed in this environment. Do not treat the NSIS UI and filesystem behavior as accepted until those Windows tests pass.
