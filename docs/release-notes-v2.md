# Plottwist 2.0.1 — Patch release notes

> **Release preparation draft.** This is the proposed release title and content for the next patch after the already-published `v2.0.0`. Do not publish this document as a release announcement until PR #48 is merged, the deployment is checked, and the `v2.0.1` tag/release is created.

## Release summary

Plottwist 2.0.1 is a maintenance and security patch for the existing Version 2 application. It does not introduce a new user-facing capability.

## Changes

- **Secure production cookies:** Session and CSRF cookies now default to Secure whenever `DEBUG=False`. The `DJANGO_SECURE_COOKIES` setting remains available to opt into Secure cookies during local HTTPS development; it cannot weaken production defaults.
- **Google OAuth configuration alignment:** The application reads `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET`. The example environment file now uses those same names. Google sign-in remains conditional on both values being configured by the deployment. This corrects configuration alignment for an existing integration; it is not a newly implemented authentication feature.
- **Verification maintenance:** Updated assertions that had drifted from the current assistant instructions, account-page width, DSP Labs wording, and workspace control visibility. These changes retain the intended behavioural checks rather than removing them.
- **Documentation:** Updated release-readiness records and clarified the boundary between source-level Python execution safeguards and full OS-level isolation.

## Existing Version 2 capabilities

### Workspace

- MATLAB source is submitted to the Groq translation service and returned as generated Python with translation warnings where applicable.
- Generated Python is validated and executed in a separate Python process using the installed scientific libraries.
- The workspace displays ordered Matplotlib figures, command output, warnings, and stage-specific errors.
- Users can download the original MATLAB source and generated Python, individual figures as PNG/PDF/DOCX, and selected figures as combined PDF/DOCX.
- Run results are temporary, session-owned artifacts with configured expiration. Signed-in users can explicitly save workspaces containing MATLAB source, generated Python, and figure images.

### DSP Labs

Three browser-based practicals are available:

1. Continuous sine signal generation and amplitude gain.
2. Sampling and quantization, including quantization error and a single-tone Nyquist indicator.
3. Digital FIR low-pass filtering for generated sine or square inputs, with input/output plots and a magnitude frequency response.

Labs calculations run through a C/WebAssembly numerical engine in the browser. They are separate from Groq translation and Python execution.

### Saved workspaces and assistant

- Signed-in users can save and reopen named workspaces containing MATLAB source, generated Python, and saved figures.
- Each saved workspace owns one persisted assistant conversation. History is scoped to the signed-in account; conversations from other workspaces are available for reading, not for running against the currently loaded workspace.
- Assistant questions and recent conversation context are sent to Groq. The workspace editor source and saved figures are not attached automatically.

## Known limitations

- MATLAB compatibility is limited to the translator's instructed numerical and elementary DSP scope; generated code and numerical meaning require review.
- Python execution has source validation, a restricted child-process environment, bounded input/output/artifacts, and a wall-time timeout, but it is not an operating-system sandbox. Stronger OS-level isolation is deferred to the proper hosting migration and must be revisited there.
- Labs are numerical teaching simulations, not hardware acquisition, ADC hardware, audio playback, or audio-processing tools.
- Experiment 03 uses centred batch convolution with future samples from its rolling buffer; it is not a causal streaming audio filter.
- Temporary run artifacts expire. Explicitly saved workspaces and their assistant conversations persist in the configured database until deleted.
- Final DOCX pagination can vary by word processor.
- Live provider quality, hosting controls, and third-party retention practices are not established by local automated tests.

## Release readiness

### Repository work

- [x] Finalisation work is isolated on `release/v2-finalization` in [PR #48](https://github.com/Granzular/plottwist/pull/48).
- [x] Production session and CSRF cookies default to Secure whenever `DEBUG=False`; focused settings tests are included.
- [x] Google OAuth environment-variable names are consistent between settings and `.env.example`. Availability remains deployment-configuration dependent.
- [x] Source-level Python execution safeguards and their limits are documented. Complete OS-level isolation remains a hosting-migration task, not a source-only V2 change.
- [x] README, User Guide, About, Privacy Policy, Labs documentation, public website documentation, and this release note have been reviewed against the current product scope.
- [x] The project owner verified the mobile workspace-tour correction.
- [x] Labs WebAssembly engine CI workflow has passed.
- [x] Project version and lockfile are set to `2.0.1`.

### Automated verification

- [ ] Re-run the Django GitHub Actions workflow after correcting the six test failures observed in run [51824292966](https://github.com/Granzular/plottwist/actions/runs/51824292966).
- [ ] Confirm the full workflow passes; record any remaining failures without weakening or skipping meaningful tests.
- [ ] CI browser tests are automated checks, but they do not replace the project owner's production review across their normal devices and browser setup.

### Owner-side production review

These checks are separate from code completion and can be performed when the project owner has a suitable computer/browser setup.

- [ ] Review the deployed production website and workspace on available devices.
- [ ] Exercise key production flows, including public navigation, sign-in (including Google when configured), workspace access, assistant availability, and Labs entry points.
- [ ] Record production-only issues separately as maintenance items unless they block the patch release.

### Merge and publication

- [ ] Review and merge PR #48 after automated verification.
- [ ] Confirm the production deployment has the intended configuration, including `DEBUG=False`, HTTPS/proxy handling, CSRF trusted origins, and Secure session/CSRF cookies.
- [ ] Confirm the deployed release candidate.
- [ ] Create the `v2.0.1` Git tag on the final merged commit and publish the GitHub Release.

The existing `v2.0.0` tag and release remain unchanged.

## Release policy

Feature development is paused for this milestone. Do not add new features as part of release closure. Any newly discovered defect should be assessed as either a release blocker or a separately tracked maintenance item. Stronger OS-level execution isolation remains deferred to the hosting migration.
