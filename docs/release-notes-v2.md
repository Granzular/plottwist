# Version 2 release notes

> **Release preparation draft — not a published release.** This document records the current Version 2 scope for review. Do not treat it as a release announcement until the release checklist is completed and a v2 tag/release is published.

## Overview

Version 2 consolidates the MATLAB-to-Python workspace and the browser-based DSP Labs practicals into one academic signal-processing tool.

## Workspace

- MATLAB source is submitted to the Groq translation service and returned as generated Python with translation warnings where applicable.
- Generated Python is validated and executed in a separate Python process using the installed scientific libraries.
- The workspace displays ordered Matplotlib figures, command output, warnings, and stage-specific errors.
- Users can download the original MATLAB source and generated Python, individual figures as PNG/PDF/DOCX, and selected figures as combined PDF/DOCX.
- Run results are temporary, session-owned artifacts with configured expiration. Separately, signed-in users can explicitly save workspaces containing MATLAB source, generated Python, and figure images.

## DSP Labs

Three browser-based practicals are available:

1. Continuous sine signal generation and amplitude gain.
2. Sampling and quantization, including quantization error and a single-tone Nyquist indicator.
3. Digital FIR low-pass filtering for generated sine or square inputs, with input/output plots and a magnitude frequency response.

Labs calculations run through a C/WebAssembly numerical engine in the browser. They are separate from Groq translation and Python execution.

## Workspace tour

The workspace tour has been refreshed to include the mobile More menu and DSP Labs. On mobile, the More menu exposes additional workspace actions, including Assistant and Labs.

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
- Browser verification status and remaining checks are recorded in [labs.md](labs.md) and the public website documentation.

## Release readiness record

- [x] Documentation consolidation merged into main; README, User Guide, About, Labs documentation, public website documentation, and this release note describe the current product scope.
- [x] Privacy Policy updated for account-backed saved workspaces, saved figures, persisted assistant conversations, and assistant requests sent to Groq.
- [x] Project metadata and uv lockfile version set to 2.0.0.
- [x] User-confirmed mobile workspace toolbar/More-menu verification completed.
- [x] Labs WebAssembly engine CI workflow passed.
- [ ] Django CI needs a fresh run on this branch. The previous recorded run had 9 browser tests fail because Chromium did not expose a DevTools port in the runner; the remaining tests passed. This was an environment/browser-startup failure, not a reported application assertion failure.
- [ ] Complete real-browser verification of public pages, all Labs experiments, and the workspace tour at desktop and mobile widths.
- [x] Production session and CSRF cookies now default to Secure whenever `DEBUG=False`; local HTTP development remains unchanged. A focused settings test covers production defaults, attempts to disable them, and local development behavior.
- [ ] Confirm the live deployment configuration and deployed release candidate.
- [ ] Create the v2.0.0 Git tag and publish the GitHub Release after the remaining verification is recorded.
