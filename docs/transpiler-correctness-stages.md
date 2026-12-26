# Transpiler correctness work — stages 1–7

**Branch:** `feat/miss-hit-parser-poc`  
**Status:** Experimental native transpiler; bounded POC improvements implemented and independently tested; selectable workspace integration added on this branch, pending integration CI and local verification; not production-ready.  
**Baseline:** `40cfc9fc5d156a1d22d71a62238438fe4fa449c9`

This record separates implementation, test evidence, known limitations and
architectural decisions. A passing fixture establishes behaviour only for the
constructs and argument forms it exercises.

## Stage 1 — Correctness defects

### Element-wise left division

The original D02 audit finding was overstated: the generator already emitted
right divided by left for MATLAB `.\\`. The correction was to make code
generation consult the semantic `reverse_operands` annotation generically.
The regression fixture verifies `[2 4].\\[8 12]` produces `[4 3]`.

### MISS_HIT multiple-output assignment

MISS_HIT 0.9.44 uses `Compound_Assignment_Statement` for multiple-output
assignment such as `[b, a] = butter(...)`; it is not an augmented operator
such as `+=`. The AST exposes targets in `l_lhs` and the right-hand
expression in `n_rhs`. The adapter now preserves every target, and a real
parser fixture verifies the two-output form.

### Diagnostics

`CodeGenerationResult` carries semantic diagnostics for both successful and
failed generation. Parser and adapter diagnostics remain attached to the
script/IR and semantic analysis. A single aggregate pipeline result covering
all stages is still a possible future API improvement, not part of this pass.

## Stage 2 — MATLAB array orientation

**Partially implemented.**

- Matrix literals emit at least two-dimensional NumPy arrays.
- MATLAB colon expressions return row-shaped arrays, including empty ranges.
- Transpose helpers promote NumPy 1-D values to row vectors before transposing.
- `A(:)` returns a column vector in MATLAB column-major order.
- Bounded one-index vector reads support numeric ranges and logical masks.
- Indexed reads and writes reject zero, negative and out-of-bounds numeric
  indices rather than inheriting NumPy's negative-index behaviour.
- Colon-range `for` loops iterate values rather than rows.

The Octave fixtures verify row/column construction, transpose, linear
indexing, logical selection and selected indexed assignment. Contextual
`end` is implemented for the tested linear-index and range forms, including
`2:end-1`. Full N-D indexing, indexed growth/expansion,
trailing singleton-dimension rules and all function-boundary shape conventions
remain unsupported.

## Stage 3 — Semantic and executable contracts

Implemented:
- Semantic and generator registries contain the same accepted function names;
  an automated parity assertion guards that contract.
- Semantic function targets now identify the compatibility wrappers actually
  used by generated code.
- Semantic operator helper targets identify the Plottwist compatibility
  module.
- The generator honours `reverse_operands`.
- Element-wise logical AND/OR use NumPy logical operations.
- Scalar short-circuit AND/OR emit Python short-circuit expressions.
- Diagnostics survive the semantic-to-code-generation boundary.

Outstanding:
- The semantic and generator registries remain separate definitions. The
  parity test prevents name drift, but a single canonical function-spec
  registry could remove duplicated metadata in a later refactor.
- Scalar-only short-circuit operands are expected; explicit semantic
  validation of array-valued short-circuit expressions remains incomplete.
- There is no single result object aggregating parser, adapter, semantic and
  generation diagnostics end-to-end.

## Stage 4 — Parser adapter and IR

Implemented:
- Confirmed the pinned MISS_HIT multiple-output assignment AST fields and
  adapted them into the Plottwist-owned IR.
- Added real parser fixtures for multiple-output assignments and logical
  binary operations.
- Unsupported syntax continues to fail closed rather than being guessed into
  Python.

Outstanding:
- Adapter fixtures do not yet cover every parser node.
- The IR does not model all MATLAB control flow, functions, switch statements,
  break/continue or general graphics state. Command-form calls are supported
  only for the benchmark's bounded commands (`clear`, `clc`, `close all`,
  `grid on`); broader command syntax remains unsupported.

## Stage 5 — MATLAB compatibility helpers

Implemented and exercised for bounded cases:
- Row/column-aware transpose and conjugate transpose.
- Inclusive colon ranges and MATLAB-shaped vector indexing.
- Column-major linear indexing and selected logical indexing/assignment.
- MATLAB-style default reduction dimension for the exercised `max` and
  `all` cases.
- `size` and `length` for scalars and the tested 1-D/2-D forms.
- Shape-aware wrappers for `butter`, `bilinear`, `filter`, `freqz`, `fft`,
  `ifft`, `tf2zp` and `impz`.
- Filter and transform defaults use the first nonsingleton dimension for the
  tested row and column vector cases.
- `freqz` corrects SciPy's `(frequency, response)` return order to the
  MATLAB-style `[response, frequency]` contract.
- `impz` returns a column impulse response and row sample-index vector,
  matching the observed Octave output fixture.

Outstanding:
- Filter initial conditions and non-default dimensions.
- Butterworth forms outside the implemented analogue low-pass `s` and digital low/high/bandpass/bandstop subset.
- All `freqz` argument forms and multidimensional axis rules.
- Full N-D `size`, reductions with dimension arguments, two-input `max`,
  complete indexing semantics and assignment expansion.
- Additional RNG generator modes and argument forms outside the implemented explicit-seed twister / randn(size) subset.

## Stage 6 — DSP coverage expansion

Benchmark 4 support was expanded across the existing DSP family and its
script-level output/graphics operations:
- Analogue low-pass and digital Butterworth coefficient generation.
- Bilinear analog-to-digital transformation.
- Row- and column-vector zero-state filtering.
- Frequency response and frequency-axis outputs.
- Row- and column-vector FFT/IFFT, including the single-sided spectrum path.
- Impulse response and sample-index outputs.
- Transfer-function zeros, poles, gain, peak-pole reduction and stability.
- The benchmark's `fprintf` formats and five-figure Matplotlib graphics subset.

The RNG implementation uses the pinned NumPy runtime's seeded MT19937-backed
normal generator. Its contract is repeatable output for the same seed, state
and call sequence within a Plottwist release, together with statistically
appropriate normal samples. Exact sample-by-sample identity with MATLAB is
deliberately not required because Plottwist does not target one MATLAB
release's internal random stream. Dedicated tests verify deterministic replay
and broad normal-distribution properties. Graphics and formatted output
support remains bounded to the calls and options used by Benchmark 4. The
semantic registry was tightened earlier to remove mappings without executable
generator contracts, including `conv` and function-form `eps`. The `eps`
constant remains available.

## Stage 7 — Numerical acceptance

**Bounded GNU Octave reference coverage plus a full Benchmark 4 execution
check.**

Two earlier MATLAB-compatible source fixtures remain in the repository:

- `scripts/octave_reference_source.m`: 14 core-language outputs covering
  matrix construction, orientation, transpose, indexing, colon ranges,
  assignment, element-wise operators and logical masks.
- `scripts/octave_dsp_reference_source.m`: 17 DSP outputs covering
  Butterworth design, filtering, frequency response, FFT/IFFT, impulse
  response, roots/gain and stability for selected row/column cases.

The full Benchmark 4 harness adds 28 deterministic DSP outputs. It executes
the generated program, checks its intermediate arrays and five figure objects,
then sends the exact same generated input vector `x` to GNU Octave and compares
the DSP/FFT results. This isolates deterministic DSP equivalence from the
independent random streams used to construct the noisy input.

`scripts/test_octave_reference.py` and `scripts/test_benchmark4.py` save
reference outputs to temporary MAT-files and compare values and exact MATLAB
array shapes. GNU Octave and `octave-signal` are installed only in the POC CI
job; neither is a Plottwist runtime dependency. The Octave Benchmark 4 fixture
passes `1/fs` to its `bilinear` API because Octave accepts sample period
`T`, whereas MATLAB's `bilinear` accepts sample rate `fs`.

Core outputs use `rtol=1e-12` and `atol=1e-12`. The original DSP fixture
uses `rtol=1e-9` and `atol=1e-11`, except its repeated zero cluster at -1,
which uses `rtol=1e-5` and `atol=2e-5`. Benchmark 4's fifth-order zero
cluster is more ill-conditioned: individual roots use `rtol=5e-4` and
`atol=5e-4`, while the polynomial reconstructed from those roots is also
compared at `rtol=1e-8` and `atol=1e-10`. Deep stopband
`magnitude_db` bins use `rtol=1e-7` and `atol=2e-5` dB because the
response is close to the floating-point floor. Phase is compared only where
both responses exceed -120 dB; phase is not numerically meaningful at near-zero
response. Pole roots and other numeric outputs retain strict comparisons.

**Evidence boundary:** GNU Octave is an independent implementation of MATLAB,
not MathWorks MATLAB. These tests establish parity for the explicit fixtures
and Benchmark 4's deterministic DSP path given an identical input vector.
They do not establish universal MATLAB compatibility, all numerical edge
cases, full N-D array behaviour or pixel-level graphics equivalence. No
MathWorks MATLAB runtime has been used. Exact seeded random-sequence matching
is outside the Plottwist compatibility contract.

## Full Benchmark 4 acceptance assessment

The complete source, `docs/benchmark4.m`, now passes through the native
parser, IR adapter, semantic analysis and Python generator. The generated
program is executed under Matplotlib's noninteractive Agg backend and is
required to create all five figures.

### Implemented for this benchmark

- Analogue low-pass Butterworth design through `butter(n, Wn, 's')`.
- Digital Butterworth low-pass design, including explicit `'low'` option.
- Bilinear analog-to-digital transformation.
- Zero-state filtering, frequency response, transfer-function roots/gain,
  pole magnitude/stability reduction and finite impulse response.
- MATLAB-shaped FFT/IFFT, first-nonsingleton-axis unwrap, and the complete
  single-sided spectrum pipeline.
- Contextual `end` in linear indexing and indexed assignment, including
  `2:end-1`.
- MATLAB command forms used by the benchmark: `clear`, `clc`, `close all`,
  and `grid on`.
- Formatted output for the conversion tokens used by the benchmark:
  `%d`, `%s`, and floating-point formats.
- The benchmark's plotting subset: `figure`, `subplot`, `plot`, `stem`,
  `grid`, `title`, `xlabel`, `ylabel`, `xline`, `xlim`, and `zplane`.

These wrappers are intentionally scoped to the argument forms and graphics
properties used by this source. They are not a general MATLAB graphics or
format-string implementation.

### RNG semantics and acceptance

`rng(seed, 'twister')` initializes the pinned NumPy MT19937-backed generator,
and `randn(size)` generates normally distributed pseudorandom samples. The
contract is deterministic replay within a Plottwist release: the same seed,
initial state and sequence of calls produce the same output. Plottwist does
not require the resulting sample array to match MATLAB's internal sequence.
This is an intentional semantic compatibility decision, not an unresolved
limitation.

`scripts/test_rng_semantics.py` verifies seed-reset reproducibility, state
advancement, requested output shape, and broad normal-distribution properties.
The test uses a fixed seed and a sufficiently large sample so the statistical
checks are repeatable.

### Numerical acceptance

`scripts/test_benchmark4.py` executes the full generated benchmark and checks
its output shapes, finite values, stability result and five generated figures.
It then supplies the exact same generated input vector `x` to GNU Octave and
compares the deterministic DSP pipeline: analogue/digital coefficients,
bilinear transform, roots/poles/gain, filtering, frequency response, impulse
response, FFTs, single-sided spectra and frequency axis. This isolates DSP
translation correctness from the independent random-number sequence.

`scripts/octave_benchmark4_reference.m` is the independent reference source. GNU Octave's `bilinear` API accepts the sample period `T`, unlike MATLAB's sample-rate `fs`; the reference therefore passes `1/fs` to preserve the same transform. The generated Python wrapper follows MATLAB's `fs` contract.
GNU Octave is an independent implementation, not MathWorks MATLAB.

**Acceptance decision:** the benchmark's listed DSP, formatting, graphics and
RNG semantics are implemented and executable for the exercised forms. Exact
MATLAB random-sequence identity is not required. The custom lexer and Groq
translation path remain untouched; this work remains isolated on
`feat/miss-hit-parser-poc`.

## Verification

The expanded isolated Python 3.13 / MISS_HIT 0.9.44 workflow passed on
commit `ee1cf069f7f3e7d81e12f43c41c3f067afcc9f44`:
[GitHub Actions run 179](https://github.com/Granzular/plottwist/actions/runs/51951531612).

All workflow steps passed:
- Parser compatibility and AST inspection.
- AST-to-IR adaptation, including zero-argument and command-form commands.
- Semantic analysis and semantic/generator registry parity.
- Native Python generation and regression checks, including contextual
  `end` indexing.
- GNU Octave core-language comparisons (14 outputs).
- GNU Octave DSP comparisons (17 outputs).
- Full Benchmark 4 parse/adapt/generate/execute check.
- Five generated figures and 28 deterministic DSP outputs compared with
  GNU Octave using the exact same input vector.

The Benchmark 4 harness passes. The RNG semantic tests separately verify
reproducibility and statistical behaviour within the pinned Plottwist runtime.
The acceptance criteria do not require MATLAB's exact seeded sequence.

## Architectural decisions and boundaries

1. Keep MISS_HIT isolated behind the adapter; Plottwist owns its IR.
2. Preserve MATLAB shape consistently at literals, indexing and library
   boundaries. Normalize external library outputs in compatibility wrappers.
3. Semantic support and executable support must remain aligned and tested.
4. Unsupported constructs fail closed. Do not emit plausible but incorrect
   Python.
5. GNU Octave is an independent reference engine for bounded fixtures, not
   MathWorks MATLAB.
6. Keep this work on `feat/miss-hit-parser-poc`. The native engine is now a
   selectable alternative in the workspace; Groq remains the default and its
   translation implementation is unchanged. MISS_HIT stays in the development
   dependency group pending GPL-3-or-later/MIT licensing review. Do not merge
   into `main`, enable the native engine in production, or remove the custom
   lexer as part of this pass.

## Next directions

1. Expand reference coverage for nonzero filter initial conditions, additional
   `freqz` argument forms and Butterworth options outside the tested subset.
2. Extend N-D indexing, contextual `end`, scalar expansion and empty-array
   behaviour only with explicit shape/bounds contracts.
3. Add pixel-level graphics checks and broaden graphics-property support only
   when required by actual benchmark inputs.
4. Reassess the expanded acceptance suite before considering production
   integration.

