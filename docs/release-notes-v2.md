# Version 2 release notes

> **Release preparation draft — not a published release.** This document records the Version 2 scope and release state. It must not be treated as a release announcement until the remaining release gates are completed and the v2 tag/release is published.

## Overview

Version 2 consolidates the MATLAB-to-Python workspace and browser-based DSP Labs practicals into one academic signal-processing tool.

## Workspace

- MATLAB source is submitted to the Groq translation service and returned as generated Python with translation warnings where applicable.
- Generated Python is validated and executed in a separate Python process using the installed scientific libraries.
- The workspace displays ordered Matplotlib figures, command output, warnings, and stage-specific errors.
- Users can download the original MATLAB source and generated Python, individual figures as PNG/PDF/DOCX, and selected figures as combined PDF/DOCX.
- Run results are temporary, session-owned artifacts with configured expiration. Signed-in users can explicitly save workspaces containing MATLAB source, generated Python, and figure images.

## DSP Labs

Three browser-based practicals are available:

1. Continuous sine signal generation and amplitude gain.
2. Sampling and quantization, including quantization error and a single-tone Nyquist indicator.
3. Digital FIR low-pass filtering for generated sine or square inputs, with input/output plots and a magnitude frequency response.

Labs calculations run through a C/WebAssembly numerical engine in the browser. They are separate from Groq translation and Python execution.

## Workspace tour

The workspace tour includes the mobile More menu and DSP Labs. On mobile, the More menu exposes additional workspace actions, including Assistant and Labs. The project owner has verified the mobile workspace-tour correction.

## Saved workspaces and assistant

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

## Release readiness record

### Code and documentation changes

- [x] V2 code changes for this finalisation pass are isolated on `release/v2-finalization` and collected in [PR #48](https://github.com/Granzular/plottwist/pull/48).
- [x] Production session and CSRF cookies default to Secure whenever `DEBUG=False`; the local HTTP development default is preserved. Focused settings tests were added.
- [x] Source-level Python execution safeguards and their limits are documented. Complete OS-level isolation remains a hosting-migration task, not a source-only V2 change.
- [x] README, User Guide, About, Privacy Policy, Labs documentation, public website documentation, and this release note have been reviewed against the current product scope. The finalisation changes to release notes and verification records are included in the branch.
- [x] The project owner verified the mobile workspace-tour correction.
- [x] Labs WebAssembly engine CI workflow has passed.

### Automated verification

- [ ] Resolve the latest Django GitHub Actions failure on PR #48. The workflow completed its setup and asset-build steps but failed in the Django test-suite step. The failure has not yet been diagnosed; do not describe it as an environment-only failure without examining the test output.
- [ ] Re-run the Django workflow and record a passing result.
- [ ] Browser tests are excluded from the current Django CI command. A passing CI run therefore does not establish full browser visual/interaction coverage.

### Owner-side process verification

These checks require the project owner's normal production/browser review. They are separate from code changes and do not require installing the full local development dependency set.

- [ ] Review the deployed production website and workspace on available devices.
- [ ] Exercise the key production flows that can be reached from the deployed service, including public navigation, sign-in, workspace access, assistant availability, and Labs entry points.
- [ ] Record any production-only issues separately as maintenance items unless they block the V2 release.

The project owner may complete these checks when a suitable computer/browser setup is available. The current lack of a local development environment is not evidence that the implementation is incomplete.

### Deployment and publication

- [ ] Merge PR #48 after automated verification and review.
- [ ] Confirm the production deployment has the intended configuration, including `DEBUG=False`, HTTPS/proxy handling, CSRF trusted origins, and Secure session/CSRF cookies.
- [ ] Confirm the deployed release candidate.
- [ ] Create the `v2.0.0` Git tag and publish the GitHub Release only after the release gates above are recorded.

## Release policy

Feature development is paused for this milestone. Do not add new features as part of release closure. Any newly discovered defect should be assessed as either a V2 release blocker or a separately tracked maintenance item. Stronger OS-level execution isolation remains deferred to the hosting migration.
