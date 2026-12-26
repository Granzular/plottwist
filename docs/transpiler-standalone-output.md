# Standalone generated Python and translation selector

## Scope

This work covers four related changes:

1. Generated native-transpiler Python must run outside Plottwist with Python and the declared NumPy, SciPy, and Matplotlib dependencies. It must not import `core`, `matlab_compat`, or the downloadable transpiler package.
2. Existing MATLAB compatibility behaviour must be preserved while compatibility calls are resolved into ordinary Python/NumPy/SciPy/Matplotlib expressions during translation post-processing.
3. Figures from both translation engines must receive the same final layout treatment before capture.
4. The workspace translation-method selector must clearly communicate that Groq and the native Transpiler are selectable methods, with the native method marked Experimental as secondary metadata.

## Architectural decisions

- Compatibility helpers are an implementation detail of the native translation pipeline, not a runtime dependency of generated Python.
- The existing helper implementations are the behavioural reference. The transformation must preserve their supported semantics rather than replace them with approximate string substitutions.
- The translation post-processing stage is the intended place to resolve native compatibility operations. It must validate the transformed Python and reject any remaining Plottwist-specific imports or helper references.
- The execution runner is a shared final rendering boundary. Figure layout is applied after submitted plotting commands and immediately before PNG capture so both translation engines receive consistent treatment.
- The application execution service must remain separate from the generated source. The execution runner must not need to make `core` importable merely to execute downloaded Python.

## Progress

### Implemented on this branch

- Native code generation now omits the Plottwist compatibility import when the emitted statements do not reference compatibility helpers. This makes helper-free native translations (for example, a scalar assignment) independent of the application package.
- Added an integration assertion that a helper-free native translation contains no Plottwist import or compatibility call and still completes through the shared execution pipeline.
- Redesigned the workspace method selector as two distinct selectable surfaces.
- Added a clear selected state, hover, active, keyboard-focus, disabled, dark-theme, narrow-screen, and reduced-motion styling.
- Changed the method group label to “Translation method”.
- Made “Experimental” a smaller amber secondary label without an icon.
- Updated the workspace's compiled selector stylesheet.
- Added a shared `figure.tight_layout()` call immediately before figure capture in the execution runner.

### Remaining

- Replace native code-generation references to `_mt` with a post-processing transformation that emits equivalent native Python expressions.
- Cover every currently generated compatibility operation, including MATLAB colon/range behaviour, 1-based and column-major indexing, contextual `end`, matrix operations, MATLAB vector orientation, DSP helper mappings, and plotting wrappers.
- Remove the execution runner's compatibility-only `sys.path` injection once no generated source imports the application package.
- Add tests that assert generated native code contains no Plottwist imports or helper calls and executes in an isolated environment with only the declared scientific dependencies.
- Add regression tests comparing the emitted expressions with the existing compatibility helper behaviour across supported scalar, vector, matrix, and plotting cases.
- Run the Django test suite and browser checks at desktop and mobile widths; inspect the actual rendered selector and figure output.

## Limitations and verification status

The selector and figure-capture changes have been committed to this feature branch, but have not been run in a local checkout or visually verified in a browser in this work session. The repository connection supports source inspection and GitHub commits, but this session does not currently have a working local checkout/runtime for executing the project's tests.

The central standalone-output requirement is **not complete** until the compatibility transformation, isolated execution tests, and removal of the execution runner's compatibility import path are implemented. Do not describe generated native Python as standalone before those checks pass.

## Next direction

Implement the compatibility transformation against the existing helper semantics, starting with the generated call inventory in `core/transpiler/codegen.py` and the behavioural definitions in `core/transpiler/matlab_compat.py`. Keep the transformation AST-based and conservative. Reject unsupported or ambiguous rewrites rather than silently changing MATLAB behaviour. Once the transformation is covered by regression tests, remove the runtime compatibility import path and verify the downloaded source in an environment where Plottwist is unavailable.
