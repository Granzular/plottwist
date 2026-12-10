# Workspace UI: generated Python disclosure

## Feature

Generated Python is a read-only, secondary inspection surface. It remains available for copying and downloading, but does not compete with the editable MATLAB source for initial attention.

## Intended behaviour

- The disclosure is collapsed by default at every viewport width.
- Users can expand it to inspect the translated Python and collapse it again.
- Copy and download actions remain available inside the expanded disclosure.
- The MATLAB editor remains the primary editable workspace.
- The figures and command output retain their existing result presentation.

## Implementation

- `templates/core/results.html` uses the native `<details>` / `<summary>` disclosure. The `open` attribute is intentionally absent.
- `static/js/workspace.js` resets the disclosure to closed on the browser `pageshow` event. This covers page restoration where the browser may retain a previous disclosure state.
- `static/js/dist/workspace.js` contains the corresponding production asset update.
- No breakpoint-specific visibility rules or separate mobile/desktop interaction models are introduced.

## Scope and decisions

This is a focused workspace interaction correction. It does not change translation, execution, saved workspace data, generated code, export endpoints, or figure layout. Native disclosure semantics are retained rather than introducing custom state management.

## Progress and verification

- [x] Inspected the workspace template, result partial, source JavaScript, compiled JavaScript, workspace CSS, and UI design guidance.
- [x] Confirmed there is no desktop-only rule that intentionally opens the Python disclosure. The same native disclosure markup is used at mobile and desktop widths.
- [x] Added a page-restoration reset so the default collapsed state is re-applied consistently.
- [ ] Browser verification at desktop and mobile widths remains outstanding because an attached browser session was unavailable in this task.
- [ ] Run the project asset build and inspect the rendered disclosure in the local application before merging.

## Limitations

The page-restoration reset deliberately closes the disclosure when the page is shown again, including when returning through browser history. It does not prevent the user from expanding the code during the current page view.
