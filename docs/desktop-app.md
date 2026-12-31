# Plottwist Desktop Application

**Status:** Architecture and implementation foundation  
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

### Online-dependent capabilities

- AI assistant requests and other services that require Plottwist's central backend.
- An online Plottwist account authenticates those central requests. One online account may be associated with multiple local profiles.
- Loss of connectivity must not disable offline translation, execution, Labs, local workspaces, or exports.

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

These identities must not be conflated. A local profile must not require email verification or Google sign-in merely to be created or used offline. Local profiles are username-only. Creating or selecting a local profile requires no password, email address, email verification, or internet connection. Usernames identify local profiles; they are not credentials and must not be presented as proof of identity.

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
- Windows is the first target. macOS/Linux are deferred. Framework choice is not yet final.
- No Electron and no Android target.
- Desktop implementation is independent of the ongoing native transpiler expansion and later package extraction.

### Shell/framework selection

Candidates require a measured prototype before commitment:

- **Python + pywebview:** direct fit with the Python/Django runtime and a relatively small shell; native WebView availability and packaging behavior must be validated per target OS.
- **Tauri + system WebView:** small native shell and strong lifecycle integration, but requires a separately packaged Python runtime/sidecar and Rust build toolchain.
- **PySide6 + Qt WebEngine:** mature Python integration, but Qt/WebEngine distribution size is a significant risk against the download target.

Do not introduce multiple shells or commit to a framework based only on theoretical installer size. Compare a minimal window, WebView rendering, Django startup/readiness/shutdown, application-data paths, and clean installer size on the intended OS.

### Decisions still required

- First supported desktop operating system(s).
- Selected shell after the prototype comparison.
- Local username uniqueness/normalization, profile switching, rename, and deletion behavior.
- Secure central-account token storage and revocation behavior.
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
   - Implement explicit central-account linking/authentication and token storage.
   - Verify assistant behavior online, offline error handling, account switching, and profile isolation.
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
- Central Plottwist account remains optional and separate, used only for online services. A central account may be connected to multiple local profiles without merging their local data.
- Offline operation must remain independent of central-account connectivity.

- Confirmed repository: `Granzular/plottwist`.
- Confirmed default branch: `main`.
- Created isolated branch: `feat/desktop-app-foundation`.
- Inspected the root project configuration, Django settings, account/workspace models, execution view, package entry point, and project development guidance.
- Confirmed `src/plottwist/__init__.py` is a placeholder and the existing console entry point is not yet a desktop launcher.
- Confirmed hosted settings currently place SQLite and execution artifacts relative to the checkout; desktop mode requires a separate settings/data-path strategy.
- No desktop runtime, shell, replacement local account implementation, or installer has been implemented yet.
- Framework and initial target operating system remain open pending the first prototype comparison.
