# Standalone generated Python and translation selector

## Scope

This work makes native-transpiler output independently executable with Python and the declared NumPy, SciPy, and Matplotlib dependencies. Generated source must not import Plottwist, its compatibility module, or the downloadable transpiler package.

It also retains the earlier workspace translation-method selector and shared figure-layout work.

## Architectural decisions

- `matlab_compat.py` remains the single source of truth for MATLAB-specific compatibility behaviour.
- Generated source uses direct Python/library calls where the translation is known to preserve behaviour.
- Remaining compatibility calls are resolved after code generation. Only referenced helper definitions, their transitive helper dependencies, and required module-level state are copied into the output.
- Helper extraction is AST-based. It does not import or execute the compatibility module.
- Copied helper names receive a private prefix to avoid collisions with names in the translated script.
- The final source is parsed and compiled before it is returned. Unresolved compatibility references and Plottwist imports are rejected.
- The execution runner must remain independent of the application import path.

## Implemented

### Standalone generation

- Added `core/transpiler/standalone.py` as the post-generation source assembler and dependency resolver.
- Added recursive helper dependency collection from `matlab_compat.py`.
- Included module-level state dependencies, currently including the shared random generator used by `rng` and `randn`.
- Added helper-name prefixing and final syntax/import validation.
- Removed the generated-code import of `core.transpiler.matlab_compat`.
- Removed the execution validator's exception for `core.transpiler`.
- Removed the execution runner's application-root `sys.path` injection.

### Direct Matplotlib mappings

The post-processor currently rewrites these simple wrapper calls:

- Two-argument `plot` and `stem` calls to `plt.plot` and `plt.stem`, preserving the wrapper's NumPy squeeze behaviour.
- `title`, `xlabel`, and `ylabel` to Matplotlib calls with string conversion.
- Literal `grid('on')` and `grid('off')` states to `plt.grid(True/False)`.
- No-argument `figure` to `plt.figure()`.
- `close` calls to `plt.close`, with no-argument close retaining the compatibility behaviour of closing all figures.

Calls with MATLAB graphics property arguments remain compatibility helpers for now. This avoids losing MATLAB style/property parsing.

### Existing workspace work

- The workspace translation selector uses distinct selectable surfaces for Groq and the native Transpiler.
- Selected, hover, active, keyboard-focus, disabled, dark-theme, narrow-screen, and reduced-motion states are styled.
- The selector group label is “Translation method”; “Experimental” is secondary metadata.
- The compiled selector stylesheet is updated.
- The shared execution runner applies `figure.tight_layout()` immediately before capture.

## Current limitations

- DSP operations, MATLAB indexing, colon/range handling, matrix semantics, vector orientation, and plotting calls with additional MATLAB properties still use compatibility helper definitions.
- The generated file currently imports NumPy and SciPy's `signal` module unconditionally. This is valid with the declared dependencies, although import minimization can be considered separately.
- Direct plotting rewrites intentionally cover only call forms whose argument and behaviour mapping is established.
- This change removes Plottwist as a generated-source dependency; it does not claim that every MATLAB compatibility operation has been replaced by a native library equivalent.

## Verification plan and status

Integration tests now cover:

- Helper-free native translation through the shared execution pipeline.
- Direct plotting rewrites and the expected Matplotlib calls.
- Recursive inclusion of the FFT helper dependency.
- Inclusion of module-level random-generator state.
- Rejection of Plottwist imports by the execution validator.
- Execution of generated helper-based code through the isolated runner, which no longer adds the application root to `sys.path`.

The repository connection in this work session does not provide a local project runtime. GitHub Actions must therefore verify the committed tests. Browser verification of the workspace selector is a separate outstanding check.

## Next directions

1. Run the feature-branch CI and fix any test or integration failures.
2. Expand direct library mappings only when they preserve the compatibility helper's documented semantics.
3. Add focused regression cases for helper dependency closure across indexing, matrix operations, DSP, graphics properties, and module-level state.
4. Consider conditional import minimization after the output and behaviour tests are stable.
