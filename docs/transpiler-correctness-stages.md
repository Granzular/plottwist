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

### Compound assignment

The adapter previously converted `Compound_Assignment_Statement` into an
ordinary assignment and discarded the compound operator. That could silently
change read/modify/write semantics. The adapter now emits a structured
unsupported-construct diagnostic and an `UnsupportedStatement` instead.
This is a deliberate fail-closed decision. The pinned MISS_HIT node's exact
operator token and MATLAB-compatible target-evaluation rules have not yet
been established, so no compound operator is claimed as supported.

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
- Compound assignments no longer lose their operator silently; they are
  explicitly unsupported.

Still outstanding:
- Confirm the pinned MISS_HIT 0.9.44 AST fields for compound-assignment
  operators using a live parser fixture.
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

The existing workflow checks internal numerical fixtures (including FFT/IFFT
round-trip and the current DSP numeric slice). No MATLAB-generated reference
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
- Fail-closed compound-assignment adaptation.
- Element-wise and scalar logical operators.

The branch push triggers the isolated workflow. Its latest run must be inspected
before this work can be called verified; commits alone are not test evidence.
The last known successful POC workflow remains the baseline run at
[run 66](https://github.com/Granzular/plottwist/actions/runs/48535031418),
which predates these changes.

## Architectural decisions and unresolved items

1. **Fail closed on compound assignment.** Do not infer the operator from
   node names or rewrite it as plain assignment. Admit it only after the
   pinned parser representation and target evaluation semantics are tested.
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
