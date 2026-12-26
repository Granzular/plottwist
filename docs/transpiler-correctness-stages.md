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

**Not implemented.**

The current generator still emits one-dimensional NumPy arrays for single-row
matrix expressions, and colon ranges remain one-dimensional. MATLAB
distinguishes row and column vectors; NumPy's one-dimensional transpose is a
no-op. This affects transpose, indexing, filtering, FFT dimensions, reductions
and plotting.

The required architectural direction is to preserve MATLAB array rank and
orientation explicitly at the IR/runtime boundary, then normalize only at
library call boundaries where SciPy expects a particular axis or shape. A
partial conversion of matrix literals alone would create inconsistent shapes
across helpers and is therefore deferred until the helper contracts and
regression fixtures can be updated together.

## Stage 3 — Semantic/code-generation contracts

Implemented:
- Code-generation results now carry the semantic diagnostics they were given,
  including warnings on successful generation and diagnostics on failure.
- The generator honours `OperatorMapping.reverse_operands`.
- Element-wise logical AND/OR map to NumPy logical operations.
- Scalar short-circuit AND/OR emit Python short-circuit expressions.

Still outstanding:
- Semantic and executable function registries remain separate. A semantic
  mapping is not proof of an executable generator mapping. Generation remains
  fail-closed when no generator target exists.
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

**Not comprehensively implemented.**

The existing helpers remain bounded to the tested scalar/vector cases. They
must not be described as general MATLAB replacements. Row/column shape,
dimension-aware reductions, logical masks, multidimensional indexing,
assignment expansion, and trailing singleton dimensions need dedicated
contract tests before broadening the helpers.

## Stage 6 — MATLAB/DSP coverage expansion

**No new MATLAB/DSP function family was admitted in this pass.**

The function registry includes semantic candidates that the generator does not
yet emit. This is intentional fail-closed behaviour, not executable support.
Do not add plotting, analogue filter design, random-number compatibility,
formatted output, or additional benchmark constructs until their argument,
shape, side-effect and numerical contracts are specified and tested.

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

A new workflow step runs `scripts/test_transpiler_stage1.py`. It covers:
- MATLAB element-wise left-division operand order.
- Diagnostic preservation through code generation.
- Fail-closed compound-assignment adaptation.
- Element-wise and scalar logical operators.

The GitHub connector confirmed that the branch contains the new commits, but
no workflow run was returned for the latest commit at the time this record was
written. The new test suite has therefore **not been reported as passing**.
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
