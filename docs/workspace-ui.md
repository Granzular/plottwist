# Workspace UI: full-width MATLAB editor and generated Python disclosure

## Feature

The MATLAB source editor is the primary workspace. Generated Python is a secondary, read-only inspection surface. It remains available for copying and downloading without taking a desktop grid column away from the MATLAB editor.

## Intended behaviour

- The workspace uses one vertical content flow at both mobile and desktop widths.
- The MATLAB editor occupies the full available workspace width.
- Generated Python appears directly below the MATLAB editor as a full-width native disclosure, collapsed by default.
- Users can expand the disclosure to inspect translated Python and collapse it again.
- Copy and download actions remain available inside the expanded disclosure.
- Figures and the command window follow the Python panel in their existing result order.
- Figure thumbnails retain their own two-column layout at larger viewports; this is independent of the main workspace flow.

## Implementation

- `templates/core/workspace.html` no longer applies the desktop `lg:grid-cols-2` layout to the workspace grid. The form and the result partial therefore flow as full-width, vertically stacked grid items at every viewport width.
- `templates/core/results.html` keeps the Python panel ahead of Figures and the Command window. The obsolete `lg:col-span-2` classes on Figures and the Command window are removed because the parent workspace no longer has two columns.
- The Python panel uses the native `<details>` / `<summary>` disclosure. The `open` attribute is intentionally absent.
- `static/js/workspace.js` resets the disclosure to closed on the browser `pageshow` event. This covers page restoration where the browser may retain a previous disclosure state.
- After asynchronous result insertion, `static/js/workspace.js` explicitly sets the newly rendered Python disclosure to `open = false`.
- `static/js/dist/workspace.js` contains the corresponding production asset updates.

## Scope and decisions

This is a layout correction, not merely a disclosure-state correction. The former desktop two-column grid caused the MATLAB form and Generated Python panel to occupy separate columns. Collapsing the Python code hid its contents but left its panel in the second column, reducing the editor width.

The single-column parent grid resolves that structural cause. No custom CSS layout, breakpoint-specific visibility rules, or separate mobile/desktop interaction models are needed. The figure gallery's internal responsive grid is unchanged.

The change does not alter translation, execution, saved workspace data, generated code, copy/download endpoints, or figure rendering.

## Progress

- [x] Inspected the workspace template and result partial.
- [x] Identified the desktop two-column parent grid as the cause of the reduced MATLAB editor width.
- [x] Changed the workspace to a single-column flow at all viewport widths.
- [x] Removed obsolete result-column spans.
- [x] Kept Generated Python collapsed by default, including after asynchronous result replacement.
- [x] Updated this document to describe the actual layout and implementation.
- [ ] Browser verification at desktop and mobile widths remains outstanding because an attached browser session is unavailable.
- [ ] Run the project's asset/build checks and inspect the rendered workspace locally before merging.

## Limitations and verification

The template and source changes have not been visually verified in a live browser in this task. The figure gallery still uses two columns on larger screens by design. The Python disclosure remains visible as a collapsed full-width summary row; it is not removed from the page.

The earlier page-restoration reset deliberately closes the disclosure when the page is shown again, including when returning through browser history. The asynchronous reset closes it after each new result fragment is inserted. Deployment must include the updated template and compiled workspace JavaScript asset for the complete behaviour to be present in production.


## Save Workspace dialog: mobile visibility

### Feature and scope

The Save Workspace dialog is shared across desktop and mobile. Mobile opens it from the toolbar's More actions menu; desktop opens it from the visible Save control. Saving, restoring, authentication, and dialog content remain unchanged.

### Diagnosis and decision

The dialog was nested inside `.workspace-save-action`. The mobile toolbar stylesheet sets that entire wrapper to `display: none`, which also removes every descendant from layout and painting. Toggling the dialog's `hidden` attribute therefore could not make it visible on small screens.

Move the dialog outside the mobile-hidden toolbar wrapper while keeping the Save trigger in the toolbar. Update the dialog's keyboard and backdrop event listeners to listen on the dialog panel itself rather than its former wrapper.

### Verification

- Add a browser regression covering the mobile More → Save workspace action.
- Assert that the dialog panel and dialog have non-zero rendered dimensions at a 360px viewport.
- Preserve existing Escape handling, focus trapping, close behaviour, saved-workspace loading, and desktop trigger behaviour.
- Live browser execution and visual inspection remain required before merge.


## Separate Save and Open Workspace actions

### Feature and scope

Saving the current workspace and restoring a saved workspace are separate user actions with separate entry points and dialogs.

- **Save** opens a dialog containing the workspace name and save action only.
- **Open** opens a dialog containing the saved-workspace list and restore actions.
- Both actions are available as explicit toolbar controls on desktop and as separate entries in the mobile More menu.
- Both actions require authentication and use the existing workspace save/list/detail endpoints.

### Implementation decisions

- The saved-workspace list was removed from the Save dialog and placed in a dedicated Open dialog.
- The existing restore pipeline remains responsible for updating MATLAB source, generated Python, figures, workspace identity, and execution state.
- The Open dialog has independent open/close state, focus handling, Escape/backdrop dismissal, and list loading.
- The mobile action menu dispatches Save and Open to their respective toolbar triggers; it no longer treats Save as the way to discover saved workspaces.
- No API or persisted workspace schema changes are required.

### Progress and verification

- [x] Inspected the existing combined dialog, restore flow, authentication gate, and responsive toolbar.
- [x] Added distinct desktop Save and Open controls.
- [x] Added distinct mobile Save and Open menu actions.
- [x] Split the save form and saved-workspace list into separate dialogs.
- [x] Kept the existing restore implementation and API endpoints.
- [x] Added mobile browser regression coverage for both dialogs.
- [ ] Run the browser regression and inspect both dialogs at desktop and mobile widths.
- [ ] Verify keyboard focus, Escape/backdrop close, authentication handling, and successful restore in a live browser.


## Editor-local Clear action

### Feature and scope

Clear is an editor operation, not a top-level workspace action. The control sits in the MATLAB source toolbar immediately after the Native transpiler toggle and before Copy. It is icon-only and smaller than the adjacent text actions.

### Implementation decisions

- The Clear control uses the existing trash icon, an accessible name, and a tooltip; no visible text label is rendered.
- Clear is removed from the desktop workspace action toolbar and the mobile More menu.
- The existing source-clearing handler, editor focus restoration, copy-state update, and running-state disablement are retained.
- No workspace persistence, execution, or API behaviour changes.

### Progress and verification

- [x] Moved Clear into the editor toolbar after the transpiler toggle and before Copy.
- [x] Replaced the visible label with a compact icon-only control.
- [x] Removed Clear from top-level desktop and mobile workspace actions.
- [x] Added browser regression assertions for order, accessible name, compact dimensions, and absence from the mobile menu.
- [ ] Run the existing browser regression; the JavaScript behaviour is unchanged, so no JavaScript bundle rebuild is required.
- [ ] Inspect the control visually at desktop and mobile widths.


## Borderless top-level workspace actions

### Feature and scope

The visible top-level workspace action controls (Save, Open, Help, Assistant, Labs, and More) no longer have an outlined border. Save already used a borderless treatment; the other toolbar actions now use the same baseline. Their existing spacing, labels, icons, focus outlines, and subtle hover background remain intact. The Run action is intentionally unchanged.

### Decision

This is a visual treatment adjustment to assess a lighter toolbar. It does not change action placement, responsive visibility, or interaction behaviour.

### Progress and verification

- [x] Removed the resting border from top-level workspace action buttons.
- [x] Kept the hover background and keyboard focus indicator.
- [x] Left the Run button and editor controls unchanged.
- [ ] Inspect the borderless toolbar at desktop and mobile widths; live visual verification remains outstanding.


## Borderless website header icon controls

### Feature and scope

The theme-mode and hamburger menu controls in the global website header no longer have a resting border. Their 40px hit areas, icon sizing, hover background, and keyboard focus outlines remain unchanged. The header divider and sign-in/sign-out controls are not affected.

### Implementation decision

Updated both the Tailwind input stylesheet and the checked-in compiled stylesheet so development builds and the deployed static asset use the same treatment. No template or JavaScript changes are needed.

### Progress and verification

- [x] Removed the border from `.site-theme-toggle` and `.site-menu-toggle`.
- [x] Preserved hover feedback and visible keyboard focus.
- [x] Updated source and compiled CSS.
- [ ] Inspect desktop and mobile header rendering in a live browser; visual verification remains outstanding.
