# Native transpiler integration

**Status:** Experimental opt-in in the workspace. Groq remains the default translation engine.

## Workspace control

The MATLAB source header exposes one compact switch labelled **Native transpiler**.

- **Off (default):** the existing Groq translation path is used. The run request has no engine query parameter.
- **On:** the run request includes `engine=native`, selecting the native MATLAB-to-Python transpiler.
- The switch stays active for subsequent runs in the current page. It resets to off after a page reload or a new workspace page load.
- The selection is page-local. It is not saved with a workspace, written to the database, or remembered across sessions.
- There is no automatic fallback. If native translation cannot parse or support the source, the run reports a translation failure rather than silently switching to Groq.

The switch is intentionally a single opt-in control rather than a two-option engine selector. The experimental engine is an alternative path, not a second default workflow. No additional tooltip or help panel is required.

## Execution path

Both engines converge on the existing execution and result pipeline:

`workspace control -> run request -> translation -> Python validation/execution -> artifacts -> results/exports`

The native engine uses the MISS_HIT parser, Plottwist intermediate representation, semantic analysis and Python code generator. It returns the same translation result fields as Groq: `success`, `python_code`, `warnings` and `error`.

The selected engine is carried by the query parameter on the existing run request. Requests without an engine parameter continue to use Groq. Python execution, artifact storage, result rendering and exports remain shared.

Native output is made standalone before execution: only the required compatibility helper dependency closure is included in the generated Python. The isolated execution worker therefore does not need to import Plottwist's application modules or add the application root to its import path.

## Dependency and deployment boundary

`miss-hit-core==0.9.44` is pinned in the development dependency group, not the production dependency set. A deployment that installs production dependencies only will not have the native parser available; selecting the switch in that environment returns the native dependency-unavailable error.

The parser is licensed under GPL-3-or-later, while Plottwist is MIT-licensed. Its dependency and distribution treatment require a deliberate licensing review before the native engine is enabled as a production capability. Keep the native path experimental until that decision is made.

For local testing, install the locked development dependencies with `uv sync --locked`.

## Failure behaviour and limitations

- Native parsing, adaptation, semantic analysis or code generation failures return a translation-stage error and no Python source.
- Unsupported constructs fail closed; the native engine does not silently fall back to Groq.
- Selecting Groq does not invoke MISS_HIT.
- The native engine supports only the documented MATLAB subset; it is not a general MATLAB implementation.
- No automatic fallback, dual-run comparison or persisted engine preference is implemented.

Successful semantic adaptations are not user-facing warnings. Warnings are reserved for detected behavioural differences, compatibility limitations or other conditions that could affect the translated result. Unsupported or ambiguous constructs remain translation errors.

## UI change scope

This UI update replaces the two-option Groq/Transpiler selector with the compact **Native transpiler** switch. It preserves the existing source-header layout and typography, uses a bordered control surface and a clearly stateful switch track, and does not add header height, explanatory text, or a tooltip. The default request behaviour remains Groq; the backend engine contract is unchanged.

The browser regression check covers the default-off state, accessible switch semantics, compact dimensions, and the request URL when the switch is enabled and disabled.
