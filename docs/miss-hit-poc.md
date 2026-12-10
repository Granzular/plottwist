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

The current follow-up probe is being expanded to print the fields for
`General_For_Statement`, `Reshape` and `Unary_Operation`
from the focused fixture. The previous successful run inventoried these node
types but did not yet print their attributes.


### Loop, indexing and operator fields

The second successful probe run captured these additional fields:

- `General_For_Statement` exposes `n_ident` (loop variable),
  `n_expr` (iteration expression), `n_body` (body), and `t_for`.
- `Unary_Operation` exposes `t_op` and `n_expr`. This is the
  relevant representation to inspect for transpose and other unary operators;
  the actual operator token values still need to be compared across both
  transpose forms.
- `Reshape` appears for colon indexing in the focused fixture and
  retains `t_colon`. A `Reference` holds the base identifier and
  argument list, so colon indexing is represented as an argument expression,
  not as a standalone high-level indexing node.
- `Action` holds the conditional expression and body as `n_expr` and
  `n_body`.
- `Binary_Operation` uses `t_op` and explicit left/right child
  fields, retaining precedence metadata.

These are concrete structural findings, not yet a translation specification.
In particular, token contents/locations and multiple instances of references
and unary operations must be examined before finalizing operator mapping.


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
