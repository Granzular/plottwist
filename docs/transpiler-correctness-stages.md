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

Two independent GNU Octave fixtures now execute the original MATLAB-compatible
source and compare its outputs against generated Python.

### Core language fixture

`scripts/octave_reference_source.m` covers:
- Row and column vector construction and transposition.
- Matrix construction and transpose.
- MATLAB column-major linear indexing with `A(:)`.
- Inclusive colon ranges and vector range indexing.
- Indexed assignment.
- Element-wise multiplication and element-wise left division.
- Logical masks and logical indexing.

### DSP fixture

`scripts/octave_dsp_reference_source.m` loads Octave's signal package and
covers:
- Butterworth numerator and denominator coefficients.
- Filtering of both row and column signals.
- Frequency response and frequency-axis outputs.
- FFT/IFFT for row and column signals.
- Impulse response and sample-index outputs.
- Transfer-function zeros, poles and gain.
- Peak-pole reduction and stability checks.

The corresponding runtime wrappers now normalize SciPy's 1-D outputs to the
observed MATLAB/Octave vector orientations. In particular, the `freqz`
wrapper corrects SciPy's `(frequency, response)` return order to the MATLAB
`[response, frequency]` contract. The filter and transform wrappers use the
first nonsingleton dimension for their default operation.

The runner is `scripts/test_octave_reference.py`. CI installs GNU Octave and
the Octave signal package only inside the isolated POC job; neither is a
Plottwist runtime dependency. Both fixtures compare exact output shapes.
Ordinary numerical outputs use strict tolerances (`rtol=1e-9`,
`atol=1e-11` for DSP, and `1e-12` for core operations). Repeated zeros at
-1 are numerically ill-conditioned: tiny coefficient differences split a
triple root into a nearby complex cluster. That root cluster uses a documented
relaxed tolerance (`rtol=1e-5`, `atol=2e-5`); poles and all other DSP
outputs retain strict comparisons.

**Evidence boundary:** GNU Octave is an independent implementation of the
MATLAB language, not MathWorks MATLAB. Passing these fixtures establishes
agreement with GNU Octave for the explicit cases above. It does not establish
universal MATLAB compatibility, all argument variants, multidimensional
signal-processing behaviour, plotting equivalence, or full Benchmark 4
equivalence. No MathWorks MATLAB runtime has been used.

### Octave reference workflow result

The expanded isolated workflow completed successfully on code commit
`48ef09136429acded46178198dae697d55ef99f7`:
[GitHub Actions run 126](https://github.com/Granzular/plottwist/actions/runs/51930728235).

All parser, adapter, semantic, code-generation, Octave core-language, Octave
signal-package and correctness-regression steps completed successfully.
The two independent fixtures compared 14 core outputs and 17 DSP outputs
(31 named outputs total), including exact shapes. This closes the initial
reference gap for the bounded cases listed above, but not the broader MATLAB
compatibility gaps described in the evidence boundary.
