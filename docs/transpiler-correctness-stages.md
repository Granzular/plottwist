# Transpiler correctness work — stages 1–7

**Branch:** `feat/miss-hit-parser-poc`  
**Status:** Bounded POC improvements implemented and independently tested; not production-ready.  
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
indexing, logical selection and selected indexed assignment. Full N-D indexing,
contextual `end`, indexed growth/expansion, trailing singleton-dimension
rules and all function-boundary shape conventions remain unsupported.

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
  break/continue, command-form calls or graphics state. These remain
  unsupported unless separately scoped and implemented.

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
- MATLAB RNG sequence compatibility and other unimplemented built-ins.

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

The remaining random-number limitation is exact MATLAB `randn` sequence
compatibility. The compatibility wrapper currently uses NumPy's seeded
MT19937-backed normal generator and emits a semantic warning; it does not
claim the same sample sequence as MATLAB's default Ziggurat transformation.
Graphics and formatted output support remains bounded to the calls and options
used by Benchmark 4. The semantic registry was tightened earlier to remove
mappings without executable generator contracts, including `conv` and
function-form `eps`. The `eps` constant remains available.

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
the DSP/FFT results. This deliberately separates DSP equivalence from the
different seeded `randn` sequences.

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
cases, full N-D array behaviour, pixel-level graphics equivalence or exact
seeded `randn` equivalence. No MathWorks MATLAB runtime has been used.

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

### Remaining numerical compatibility gap: seeded `randn`

The `rng(seed, 'twister')` and `randn(size)` calls execute through a
reproducible NumPy MT19937-backed approximation. The normal transformation is
NumPy's, not MATLAB's. The CI probe confirms that neither NumPy's legacy
`RandomState.standard_normal` nor `Generator(MT19937).standard_normal`
matches GNU Octave's `rng(42,'twister'); randn(...)` sequence.

MathWorks documents the CPU `mt19937ar` stream's default normal transform as
Ziggurat ([MathWorks random-stream documentation](https://www.mathworks.com/help/matlab/math/creating-and-controlling-a-random-number-stream.html)).
Matching that exact stream cannot be inferred from the name "MT19937" alone;
the seed initialization, normal transformation and state consumption matter.
The GNU Octave probe is diagnostic only and is not a MathWorks RNG oracle.
No proprietary MathWorks implementation has been copied or reverse-engineered.
A MathWorks-produced reference vector is still required to validate exact
seeded `randn` equivalence. Until that is available, generated noise and any
downstream result dependent on that noise must not be described as bit-for-bit
MATLAB-equivalent.

### Numerical acceptance

`scripts/test_benchmark4.py` executes the full generated benchmark and checks
its output shapes, finite values, stability result and five generated figures.
It then supplies the exact same generated input vector `x` to GNU Octave and
compares the deterministic DSP pipeline: analogue/digital coefficients,
bilinear transform, roots/poles/gain, filtering, frequency response, impulse
response, FFTs, single-sided spectra and frequency axis. This isolates DSP
translation correctness from the independent random-number sequence.

`scripts/octave_benchmark4_reference.m` is the independent reference source. GNU Octave's `bilinear` API accepts the sample period `T`, unlike MATLAB's sample-rate `fs`; the reference therefore passes `1/fs` to preserve the same transform. The generated Python wrapper follows MATLAB's `fs` contract.
`scripts/test_rng_reference.py` records the RNG comparison against Octave.
GNU Octave is an independent implementation, not MathWorks MATLAB.

**Acceptance decision:** the benchmark's listed DSP, formatting and graphics
operations are implemented and executable. Full numerical equivalence remains
blocked only by exact seeded `randn` compatibility. Do not claim complete
Benchmark 4 equivalence until a MathWorks reference vector has been compared.
The custom lexer and Groq translation path remain untouched; this work remains
isolated on `feat/miss-hit-parser-poc`.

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

The Benchmark 4 harness passes. The workflow explicitly reports the remaining
seeded `randn` sequence limitation; it does not silently count that as exact
MATLAB numerical parity. The subsequent documentation-only update records the
MathWorks reference requirement.

## Architectural decisions and boundaries

1. Keep MISS_HIT isolated behind the adapter; Plottwist owns its IR.
2. Preserve MATLAB shape consistently at literals, indexing and library
   boundaries. Normalize external library outputs in compatibility wrappers.
3. Semantic support and executable support must remain aligned and tested.
4. Unsupported constructs fail closed. Do not emit plausible but incorrect
   Python.
5. GNU Octave is an independent reference engine for bounded fixtures, not
   MathWorks MATLAB.
6. Keep this work on `feat/miss-hit-parser-poc`. Do not merge into `main`,
   add MISS_HIT to production dependencies, alter the Groq path or remove the
   custom lexer as part of this pass.

## Next directions

1. Obtain a MathWorks-generated seeded `randn` reference and decide whether
   exact MATLAB Ziggurat sequence equivalence is required. Do not claim it
   based on Octave or NumPy-only tests.
2. Expand reference coverage for nonzero filter initial conditions, additional
   `freqz` argument forms and Butterworth options outside the tested subset.
3. Extend N-D indexing, contextual `end`, scalar expansion and empty-array
   behaviour only with explicit shape/bounds contracts.
4. Add pixel-level graphics checks and broaden graphics-property support only
   when required by actual benchmark inputs.
5. Reassess the expanded acceptance suite before considering production
   integration.

