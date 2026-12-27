# Native Transpiler Correction Work

## Purpose and scope

This work applies the verified findings in `docs/transpiler-audit-report.md` to the native MATLAB-to-Python translation path. It is a correctness and simplification pass, not a transpiler rewrite.

Implementation branch: `fix/native-transpiler-semantic-corrections`

Base branch: `fix/standalone-python-output-and-engine-selector`

The work is limited to parsing/IR diagnostics, semantic analysis, Python code generation, MATLAB compatibility semantics, standalone generation, and focused regression coverage. It does not change the LLM engine, UI, Labs, authentication, deployment, execution-validator policy, or unrelated test/CI infrastructure. Benchmark 5 is not part of the repository or this task.

## Implemented corrections

| Audit finding | Status | Implementation |
|---|---|---|
| D1 — single-output calls to multi-output DSP functions | Implemented | A one-target assignment selects the first MATLAB output. Multi-target assignments preserve output order. Unsupported output counts and unsupported multi-output functions are rejected. |
| D2 — matrix expressions emitted as nested arrays | Implemented | Matrix rows are normalized to 2-D blocks and joined with `numpy.concatenate` along the MATLAB row/column axis. |
| D3 — multidimensional indexing shape | Bounded | 2-D row/column subscript indexing preserves selected dimensions. Full N-D indexing and matrix-valued multi-subscript forms are explicitly rejected. |
| D4 — linear/logical indexing orientation | Implemented for supported vectors and matrices | Vector results preserve source row/column orientation; matrix logical selection returns a column; numeric matrix indexing preserves the index-vector shape; `A(:)` returns a column. |
| D5 — fractional indices silently truncated | Implemented | Numeric indices must be finite real integers and within bounds. No integer coercion occurs before validation. |
| D6 — doubled quote escapes lost | Implemented | MATLAB single- and double-quoted literal decoding preserves doubled quote characters. Text-oriented function arguments receive Python text; assigned character arrays retain array shape. |
| D7 — generated import/helper collisions | Implemented | NumPy, SciPy signal, and Matplotlib aliases are selected against source symbols. Copied helper prefixes are checked against generated/source identifiers and extended when necessary. |
| D8 — MATLAB constants | Implemented | `true`, `false`, `NaN`, `Inf`, `pi`, and `eps` are mapped when not shadowed by a script variable. |
| D9 — contextual `end` | Implemented for supported indexing | `end` resolves against the indexed dimension, including supported arithmetic expressions. Bare/out-of-index `end` is rejected. |
| D10 — `butter` option parsing | Implemented for supported options | Filter type and analog `'s'` options are parsed independently, regardless of order. Conflicting/unknown filter options fail explicitly. |
| D11 — `max` semantics | Implemented for one- and two-input forms | One-input reduction uses MATLAB's first non-singleton dimension and omit-NaN behaviour. Two-input form uses elementwise maximum with broadcasting. Multiple-output `max` remains explicitly unsupported. |
| D12 — `size(A)` result shape | Implemented | No-dimension form returns a 1-by-N dimension vector; dimension-specific form returns a scalar dimension. |
| D13 — command-form `figure;` | Implemented | Bare command form is adapted and lowered to Matplotlib. |
| D14 — one-argument `plot(y)` and `stem(y)` | Implemented | Compatibility helpers provide MATLAB's implicit 1-based x-axis. Two-argument forms lower directly to Matplotlib. |
| D15 — `clear` and `clc` | Implemented for script semantics | `clear` lowers to guarded `del` statements for named or script variables; `clc` lowers to `pass`. Neither needs a compatibility wrapper. |
| D16 — function-file diagnostics | Implemented | Function files return an explicit unsupported diagnostic instead of a generic internal error. Script files remain the supported root form. |
| D17 — array-valued `if` conditions | Bounded | Statically identifiable matrix/range conditions are rejected during semantic analysis. Generated conditions use scalar extraction, so other non-scalar results fail instead of triggering NumPy truth-value ambiguity. |
| D18 — empty colon length | Implemented | Empty ranges produce zero length. |
| D19 — character matrices | Bounded | Single-quoted character arrays and character matrices preserve dimensions; double-quoted strings remain scalar strings. Full MATLAB character/string-array behaviour is not claimed. |
| D20 — formatted output and graphics properties | Partial | Common graphics name/value pairs and LineSpec parsing are handled. `fprintf` supports the conversion tokens used by the project plus common escape sequences and escaped percent. Full MATLAB graphics/formatting parity is not claimed. |
| D21 — indexed assignment/deletion | Bounded | Replacement shape/orientation is checked. Linear vector deletion and complete row/column deletion are supported. Indexed growth and unsupported deletion patterns fail explicitly. |
| D22 — matrix division and powers | Bounded | Matrix left/right division uses least-squares solves with scalar cases handled separately; right division uses conjugate-transpose formulation. Fractional matrix powers use SciPy's fractional matrix power. MATLAB-specific rank-deficient edge cases still require reference comparison. |

## Compatibility helper audit

The target is the smallest compatibility layer that preserves MATLAB semantics. Existing helpers were reviewed before adding new ones. No new compatibility functions were introduced.

### Removed or replaced

| Existing helper | Decision | Replacement |
|---|---|---|
| `clear` | Remove | Native guarded Python `del` statements generated for the script symbols. |
| `clc` | Remove | Native `pass`; command-window clearing has no script-output equivalent. |
| `subplot` | Remove | Direct `matplotlib.pyplot.subplot`. |
| `close` | Remove | Direct `matplotlib.pyplot.close`. |
| `grid` | Remove | Direct `matplotlib.pyplot.grid`, including scalar state conversion. |
| `xlim` | Remove | Direct `matplotlib.pyplot.xlim` with the MATLAB limits vector unpacked. |
| `index_range` | Remove | Direct NumPy conversion of the existing inclusive `colon` result. |
| `matlab_string` | Remove | Character/numeric conversion is implemented in the existing `string` helper. |

The removed functions were forwarding or no-op wrappers. Their references, mappings, and standalone dependencies were updated. No backward-compatibility layer for old generated output is retained.

### Retained helpers and justification

| Helper/group | Why it remains necessary |
|---|---|
| `colon`, `end_index` | Inclusive MATLAB range construction and contextual end resolution differ from Python ranges/indexing. |
| `index`, `set_index`, `_checked_index` | 1-based, column-major indexing, orientation, strict bounds, and MATLAB assignment/deletion semantics are not NumPy defaults. |
| `mtimes`, `mpower`, `mrdivide`, `mldivide`, `transpose`, `ctranspose` | MATLAB matrix operators and scalar/matrix overloads differ from Python operators. |
| `size`, `length`, `all`, `max`, `nextpow2`, `_first_nonsingleton_axis` | MATLAB shape, reduction-dimension, empty-array, and DSP helper semantics differ from direct Python calls. |
| `butter`, `bilinear`, `filter`, `freqz`, `fft`, `ifft`, `tf2zp`, `impz`, `unwrap` | Adapt MATLAB signatures, return ordering, output shapes, defaults, and supported overloads to SciPy/NumPy. |
| `rng`, `randn`, `_rng` | Preserve the script-level random generator state and MATLAB-style dimension arguments. Exact MATLAB random sequence identity is not guaranteed. |
| `fprintf` | Implements MATLAB-style format repetition, conversion tokens, character arrays, and common escape sequences. |
| `string` | Converts MATLAB character arrays and scalar logical/numeric values to text at text-oriented API boundaries. |
| `figure` | Handles MATLAB named-figure options not represented by a direct Matplotlib call. |
| `plot`, `stem`, `_plot_kwargs` | One-argument implicit x-axis and MATLAB LineSpec/name-value parsing require adaptation. Simple two-argument calls lower directly. |
| `title`, `xlabel`, `ylabel` | Retained for supported MATLAB property/value arguments; simple calls lower directly. |
| `xline`, `zplane` | MATLAB-specific plotting forms without a direct equivalent. |

### New helper review

No new compatibility helper functions were added. The code generator has a small `_literal_value` method to decode the same MATLAB literal representation at multiple call sites, including doubled quotes and command arguments. It centralizes literal semantics rather than adding a generated compatibility wrapper.

## Standalone output decisions

- Generated Python does not import or depend on Plottwist modules.
- Only required imports are emitted.
- Only the recursively required compatibility helper closure is copied.
- Helper names and dependency aliases are collision-checked.
- Simple Matplotlib calls are emitted directly; wrappers remain only where MATLAB behaviour needs adaptation.
- The final generated source is parsed and compiled before it is returned.

## Regression and integration coverage

Focused regression coverage has been added for matrix concatenation, output arity/order, 2-D indexing orientation, logical selection, strict indices, assignment orientation/deletion, character literals/matrices, constants, contextual `end`, array conditions, function arity, `size`, `length`, `max`, Butterworth options, matrix division/powers, graphics properties, and `fprintf` formatting.

The complete `docs/benchmark4.m` source is now included in the native code-generation test. The test inspects standalone output and executes it. A separate Django integration test runs the same benchmark through `run_matlab(..., engine="native")`, which exercises the isolated execution path and figure artifact collection.

## Explicit limitations

- The supported indexing model is 2-D plus MATLAB linear indexing. Full N-D indexing, matrix-valued multi-subscript shapes, and indexed array growth are not implemented.
- Some function output combinations, including multi-output `max` and `size`, are rejected rather than approximated.
- Array-condition static analysis cannot infer every function's output shape; runtime scalar extraction rejects unresolved non-scalar conditions.
- Character/string semantics are bounded to the cases used by the supported DSP subset.
- `xline`, `zplane`, graphics property coverage, and `fprintf` formatting are not full MATLAB implementations.
- MATLAB/Octave numerical equivalence and exact random-stream identity require reference-runtime comparison. Python execution alone does not establish those claims.

## Scope exclusions

No Benchmark 5 file or tests were created. No changes were made to the LLM engine, UI, Labs, authentication, deployment, execution-validator policy, unrelated application tests, or unrelated CI/browser infrastructure. The existing Django workflow has one scoped step to execute the two native-transpiler regression scripts; no unrelated CI jobs were changed. Existing environmental failures are not treated as transpiler defects unless the focused transpiler tests themselves fail.

## Verification status and next direction

A local project checkout/runtime is not available in this work session. Verification was performed through GitHub Actions.

**Focused transpiler verification: passed**
- `scripts/test_semantic_analysis.py`
- `scripts/test_codegen.py`
- `manage.py test core.test_transpiler_integration` — all 17 integration tests passed.
- The complete `docs/benchmark4.m` translated through the native engine, generated standalone Python, and executed both directly and through `run_matlab(..., engine="native")`.
- Benchmark 4 produced the expected array shapes and five figures. The bilinear-transformed coefficients agreed with the direct digital Butterworth design within the regression tolerance.
- Character-array text arguments, named figures, plotting, `fprintf`, and command-form `close`/`grid` are covered by passing integration tests.

**Full Django suite: unrelated browser failure**
- The full suite ran 268 tests. The transpiler tests passed.
- The only remaining failure is `core.test_browser.WorkspaceBrowserTests.test_workspace_selection_downloads_and_responsive_layout`: headless browser computed an empty background color where the test expects `#fafaf8`. Browser-profile temporary-directory cleanup also reported a non-empty directory.
- This is outside the transpiler scope. No browser tests or browser implementation were changed. The workflow job is therefore red despite the dedicated transpiler regression step passing.

**Not verified**
- MATLAB/Octave reference-runtime equivalence. Benchmark 4 was checked against internal DSP identities and expected shapes, not against MATLAB/Octave execution.
- Exact MATLAB random-stream identity. The generated code uses NumPy's legacy MT19937 state, but identical normal samples are not claimed.

Next:
1. Compare Benchmark 4 outputs against MATLAB/Octave when a reference runtime is available.
2. Extend the documented MATLAB subset only when the semantic contract and regression tests are explicit.
3. Re-audit the compatibility layer whenever a new mapping is introduced; direct idiomatic Python remains the default.
