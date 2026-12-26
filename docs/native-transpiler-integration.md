# Selectable translation engines

**Branch:** `feat/miss-hit-parser-poc`  
**Status:** Experimental; integrated for local branch testing, not merged and not enabled in production.

## Scope

The workspace exposes a temporary engine selector beside the MATLAB source
editor. Each run uses one of two translation engines:

- **Groq** — the existing provider-backed translator. It remains the default.
- **Transpiler (Experimental)** — the bounded native engine using the MISS_HIT parser, Plottwist IR, semantic analysis and Python code generator. It is not a general MATLAB implementation and is not production-ready.

The selection is held in the current page only. It is not saved with a
workspace, written to the database, or remembered across page reloads.

## Execution path

Both engines converge on the existing workflow after translation:

`request -> engine selection -> translation -> Python validation/execution -> artifacts -> results/exports`

The experimental native engine returns the same translation result fields as Groq:
`success`, `python_code`, `warnings`, and `error`. It does not introduce
a second execution service, artifact format, or export path. The Groq
translation implementation and provider settings are unchanged.

The selected engine is sent as a query parameter on the existing run request.
Requests without an engine parameter continue to select Groq.

## Runtime and isolation

Generated native code imports the Plottwist MATLAB compatibility helpers from
`core.transpiler.matlab_compat`. The execution validator permits this exact
module path and continues to reject other `core.*` imports. The isolated
execution worker adds the application root to its import path so that the
trusted helper module can be imported; user code still runs in the existing
temporary child process with its time, output, figure and import restrictions.

## Dependency and licensing boundary

`miss-hit-core==0.9.44` is pinned in the development dependency group for
this branch. It is not added to the production dependency set. The package is
licensed under GPL-3-or-later, while Plottwist is MIT-licensed. This branch
keeps the parser development-only pending a deliberate licensing and
distribution review. A production release must not enable the native engine
unless its runtime dependency and licensing treatment have been decided.

For local branch testing, install the locked development dependencies with
`uv sync --locked`.

## Failure behaviour

- Native parsing, adaptation, semantic analysis or code generation failures
  return a translation-stage error and no Python source.
- Unsupported constructs fail closed; the native engine does not silently
  fall back to Groq.
- Selecting Groq never invokes MISS_HIT.
- Execution, artifact handling, result rendering and exports remain shared.

## Verification

The integration test exercises a minimal native MATLAB assignment through
the real workflow and isolated Python execution service. Additional tests
check unsupported syntax, the exact compatibility import allowlist, and
invalid engine selection. The MISS_HIT POC numerical/reference suite remains
a separate verification gate.

## Known limitations and next steps

- The native engine supports only the explicitly implemented MATLAB subset
  recorded in `docs/transpiler-correctness-stages.md`.
- The current selector is temporary page state, not a persisted preference.
- No automatic fallback or dual-run comparison is implemented.
- The existing test suite and new integration CI job must pass before local
  branch testing is treated as verified.
- After the user tests this branch, review failures and any merge conflicts
  separately. Do not merge this branch into `main` as part of this work.


## Experimental status and diagnostics

The workspace labels the native Transpiler as **Experimental**. Its supported
MATLAB subset is deliberately limited; unsupported constructs fail closed,
and the engine must not be treated as a general-purpose MATLAB replacement.

Successful semantic adaptations are not user-facing warnings. In particular,
the transpiler does not warn merely because it converts 1-based indexing,
preserves inclusive colon ranges, or routes MATLAB operators/functions through
compatibility helpers. Those are implementation details handled by code
generation and the compatibility runtime.

User-facing warnings are reserved for a detected behavioural difference,
compatibility limitation, or other condition that could affect the translated
result. Unsupported or ambiguous constructs remain translation errors. This
policy avoids presenting routine implementation commentary as a warning;
it does not imply that every MATLAB edge case is supported.
