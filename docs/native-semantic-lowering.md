# Native MATLAB semantic lowering

**Branch:** `feat/transpiler-native-semantic-lowering`  
**Status:** Implemented for the bounded operation set below; expanded function-contract regressions and complete Benchmark 4 execution passed in GitHub Actions (Python 3.13) on 2026-12-28.  
**Runtime dependencies:** Python, NumPy, SciPy and Matplotlib.

## Architectural decision

There is one transpiler pipeline:

```text
MATLAB source
  -> MISS_HIT parser and Plottwist IR
  -> semantic analysis and lowering
       + direct function mappings
       + MATLAB-specific semantic decisions
  -> Python code generation
  -> standalone Python program
```

Direct mappings and semantic lowering are rule categories in the same semantic/code-generation layer. They are not separate transpilers.

The generated program uses native Python, NumPy, SciPy and Matplotlib. It does not import `core.transpiler`, `matlab_compat.py`, or copied `_pt_compat_*` helper definitions. The old compatibility module remains in the repository for legacy internal callers and historical tests; the current generator does not use it. Final Python is parsed into an AST and passed through a conservative optimizer that folds numeric constants and removes safe identity operations before standalone source is emitted.

## Direct function candidates

The following 30 function candidates are handled by native lowering:

- Matrix and transpose operations: `mtimes`, `mpower`, `ctranspose`, `transpose`.
- Array and reduction operations: `length`, `size`, `nextpow2`, `all`, `max`.
- DSP operations: `filter`, `freqz`, `fft`, `ifft`, `tf2zp`, `impz`, `bilinear`, `butter`.
- Random operations: `randn`, `rng`.
- Graphics operations: `subplot`, `close`, `figure`, `plot`, `stem`, `grid`, `title`, `xlabel`, `ylabel`, `xline`, `xlim`.

## MATLAB-specific operations

The following 13 operations are lowered as semantic rules rather than runtime compatibility calls:

- `colon`: inclusive range generation with MATLAB row-vector orientation.
- `mrdivide` and `mldivide`: scalar handling and matrix least-squares solutions.
- `index`, `index_range`, `set_index`, and `end_index`: 1-based indexing, contextual `end`, column-major linear indexing, and indexed assignment.
- `fprintf`: native Python formatted output for the supported scalar format forms.
- `string`: native string conversion for supported scalar values.
- `zplane`: a Matplotlib pole-zero diagram composition.
- `filter`, `fft`, and `ifft`: native SciPy/NumPy operations with MATLAB's first-nonsingleton default axis.

`matlab_string` is a Plottwist helper, not a MATLAB built-in, and is not counted. `clear` and `clc` are discarded environment commands, not direct translation candidates.

## Semantic contracts

- MATLAB `*` dispatches to scalar multiplication or matrix multiplication; `.*` remains element-wise.
- Semantic analysis now records an `OperandFact` for each analyzed expression: a bounded value category and any statically known MATLAB dimensions. The generator consumes these facts rather than maintaining its own competing scalar/array classifier. Facts are propagated through assignments, arithmetic, indexing, ranges, function-call IR nodes, and supported scalar/array-preserving functions. Multi-output DSP calls carry per-output facts (including vector orientation for `freqz`, `tf2zp`, `impz`, `butter`, and `bilinear`); vector `max`/`all` reductions are classified as scalar results. Conditional facts are intersected across all possible paths: identical category/shape facts survive, while differing facts become unknown; loops remain conservative because they may execute zero or multiple times.
- Matrix-specific operators and `mtimes`/`mrdivide`/`mldivide`/`mpower` calls fail during semantic analysis when scalar/array meaning cannot be established statically. No runtime scalar-versus-matrix dispatch is emitted.
- MATLAB `^` and `mpower(A, B)` use the same compile-time base classification: known scalar bases use Python `**`, known matrix bases use `np.linalg.matrix_power`; `.^` remains element-wise. No runtime `np.ndim` dispatch is emitted for these statically classified forms.
- `'` is conjugate transpose; `.'` is nonconjugate transpose.
- Matrix division uses `numpy.linalg.lstsq` for general rectangular or square systems, including the conjugate-transpose formulation for right division. Scalar division cases use element-wise scaling or the Moore-Penrose pseudoinverse as appropriate. Rank-deficient systems follow NumPy's least-squares/pseudoinverse behaviour; exact numerical equivalence for ill-conditioned systems is not guaranteed.
- Colon ranges preserve MATLAB row-vector orientation. Constant ranges are folded during generation; dynamic ranges calculate an inclusive element count from the operands instead of relying on a fixed epsilon added to the endpoint. A zero step is rejected at execution.
- Linear indexing uses Fortran/column-major order. Numeric subscripts are translated from 1-based to 0-based indices; generated code rejects fractional indices and checks numeric bounds and logical-mask dimensions. Contextual `end` is resolved against the indexed array and subscript position. Basic indexed assignment is supported; indexed growth and complete N-D shape rules are not.
- `filter`, `fft`, `ifft`, `all`, and one-input `max` explicitly select MATLAB's first nonsingleton dimension when no dimension is supplied. When semantic analysis has established the operand dimensions, code generation emits the numeric axis directly; runtime axis discovery is retained only for operands whose shape is genuinely unknown. Known array categories no longer receive redundant scalar-versus-array checks when only their dimensions remain dynamic. Literal randn dimensions are propagated, facts assigned identically across every conditional path are retained, and compile-time size(A, dim) values are folded when A's dimensions are known. Scalar `all`/`max` results are normalized directly to MATLAB's 1-by-1 shape, and scalar FFT/IFFT with an explicit transform length is lowered to a padded 1-by-N transform rather than silently discarding the requested length. Literal `butter` response and analog options are resolved during translation and emitted as fixed SciPy keyword values; direct string assignments are propagated as compile-time constants, including a literal fourth-argument `'s'` flag even when the response option itself is dynamic. Unsupported literal options are rejected before Python generation.
- `all(A, dim)` returns the logical input unchanged when `dim` exceeds the represented rank; a nonpositive or nonintegral dimension is rejected. One-dimensional reductions are normalized to MATLAB's 1-by-1 result shape.
- `nextpow2` is elementwise and handles scalar and array inputs. `randn(n)` and `randn([n])` both produce square arrays; a multi-element size vector produces the requested dimensions.
- `butter` supports the analog `'s'` flag in either the three-argument low-pass form or the fourth argument after a response type. Unsupported response types and argument forms fail during translation.
- `freqz`, `tf2zp`, and `bilinear` evaluate each SciPy operation once before adapting the returned tuple. `impz` returns the impulse response as a column vector and the sample-index vector as a row, matching the established Benchmark 4 shape contract.
- Single-input `plot` and `stem` normalize row/column vectors before passing them to Matplotlib. `xline` preserves line style, color, and visible labels; `xlim('auto')` and `xlim('tight')` are translated explicitly.
- `freqz`, `tf2zp`, `impz`, `bilinear`, and `butter` adapt SciPy's argument and return conventions to the bounded MATLAB forms.
- `rng` and `randn` provide deterministic replay for the same seed and call sequence within the Plottwist runtime. Exact sample-for-sample identity with MATLAB's internal random stream is not a compatibility requirement.
- Plotting calls emit Matplotlib operations. The supported style/property subset includes common line formats and property pairs such as `LineWidth`.

## Explicit limitations

This is not a general MATLAB compiler. The following remain outside the verified contract:

- General MATLAB functions, scripts with local functions, classes, and unsupported control-flow or language constructs.
- Full N-dimensional indexing, indexed growth, all trailing-singleton shape rules, and every MATLAB array orientation rule.
- Nonzero filter initial conditions and arbitrary filter dimensions.
- Every `freqz` and `impz` calling convention, nonzero filter initial conditions, arbitrary filter dimensions, and all possible Butterworth options. Only the documented bounded signatures are accepted; extra or unsupported arguments fail closed.
- Full MATLAB graphics state, handles, axes semantics, property names, and every `plot`/`stem` option. `xline` name-value properties and advanced `xlim` modes remain unsupported.
- `fprintf` supports bounded scalar formatting through Python's built-in `print(..., end='')`, keeping generated code compatible with the execution sandbox. MATLAB's returned character count, full format cycling, array cycling, file identifiers, and file-output forms remain unsupported.
- `string` supports scalar conversion and basic logical/numeric string arrays. Full MATLAB string-array missing-value, categorical, and formatting semantics remain unsupported.
- Exact MATLAB random-number sequences.
- Exact numerical equivalence for singular or ill-conditioned matrix-division cases.
- Runtime-dependent operand classification. When a base cannot be classified statically, the bounded lowering currently selects the matrix-power path; runtime scalar/matrix dispatch is intentionally not generated.

Unsupported constructs must continue to fail closed rather than silently generate plausible but semantically incorrect Python.

## Verification

The branch's GitHub Actions workflow runs the following executable checks (the expanded remaining-function cases are in `scripts/test_codegen.py`; the current passing run covers both that suite and the complete Benchmark 4 execution):

- Parser/IR and semantic-analysis regressions.
- Code-generation and standalone-output checks.
- Executed DSP fixtures for Butterworth design, filtering, frequency response, FFT/IFFT, transfer-function roots and impulse response.
- Executed native matrix, transpose, dimension, reduction, indexing, logical-mask, random, graphics, bilinear-transform and formatted-output fixtures.
- Generated-source assertions that reject `_mt.` calls and `_pt_compat_*` definitions.
- Full `docs/benchmark4.m` parse, semantic analysis, standalone generation, execution, numerical shape checks and five-figure creation. The CI run skips only the independent GNU Octave comparison; that comparison remains available when GNU Octave and its signal package are installed.

A passing fixture establishes behaviour only for the exercised input forms. It does not establish universal MATLAB compatibility. The focused workflow and complete Benchmark 4 execution are the acceptance gates; the full Django test workflow is checked separately.

## Future directions

1. Expand executable reference fixtures for N-D indexing, indexed growth, complex/rank-deficient matrix division, and `fprintf` format cycling.
2. Extend graphics property translation only when backed by explicit MATLAB-to-Matplotlib behaviour tests.
3. Extend compile-time facts only where they can be established safely from the supported script subset.
4. Improve source-location propagation through generated statements and diagnostics.
