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

The same brand icon is applied through the relevant Windows surfaces:

1. **Native window and taskbar:** the startup window receives the generated 128px PNG through Tauri's native window icon API.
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
- [ ] Confirm current-head Windows CI build succeeds with the new Tauri configuration.
- [ ] Inspect the produced executable's embedded icon and the installer/uninstaller icons.
- [ ] Install on Windows 10/11 and verify taskbar, window corner, Start Menu shortcut, installed executable, installer, and uninstaller all display the Plottwist emblem.
- [ ] Verify Windows icon cache behavior after upgrading over an existing prototype installation.

## Limitations and acceptance criteria

A successful source edit or CI build alone does not prove that Windows displays the correct icon on every surface. Final acceptance requires inspecting the actual built artifacts and running the installed application on Windows. Windows may cache old shortcut/taskbar icons; verify after a clean install and, separately, after an upgrade.

This change does not rename the internal Django sidecar, change the persistent data directory, alter the startup lifecycle, or modify hosted Plottwist identity. The existing `%LOCALAPPDATA%\\Plottwist\\ShellPrototype` data path is deliberately preserved so existing desktop prototype data is not stranded by the product rename.
