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

Every retained function is listed individually. Internal helpers are included because they are part of the compatibility dependency closure.

| Helper | Current purpose | Decision | Justification |
|---|---|---|---|
| `colon` | Inclusive MATLAB range generation | Keep | Python ranges exclude the stop value and do not produce MATLAB row-vector semantics. |
| `mtimes` | MATLAB matrix/scalar multiplication | Keep | MATLAB `*` is matrix multiplication; scalar expansion and vector shapes need explicit handling. |
| `mpower` | MATLAB matrix power | Keep | Python `**` is elementwise for arrays; fractional matrix powers need SciPy. |
| `ctranspose` | Conjugate transpose | Keep | NumPy transpose does not conjugate complex values. |
| `transpose` | Non-conjugate transpose | Keep | MATLAB transpose preserves complex values without conjugation. |
| `mrdivide` | MATLAB matrix right division | Keep | Requires a solve with MATLAB-compatible orientation and shape handling. |
| `mldivide` | MATLAB matrix left division | Keep | Requires a solve rather than NumPy elementwise division. |
| `length` | Largest array dimension, including empty arrays | Keep | Python `len` reports only the first dimension. |
| `size` | MATLAB dimension vector and dimension-specific size | Keep | Python shape is a tuple; MATLAB returns a row vector and scalar dimensions. |
| `nextpow2` | Power-of-two exponent | Keep | No direct NumPy equivalent with the MATLAB contract. |
| `_first_nonsingleton_axis` | Selects MATLAB's default reduction/transform axis | Keep | NumPy/SciPy defaults do not consistently match MATLAB's first non-singleton dimension. |
| `filter` | Adapts `signal.lfilter` to MATLAB orientation and axis behaviour | Keep | Direct calls do not preserve the supported MATLAB input/output shape contract. |
| `freqz` | Adapts SciPy frequency response ordering, frequency units, and column shapes | Keep | SciPy's return order differs from MATLAB's. |
| `fft` | Adapts FFT axis and vector orientation | Keep | NumPy's default axis differs for MATLAB row/column vectors. |
| `ifft` | Adapts inverse FFT axis and vector orientation | Keep | Same axis and shape mismatch as `fft`. |
| `tf2zp` | Adapts zero/pole/gain output order and shapes | Keep | Preserves MATLAB output ordering and vector orientation. |
| `impz` | Generates an impulse response and sample-index vector | Keep | SciPy has no direct equivalent with the supported MATLAB output contract. |
| `all` | MATLAB default reduction dimension and result shape | Keep | NumPy's default reduction collapses all dimensions. |
| `max` | MATLAB default dimension, NaN handling, and two-input elementwise form | Keep | Direct Python/NumPy calls do not provide the full supported MATLAB contract. |
| `_checked_index` | Validates 1-based integer indices and bounds | Keep | Prevents NumPy's permissive indexing and silent fractional-index coercion. |
| `index` | MATLAB linear and 2-D indexing | Keep | Implements column-major indexing, vector orientation, logical selection, and contextual index handling. |
| `set_index` | MATLAB indexed replacement and supported deletion | Keep | Preserves target shape/orientation and MATLAB assignment rules. |
| `rng` | Sets script-level random state | Keep | Keeps calls to `randn` on one generator; exact MATLAB normal samples are not guaranteed. |
| `randn` | MATLAB-style dimension arguments for normal samples | Keep | NumPy's argument convention differs for a MATLAB size vector. |
| `bilinear` | Adapts bilinear-transform coefficient shapes | Keep | Preserves the supported MATLAB coefficient-vector output contract. |
| `butter` | Parses MATLAB filter/analog options and coefficient shapes | Keep | SciPy's option interface and accepted option ordering differ. |
| `fprintf` | MATLAB format repetition, conversions, character arrays, and escapes | Keep | Python's formatting/print APIs do not implement MATLAB's format-string behaviour. |
| `figure` | Handles MATLAB named-figure options | Keep | Named-figure properties require adaptation beyond a plain `plt.figure()`. |
| `_plot_kwargs` | Parses MATLAB LineSpec and supported name/value graphics properties | Keep | Matplotlib's style/property syntax differs; simple calls bypass this helper. |
| `plot` | Implements one-argument `plot(y)` and style/property forms | Keep | MATLAB supplies an implicit 1-based x-axis and uses LineSpec syntax. Two-argument calls lower directly. |
| `stem` | Implements one-argument `stem(y)` and style/property forms | Keep | Same implicit x-axis and LineSpec differences as `plot`. Two-argument calls lower directly. |
| `title` | Handles supported MATLAB title property/value arguments | Keep | Simple one-argument calls lower directly to Matplotlib. |
| `xlabel` | Handles supported MATLAB x-label property/value arguments | Keep | Simple one-argument calls lower directly to Matplotlib. |
| `ylabel` | Handles supported MATLAB y-label property/value arguments | Keep | Simple one-argument calls lower directly to Matplotlib. |
| `xline` | Adapts MATLAB line specifications and labels to `axvline` | Keep | No direct Matplotlib function has the same MATLAB interface. |
| `zplane` | Draws zeros/poles with MATLAB-style plot semantics | Keep | Matplotlib has no direct equivalent. |
| `string` | Converts character arrays and scalar logical/numeric values to text | Keep | Text APIs need a Python string while MATLAB character data retains array shape elsewhere. |
| `end_index` | Resolves contextual MATLAB `end` | Keep | Depends on the indexed array and subscript position, unlike a fixed Python name. |
| `unwrap` | Adapts default axis and vector orientation for phase unwrapping | Keep | NumPy's default axis does not consistently match MATLAB's. |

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
- The only remaining failure is `core.test_browser.WorkspaceBrowserTests.test_workspace_selection_downloads_and_responsive_layout`: headless browser computed an empty background color where the test expects `#fafaf8`.
- This is outside the transpiler scope. No browser tests or browser implementation were changed. The workflow job is therefore red despite the dedicated transpiler regression step passing.

**Not verified**
- MATLAB/Octave reference-runtime equivalence. Benchmark 4 was checked against internal DSP identities and expected shapes, not against MATLAB/Octave execution.
- Exact MATLAB random-stream identity. The generated code uses NumPy's legacy MT19937 state, but identical normal samples are not claimed.

Next:
1. Compare Benchmark 4 outputs against MATLAB/Octave when a reference runtime is available.
2. Extend the documented MATLAB subset only when the semantic contract and regression tests are explicit.
3. Re-audit the compatibility layer whenever a new mapping is introduced; direct idiomatic Python remains the default.
