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
- [ ] Confirm the CI run passes on the published wheel.
- [ ] Inspect AST structure and source-location behaviour in CI.
- [ ] Decide whether the package is suitable for production integration.
