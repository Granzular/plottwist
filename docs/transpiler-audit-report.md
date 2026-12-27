A. Executive summary

The native MATLAB-to-Python transpiler is an experimental, bounded prototype, not a production-ready MATLAB implementation. Its staged architecture is sound for a deliberately limited subset, and the tested Benchmark 4 Python path works, but the implementation still has multiple Critical/High semantic defects that either silently produce incorrect values/shapes or generate Python that fails at runtime.

The most serious problems are:

- Single-output calls to multi-output DSP functions return tuples instead of the first output.
- Matrix/vector concatenation is lowered to nested np.array calls, producing wrong dimensions.
- Row/column indexing and linear/logical indexing lose MATLAB orientation.
- Generated standalone imports (np, signal, plt) can collide with valid MATLAB variable names.
- Core literals such as true, false, NaN, and Inf are not translated.
- Several command forms and overloads are accepted by name but fail at runtime instead of failing clearly during translation.

Readiness verdict: suitable only as an experimental implementation for benchmark-shaped scripts with close manual review. It should not be relied on for general DSP coursework until the correctness findings in Section D are addressed.

The repository was not modified during this audit. git status --short still shows the pre-existing modification M core/execution.py.

———

B. Architecture and pipeline

The actual native translation flow is:

MATLAB source
  -> core/transpiler/engine.py: translate_matlab_native()
  -> MISS_HIT 0.9.44 parser
  -> core/transpiler/miss_hit_adapter.py: MissHitAdapter.adapt()
  -> core/transpiler/ir.py
  -> core/transpiler/semantic.py: analyze_script()
  -> core/transpiler/codegen.py: translate_script() / generate_python()
  -> core/transpiler/standalone.py: make_standalone()
  -> core/workflow.py: run_matlab(engine="native")
  -> core/execution.py: execute_python()
  -> core/_execution_runner.py child process

Key stage details:

- Parsing: translate_matlab_native() uses MISS_HIT’s lexer and parser directly (core/transpiler/engine.py:32-56). The project’s own core/transpiler/lexer.py is not used by the native engine; it remains a separate lexer path used by core/ai_assistant.py and its own tests.
- Adapter and IR: MissHitAdapter.adapt() converts MISS_HIT AST nodes into Plottwist IR (core/transpiler/miss_hit_adapter.py:108-276). ReferenceExpression intentionally keeps call-versus-index ambiguity unresolved until semantic analysis (core/transpiler/ir.py:77-83; core/transpiler/miss_hit_adapter.py:1-5).
- Semantic analysis: SemanticAnalyzer resolves assigned names as array indexes and explicit registry names as function calls, annotates operators/ranges/indexes, and emits diagnostics (core/transpiler/semantic.py:304-437). It validates function names, but not arity, option order, or shape contracts.
- Code generation: PythonGenerator lowers statements and expressions (core/transpiler/codegen.py:73-310). It uses _FUNCTIONS to emit _mt.* calls, which are later resolved by the standalone assembler. FunctionMapping.returns_multiple_values exists (core/transpiler/semantic.py:43-48) but is not consulted for single-output assignment generation.
- Standalone assembly: make_standalone() rewrites simple plotting wrappers to direct Matplotlib calls, recursively collects referenced helpers from matlab_compat.py, renames them with _pt_compat_, adds imports, and performs syntax/import checks (core/transpiler/standalone.py:15-96, 195-276).
- Execution: The generated source goes through the shared workflow and isolated child runner (core/workflow.py:54-118; core/execution.py:124-247; core/_execution_runner.py:10-68). The runner does not add the application root to sys.path.

Documentation is materially out of date in places:

- docs/native-transpiler-integration.md:33-38 still claims generated code imports core.transpiler.matlab_compat, the validator permits that exact module path, and the runner adds the application root to sys.path. The actual implementation is the opposite: generated code is standalone, core.* imports are rejected, and the runner does not inject the application path.
- docs/transpiler-correctness-stages.md:90-93,210-211 describes command-form support for clear, clc, close all, and grid on; clear and clc are currently no-ops, and bare command-form figure is broken.
- docs/transpiler-standalone-output.md:15-16 says the helper prefix avoids collisions; the prefix is not collision-proof against user-defined _pt_compat_* names.
- docs/native-transpiler-integration.md:93-96 says user warnings are reserved for detected behavioural differences, but no current semantic pass appears to emit such warnings; the warning path is available in the engine but unused by explicit diagnostics.

———

C. Supported behaviour

The following are demonstrably supported within the tested, bounded subset:

- Basic assignments and expressions: scalar arithmetic, matrix versus element-wise operators, relational/logical operators, and transpose operators are mapped in core/transpiler/semantic.py:189-231 and lowered in core/transpiler/codegen.py:209-301. .\ operand reversal, logical operators, and transpose distinctions are covered by scripts/test_transpiler_stage1.py and scripts/test_codegen.py.
- Simple matrix construction and colon ranges: rectangular scalar matrix literals, inclusive colon ranges, and row/column-aware transpose helpers are implemented in core/transpiler/codegen.py:225-240 and core/transpiler/matlab_compat.py:8-58. Basic cases are exercised in scripts/test_codegen.py.
- Bounded indexing: one-based scalar indexing, colon slices, simple 2:end-1 contextual end, linear indexing, row-vector logical masks, A(:) column-major flattening, and simple indexed assignment are implemented in core/transpiler/matlab_compat.py:222-294 and core/transpiler/codegen.py:166-207, 281-288. scripts/test_codegen.py:114-158 checks several of these cases.
- Control flow: if/elseif/else and colon-range for loops are generated (core/transpiler/codegen.py:131-146). while and switch fail closed with explicit unsupported diagnostics.
- Bounded DSP/numerical helpers: butter, bilinear, filter, freqz, fft, ifft, tf2zp, impz, unwrap, max, all, length, size, nextpow2, sin, cos, tan, abs, angle, and log10 are registered in core/transpiler/semantic.py:118-187 and implemented in core/transpiler/matlab_compat.py. The benchmark-shaped subset is exercised by scripts/test_codegen.py:42-100 and scripts/test_benchmark4.py.
- Bounded plotting: figure, subplot, plot, stem, grid, title, xlabel, ylabel, xline, xlim, and zplane are implemented as compatibility wrappers (core/transpiler/matlab_compat.py:433-557). Simple two-argument plotting calls are rewritten directly to Matplotlib (core/transpiler/standalone.py:46-96), and figure capture is handled by core/_execution_runner.py.
- Standalone helper closure: recursive helper dependency collection, module-level RNG state inclusion, helper renaming, and final parse/import validation are implemented (core/transpiler/standalone.py:195-276). Integration tests cover FFT helper closure, RNG state, fprintf, and absence of core.transpiler/_mt. references (core/test_transpiler_integration.py:11-89).
- Fail-closed diagnostics: unsupported parser constructs generally become explicit errors (core/transpiler/miss_hit_adapter.py:126-139; core/transpiler/semantic.py:358-431). scripts/test_miss_hit_adapter.py and scripts/test_semantic_analysis.py verify registry parity and several unsupported cases.

These are bounded successes. In particular, the existence of a registered function name does not mean all MATLAB argument forms, shapes, defaults, or edge cases are supported.

———

D. Incorrect or incomplete behaviour

D1 — Single-output calls to multi-output functions return tuples

Status: Confirmed defect · Severity: Critical
Affected: butter, freqz, tf2zp, impz, bilinear when assigned to one MATLAB output.
Source: core/transpiler/codegen.py:124-126, 277-298; core/transpiler/semantic.py:43-48; core/transpiler/matlab_compat.py:132-140, 163-173, 176-189, 341-361.
Example: b = butter(2, 0.2);, H = freqz([1], [1 -0.5]);, z = tf2zp([1], [1 -0.5]);.
Observed: generated code calls _pt_compat_butter(...), _pt_compat_freqz(...), or _pt_compat_tf2zp(...) directly. The helpers return tuples: (numerator, denominator), (response, frequency), and (zeros, poles, gain). FunctionMapping.returns_multiple_values is not used for single-target assignment.
Expected: MATLAB single-output assignment takes only the first output: b is the numerator, H is the response, and z is the zeros.
Impact: Common DSP calls silently bind tuple objects; downstream arithmetic, shape checks, filtering, and plotting then fail or produce wrong results.
Tests: No test covers single-output calls to these functions. scripts/test_codegen.py exercises only multi-output [b, a] = ... forms.

D2 — Matrix/vector concatenation is emitted as nested np.array

Status: Confirmed defect · Severity: Critical
Affected: horizontal and vertical concatenation, including mixed scalar/vector/matrix expressions.
Source: core/transpiler/codegen.py:225-231; adapter construction at core/transpiler/miss_hit_adapter.py:256-262.
Example: a = [1 2]; b = [3 4]; c = [a b]; d = [a; b];.
Observed: MatrixExpression always becomes np.array(...). c becomes np.array([a, b], ndmin=2) with shape (2, 1, 2); d becomes np.array([[a], [b]], ndmin=2) with shape (2, 1, 1, 2).
Expected: c is 1x4 [1 2 3 4]; d is 2x2 [[1 2], [3 4]].
Impact: Matrix construction, block vectors, block matrices, and mixed concatenation are broadly wrong. The transpiler accepts the syntax and emits incorrect Python rather than failing closed.
Tests: No concatenation test exists.

D3 — Multi-dimensional indexing loses row/column shape

Status: Confirmed defect · Severity: High
Affected: two-index reads such as M(1, :) and M(:, 2).
Source: core/transpiler/matlab_compat.py:248-253; generated calls at core/transpiler/codegen.py:281-288.
Example: M = [1 2; 3 4]; y = M(1, :); z = M(:, 2);.
Observed: y.shape == (2,) and z.shape == (2,); NumPy drops singleton dimensions.
Expected: y is 1x2 and z is 2x1.
Impact: Orientation is lost before downstream filter, FFT, plotting, or indexed assignment. This is especially serious because the engine accepts the expression instead of rejecting full N-D indexing as unsupported.
Tests: No test asserts the shapes of M(1, :) or M(:, 2).

D4 — Linear and logical indexing is always forced to a row

Status: Confirmed defect · Severity: High
Affected: linear numeric vector indexing, matrix logical indexing, and column-vector logical indexing.
Source: core/transpiler/matlab_compat.py:222-247, especially the unconditional selected.reshape(1, -1) at line 247.
Example: M = [1 2; 3 4]; a = M([1; 3]); c = M(M > 2); x = [10; 20; 30]; y = x(x > 15);.
Observed: a is (1, 2) containing [[1, 2]]; c is (1, 2) containing [[3, 4]]; column-vector y becomes (1, 2).
Expected: a is a column vector [1; 2]; matrix logical indexing returns a column vector [3; 4]; column-vector logical selection preserves column orientation [20; 30].
Impact: Shape and orientation errors propagate silently into DSP and plotting operations.
Tests: Existing tests cover only row-vector masks (scripts/test_codegen.py:157-158) and do not detect matrix or column-vector cases.

D5 — Non-integer numeric indices are silently truncated

Status: Confirmed defect · Severity: High
Affected: scalar and vector numeric indexing and indexed assignment.
Source: core/transpiler/matlab_compat.py:210-219, 232-236, 271-275.
Example: x = [10 20 30]; y = x(1.9); x(2.5) = 99;.
Observed: _checked_index converts with np.asarray(..., dtype=int) and scalar indexing uses int(...). y == 10; the assignment silently becomes x(2) = 99.
Expected: MATLAB rejects non-integer numeric subscripts rather than truncating them.
Impact: Invalid MATLAB is accepted and executed with potentially misleading results.
Tests: No non-integer index test exists.

D6 — Doubled quote escapes in character/string literals are lost

Status: Confirmed defect · Severity: High
Affected: MATLAB character arrays and double-quoted strings containing escaped quote characters.
Source: core/transpiler/miss_hit_adapter.py:220-223; core/transpiler/codegen.py:213-224.
Example: s = 'it''s'; t = 'a''b''c'; u = "say ""hi""";.
Observed: generated Python contains 'its', 'abc', and 'say hi'; the escaped apostrophes and quotation marks disappear.
Expected: it's, a'b'c, and say "hi".
Impact: Any MATLAB string containing an escaped quote is silently corrupted.
Tests: No doubled-quote escape test exists.

D7 — Generated imports and helper names collide with user variables

Status: Confirmed defect · Severity: Critical
Affected: valid MATLAB scripts that use variable names such as np, signal, plt, or _pt_compat_*.
Source: core/transpiler/standalone.py:242-261; helper naming at core/transpiler/standalone.py:242-253.
Example:

signal = [1 0 0 0];
[b, a] = butter(2, 0.2);
y = filter(b, a, signal);

and:

np = 5;
y = sin(1);

Observed: standalone output always emits import numpy as np, from scipy import signal, and optionally import matplotlib.pyplot as plt. In the first example, signal is overwritten by the MATLAB variable and helper code later accesses signal.butter/signal.lfilter, producing AttributeError: 'numpy.ndarray' object has no attribute .... In the second, np = 5 shadows the NumPy alias and sin(1) fails with AttributeError: 'int' object has no attribute 'sin'. plt has the same problem for direct Matplotlib rewrites. A user-defined _pt_compat_fft can overwrite a copied helper because the prefix is predictable and not reserved.
Expected: Generated code must preserve user variables regardless of their names, or reject the collision explicitly.
Impact: Valid MATLAB scripts can generate standalone Python that fails at runtime. This breaks the standalone requirement and is a broad correctness issue.
Tests: No name-collision test exists.

D8 — Core MATLAB literals/constants are missing

Status: Confirmed defect · Severity: High
Affected: true, false, NaN, Inf (and end outside indexing).
Source: core/transpiler/codegen.py:210-212.
Example: x = true; y = NaN; z = Inf;.
Observed: the generator maps only pi and eps; other names pass through. Generated code contains x = true, y = NaN, z = Inf, causing runtime NameError for true, NaN, or Inf in Python.
Expected: MATLAB logical/numeric constants should lower to appropriate Python/NumPy values (True, False, np.nan, np.inf) or a MATLAB-compatible helper.
Impact: Basic MATLAB scripts using common constants fail at runtime.
Tests: No test covers these literals.

D9 — Contextual end is incomplete and not rejected outside indexing

Status: Confirmed defect · Severity: High
Affected: compound end expressions and bare end outside an index context.
Source: core/transpiler/codegen.py:153-164 (_contains_end is unused), 181-207, and 209-301.
Example: x = [10 20 30 40]; y = x(end*1); and x = [1 2 3]; y = end;.
Observed: a probe of x(end*1) failed translation with Generated invalid or unresolved standalone Python: invalid syntax; bare y = end compiled as a Python identifier and failed at runtime with NameError.
Expected: contextual end resolves to the relevant dimension length inside indexing; end outside indexing should produce a clear translation error.
Impact: Valid compound end expressions fail, while invalid bare end survives to runtime.
Tests: scripts/test_codegen.py:123-135 tests 2:end-1 only; compound and bare forms are uncovered.

D10 — butter option parsing is wrong for multi-option forms

Status: Confirmed defect · Severity: High
Affected: butter calls combining filter type and analog option.
Source: core/transpiler/matlab_compat.py:341-361.
Example: [b, a] = butter(2, 0.5, 'high', 's');.
Observed: the helper only inspects options[0]. 'high', 's' is treated as a digital high-pass (analog=False); 's', 'high' is treated as an analog low-pass because 's' forces btype="lowpass".
Expected: MATLAB option-order semantics, including analog 's' combined with the requested filter type.
Impact: Analog/digital filter selection and passband type can be wrong, producing incorrect filter coefficients.
Tests: Existing tests cover only 's', 'low', and benchmark forms.

D11 — max does not match MATLAB NaN or two-input semantics

Status: Confirmed defect · Severity: High
Affected: one-input max with NaN and two-input element-wise max.
Source: core/transpiler/matlab_compat.py:201-207; semantic registry at core/transpiler/semantic.py:183-186 does not validate arity.
Example: m = max([1 NaN 3]); y = max([1 5], [3 2]);.
Observed: the helper calls np.max, so a direct helper probe returns nan for max([[1, NaN, 3]]); MATLAB’s one-input max ignores NaN by default and returns 3. The two-input form compiles to _pt_compat_max(x, y) and raises TypeError: _pt_compat_max() takes 1 positional argument but 2 were given. (The full translation of NaN currently fails earlier because of D8.)
Expected: one-input NaN-ignoring behavior and two-input element-wise maximum [3, 5].
Impact: Common reduction and element-wise maximum operations are either numerically wrong or fail at runtime.
Tests: No NaN or two-input max test exists.

D12 — size returns a Python tuple, not a MATLAB-shaped vector

Status: Confirmed defect · Severity: Medium
Affected: size(x) without a dimension argument.
Source: core/transpiler/matlab_compat.py:87-96.
Example: x = [1 2 3]; s = size(x);.
Observed: s is the Python tuple (1, 3), not a NumPy array with MATLAB shape.
Expected: MATLAB size(x) returns a 1x2 vector [1 3].
Impact: Downstream shape-sensitive operations, concatenation, and arithmetic on s behave differently; size(x, dim) works for the tested cases, but the no-dimension form does not preserve MATLAB array semantics.
Tests: scripts/test_codegen.py:97-98 explicitly asserts the tuple behavior, so the current test suite encodes the mismatch rather than detecting it.

D13 — Bare command-form figure is emitted as a bare Python name

Status: Confirmed defect · Severity: High
Affected: figure; without parentheses.
Source: core/transpiler/miss_hit_adapter.py:176-184 special-cases only naked clear and clc; core/transpiler/codegen.py:209-212; core/transpiler/standalone.py:87-89.
Example: figure; plot([1 2], [3 4]);.
Observed: generated code contains bare figure, then the standalone rewriter only handles _mt.figure() calls. Runtime error: NameError: name 'figure' is not defined.
Expected: create/open a figure as MATLAB does.
Impact: A standard MATLAB plotting command fails at runtime. Benchmark 4 uses figure('Name', ...), so its success does not detect this.
Tests: No bare-figure test exists.

D14 — One-argument plot/stem compiles but fails at runtime

Status: Confirmed defect · Severity: High
Affected: plot(y) and stem(y).
Source: core/transpiler/matlab_compat.py:488-495; direct rewrite condition at core/transpiler/standalone.py:46-69; no arity validation in semantic analysis.
Example: plot([1 2 3]);.
Observed: the helper requires x, y; the standalone transformer rewrites only two-argument calls, so execution raises TypeError: _pt_compat_plot() missing 1 required positional argument: 'y'.
Expected: MATLAB uses x = 1:length(y) when only y is supplied.
Impact: A common plotting form is accepted by translation but fails only after execution.
Tests: No one-argument plotting test exists.

D15 — clear is a no-op and does not clear variables

Status: Confirmed defect · Severity: Medium
Affected: clear and clear name.
Source: core/transpiler/matlab_compat.py:425-426.
Example: x = 1; clear x; y = x;.
Observed: clear returns None and leaves x defined; y becomes 1.
Expected: clear x removes x, so a subsequent reference to x should fail or reflect the cleared workspace.
Impact: Scripts relying on workspace clearing behave differently. clc being a no-op is acceptable for a noninteractive script, but clear is not.
Tests: No clear behavior test exists.

D16 — Function files produce a generic internal error instead of a clear unsupported diagnostic

Status: Confirmed defect · Severity: Medium
Affected: MATLAB function files (function y = f(x) ... end).
Source: core/transpiler/miss_hit_adapter.py:114-116 expects Script_File; core/transpiler/engine.py:89-93 catches all exceptions generically.
Example:

function y = f(x)
y = x + 1;
end

Observed: Native translation could not complete. Check the server diagnostics.
Expected: an explicit unsupported-construct diagnostic, consistent with while and switch, which produce clear unsupported messages.
Impact: Users cannot tell whether the source is unsupported or the service failed internally.
Tests: No function-file test exists.

D17 — Array-valued if/loop conditions are not validated

Status: Confirmed defect · Severity: Medium
Affected: conditions in if/elseif and loop control.
Source: core/transpiler/codegen.py:131-140; semantic analysis does not validate condition shape/type.
Example: x = [1 1]; if x; y = 1; else; y = 0; end.
Observed: generated Python is if x:, which raises ValueError: The truth value of an array with more than one element is ambiguous. if [] similarly raises an ambiguity error.
Expected: MATLAB restricts conditions to scalar logical values; invalid conditions should be rejected during semantic analysis with a clear diagnostic.
Impact: Invalid MATLAB reaches runtime and exposes Python/NumPy error behavior instead of a controlled translation error.
Tests: No array-condition test exists.

D18 — length of an empty range is wrong

Status: Suspected edge-case defect · Severity: Low
Affected: length on empty colon ranges.
Source: core/transpiler/matlab_compat.py:81-84; colon() returns shape (1, 0) at core/transpiler/matlab_compat.py:13-20.
Example: x = 5:1; n = length(x);.
Observed: x.shape == (1, 0) and length(x) returns max((1, 0)) == 1.
Expected: MATLAB’s empty-array length is 0. This is labeled suspected because MATLAB/Octave was not available locally for direct confirmation.
Impact: Empty-range edge cases produce a wrong scalar length.
Tests: No empty-range length test exists.

D19 — Character arrays are not represented as MATLAB char matrices

Status: Confirmed limitation; scope-dependent · Severity: Medium if char arrays are in scope
Affected: matrix concatenation of character rows and character-array indexing/length.
Source: core/transpiler/codegen.py:213-231.
Example: s = ['ab'; 'cd'];.
Observed: generated np.array([['ab'], ['cd']], ndmin=2) has shape (2, 1) and dtype <U2.
Expected: a MATLAB 2x2 character matrix. Double-quoted strings also become Python scalars rather than MATLAB string/char objects.
Impact: Character-array indexing, dimensions, concatenation, and display semantics differ. If character matrices are outside the documented subset, this should be documented as an explicit unsupported construct and rejected rather than silently approximated.
Tests: No char-matrix test exists.

D20 — Formatting and graphics property semantics are only approximate

Status: Confirmed limitations / parity gaps · Severity: Medium/Low
Affected: fprintf edge cases, plotting property-value pairs, titles/labels with properties, and custom xline/zplane behavior.
Source: core/transpiler/matlab_compat.py:364-412, 458-528, 539-557.
Example: fprintf('%d', 1.5);, plot(x, y, 'Color', 'r');, title('t', 'FontSize', 12);.
Observed: fprintf uses Python % formatting and int() for integer conversions; a probe of fprintf('%d', 1.5) printed 1 (exact MATLAB parity for non-integer %d was not locally verified). _plot_kwargs treats the first string argument as a MATLAB style string; plot(x, y, 'Color', 'r') is misparsed because 'Color' is popped as a style and 'r' is then treated as a property key with no value. title, xlabel, and ylabel ignore additional property arguments. xline and zplane are custom approximations rather than full MATLAB graphics equivalents.
Impact: Generated plotting code can execute but not match MATLAB styling, formatting, or edge-case output.
Tests: Graphics tests verify figure counts and generated code strings, not pixel/layout or property parity.

D21 — Indexed assignment does not preserve replacement orientation and cannot delete elements

Status: Confirmed defect · Severity: High
Affected: column/slice replacement with oriented vectors and deletion assignments such as x(1) = [].
Source: core/transpiler/matlab_compat.py:261-294; generated assignment at core/transpiler/codegen.py:121-123.
Example: A = [1 2; 3 4]; A(:, 1) = [9; 8]; and x = [1 2]; x(1) = [];.
Observed: A(:, 1) = [9; 8] compiles to _pt_compat_set_index(A, (slice(None), 1), ...) and fails with ValueError: could not broadcast input array from shape (2, 1) into shape (2,); x(1) = [] compiles but raises a NumPy assignment error. A(1, :) = [9 8] and A(:) = [9 8 7 6] happen to work.
Expected: A becomes [[9, 2], [8, 4]], and x(1) = [] removes the first element, yielding [2].
Impact: Common MATLAB indexed-assignment patterns fail at runtime or silently depend on NumPy broadcasting rules.
Tests: Existing indexing tests cover scalar and row replacement, not column replacement or deletion.

D22 — Matrix division and matrix powers are narrower than MATLAB

Status: Confirmed limitation · Severity: Medium
Affected: rectangular/underdetermined/singular mrdivide/mldivide and non-integer square-matrix powers.
Source: core/transpiler/matlab_compat.py:31-38, 61-78.
Example: A = [1 2; 3 4; 5 6]; b = [1; 2; 3]; x = A \ b;.
Observed: mldivide calls np.linalg.solve(a, b) and mrdivide uses np.linalg.solve(b.T, a.T).T or np.linalg.inv; non-square systems raise LinAlgError rather than returning MATLAB’s least-squares solution. mpower explicitly rejects non-integer matrix exponents (core/transpiler/matlab_compat.py:36-37).
Expected: MATLAB’s \ and / handle rectangular and underdetermined systems with least-squares/pseudoinverse semantics, and square-matrix powers have broader behavior than integer-only powers.
Impact: Numerical scripts using general linear algebra can fail or produce different results.
Tests: No rectangular, singular, or non-integer matrix-power test exists.

———

E. Unsupported behaviour

Intentionally unsupported / fail-closed constructs

- while, switch, try, parfor, classdef, break, continue, and general MATLAB functions are not modeled by the IR; the documentation records this at docs/transpiler-correctness-stages.md:90-93. while and switch currently fail with explicit unsupported diagnostics.
- for loops accept only colon ranges. for k = [1 2 3] raises Only MATLAB colon ranges are supported as for-loop iterables. at core/transpiler/codegen.py:141-146.
- Full N-D indexing, indexed growth/expansion, trailing singleton-dimension rules, and all function-boundary shape conventions are documented as unsupported at docs/transpiler-correctness-stages.md:37-53. However, several such forms are accepted and silently miscompiled rather than rejected (D2, D3, D4, D21).
- function files are unsupported, but currently produce a generic internal error instead of a clear unsupported diagnostic (D16).

Missing or incomplete support that is not clearly rejected

- reshape is absent from FUNCTION_MAPPINGS; reshape(1:6, 2, 3) fails as an unresolved function rather than being documented as unsupported.
- Several registered functions have unvalidated overloads. freqz, fft, butter, filter, and max are resolved by name, so unsupported argument counts/forms can pass semantic analysis and fail only at runtime.
- x += 2 produces a confusing command-form diagnostic (MATLAB command-form call 'x' has no implemented mapping) rather than a clear unsupported-assignment diagnostic.
- x(1) = [] and A(:, 1) = [9; 8] are not explicitly rejected; they reach NumPy and fail at runtime (D21).
- mrdivide, mldivide, and mpower are bounded implementations rather than general MATLAB equivalents (D22).
- fprintf, graphics property parsing, xline, and zplane are bounded approximations (D20).
- rng/randn are intentionally reproducible within the pinned NumPy MT19937 stream, not MATLAB-sequence-identical; this is documented at core/transpiler/matlab_compat.py:302-310 and docs/transpiler-correctness-stages.md:221-225.

Documentation discrepancies

- docs/native-transpiler-integration.md:33-38 describes an older architecture that is no longer true.
- docs/transpiler-correctness-stages.md:90-93,210-211 claims clear, clc, close all, and grid on command-form support; clear and clc are currently no-ops, and bare command-form figure is broken.
- docs/transpiler-standalone-output.md:15-16 claims helper prefixing avoids collisions; the prefix is predictable and can collide with user-defined names.
- The warning policy at docs/native-transpiler-integration.md:93-96 is not currently backed by observable behavioral-difference warnings in semantic analysis.

———

F. Standalone generation assessment

The standalone mechanism is real, but it guarantees syntactic standalone output, not always genuinely executable standalone output.

What works:

- make_standalone() parses generated Python, rewrites supported Matplotlib calls, recursively collects helper definitions from matlab_compat.py, includes module-level state such as _rng, renames helpers, and adds imports (core/transpiler/standalone.py:15-96, 195-276).
- It removes _mt references and rejects core/core.* imports during final validation (core/transpiler/standalone.py:264-275).
- Integration tests verify helper closure for FFT, RNG state, fprintf, plotting rewrites, and absence of core.transpiler/_mt. references (core/test_transpiler_integration.py:11-89).
- The execution runner does not add the application root to sys.path (core/_execution_runner.py:11-16).

Gaps:

- The generated file unconditionally emits import numpy as np and from scipy import signal, and optionally import matplotlib.pyplot as plt (core/transpiler/standalone.py:255-261). This is acknowledged in docs/transpiler-standalone-output.md:54, but it is not minimized or collision-safe.
- Final validation checks only syntax, unresolved _mt attributes, and core imports. It does not check for unresolved bare names, shadowed imports, helper-name collisions, semantic shape errors, or unavailable runtime dependencies. compile(final_tree, ...) at core/transpiler/standalone.py:275 is a syntax check, not an execution check.
- D7, D8, D13, and D14 show generated code that passes standalone validation and compiles but fails at runtime.
- D1, D2, D3, D4, D5, D6, D10, D11, D12, D17, D19, and D21 show generated code that may compile and execute but produce wrong values, shapes, or behavior.
- The existing codegen tests execute generated code in the same process (scripts/test_codegen.py:44, 80, 116, 130, 154), which does not simulate a clean external interpreter with only the declared dependencies. The isolated execution runner is exercised in integration tests for limited cases, but not systematically for all generated constructs.
- Helper dependency collection is recursive and works for the tested FFT/RNG/fprintf cases, but there is no test for an unresolved helper dependency or a helper referencing an unavailable global.

Conclusion: the standalone architecture is a useful base, but the product requirement “copy, install stated dependencies, execute independently” is not yet met across the supported surface because of name collisions and semantic defects.

———

G. Execution and security assessment

Validator and runner

- _check_source() is in core/execution.py:39-67. Allowed top-level imports are numpy, matplotlib, scipy, math, cmath, statistics, time, warnings, and re (core/execution.py:23-25).
- FORBIDDEN_NAMES and FORBIDDEN_ATTRIBUTES are defined at core/execution.py:26-36. The validator rejects forbidden names, attributes, relative imports, star imports, and private attributes.
- Execution uses sys.executable -I -B -u with a temporary working directory, reduced environment, timeout, and output/artifact limits (core/execution.py:173-247). The child runner does not import Django settings or translation code (core/_execution_runner.py:10-68).
- Artifact validation checks the manifest shape, figure count/names, symlinks, PNG signatures, and byte limits (core/execution.py:91-121). Raw tracebacks are redacted from frontend-facing output (core/workflow.py:32-37, 106-118).
- The child process still retains the host user's permissions; the code and documentation correctly describe these as basic safeguards, not a complete sandbox.

Confirmed false positives

- random, itertools, functools, and collections are rejected solely because they are absent from ALLOWED_IMPORTS (core/execution.py:23-25), even though legitimate numerical/standard-library code may need them.
- _check_source() rejects every attribute starting with _ (core/execution.py:63-66), including legitimate library methods that happen to be private.
- The broad forbidden attribute list includes names such as read, write, load, save, use, and savefig, which can reject legitimate library methods unrelated to the intended dangerous operations.

Confirmed validator acceptance gaps / architectural limitations

- import scipy.io; scipy.io.loadmat('x') passes _check_source() because scipy is allowed at the top level and loadmat/savemat are not in FORBIDDEN_ATTRIBUTES.
- import matplotlib.pyplot as plt; fig.canvas.print_png('x.png') also passes; canvas methods can write files and are not comprehensively denied.
- These are confirmed validator acceptance gaps, not proof of a complete sandbox escape. Because the child retains host user permissions, file-writing library paths remain a real boundary limitation and should be addressed explicitly.

Working-tree regression

The working tree contains a pre-existing modification to core/execution.py (not made by this audit) removing 'compile' from FORBIDDEN_NAMES. As a result, compile("x = 1", "x", "exec") is accepted by _check_source(), and core/tests.py:1139-1156 fails because it expects compile to be rejected before Popen. The runner itself uses trusted exec(compile(source, ...)) at core/_execution_runner.py:39, which is separate from the user-source validator but should remain clearly documented as a trusted-runner boundary.

———

H. Test and benchmark coverage

Existing tests and observed results

- scripts/test_transpiler_stage1.py: passes; covers .\ operand reversal, diagnostics preservation, multi-output adapter handling, and logical operators.
- scripts/test_semantic_analysis.py: passes; covers symbol traversal, function/index resolution, DSP registry parity, operator distinctions, and unknown-function failure.
- scripts/test_miss_hit_adapter.py: passes; covers AST/IR structure, command forms, transpose/operator distinctions, unsupported diagnostics, semantic warning metadata, and Benchmark 4 adaptation.
- scripts/test_rng_semantics.py: passes; covers reproducibility, state advancement, statistics, and shape checks.
- scripts/test_codegen.py: fails at line 60 on the stale assertion assert "scipy" in code and "_mt.colon" in code; standalone generation now rewrites _mt.colon, so later assertions are not reached. The test also asserts size(...) == (1, 5) at scripts/test_codegen.py:97-98, encoding the non-MATLAB tuple behavior.
- scripts/test_benchmark4.py: the Python-side Benchmark 4 execution produces five figures and passes its numeric/shape checks, then fails at line 113 because GNU Octave is not installed locally. The Octave-reference portion cannot be verified in this environment.
- scripts/test_octave_reference.py: requires GNU Octave and was not runnable locally; it is a valuable independent reference harness when the dependency is present.
- core.test_transpiler_integration: 8 tests pass; 1 test errors at core/test_transpiler_integration.py:37-40 because the test fixture passes literal escaped newline text to ast.parse instead of real newlines, producing a SyntaxError in the test itself.
- core.tests.ExecutionTests.test_rejects_dangerous_imports_and_operations_before_launch: fails because of the pre-existing compile removal in core/execution.py; Popen is called for the compile(...) case.

Coverage gaps

- docs/benchmark5.m does not exist, so the documented MATLAB core-language benchmark is unavailable for audit.
- No tests cover D1 single-output multi-output calls, D2 concatenation, D3 row/column indexing shapes, D4 matrix/column logical indexing, D5 non-integer indices, D6 doubled quote escapes, D7 name collisions, D8 literals, D9 compound/bare end, D10 butter option order, D11 max NaN/two-input behavior, D12 size vector shape, D13 bare figure, D14 one-argument plot/stem, D15 clear, D16 function-file diagnostics, D17 array conditions, D18 empty-range length, D19 char matrices, D20 graphics/formatting property pairs, D21 indexed assignment orientation/deletion, or D22 rectangular matrix division.
- Standalone output is not systematically executed in a clean independent interpreter. Most codegen tests use same-process exec; integration tests use the isolated runner only for a small set of cases.
- Plotting tests check figure counts and generated code strings, not pixel/layout, axes, labels, or property semantics.
- Benchmark 4 exercises a narrow successful subset and cannot detect most findings above. Its Python success does not establish native-transpiler correctness for general DSP scripts.
- Groq/LLM engine results are separate from native-transpiler correctness and should not be treated as evidence for the native engine.

Verification limits

- GNU Octave/MATLAB is unavailable locally, so Octave parity and exact MATLAB edge-case confirmation were not possible.
- The integration suite is not fully green because of the broken test fixture and the pre-existing execution-security regression.
- scripts/test_codegen.py stops at its stale assertion, so later codegen checks were not re-run through that script.

———

I. Prioritised findings

1. D1 — Single-output calls to multi-output functions return tuples (Critical). This directly breaks common DSP calls.
2. D2 — Concatenation is emitted as nested np.array (Critical). This breaks fundamental matrix construction and silently produces wrong shapes.
3. D7 — Generated imports/helper names collide with user variables (Critical). Valid MATLAB scripts can generate standalone Python that fails at runtime.
4. D3 and D4 — Row/column and linear/logical indexing lose MATLAB orientation (High). Shape errors propagate through DSP and plotting.
5. D21 — Indexed assignment loses replacement orientation and cannot delete elements (High).
6. D5 — Non-integer indices are silently truncated (High).
7. D6 — Doubled quote escapes are corrupted (High).
8. D8 — true, false, NaN, and Inf are not translated (High).
9. D10 — butter option-order parsing can select the wrong filter (High).
10. D11 — max NaN and two-input semantics are wrong (High).
11. D13 and D14 — Bare figure and one-argument plot/stem fail at runtime (High).
12. D9 — Compound/bare end is incomplete or unrejected (High).
13. D17 — Array-valued conditions are not rejected (Medium).
14. D12, D15, D16, D18, D19, D20, and D22 (Medium/Low). These are significant correctness, diagnostic, and scope issues but are lower priority than the shape/value and standalone failures above.

———

J. Recommendations and next steps

Correctness first

1. Fix single-output calls to multi-output functions by using returns_multiple_values and emitting only the first result unless the MATLAB assignment requests multiple outputs.
2. Replace MatrixExpression lowering with proper horizontal/vertical concatenation helpers, including mixed scalar/vector/matrix inputs and empty arrays.
3. Preserve MATLAB row/column orientation in multi-index reads, linear/logical indexing, and indexed assignment; reject unsupported N-D forms rather than silently emitting NumPy views.
4. Make indexed assignment normalize replacement orientation and explicitly support or reject deletion assignments such as x(1) = [].
5. Reject non-integer numeric indices at semantic or helper-validation time.
6. Fix quote decoding in the adapter/codegen path and add literal mapping for true, false, NaN, and Inf.

Standalone and semantic hardening

7. Use collision-resistant internal aliases for NumPy, SciPy, Matplotlib, and compatibility helpers, or namespace them so user variables cannot shadow them. Add a final name-resolution check where practical.
8. Validate function arity and supported option forms during semantic analysis, not only at runtime. This should cover butter, freqz, fft, filter, max, plot, stem, and command forms.
9. Fix butter option parsing, max NaN/two-input behavior, size shape semantics, bare figure, one-argument plotting, clear, and array-condition validation.
10. Add clear unsupported-construct diagnostics for function files, compound end, array iterables in for, reshape, augmented assignment, and other currently confusing failures.

Standalone/security boundary

11. Expand standalone validation beyond syntax/import checks: test generated code in a clean interpreter with only declared dependencies, and verify that all helper names and imports resolve.
12. Review the execution validator separately for false positives and acceptance gaps. In particular, address scipy.io.loadmat/savemat and Matplotlib canvas file-writing paths without weakening intended restrictions, and review the pre-existing compile denylist change.
13. Keep the current subprocess isolation, timeout, output, artifact, and redaction guarantees; document clearly that they are safeguards rather than a complete sandbox.

Tests and benchmarks

14. Add focused regression tests for every D finding, with value and shape assertions, not only successful compilation.
15. Create the missing docs/benchmark5.m or explicitly document that the core-language benchmark is not present, and add core-language coverage for concatenation, indexing, literals, command forms, and control flow.
16. Run the Octave/MATLAB reference harness in CI where the runtime is available, and add independent clean-interpreter execution tests for standalone output.
17. Fix the broken integration-test fixture at core/test_transpiler_integration.py:37-40 and the stale codegen assertion at scripts/test_codegen.py:60.

Architecture, documentation, and dependency review

18. The staged IR/semantic/codegen/standalone architecture is workable for a bounded transpiler and does not need a redesign. The main architectural weakness is that semantic analysis resolves names but does not enforce enough shape, arity, and option contracts before code generation.
19. Fix stale documentation in docs/native-transpiler-integration.md:33-38, docs/transpiler-correctness-stages.md:90-93,210-211, and docs/transpiler-standalone-output.md:15-16, and align the warning policy with actual diagnostics.
20. Resolve the MISS_HIT development-only/GPL licensing boundary before treating the native engine as production functionality.