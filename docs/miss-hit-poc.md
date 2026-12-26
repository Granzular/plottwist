# MISS_HIT parser proof of concept

## Purpose

Verify whether the published `miss-hit-core==0.9.44` release can serve as
Plottwist's MATLAB lexical and syntactic frontend under Python 3.13. This is a
compatibility experiment only. It does not yet add MISS_HIT to application
dependencies, replace the custom lexer, or translate MATLAB into Python.

## Scope of the experiment

The CI proof checks:

- Import and direct use of the parser API from the published PyPI package.
- Parsing the existing `docs/benchmark4.m` advanced IIR DSP example.
- Parsing representative DSP syntax: ranges, matrix whitespace and rows,
  conjugate/nonconjugate transpose, function calls, multiple assignment,
  indexing, and control flow.
- Presence of representative AST node types.
- Rejection of malformed MATLAB source with diagnostics.
- Preservation of source token line and column locations.
- Compatibility with the project's Python 3.13 target.

## Current implementation

- `scripts/miss_hit_poc.py` is an isolated executable experiment.
- `.github/workflows/miss-hit-poc.yml` installs the exact pinned release in
  a clean Python 3.13 CI environment and runs the experiment.
- The experiment uses MISS_HIT's direct Python API. It does not shell out to
  the command-line tools or scrape their text output.

## Explicitly out of scope

- Python code generation and MATLAB function semantic mappings.
- Integration with Groq or the current translation workflow.
- Runtime execution, sandboxing, or execution policy.
- Adding the dependency to `pyproject.toml` or updating `uv.lock`.
- Removing the custom lexer or its tests/documentation.
- Supporting all MATLAB releases or all MATLAB language constructs.

## Decision gate

Do not adopt MISS_HIT as the production frontend until this CI run passes.
After that, inspect the actual AST shape and diagnostics in more depth, then
build a small Plottwist-owned adapter and normalized translation model.
Only after adapter-level tests pass should the pinned dependency be added and
the custom lexer be removed.

## Progress

- [x] Create isolated Python 3.13 proof script.
- [x] Pin the experiment to `miss-hit-core==0.9.44`.
- [x] Include the existing Benchmark 4 source.
- [x] Add CI execution.
- [x] Confirm the CI run passes on the published wheel under Python 3.13.
- [x] Verify representative AST node presence and token source locations.
- [x] Inspect AST node fields and parent/child relationships needed by the adapter.
- [ ] Complete adapter regression checks before deciding on production integration.

## Latest verification

GitHub Actions run #5 passed on commit
`69a6bbeb7f3b2ec716c9ff197e173b72da3ae74e`:

- Python 3.13.18 with the exact `miss-hit-core==0.9.44` wheel installed.
- Benchmark 4 parsed as `Script_File` with 685 visited AST nodes.
- The representative DSP fixture parsed as `Script_File` with 93 visited AST nodes.
- Malformed MATLAB was rejected through MISS_HIT's fatal parser `Error`.
  In this release, that exception is the reliable rejection signal; the
  aggregate `Message_Handler.errors` counter remains zero for this fatal
  path, so the proof records the exception explicitly.
- The first identifier's location was preserved as line 1, zero-based column 0.

The AST inspection phase adds `scripts/inspect_miss_hit_ast.py`, which uses the pinned parser to report concrete attributes and direct child-field types for selected nodes from Benchmark 4 and a focused syntax fixture. The CI workflow now runs this probe after the compatibility proof. Its output must be reviewed before adapter design; node names and fields are not assumed from documentation alone.\n\nThe first two CI failures were in the proof harness, not in parsing valid
MATLAB or Python 3.13 compatibility: the message handler initially lacked
file registration, and the malformed-input assertion initially assumed the
fatal exception would increment the aggregate error counter. Both harness
issues are corrected. This passing result establishes parser compatibility
for the tested inputs only; it does not yet establish adapter readiness or
complete MATLAB/DSP semantic coverage.


## AST inspection findings (initial CI output)

The first AST inspection run confirmed these concrete structures from the
pinned release:

- `Script_File` exposes `n_statements` as a `Sequence_Of_Statements`, plus
  `l_functions` and file/scope metadata.
- `Simple_Assignment_Statement` exposes `n_lhs` and `n_rhs`; the
  assignment operator is retained as `t_eq`.
- `Function_Call` exposes `n_name` and `l_args`, with a
  `variant` field. The observed command-form call is distinct from
  ordinary expression calls and must be handled deliberately.
- `Range_Expression` exposes `n_first`, `n_stride` and
  `n_last`, preserving the optional stride distinction.
- `Matrix_Expression` exposes `n_content`, whose value is a
  `Row_List`.
- `If_Statement` exposes `l_actions` and `has_else`.
- Nodes expose `n_parent` references, while tokens are retained in
  `t_*` fields. Literal values therefore need to be read from token
  objects, not assumed to be plain Python scalar attributes.

The first inspection attempt stopped after reporting these nodes because it
incorrectly required a `For_Statement` node in Benchmark 4. That is a
probe assertion issue, not a parser failure. The inspection script has been
adjusted to print all observed node types and report absent requested types
without aborting. A follow-up CI run is needed to capture the focused fixture's
loop, indexing, transpose and operator node shapes before the adapter contract
is finalized.


### Follow-up observations from the successful inspection run

The corrected inspection probe passed in CI. The source-specific node inventory
shows an important distinction:

- Benchmark 4 contains `Function_Call` nodes for command-form syntax such as
  `clear` and `clc`. These expose `variant='command'`, `n_name`
  and `l_args`.
- The focused fixture's ordinary parenthesized expression `butter(…)` did
  not appear as a `Function_Call`. It appears through `Reference`,
  exposing `n_ident` and `l_args`. The adapter must therefore
  interpret references contextually; it must not assume every callable-looking
  MATLAB expression has a dedicated call node.
- The loop node in the focused fixture is `General_For_Statement`, not
  `For_Statement` or `For_Loop`. Benchmark 4 itself contains
  no for-loop node.
- The focused fixture's node inventory includes `Binary_Operation`,
  `Unary_Operation`, `Compound_Assignment_Statement`,
  `Reshape`, `Row` and `Row_List`.
- The matrix AST is nested: `Matrix_Expression.n_content` is a
  `Row_List`, and rows are represented separately. The adapter should
  preserve this structure rather than flattening matrix literals prematurely.

The next probe extension inspects the concrete fields of those expression,
loop, row and reshape nodes. This is needed to determine the exact representation
of multiple-output assignment, indexing and the two transpose forms. Do not
finalize the adapter model until those fields are captured.


The detailed field output further confirms:

- Multiple-output assignment is represented by `Compound_Assignment_Statement`
  with `l_lhs` (a list of targets) and `n_rhs`. This is distinct from
  `Simple_Assignment_Statement`, which has one `n_lhs`.
- A `Reference` exposes `n_ident` and `l_args`. The same broad
  representation is used for indexing and ordinary parenthesized calls in the
  observed fixture. The adapter cannot classify a reference as a call solely
  from its AST class.
- `Binary_Operation` exposes `t_op`, `n_lhs` and `n_rhs`,
  plus precedence metadata.
- `Row_List.l_items` contains `Row` objects, and each
  `Row.l_items` contains its expressions. This retains matrix row boundaries.
- `If_Statement.l_actions` contains `Action` nodes. Each observed
  action exposes `n_expr` and `n_body`, with its keyword token
  retained in `t_kw`.
- `Compound_Assignment_Statement` also appears for indexed assignment
  targets, so its LHS representation must be inspected rather than assumed to
  be a plain identifier.

The extended probe subsequently captured the fields for
`General_For_Statement`, `Reshape` and `Unary_Operation`.
The adapter regression fixture now verifies their relevant structure and
operator distinctions directly.


### Loop, indexing and operator fields

The second successful probe run captured these additional fields:

- `General_For_Statement` exposes `n_ident` (loop variable),
  `n_expr` (iteration expression), `n_body` (body), and `t_for`.
- `Unary_Operation` exposes `t_op` and `n_expr`. The
  adapter regression test verifies that the token values for `'` and `.'`
  remain distinct.
- `Reshape` appears for colon indexing in the focused fixture and
  retains `t_colon`. A `Reference` holds the base identifier and
  argument list, so colon indexing is represented as an argument expression,
  not as a standalone high-level indexing node.
- `Action` holds the conditional expression and body as `n_expr` and
  `n_body`.
- `Binary_Operation` uses `t_op` and explicit left/right child
  fields, retaining precedence metadata.

These are concrete structural findings, not a complete translation
specification. The adapter tests now exercise token values, source locations,
multiple references, and both transpose forms.


## AST adapter and translation IR — Phase 3

### Direction

The parser AST is an input format, not Plottwist's translation model. The adapter converts MISS_HIT nodes into a Plottwist-owned IR so semantic analysis and Python generation will not depend on MISS_HIT node classes or field names.

The current implementation adds:

- core/transpiler/ir.py: immutable IR dataclasses for scripts, statements, expressions, source locations, and structured translation diagnostics.
- core/transpiler/miss_hit_adapter.py: a thin AST-to-IR adapter. It does not generate Python or execute source.
- scripts/test_miss_hit_adapter.py: focused conversion checks run in the isolated MISS_HIT CI workflow.

### Preserved distinctions

- ReferenceExpression intentionally represents a parenthesized MATLAB reference without deciding whether it means a function call or array indexing. That decision requires semantic context.
- CommandCallExpression represents MISS_HIT command-form calls separately.
- Unary operator tokens are retained verbatim. The fixture verifies that apostrophe transpose and dot-apostrophe transpose remain distinct.
- Binary operator tokens are retained verbatim, including matrix and element-wise operators.
- Matrix row boundaries, range start/step/end, multiple assignment targets, colon indexing, and loop/conditional structure are represented explicitly.
- Source locations use one-based lines and zero-based columns, matching the token location convention observed in the parser proof.

### Structured diagnostics

The IR defines stable diagnostic codes, severity, category, message, and an optional source location. Categories are semantic_adaptation, behavioural_difference, and unsupported_construct.

The adapter currently emits an error diagnostic for AST constructs it does not support. It does not yet emit semantic adaptation warnings; those belong to the semantic mapping/code-generation stage, where the translator can state what was changed and why. This keeps parser conversion separate from semantic judgement.

### Current limits

- This is an initial IR coverage slice, not a complete MATLAB grammar model.
- Parenthesized reference resolution is intentionally deferred.
- Function files, while loops, break/continue, cell arrays, structs, anonymous functions, and other unimplemented AST nodes are diagnosed as unsupported.
- No Python generation or numerical equivalence checks are included yet.
- The production dependency remains unchanged; MISS_HIT is installed only by this experiment's CI workflow.
- The custom lexer remains untouched and is not yet removed.

### Verification gate

The adapter phase is considered ready for the next semantic-mapping stage only when CI verifies AST conversion for the focused fixture and the existing Benchmark 4 remains parseable. A passing adapter test does not by itself prove MATLAB/Python numerical equivalence or production readiness.


### Adapter verification

The adapter's initial regression workflow passed on commit
73628161f9cb5f2a81a828b7e52d17d6deb6f436
([GitHub Actions run 26](https://github.com/Granzular/plottwist/actions/runs/48526276355)).

Verified in Python 3.13.18 with miss-hit-core 0.9.44:

- AST statements and expressions convert into the Plottwist-owned IR.
- Assignment and wrapper-node source locations are retained. Wrapper nodes
  inherit the location of their first source-ordered child when they do not
  own a token.
- Command-form calls remain distinct from parenthesized references.
- Conjugate transpose and nonconjugate transpose remain distinct.
- Matrix multiplication and element-wise multiplication remain distinct.
- Matrix row boundaries, ranges, multiple outputs, colon indexing, if/for
  control flow are represented.
- An unsupported while-loop produces an explicit unsupported-construct error
  diagnostic instead of being dropped.
- The structured diagnostic model can represent a source-located semantic
  adaptation warning.

The test harness initially exposed two implementation details that were
corrected: MISS_HIT statement-sequence containers use a list field that is
not named consistently with matrix row containers, and wrapper AST nodes do
not always own source tokens. The adapter now discovers direct AST child
sequences without following parent links and inherits locations from children
for wrappers.

The follow-up adapter run also converted Benchmark 4 successfully:
111 top-level IR statements and zero unsupported-construct diagnostics.
This is an adapter coverage result, not proof that generated Python preserves
the benchmark's numerical behaviour; code generation and execution comparison
remain future work.


### Benchmark 4 adapter coverage result

The expanded adapter workflow passed on commit
f96e062ef9c6b3a647218bd2cd6448c0ab544525
([GitHub Actions run 27](https://github.com/Granzular/plottwist/actions/runs/48526376157)).

The adapter converted the existing Benchmark 4 source into 111 top-level IR
statements and emitted zero unsupported-construct diagnostics. The focused
fixture also verified that semantic-adaptation warnings can carry a stable
code, severity, category, message and source location.

This establishes that the current IR slice can represent the constructs
present in Benchmark 4. It does not establish numerical equivalence because
the IR is not yet converted into Python and executed against MATLAB reference
outputs.


## Phase 4 — MATLAB semantic analysis and Python mapping

### Objective and boundary

Phase 4 adds a semantic-analysis pass over the Plottwist IR. It does not
generate Python, execute translated code, change the Groq path, or add MISS_HIT
to production dependencies. The parser adapter remains responsible only for
syntax-to-IR conversion; this phase owns the first explicit MATLAB-to-Python
semantic contracts.

Implementation: `core/transpiler/semantic.py`.

### Reference resolution

MISS_HIT represents parenthesized syntax as a `ReferenceExpression`, which
can mean either a function call or array indexing. The analyzer resolves this
using two explicit sources:

1. Names assigned anywhere in the script (including the base of indexed
   assignments and loop variables) are treated as script variables.
2. Names in the explicit supported-function registry are treated as calls.

An unregistered name that is neither a known script variable nor a supported
function is not guessed or passed through. It produces an
`UNSUPPORTED_OR_AMBIGUOUS_FUNCTION` error. This is deliberately conservative:
a later phase may add function-file/import context, but this phase does not
invent a MATLAB workspace or dynamic dispatch model.

### Operator semantic contracts

The analyzer preserves the MATLAB operator and records its semantic mapping:

| MATLAB | Python-side meaning | Mapping contract |
| --- | --- | --- |
| `*` | Matrix multiplication or scalar multiplication | `plottwist_matlab.mtimes` helper |
| `.*` | Element-wise multiplication | `*` |
| `^` | Matrix power or scalar power | `plottwist_matlab.mpower` helper |
| `.^` | Element-wise power | `**` |
| `'` | Conjugate transpose | `plottwist_matlab.ctranspose` helper |
| `.'` | Nonconjugate transpose | `plottwist_matlab.transpose` helper |
| `/` | Matrix right division | Dedicated `matlab_mrdivide` helper |
| `\\` | Matrix left division | Dedicated `matlab_mldivide` helper |
| `./` | Element-wise right division | `/` |
| `.\\` | Element-wise left division | Reverse operands, then divide |
| `&` / `|` | Element-wise logical operations | NumPy logical helpers |
| `&&` / `||` | Scalar short-circuit operations | Dedicated scalar helpers |

The mapping records are annotations, not emitted Python. MATLAB `*` and
`^` also support scalar operands, while NumPy's matrix operators do not; the
compatibility helpers must branch between scalar and matrix behaviour.
Transpose helpers must preserve MATLAB row/column orientation for vectors,
which NumPy's default handling of one-dimensional arrays does not. Helper
contracts still need implementation and numerical tests before code
generation can rely on them. Operators with identical Python spelling and
meaning are retained without an unnecessary warning.

### Indexing and ranges

- An indexed reference is annotated with MATLAB's 1-based source convention
  and Python's 0-based target convention.
- Colon indexing is represented as a full-slice case.
- Range expressions are explicitly marked for MATLAB colon semantics:
  inclusive endpoint, optional step, and source order.
- The analyzer emits source-located diagnostics for index-base adjustment and
  inclusive-range handling. The future generator must adjust scalar indices
  and range bounds without changing MATLAB's selected elements.

The exact handling of negative indices, logical masks, index vectors, empty
ranges, floating-point endpoint tolerance, and indexed assignment shape is
not implemented in this phase.

### Initial function mapping registry

The first explicit registry covers:

- DSP: `butter`, `bilinear`, `filter`, `freqz`, `fft`, `ifft`,
  `conv`.
- Plotting: `plot`, `stem`.
- Basic numeric/array functions: `sin`, `cos`, `abs`, `angle`,
  `unwrap`, `randn`, `length`, `size`, `all`, `max`.

Mappings are explicit qualified Python targets. Some targets are Plottwist
compatibility helpers rather than direct NumPy/SciPy aliases. The registry
also carries known semantic caveats, including MATLAB's default FFT dimension,
random-stream incompatibility, and default reduction-dimension differences. For example, MATLAB `filter` maps to
`scipy.signal.lfilter`, but initial-condition and vector-orientation
behaviour must be checked; MATLAB `conv` needs shape/option normalization;
and MATLAB `butter` options such as `'s'` and filter-type strings need
argument normalization. A registered name is not a claim that all overloads
or options are supported.

Calls outside this registry produce errors. Command-form calls are also
reported as unsupported by this semantic slice rather than silently treated
as Python statements.

### Diagnostic policy

Diagnostics retain the stable IR fields: code, severity, category, message,
and source location.

- `semantic_adaptation`: a concrete syntax/semantic adjustment is required,
  such as matrix multiplication, transpose, or 1-based index conversion.
- `behavioural_difference`: the target library may differ in behaviour or
  needs explicit compatibility handling, such as inclusive MATLAB ranges or
  function-specific caveats.
- `unsupported_construct`: the analyzer cannot safely resolve or map the
  construct. This is an error, not a warning.

No blanket warning is emitted merely because MATLAB syntax differs from
Python. Diagnostics are tied to an identified mapping or unresolved behaviour.

### Verification added

`scripts/test_semantic_analysis.py` is now part of the isolated Python 3.13
MISS_HIT workflow. It checks:

- Script variable collection, including indexed assignment targets and
  nested loop variables.
- Function-versus-index resolution.
- Explicit DSP targets for `butter`, `filter`, `freqz`, `fft`, and
  `ifft`.
- Distinct matrix/element-wise multiplication and power semantics.
- Conjugate/nonconjugate transpose distinctions.
- Source-located index and range diagnostics.
- Fail-closed handling of an unregistered function.

The CI run triggered by the Phase 4 commits is the verification gate. Until
that run passes, the implementation is committed but not verified.

### Current Phase 4 limitations

- No Python code generator exists yet.
- No MATLAB helper implementations exist yet for matrix division, colon
  ranges, MATLAB `length`, or short-circuit operations.
- Function argument normalization and output-shape compatibility are not
  implemented.
- The current symbol collection is script-level and intentionally simple;
  it is not a complete MATLAB scope, function-handle, or dynamic-workspace
  analysis.
- The registry is a deliberately small supported subset, not a complete DSP
  compatibility list.
- No numerical comparison against MATLAB or trusted reference outputs has
  been performed.
- Benchmark 4 remains an adapter regression input; its complete semantic
  analysis is not claimed to be supported.

### Next direction

Phase 5 should define the code-generation boundary and implement a narrow
end-to-end vertical slice before broadening the function registry. Start with
the tested expressions and core DSP calls, add compatibility helpers only
where the semantic contracts require them, then compare numerical outputs
against fixed reference fixtures. Keep unsupported constructs as errors and
preserve the existing translation response contract
(`success`, `python_code`, `warnings`, `error`). Do not integrate this
experimental path into the production workflow or remove the custom lexer
until the end-to-end slice is verified.


## Phase 5 — Initial Python code generation

### Objective and boundary

Phase 5 introduces the first end-to-end native translation slice. The generator consumes Plottwist IR plus semantic annotations; it does not inspect MISS_HIT nodes, execute user source, alter the Groq translator, or connect to the production execution endpoint.

Implementation:

- `core/transpiler/codegen.py`: conservative Python generator.
- `core/transpiler/matlab_compat.py`: small runtime helpers for MATLAB colon ranges, scalar/matrix multiplication, matrix power, and transpose.
- `scripts/test_codegen.py`: executable DSP regression fixture and negative tests.

### Supported vertical slice

The first executable fixture covers:

- Scalar assignments and arithmetic expressions.
- MATLAB colon ranges, including inclusive endpoint handling.
- NumPy-backed trigonometric functions.
- Butterworth filter design through SciPy.
- MATLAB `filter` through SciPy's `lfilter` mapping.
- Frequency response through SciPy's `freqz`.
- FFT and inverse FFT through NumPy.
- Multiple output assignment for functions returning tuples.
- Explicit compatibility helpers for scalar/matrix `*`, integer matrix `^`, and transpose.

The generated Python imports NumPy, SciPy signal functions, and the Plottwist compatibility module. The compatibility helpers are ordinary Python code and are not an execution sandbox.

### Fail-closed behaviour

The generator refuses to emit code when semantic analysis has errors. It also rejects constructs for which this slice has no implemented code-generation contract, including array indexing, indexed assignment, unsupported command-form statements, and function mappings that have not been wired into the generator. It does not pass unknown MATLAB names through as Python.

This is intentionally narrower than the semantic registry. A semantic mapping annotation alone does not imply that executable code generation is implemented.

### Verification

The isolated CI workflow installs NumPy and SciPy and runs `scripts/test_codegen.py` after parser, adapter, and semantic checks. The test:

- Parses and adapts a small DSP MATLAB program.
- Generates Python and compiles it.
- Executes the generated fixture in a test namespace.
- Checks the expected signal/range shapes and finite filter output.
- Checks an FFT/IFFT round trip numerically.
- Exercises the compatibility helpers.
- Confirms unsupported array indexing fails closed.

A passing run verifies this fixture and these helper contracts only. It does not establish full MATLAB compatibility or successful translation of Benchmark 4.

### Current limitations

- No general MATLAB function argument/option normalization (for example, all `butter` overloads).
- No MATLAB indexed reads/writes or logical/index-vector slicing in generated code.
- No complete row/column orientation model for every NumPy/SciPy operation.
- No `tf2zp`, `impz`, plotting layout, subplot, graphics-handle, command-form, or formatted-output translation.
- No complete MATLAB RNG compatibility; seeded MATLAB and NumPy streams differ.
- No generated-code integration into the production request/response path.
- No numerical equivalence comparison against MATLAB itself; the FFT round-trip and structural assertions are internal regression checks.

### Next direction

Phase 6 should expand the same vertical slice only where concrete regression inputs require it. First inspect generated output and CI logs, correct any generator/runtime mismatches, then add indexing and the specific DSP/plotting constructs needed by Benchmark 4 with numerical reference fixtures. Keep the experimental dependency boundary and existing Groq/runtime workflow unchanged.


## Phase 6 — Benchmark 4 DSP coverage expansion

### Starting point and Phase 5 correction

The first complete Phase 5 workflow did not pass. The code-generation fixture exposed two sequential issues: MATLAB matrix/scalar division was initially not wired to a helper, and after that correction the generated program failed because MATLAB's built-in constant `pi` was emitted as an ordinary Python name. The division helper was wired in Phase 5 follow-up commits; Phase 6 now maps `pi` to `numpy.pi`. The workflow result must be checked against the latest commit rather than treating the earlier Phase 5 implementation as verified.

### Phase 6 objective

Expand the executable numeric portion of `docs/benchmark4.m` before attempting its complete script. This phase adds the numeric helpers needed by the benchmark's filter-analysis path while keeping unsupported syntax explicit.

Implementation updates:

- `core/transpiler/semantic.py`: adds explicit registry entries for `log10`, `tf2zp`, `impz`, and `nextpow2`, alongside the previously registered DSP functions.
- `core/transpiler/codegen.py`: maps MATLAB `pi` and `eps` constants and wires the added DSP/array helper calls.
- `core/transpiler/matlab_compat.py`: adds MATLAB-style `length`, `size`, `nextpow2`, finite `impz`, `all`, and `max` helpers.
- `scripts/test_codegen.py`: adds a second executable fixture based on Benchmark 4's Butterworth, pole-zero, impulse-response and FFT analysis.

### Current executable coverage

The new focused fixture verifies:

- Digital Butterworth filter design using the supported SciPy overload.
- Transfer-function coefficient conversion to zeros, poles and gain using `scipy.signal.tf2zpk`.
- A finite impulse response and sample-index vector.
- MATLAB-style `length`, `nextpow2`, `pi`, and common vector reductions.
- FFT magnitude calculation and pole-stability evaluation.
- Generated Python compilation and execution.

The helper implementations cover the specific scalar/vector cases exercised by these tests. They are not complete replacements for all MATLAB overloads or N-dimensional array behaviour.

### Explicit exclusions remaining

This is not a full Benchmark 4 translation. The following are still unsupported or incomplete:

- Contextual `end` indexing, including `P1_x(2:end-1)`.
- Logical masks, index vectors, and complete MATLAB row/column orientation. Basic scalar, numeric-range, full-colon reads and simple indexed assignment are now supported.
- Analogue `butter(..., 's')` normalization and the complete MATLAB filter-design option set.
- MATLAB RNG stream compatibility and `rng` command handling.
- `fprintf` formatting and command-form statements such as `clear`, `clc`, `close`, and `grid`.
- Figure/subplot state, plotting calls, `xline`, `xlim`, `zplane`, and graphics styling.
- Complete MATLAB `size`, `all`, and `max` behaviour for arbitrary dimensions and overloads.

These are separate semantic/code-generation tasks. They must not be treated as supported merely because their names appear in the mapping registry. The generator remains fail-closed when it encounters a construct without a working emission path.

### Verification and next direction

The isolated Python 3.13 workflow now runs the expanded `scripts/test_codegen.py` after parser, adapter and semantic tests. The new numeric fixture is the Phase 6 verification gate. A passing result verifies this fixture and its helper contracts, not the entire Benchmark 4 file.

Next work should address the remaining Benchmark 4 constructs in dependency order: first MATLAB indexing and indexed assignment (including contextual `end`), then analogue Butterworth/bilinear argument semantics and deterministic-randomness caveats, then plotting/graphics and formatted output. Preserve source-located warnings for real behavioural differences and errors for unsupported constructs. Do not connect this experimental translator to the production request path, add MISS_HIT to production dependencies, merge branches, or remove the custom lexer as part of this phase.


### Phase 6 indexing increment

The generator and compatibility module now support a deliberately bounded indexing subset:

- One-based scalar indexing for vectors.
- One-based numeric range indexing with inclusive MATLAB endpoints.
- Full-colon vector selection.
- Simple one-dimensional indexed assignment.
- MATLAB column-major linear indexing for the one-index vector cases covered by tests.

Contextual `end` remains unsupported and is rejected explicitly rather than emitted as an unresolved Python name. Logical indexing, arbitrary index vectors, full multidimensional linear-index semantics and shape/orientation edge cases remain outside this increment. The code-generation regression test checks scalar reads, range reads, full-colon reads and a scalar indexed write.


## Correctness stages 1–7 follow-up

The current correctness pass and its verification record are maintained in
[transpiler-correctness-stages.md](transpiler-correctness-stages.md). That
document records the implemented fixes, test evidence, bounded support
contracts, unresolved MATLAB-compatibility gaps, architectural decisions and
next steps.

The isolated POC workflow passed on
[run 96](https://github.com/Granzular/plottwist/actions/runs/51928453791).
This does not establish complete MATLAB equivalence or production readiness.

The independent GNU Octave numerical reference fixture is now part of the
isolated workflow. The expanded suite passed on
[run 102](https://github.com/Granzular/plottwist/actions/runs/51929989425),
including all 14 output comparisons. See
[transpiler-correctness-stages.md](transpiler-correctness-stages.md) for the
fixture scope and explicit evidence limitations.

The Octave reference suite now includes both core-language and DSP fixtures.
The successful
[workflow run 126](https://github.com/Granzular/plottwist/actions/runs/51930728235)
compared 31 named outputs: 14 core-language outputs and 17 DSP outputs.
The tested DSP slice includes Butterworth design, row/column filtering,
frequency response, FFT/IFFT, impulse response, transfer-function roots and
stability reductions. See
[transpiler-correctness-stages.md](transpiler-correctness-stages.md) for
tolerances, scope and the GNU Octave versus MATLAB evidence boundary.
