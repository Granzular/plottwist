# Native MATLAB-to-Python Transpiler Expansion

## Target operations

Implement in focused batches. The order below is the current roadmap, not a requirement to implement everything at once.

### 1. Indexing and array semantics
- N-dimensional indexing.
- Indexed array growth and assignment.
- Trailing-singleton dimensions.
- MATLAB row/column orientation and shape preservation.
- Linear indexing versus dimension-based indexing.
- Colon and logical indexing edge cases.

### 2. Matrix division
- `/` and `mrdivide`.
- `\\` and `mldivide`.
- Complex-valued operands.
- Rank-deficient systems.
- Singular and ill-conditioned systems.
- MATLAB-compatible result shape and numerical behavior.

### 3. DSP operations and calling conventions
- `filter`: default zero initial conditions; nonzero initial conditions; returned final state; row and column vectors; matrix inputs; explicit dimensions; complex-valued data and coefficients; numerator/denominator length differences; output shape and state shape.
- `ifft`: default transform length; explicit transform length with truncation and zero-padding; explicit dimension; empty transform-length placeholder with explicit dimension; row/column vectors; N-D arrays; complex inputs; output shape and normalization.
- `freqz`: default frequency grid; explicit point count; explicit sampling frequency; explicit frequency vector; whole-circle response; normalized versus physical frequency units; row/column coefficient vectors; complex coefficients; output count and H/frequency-vector orientation.
- `butter`: filter order; normalized cutoff; low/high/bandpass/bandstop forms; analog design option; scalar and paired cutoff values.
- Other existing DSP mappings as gaps are identified.

### 4. Graphics properties and handles
- Figure, axes, and graphics handles.
- Property assignment and retrieval.
- Axes targeting and current-axes behavior.
- Supported plot and graphics option forms.

### 5. Formatted output
- `fprintf` format specifiers.
- Scalar and array formatting.
- File output.
- Return count.
- MATLAB-compatible formatting and output ordering.

### 6. Safe compilation and diagnostics
- Strengthen static validation for unsupported or ambiguous constructs.
- Ensure unsupported semantics produce precise diagnostics.
- Expand regression coverage for accepted and rejected syntax.

## Strict implementation rules

1. **Inspect before changing.** Trace each target through parsing, semantic analysis, code generation, compatibility helpers, and tests before editing.
2. **Static analysis first.** Resolve types, shapes, dimensions, orientation, argument forms, and other knowable properties during translation.
3. **No speculative runtime fallback.** Do not preserve or add runtime dispatch to compensate for a compile-time decision. Generate runtime handling only when semantic analysis proves the relevant property is genuinely dynamic.
4. **Reject unresolved semantics.** If required behavior cannot be established statically and no explicitly supported dynamic case applies, fail translation with a precise diagnostic.
5. **Preserve MATLAB semantics.** Match MATLAB behavior for indexing, dimensions, orientation, broadcasting, argument conventions, output count/order, and edge cases within the declared supported subset.
6. **No silent approximation.** Do not substitute a merely similar NumPy/SciPy behavior when MATLAB semantics differ. Document and test any deliberately bounded subset.
7. **Keep changes scoped.** Target at most three operations/functions per batch. Do not bundle unrelated cleanup, refactors, or speculative abstractions.
8. **Test each target independently.** Add focused tests for normal cases, boundary cases, shape/orientation, and unsupported inputs.
9. **Test integration.** Run relevant transpiler tests and representative end-to-end generated-code tests after focused tests pass.
10. **Test generated behavior, not strings alone.** Where practical, execute generated Python and compare values, shapes, and observable behavior against a MATLAB/Octave reference.
11. **Keep generated code self-contained within the existing runtime contract.** Do not make translation depend on Django request state or application-only helpers.
12. **Do not regress existing coverage.** Run the existing transpiler suite and retained benchmarks affected by the change.
13. **One correction at a time.** Diagnose the failing semantic case, make the smallest coherent correction, and rerun its focused and integration tests before moving on.
14. **Document boundaries.** Record supported forms, rejected forms, semantic decisions, tests, limitations, and remaining work in the relevant documentation.

## Current batch

Target: `filter`, `ifft`, and `freqz`.

The concrete cases for this batch are enumerated in `docs/benchmark5.m`. The paired empty LLM translation file is `docs/benchmark5_groq.py`; it is intentionally blank for the user to populate locally.

Before implementation:
- Trace current semantic facts and code-generation paths for each function.
- Identify runtime fallbacks that conflict with the static-analysis rules above.
- Define exact supported signatures and MATLAB-compatible shape/dimension behavior.
- Add focused failing tests before changing implementation.

## Reference and benchmark policy

- `docs/benchmark4.m` is an advanced DSP integration benchmark and a useful regression/evaluation target.
- Benchmark 4 is **not sufficient as the transpiler specification or as the sole acceptance suite**.
- `docs/benchmark5.m` isolates the current `filter`/`ifft`/`freqz` expansion targets and is intended as a focused translation benchmark, not a replacement for per-case unit tests.
- Build focused tests for each operation and semantic rule; retain broader benchmarks as integration checks.
- Use the accompanying Octave reference only for behaviors it actually specifies. Do not treat harness-provided dynamic inputs as statically knowable facts.
- Add the user's additional reference here when supplied and record which requirements it establishes.

## Completion criteria

A batch is complete only when:
- Supported and rejected forms are explicitly defined.
- Static analysis establishes every compile-time semantic decision.
- Focused tests pass for values, shapes, orientation, and edge cases.
- Generated Python integration tests pass.
- Relevant existing regression tests pass.
- Documentation records decisions, limitations, and follow-up work.
