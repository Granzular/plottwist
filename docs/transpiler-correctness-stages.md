# Transpiler correctness work — stages 1–7

**Branch:** `feat/miss-hit-parser-poc`  
**Status:** Partial implementation; not production-ready.  
**Baseline:** `40cfc9fc5d156a1d22d71a62238438fe4fa449c9`

This record tracks the correctness pass initiated after the initial architecture
audit. It deliberately separates implemented changes from work that remains
unverified or out of scope.

## Stage 1 — Correctness defects

### Element-wise left division

The audit's original D02 finding was overstated. The current generator already
emitted the right operand divided by the left operand for MATLAB `.\\`, so
the tested output path was correct. The mapping's `reverse_operands` flag was
not being consulted, however. Code generation now honours that semantic
annotation generically, and a regression fixture checks that
`[2 4].\\[8 12]` produces `[4 3]`.

### MISS_HIT compound-assignment node

The initial audit misread the parser node name. MISS_HIT 0.9.44 uses
`Compound_Assignment_Statement` for multiple-output assignment such as
`[b, a] = butter(...)`. The AST exposes the targets in `l_lhs` and the
right-hand expression in `n_rhs`; it does not represent an augmented
operator such as `+=`.

The adapter now converts every `l_lhs` entry into an IR assignment target.
The real parser fixture checks that both targets survive adaptation. This
restores multiple-output assignment instead of incorrectly rejecting it.
The node representation has been confirmed from the pinned parser's AST
inspection output.

## Stage 2 — MATLAB array orientation

**Partially implemented; not a complete MATLAB shape model.**

- Matrix literals now emit at least two-dimensional NumPy arrays. A one-row
  MATLAB literal therefore remains `(1, N)` rather than becoming `(N,)`.
- MATLAB colon expressions return row-shaped `(1, N)` arrays.
- Transpose helpers promote NumPy 1-D inputs to row vectors before
  transposing, so transpose produces a column vector.
- `A(:)` returns a column vector in MATLAB column-major order.
- One-index vector reads preserve row-shaped index results; numeric and
  logical one-index selection are supported for the bounded vector cases.
- Index zero, negative values and out-of-bounds numeric indices are rejected
  rather than accidentally using NumPy's negative indexing.

The code generator iterates colon-range values element-by-element for `for`
loops. SciPy-returned arrays, multidimensional indexing, assignment expansion,
trailing singleton dimensions, and per-function axis conventions are not yet
normalized consistently. Consequently this stage is an important correction,
not a complete MATLAB array representation.

## Stage 3 — Semantic/code-generation contracts

Implemented:
- Code-generation results now carry the semantic diagnostics they were given,
  including warnings on successful generation and diagnostics on failure.
- The generator honours `OperatorMapping.reverse_operands`.
- Element-wise logical AND/OR map to NumPy logical operations.
- Scalar short-circuit AND/OR emit Python short-circuit expressions.

Still outstanding:
- Semantic and executable function registries remain separate. The semantic
  registry has now been narrowed by removing `bilinear`, `conv`, `plot`,
  `stem`, `randn`, and function-form `eps` entries that did not have a
  working generator contract. `eps` remains supported as the MATLAB constant.
  The remaining registry still needs an automated registry-to-generator
  consistency test.
- A single pipeline result type should eventually preserve parser, adapter,
  semantic and generation diagnostics without requiring callers to combine
  separate return objects.
- Scalar short-circuit operands are expected. MATLAB array-valued short-circuit
  expressions are not supported and need explicit semantic validation.

## Stage 4 — Adapter and IR completeness

Implemented:
- Confirmed the pinned MISS_HIT node fields: `l_lhs` contains multiple
  assignment targets and `n_rhs` contains the expression. The adapter now
  preserves all targets in the IR.
- The adapter regression fixture checks the actual two-output AST conversion.

Still outstanding:
- Add adapter fixtures for every newly admitted syntax node.
- Add adapter fixtures for every newly admitted syntax node.
- Add IR nodes only when a target construct is selected for implementation.
  Unsupported syntax must continue to produce source-located diagnostics.

## Stage 5 — Compatibility helpers

**Partially implemented and deliberately bounded.**

The compatibility layer now includes row/column-aware transpose, row-shaped
colon ranges, column-shaped `A(:)`, column-major one-index linear access,
limited logical one-index selection, and bounds checks for numeric indexing
and indexed assignment. Existing `size`, `all`, `max`, `filter`, `impz`, and
other helpers remain restricted to the exercised scalar/vector or selected
2-D cases. Full MATLAB dimension arguments, N-D indexing, shape propagation
for all SciPy outputs, indexed growth/expansion, and every reduction overload
remain unsupported.

## Stage 6 — MATLAB/DSP coverage expansion

**No new function family was admitted. The semantic registry was tightened.**

Mappings without executable generator contracts (`bilinear`, `conv`, `plot`,
`stem`, `randn`, and function-form `eps`) were removed from the accepted
semantic registry. This prevents semantic analysis from presenting those
calls as mapped when code generation cannot emit them. Plotting, analogue
filter design, MATLAB-compatible RNG, formatted output and additional
Benchmark 4 constructs remain unsupported.

## Stage 7 — Numerical acceptance

**Not completed.**

The passing workflow checks internal numerical fixtures (including FFT/IFFT
round-trip, analytically expected element-wise division, orientation,
transpose, indexing and DSP numeric slices). No MATLAB-generated reference
fixture has been added in this pass. Therefore no MATLAB/Python numerical
equivalence claim is made. A meaningful acceptance suite needs versioned
reference inputs and outputs produced by MATLAB or an independently trusted
reference implementation, explicit tolerances, shape assertions, and separate
tests for real/complex values.

## Verification status

The workflow now runs `scripts/test_transpiler_stage1.py` and the expanded
`scripts/test_codegen.py`. The latter includes shape/orientation and index
bounds regressions. The stage-1 test covers:
- MATLAB element-wise left-division operand order.
- Diagnostic preservation through code generation.
- Multi-output assignment target preservation.
- Element-wise and scalar logical operators.

The isolated Python 3.13 / MISS_HIT 0.9.44 workflow passed on
commit `4360f4ed1f079f3f0998683a0fc92e0f3717406a`:
[workflow run 96](https://github.com/Granzular/plottwist/actions/runs/51928453791).

Verified steps:
- MISS_HIT parser compatibility proof.
- AST inspection and AST-to-IR adapter fixtures.
- Semantic analysis, including function-registry parity.
- Python generation and executable DSP regression fixtures.
- Row/column orientation, transpose, colon iteration, one-based indexing,
  logical selection and bounds checks.
- Element-wise left division, multi-output assignment, logical operators and
  diagnostic propagation.

This is a passing isolated POC suite, not a full MATLAB conformance suite.
The Django application test workflow was not used as a correctness gate for
this parser-only branch; it is unrelated to the native transpiler changes.

## Architectural decisions and unresolved items

1. **Interpret parser node names from their actual AST fields.** The
   `Compound_Assignment_Statement` node in MISS_HIT 0.9.44 represents multiple
   output targets, not an augmented assignment operator. Preserve its `l_lhs`
   targets and `n_rhs` value; do not infer meaning from the class name alone.
2. **Preserve MATLAB shape before expanding helper coverage.** Adopt a
   consistent row/column representation across literals, ranges, indexing,
   assignments and function boundaries; avoid isolated fixes.
3. **Keep semantic support distinct from executable support.** A function
   mapping may describe intended semantics, but only a generator mapping plus
   numerical tests qualifies as executable support.
4. **Do not claim numerical equivalence without external reference fixtures.**
   The existing internal round-trip tests are regression checks, not MATLAB
   equivalence evidence.
5. **Keep this work on the POC branch.** No production dependency, Groq-path,
   main-branch merge, or custom-lexer removal is part of this correctness pass.


## Independent numerical reference acceptance

A second-stage acceptance fixture now uses GNU Octave as an independent
execution engine. The source program is stored in
`scripts/octave_reference_source.m`. CI executes that exact source in Octave,
saves its outputs to a temporary MAT-file, executes the same source after
MISS_HIT adaptation and Python generation, and compares every named result
with shape-preserving comparisons.

The fixture currently covers:
- Row and column vector construction and transposition.
- Matrix construction and transpose.
- MATLAB column-major linear indexing with `A(:)`.
- Inclusive colon ranges and vector range indexing.
- Indexed assignment.
- Element-wise multiplication and element-wise left division.
- Logical masks and logical indexing.

The runner is `scripts/test_octave_reference.py`. GNU Octave is installed
only in the isolated POC GitHub Actions job; it is not a runtime dependency
of Plottwist. The test compares numerical values and exact array shapes using
a strict floating-point tolerance (`rtol=1e-12`, `atol=1e-12`).

**Evidence boundary:** GNU Octave is an independent implementation of the
MATLAB language, not MathWorks MATLAB. Passing this suite establishes
agreement with GNU Octave for these explicit fixtures, not universal MATLAB
compatibility. The current fixture also does not exercise the signal package,
filter design, `filter`, `freqz`, `tf2zp`, plotting or Benchmark 4 end-to-end.
Those require a separately scoped reference suite with Octave's signal package
and explicit option/axis contracts.


### Octave reference workflow result

The expanded isolated workflow completed successfully on code commit
`e31691f569f96c0a00db6809e1771069fb230ed6`:
[GitHub Actions run 102](https://github.com/Granzular/plottwist/actions/runs/51929989425).

All parser, adapter, semantic, code-generation, GNU Octave reference parity
and correctness regression steps completed successfully. GNU Octave was
installed in the runner, the original MATLAB-compatible source fixture was
executed, the generated Python was executed, and all 14 named outputs passed
shape and numerical comparisons. This validates only the explicit fixture
cases listed above; it does not close the remaining DSP/reference-coverage
gaps.
