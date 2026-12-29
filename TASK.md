# Native MATLAB-to-Python Transpiler Expansion

## Scope and roadmap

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
- `filter`: default zero initial conditions; nonzero initial conditions; returned final state; row and column vectors; matrix inputs; default and explicit dimensions; complex-valued data and coefficients; numerator/denominator length differences; output shape and state shape.
- `ifft`: default transform length and dimension; explicit transform length with truncation and zero-padding; explicit dimension; empty transform-length placeholder with explicit dimension; row/column vectors; N-D arrays; complex inputs; output shape and normalization.
- `freqz`: default frequency grid; explicit point count; explicit sampling frequency; explicit frequency vector; whole-circle response; normalized versus physical frequency units; row/column coefficient vectors; complex coefficients; output count and H/frequency-vector orientation.
- `butter`: filter order; normalized cutoff; low/high/bandpass/bandstop forms; analog design option; scalar and paired cutoff values.
- Additional existing DSP mappings may be added only as separately scoped batches after their requirements and acceptance cases are documented.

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
- Strengthen structural validation for unsupported or ambiguous constructs.
- Preserve explicit capability policies for supported syntax and operations.
- Ensure unsupported semantics produce precise diagnostics.
- Expand regression coverage for accepted and rejected syntax.

## Strict implementation rules

1. **Inspect before changing.** Trace each target through parsing, semantic analysis, code generation, compatibility helpers, capability validation, and tests before editing.
2. **Static analysis first.** Resolve types, shapes, dimensions, orientation, argument forms, and every other property knowable from the source during translation.
3. **No speculative runtime fallback.** Do not preserve or add runtime dispatch to compensate for a compile-time decision. Runtime handling is permitted only when semantic analysis establishes that the relevant property is genuinely dynamic and cannot be resolved from the source.
4. **Reject unresolved semantics.** If required behavior cannot be established statically and the case is not an explicitly supported dynamic case, fail translation with a precise diagnostic. Do not guess or silently defer the decision to generated Python.
5. **Preserve MATLAB semantics.** Match MATLAB behavior for indexing, dimensions, orientation, broadcasting, argument conventions, output count/order, and edge cases within the explicitly declared supported subset.
6. **No silent approximation.** Do not substitute merely similar NumPy/SciPy behavior when MATLAB semantics differ. Any bounded subset must be explicitly specified, tested, and documented; unsupported forms must be rejected.
7. **Keep changes scoped.** Target at most three operations/functions per batch. Do not bundle unrelated cleanup, refactors, or speculative abstractions. Newly discovered work outside the current batch must be recorded for a separately scoped batch.
8. **Specify before implementing.** Before implementation, define the accepted syntax/signatures, rejected forms, semantic rules, output shapes, and observable behavior for each target. Tests and implementation must follow that contract; do not infer the specification from existing code or from whichever behavior is easiest to implement.
9. **Test each target independently.** Add focused tests for normal cases, boundary cases, default behavior, dimensions, shapes/orientation, and unsupported inputs before changing implementation.
10. **Use a defined reference oracle.** Every supported semantic case must have an independently established expected result:
    - Run MATLAB as the reference when MATLAB is available.
    - Otherwise, run GNU Octave for cases whose relevant behavior is implemented by Octave and whose documented semantics match the MATLAB behavior being specified.
    - Do not use an Octave result as proof of MATLAB compatibility for a known or suspected MATLAB/Octave difference. Such a case requires a MATLAB reference result.
    - If neither suitable MATLAB nor GNU Octave behavior is available, derive the expected result independently from the applicable mathematical or language specification, record the derivation and the absence of an executable reference, and do not claim MATLAB/Octave cross-runtime verification.
    - Store reproducible reference inputs and outputs or reference scripts with the tests. Do not derive expected values from the transpiler output or from the implementation being tested.
11. **Test generated behavior, not strings alone.** Execute generated Python and compare values, shapes, orientation, output ordering, and other observable behavior against the expected results established under rule 10. String assertions may supplement these tests but cannot replace execution tests for executable semantics.
12. **Test integration.** After focused tests pass, run the relevant transpiler tests and representative end-to-end generated-code tests.
13. **Preserve the runtime contract.** Generated code must remain self-contained within the existing runtime contract. Do not make translation depend on Django request state or application-only helpers.
14. **Do not regress existing coverage.** Run the existing transpiler suite and retained benchmarks affected by the change. Investigate failures caused by the change; do not dismiss them as environmental without establishing that they are unrelated.
15. **One correction at a time.** Diagnose the failing semantic case, make the smallest coherent correction, and rerun its focused and integration tests before moving on.
16. **Test rejection behavior.** For every rejected form, assert that translation fails, the diagnostic identifies the unsupported construct and explains the reason, and source location is included when available. Also test valid neighboring syntax to guard against overbroad rejection.
17. **Preserve structural validation.** Validate parsed syntax and semantic capabilities, not raw text matches. Identifiers, string contents, comments, or unrelated source text must not be rejected merely because they contain words associated with unsupported operations. Keep capability checks tied to the actual syntax/operation being compiled.
18. **Document boundaries.** Record accepted and rejected forms, semantic decisions, reference source, tests, limitations, and remaining work in the relevant documentation.

## Current batch

Target: `filter`, `ifft`, and `freqz`.

The concrete examples currently present are in `docs/benchmark5.m`. The paired empty LLM translation file is `docs/benchmark5_groq.py`; it is intentionally blank for the user to populate locally.

**Benchmark coverage is not yet complete for every requirement listed above.** Before implementation, reconcile the benchmark and focused tests with the full target contract. At minimum, add explicit cases for:
- `filter`: numerator/denominator length differences; default dimension selection for a matrix; initial/final state behavior and state shape beyond the current scalar first-order example.
- `ifft`: default dimension selection for a matrix; N-D input; explicit column-vector and row-vector shape assertions.
- `freqz`: column coefficient vectors; explicit assertions for output orientation and frequency units.

Do not treat a listed requirement as benchmark-covered until a corresponding input case and observable assertion exist. The benchmark is an evaluation fixture; focused tests remain the acceptance tests.

Before implementation:
- Trace current semantic facts and code-generation paths for each function.
- Identify runtime fallbacks that conflict with the static-analysis rules above.
- Define exact supported signatures, rejected signatures, and MATLAB-compatible shape/dimension behavior.
- Identify the reference oracle for every supported semantic case under rule 10.
- Add focused failing tests before changing implementation.

## Reference and benchmark policy

- `docs/benchmark4.m` is an advanced DSP integration benchmark and a useful regression/evaluation target.
- `scripts/octave_benchmark4_reference.m` is an independent GNU Octave reference for the deterministic DSP paths it explicitly implements. Its harness-supplied input `x` is dynamic test data, not a statically knowable source property.
- Benchmark 4 is **not sufficient as the transpiler specification or as the sole acceptance suite**.
- `docs/benchmark5.m` isolates the current `filter`/`ifft`/`freqz` expansion targets. It is a focused translation/evaluation benchmark, not a replacement for per-case unit tests and is not complete until the coverage gaps above are addressed.
- Use a reference script only for the operations, inputs, and outputs it actually specifies. Do not infer coverage of an unimplemented behavior from a related reference case.
- Apply the reference-oracle selection rules in strict implementation rule 10 to every accepted semantic case. Record whether the result came from MATLAB, GNU Octave, or an independent derivation.
- Add each new user-supplied reference to this section only after inspecting it; record exactly which requirements and cases it establishes. Do not treat a supplied reference as authoritative for behavior it does not exercise.

## Completion criteria

A batch is complete only when:
- Accepted syntax/signatures and rejected forms are explicitly defined.
- Every compile-time knowable semantic property is resolved during translation.
- Every runtime-handled property is demonstrated to be genuinely dynamic.
- Unsupported and ambiguous forms have tests for precise diagnostics and source locations where available.
- Focused tests cover normal cases, boundaries, defaults, dimensions, shapes, orientation, output ordering, and relevant edge cases.
- Every supported semantic case has an independently established expected result and a recorded oracle source under rule 10.
- MATLAB/Octave comparisons pass for all cases assigned to those references; independently derived cases document their derivation and are not represented as cross-runtime verified.
- Generated Python executes successfully under the existing runtime contract and matches the established expected behavior.
- Relevant integration tests and existing regression tests pass.
- Existing supported syntax remains accepted and behavior is not regressed.
- Documentation records decisions, reference provenance, limitations, and follow-up work.
