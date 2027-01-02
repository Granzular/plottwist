!macro NSIS_HOOK_PREINSTALL
  ; WebView2 is a platform prerequisite. Do not silently download it or ship
  ; the large fixed runtime inside this prototype installer.
  SetRegView 64
  ClearErrors
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  StrCmp $0 "" check_user_runtime
  StrCmp $0 "0.0.0.0" check_user_runtime
  Goto webview2_check_complete

check_user_runtime:
  ClearErrors
  ReadRegStr $0 HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  StrCmp $0 "" webview2_missing
  StrCmp $0 "0.0.0.0" webview2_missing
  Goto webview2_check_complete

webview2_missing:
  MessageBox MB_ICONSTOP|MB_OK "Microsoft Edge WebView2 Runtime is required to install Plottwist. Install the Evergreen Standalone Runtime from https://developer.microsoft.com/microsoft-edge/webview2/ and run this installer again."
  Abort

webview2_check_complete:
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  ; Tauri's uninstaller confirmation page records the user's "Delete app data"
  ; checkbox in this state. Preserve the local database and user files by default.
  ; The update flag protects data during Tauri's non-interactive update path.
  ${If} $DeleteAppDataCheckboxState = 1
  ${AndIf} $UpdateMode <> 1
    SetShellVarContext current
    RMDir /r "$LOCALAPPDATA\\Plottwist\\ShellPrototype"
  ${EndIf}
!macroend
