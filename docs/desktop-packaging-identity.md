# Plottwist Desktop Packaging Identity

**Working branch:** `feat/desktop-app-foundation`  
**Scope:** Windows desktop application identity and icon propagation.

## Product and executable names

- Product/display name: **Plottwist**.
- Main Windows application executable: **`plottwist.exe`**.
- NSIS installer name is generated from the product name and version (for example, `Plottwist_0.1.0_x64-setup.exe`).
- `plottwist-server.exe` is the bundled Django sidecar process. It is an internal runtime component, not the desktop application executable.
- The former `Plottwist Shell Prototype` product name and `plottwist-shell-prototype` package name were prototype labels and are not appropriate for the user-facing application.

## Icon implementation

The existing Plottwist emblem in `desktop/prototypes/tauri/icon.svg` remains the single source for generated desktop icon assets. The build generates the Tauri icon set before packaging.

The same brand icon is configured through the relevant Windows surfaces:

1. **Native window and taskbar:** the startup window loads the Windows application icon resource embedded by Tauri from the generated icon set, then applies it through the native window icon API. This uses the same resource as the executable's own application icon.
2. **Application executable and installed shortcut:** Tauri's `bundle.icon` list embeds the generated icon resources in the Windows application binary; the installed shortcut uses the application executable's icon.
3. **NSIS installer:** `installerIcon` explicitly points to the generated `icons/icon.ico`.
4. **Uninstaller:** `uninstallerIcon` explicitly points to the same generated ICO.

The `npm run build` script generates icons before invoking the Tauri NSIS build, so a clean local build does not depend on generated icon files being present in the checkout. CI also retains its explicit icon-generation step before Rust tests and packaging.

## Implementation progress

- [x] Replace prototype product name with `Plottwist`.
- [x] Replace prototype bundle identifier with `com.plottwist.desktop`.
- [x] Rename the Rust package/binary target to `plottwist`, producing `plottwist.exe`.
- [x] Apply the generated brand icon to the native window/taskbar.
- [x] Configure NSIS installer and uninstaller icons explicitly.
- [x] Generate icon assets as part of the normal build command.
- [x] Current-head Windows CI build succeeds, including icon generation, Rust compilation/tests, and NSIS installer packaging.
- [x] Confirmed the build produces `plottwist.exe` and `Plottwist_0.1.0_x64-setup.exe`; Tauri compiled the application with the generated icon resource and NSIS accepted the explicit installer/uninstaller icon paths. Binary-level icon extraction and visual inspection remain pending.
- [ ] Install on Windows 10/11 and visually verify taskbar, window corner, Start Menu shortcut, installed executable, installer, and uninstaller all display the Plottwist emblem.
- [ ] Verify Windows icon cache behavior after upgrading over an existing prototype installation.

## Limitations and acceptance criteria

A successful source edit or CI build alone does not prove that Windows displays the correct icon on every surface. Final acceptance requires inspecting the actual built artifacts and running the installed application on Windows. Windows may cache old shortcut/taskbar icons; verify after a clean install and, separately, after an upgrade.

This change does not rename the internal Django sidecar, change the persistent data directory, alter the startup lifecycle, or modify hosted Plottwist identity. The existing `%LOCALAPPDATA%\\Plottwist\\ShellPrototype` data path is deliberately preserved so existing desktop prototype data is not stranded by the product rename.
