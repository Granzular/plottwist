# Version 2 release notes

> **Release preparation draft — not a published release.** This document records the current Version 2 scope for review. Do not treat it as a release announcement until the release checklist is completed and a v2 tag/release is published.

## Overview

Version 2 consolidates the MATLAB-to-Python workspace and the browser-based DSP Labs practicals into one academic signal-processing tool.

## Workspace

- MATLAB source is submitted to the Groq translation service and returned as generated Python with translation warnings where applicable.
- Generated Python is validated and executed in a separate Python process using the installed scientific libraries.
- The workspace displays ordered Matplotlib figures, command output, warnings, and stage-specific errors.
- Users can download the original MATLAB source and generated Python, individual figures as PNG/PDF/DOCX, and selected figures as combined PDF/DOCX.
- Results are temporary, session-owned artifacts with configured expiration; this is not persistent saved-plot history.

## DSP Labs

Three browser-based practicals are available:

1. Continuous sine signal generation and amplitude gain.
2. Sampling and quantization, including quantization error and a single-tone Nyquist indicator.
3. Digital FIR low-pass filtering for generated sine or square inputs, with input/output plots and a magnitude frequency response.

Labs calculations run through a C/WebAssembly numerical engine in the browser. They are separate from Groq translation and Python execution.

## Workspace tour

The workspace tour has been refreshed to include the mobile More menu and DSP Labs. On mobile, the More menu exposes additional workspace actions, including Assistant and Labs.

## Known limitations

- MATLAB compatibility is limited to the translator's instructed numerical and elementary DSP scope; generated code and numerical meaning require review.
- Python execution safeguards are not a complete operating-system sandbox.
- Labs are numerical teaching simulations, not hardware acquisition, ADC hardware, audio playback, or audio-processing tools.
- Experiment 03 uses centred batch convolution with future samples from its rolling buffer; it is not a causal streaming audio filter.
- Workspace execution artifacts expire and are not persistent saved workspaces or plot history.
- Final DOCX pagination can vary by word processor.
- Browser verification status and remaining checks are recorded in [labs.md](labs.md) and the public website documentation.

## Before publication

- [ ] Complete the documentation and implementation audit against the release candidate.
- [ ] Run the Django checks, full test suite, DSP build/tests, and static asset checks.
- [ ] Verify the public pages, workspace, Labs experiments, and tour at desktop and mobile widths in a real browser.
- [ ] Confirm deployment configuration and public privacy/terms statements.
- [ ] Publish the v2 tag and GitHub Release only after the above checks are recorded.
