# Standalone generated Python and translation selector

## Scope

This work makes native-transpiler output independently executable with Python and the declared NumPy, SciPy, and Matplotlib dependencies. Generated source must not import Plottwist, its compatibility module, or the downloadable transpiler package.

It also retains the earlier workspace translation-method selector and shared figure-layout work.

## Architectural decisions

- `matlab_compat.py` remains the single source of truth for MATLAB-specific compatibility behaviour.
- Generated source uses direct Python/library calls where the translation is known to preserve behaviour.
- Remaining compatibility calls are resolved after code generation. Only referenced helper definitions, their transitive helper dependencies, and required module-level state are copied into the output.
- Helper extraction is AST-based. It does not import or execute the compatibility module.
- Copied helper names receive a private prefix selected against identifiers in the translated script. If the preferred prefix collides, it is changed until the copied names are unique.
- NumPy, SciPy signal, and Matplotlib aliases are selected against MATLAB identifiers before code generation. User variables named `np`, `signal`, `plt`, or a generated helper name do not shadow runtime dependencies.
- Imports are emitted only when the generated body or retained helper closure needs them. Helpers with their own local imports do not force unrelated module-level imports.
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

- Two-argument `plot` and `stem` calls to `plt.plot` and `plt.stem`, preserving the wrapper's NumPy squeeze behaviour. One-argument forms retain a small helper because MATLAB supplies the implicit 1-based x-axis.
- `title`, `xlabel`, and `ylabel` calls without property/value arguments to direct Matplotlib calls. Calls with supported property/value arguments retain compatibility helpers.
- `grid` states, including dynamic scalar states, to direct `plt.grid` calls.
- No-argument `figure` to `plt.figure()`; named-figure options retain a helper.
- `subplot` to direct `plt.subplot`.
- `xlim` to direct `plt.xlim` with the MATLAB limits vector unpacked.
- `close` calls to `plt.close`, with no-argument close retaining the behaviour of closing all figures.

Calls with MATLAB graphics property arguments remain compatibility helpers for now. This avoids losing MATLAB style/property parsing.

### Existing workspace work

- The workspace translation selector uses distinct selectable surfaces for Groq and the native Transpiler.
- Selected, hover, active, keyboard-focus, disabled, dark-theme, narrow-screen, and reduced-motion states are styled.
- The selector group label is “Translation method”; “Experimental” is secondary metadata.
- The compiled selector stylesheet is updated.
- The shared execution runner applies `figure.tight_layout()` immediately before capture.

## Current limitations

- The compatibility layer remains necessary for MATLAB-specific array construction/indexing, column-major linear indexing, row/column orientation, matrix operators, DSP output ordering and shape, random state, formatted output, and graphics operations without direct equivalents.
- Full N-D indexing, indexed growth/expansion, and trailing-singleton shape rules remain unsupported and are rejected by the indexing helpers rather than silently passed to NumPy.
- Plotting property/value support is bounded. `xline`, `zplane`, and some `fprintf` formats remain approximations rather than full MATLAB implementations.
- The generated file imports NumPy, SciPy signal, and Matplotlib only when the emitted body or retained helper closure requires them.
- The compatibility layer is deliberately small: forwarding helpers for `clear`, `clc`, `subplot`, `close`, `grid`, `xlim`, `index_range`, and `matlab_string` were removed. Their behaviour is emitted directly or folded into the remaining `string` implementation.
- This change removes Plottwist as a generated-source dependency; it does not claim universal MATLAB compatibility.

## Verification plan and status

Focused tests now cover:

- Conditional dependency imports and collision-safe dependency/helper names.
- Direct Matplotlib rewrites, bare `figure`, one-argument `plot`/`stem`, and supported property/value parsing.
- Recursive inclusion of DSP/indexing helper dependencies and module-level RNG state.
- MATLAB concatenation, single/multiple function outputs, indexing orientation, strict integer indices, assignment orientation/deletion, literals, contextual `end`, array conditions, function arity, `size`, `length`, `max`, Butterworth option order, and matrix operations.
- Rejection of Plottwist imports and unsupported N-D indexing.
- Execution of generated helper-based code through the isolated runner.

The repository connection in this work session does not provide a local project runtime. GitHub Actions is the execution environment for committed tests; GNU Octave/MATLAB parity remains unverified until the reference workflow completes.

## Next directions

1. Complete feature-branch CI and resolve transpiler-specific failures.
2. Run the bounded core-language and DSP fixtures against GNU Octave when that runtime is available.
3. Extend 2-D indexing, deletion, DSP options, and graphics properties only with explicit shape/arity contracts.
4. Re-audit the compatibility layer whenever a new function mapping is added; direct Python/library output remains the default.
