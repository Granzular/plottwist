# DSP Practicals — Part 1 Specification

## Document status

- **Status:** Part 1 scope adopted; Signal Generation and Signal Operations calculation contracts documented.
- **Implementation status:** Signal Generation and Signal Operations calculation modules and the Signal Visualisation renderer are implemented. The visualisation workspace now consumes signals through the shared lab hand-off contract. Student-facing Generation and Operations producer workflows remain outstanding.
- **Audience:** Future contributors implementing the frontend DSP practicals.
- **Normative language:** "Must" and "must not" describe requirements. "Should" describes a strong recommendation. Anything marked "open decision" must be settled before the affected behaviour is implemented.
- **Scope:** This document defines the agreed Part 1 boundaries and the implementation contracts for Signal Generation and Signal Operations. It is not permission to expand the practicals into later CSC 311 topics.

This document is the implementation reference for Part 1. If implementation work exposes a genuine mathematical or technical conflict, document the conflict and obtain a decision before changing an adopted requirement. Do not silently reinterpret this specification.

## 1. Part 1 overview

Part 1 contains exactly three independent student-facing experiments:

1. **Generation of Basic Signals** — construct basic continuous-time and discrete-time signals.
2. **Operations on Discrete-Time Signals** — transform one discrete-time signal or combine multiple sequences.
3. **Visualisation and Representation of Signals** — display and compare generated or transformed signals.

These are individual experiments, not parent categories. The Labs page must present these three choices directly and must not add a category-selection layer or nest experiments under another heading. Internally, the experiments may reuse calculation and rendering modules. Each experiment follows its own predefined workflow and exposes only the parameters relevant to that workflow; arbitrary module insertion, removal, or rearrangement is not part of the initial student experience.

### 1.1 Signal Generation scope

The initial signal catalogue is:

- Impulse
- Step
- Ramp
- Sine
- Cosine
- Exponential
- Square

Each applicable signal is available in continuous-time and discrete-time forms.

Generation requirements and conventions:

- Continuous-time signals are represented by numerical evaluation over a finite, uniformly spaced time grid.
- Discrete-time signals are represented by integer-indexed sequences.
- The continuous-time evaluation interval and resolution are explicit inputs.
- A discrete-time interval uses integer start and end indices, inclusive.
- The initial square wave is bipolar and has a fixed 50% duty cycle.
- A continuous-time ideal impulse is represented symbolically as a Dirac delta, not as an ordinary finite-valued sample or an artificially narrow spike.
- A discrete-time impulse is an ordinary sequence with a nonzero sample at its specified index.

The signal generator is deterministic, validates its inputs, and returns signal data. It does not render charts.

### 1.1.1 Signal Generation calculation contract

The calculation API is exported from `static/js/dsp/generation/index.js`. Each generator accepts one options object. The domain and all mathematical parameters are explicit; generators do not infer defaults from UI state.

Common sampling options:

| Domain | Required fields | Rules |
|---|---|---|
| Continuous | `domain: "continuous"`, `start`, `end`, `step` | All values are finite; `end > start`; `step > 0`; the interval must contain a whole number of steps. Both endpoints are included. |
| Discrete | `domain: "discrete"`, `start`, `end` | Start and end are safe integers; `end >= start`; every integer index from start through end is included, so a one-sample sequence is valid. A `step` option is invalid. |

Generated continuous numerical signals contain between 2 and 1,000,000 samples; discrete numerical signals contain between 1 and 1,000,000 samples. Continuous coordinates are constructed uniformly from the supplied start and step, with the aligned end as the final coordinate. Discrete coordinates are integer indices. Invalid or non-aligned grids are rejected; generators do not silently truncate or extend the requested interval.

The public functions and mathematical definitions are:

| Function | Required family parameters | Definition |
|---|---|---|
| `generateImpulse(options)` | `location`, `weight` | Continuous: symbolic Dirac delta at `location` with `weight`. Discrete: zero sequence except for `weight` at the matching integer index; if the location is outside the requested interval, all samples are zero. |
| `generateStep(options)` | `amplitude`, `origin` | `A u(x-x₀)`, zero for `x < x₀` and `A` for `x ≥ x₀`. |
| `generateRamp(options)` | `slope`, `origin` | `m(x-x₀)u(x-x₀)`, zero before the origin and rising linearly from it. |
| `generateSine(options)` | `amplitude`, `frequency`, `phase`, `offset` | `A sin(2πfx + φ) + B`. |
| `generateCosine(options)` | `amplitude`, `frequency`, `phase`, `offset` | `A cos(2πfx + φ) + B`. |
| `generateExponential(options)` | `amplitude`, `rate`, `origin` | `A exp(r(x-x₀))`. Positive, negative, and zero rates represent growth, decay, and a constant respectively. |
| `generateSquare(options)` | `amplitude`, `frequency`, `phase` | Bipolar square wave with levels `+A` and `-A`, fixed 50% duty cycle. The first half-cycle is `+A`; the second is `-A`. |

Here `x` is the continuous coordinate `t` or discrete index `n`. Frequency is measured in cycles per unit of the independent variable (Hz for seconds); phase is in radians. Frequency must be positive. Phase is applied as `2πfx + φ`. At the square-wave half-cycle boundary, the negative level applies; at the cycle boundary, the positive level applies.

Amplitude, offset, slope, rate, origin, location, weight, frequency, phase, start, end, and step must be finite real JavaScript numbers. Discrete impulse locations must be safe integers. Discrete start/end indices must be safe integers. Calculated samples and generated coordinates must remain finite; overflow is rejected. The signed exponential rate is intentionally unrestricted apart from finiteness, subject to finite output samples.

The continuous-time impulse is the only generator that does not return a numerical grid. It returns the symbolic impulse object required by section 3.2 and does not accept start/end/step. The discrete impulse uses the ordinary numerical signal object. Other generators return the numerical signal object from section 3.1.

Numerical signal metadata records the generator and its explicit family parameters. Metadata is descriptive and is not needed to interpret the coordinates or samples. Generation does not mutate options, render charts, use the DOM, call the backend, or invoke Groq.

The implementation uses native JavaScript Number arithmetic (IEEE 754 double precision). It rejects non-finite outputs and does not interpolate, clamp, round, or coerce parameters. Tests compare floating-point results with tolerances where appropriate.

### 1.2 Signal Operations scope

The adopted operation catalogue contains eight operations:

1. Amplitude scaling
2. Amplitude shifting
3. Addition
4. Subtraction
5. Multiplication
6. Time shifting
7. Time reversal
8. Time scaling

Discrete-time time scaling is initially restricted to integer-factor expansion and compression. Fractional-index interpolation is excluded.

### 1.3 Signal Visualisation scope

The initial visualisation capabilities are:

- Continuous-time line plots.
- Discrete-time stem plots.
- Overlay/comparison plots for compatible signals.
- Separate plots for independent inspection.
- Correct symbolic representation of an ideal continuous-time impulse.

Visualisation consumes signal data. It must not implement signal generation or signal-operation mathematics.

### 1.3.1 Signal Visualisation calculation and rendering contract

The visualisation layer consumes the shared signal objects defined in section 3. It does not generate, transform, interpolate, or otherwise modify signal samples. Signals are supplied by the other laboratory experiments through the session-scoped hand-off defined in section 12.

#### Charting library

Use **Chart.js 4.6.3** for the initial renderer. It provides responsive Canvas charts, linear axes, legends, tooltips, and a plugin API. Its built-in min/max decimation is limited to line datasets, so discrete stem rendering uses a small Plottwist-owned display decimator. Only the Chart.js components required by this visualiser should be registered; do not add a second charting library or a time-axis adapter.

- [Chart.js documentation](https://www.chartjs.org/docs/latest/)
- [Responsive charts](https://www.chartjs.org/docs/latest/configuration/responsive.html)
- [Data decimation](https://www.chartjs.org/docs/latest/configuration/decimation.html)
- [Plugin API](https://www.chartjs.org/docs/latest/developers/plugins.html)

Chart.js is a rendering dependency only. It must not be imported by signal generation or signal operations modules.

#### Plot types and compatibility

- Continuous numerical signals render as straight line plots against their actual continuous coordinates. Do not use curve smoothing.
- Discrete numerical signals render as stem plots: each sample has a vertical stem from zero to its value and a marker at the sample coordinate.
- A plot contains signals from one domain only. Continuous and discrete signals cannot be overlaid.
- Continuous signals may use different valid uniform grids. Discrete signals may represent different integer-index ranges. Overlay uses each signal's own coordinates on the shared linear x-axis; it does not interpolate, resample, or align samples.
- A symbolic continuous impulse may be plotted alone or overlaid with continuous numerical signals. A discrete impulse is an ordinary numerical sequence and uses the stem renderer.
- Separate plots are separate chart instances. A chart instance must be destroyed before its canvas is reused.

#### Axes, legends, and interaction

- The horizontal axis is labelled `t (s)` for continuous signals and `n` for discrete signals. The vertical axis is labelled `Amplitude` unless the caller supplies a clearer label.
- The zero level must remain visible because it is the stem baseline and the reference for signal polarity.
- Each signal receives a distinct, consistent series style. Legends identify the supplied signal labels; absent labels use stable generated names.
- Tooltips identify the signal and report the actual coordinate and sample value.
- Charts resize with their containing layout. The canvas must have a dedicated, relatively positioned responsive container.
- Initial rendering disables animation to reduce CPU use and avoid unnecessary motion on low-resource devices.
- The canvas exposes an accessible text label describing the plot. The surrounding practical UI remains responsible for explanatory text and any tabular sample inspection.

#### Symbolic continuous-time impulse

A symbolic impulse is not converted to a finite sample or assigned a finite peak amplitude. Render it as a vertical arrow from the zero axis, with direction indicating the sign of its weight and an adjacent label identifying its location and weight. The arrow length is diagrammatic and must not be interpreted as a measured amplitude. When impulses are present, the finite y-axis range must leave room on both sides of zero for the arrows.

#### Large datasets

- Continuous line datasets use Chart.js min/max decimation when needed. The original signal object and its sample arrays remain unchanged.
- Discrete stem datasets use display-only min/max bucket reduction when the sample count exceeds the current canvas display budget. Preserve the first/last samples and local minima/maxima in each bucket. The original sequence remains unchanged.
- When display reduction occurs, the UI must disclose that the plot is simplified and report the original and displayed sample counts. This is a rendering optimisation, not a signal operation.
- No zoom/pan plugin, signal export, frequency-domain display, or interactive signal editing is included in this initial visualisation phase.

#### Module boundary

The pure plot-model preparation and display-decimation functions must be testable in Node without a DOM or Canvas. The Chart.js adapter exposes `renderSignalPlot(canvas, signals, options)`, `getSignalPlotDisplayInfo(chartOrCanvas)`, and `destroySignalPlot(chartOrCanvas)`. Display information reports original and rendered sample counts and whether the current view is simplified. The adapter owns chart creation, responsive rendering, plugin drawing, and chart destruction. The Signal Visualisation workspace integrates the renderer with the existing generation API. The workspace owns practical controls, plot selection, and tabular sample inspection.
### 1.4 Topics outside Part 1

The following are not part of these three initial module families:

- Sampling and reconstruction.
- Discrete-time LTI system analysis.
- Convolution and correlation.
- Differentiation and integration.
- DFT and FFT.
- Z-transform.
- FIR and IIR filter design.
- Filtering and frequency-response analysis.
- Noise and random-signal generation.
- Arbitrary waveform or user-expression construction.

These topics may be specified as later practicals. They must not be pulled into Part 1 as incidental dependencies.

## 2. Technical and architectural requirements

### 2.1 Execution environment

- DSP practical modules are frontend-native JavaScript ES modules.
- Modules are dynamically imported by the frontend when needed.
- Numerical calculations execute in the browser.
- DSP calculations must not be sent to the Django Python subprocess or Groq MATLAB translation workflow.
- Do not introduce arbitrary student-supplied JavaScript execution.
- Use native JavaScript unless a concrete requirement justifies an additional dependency.
- Calculation modules must be testable without rendering a page or mounting the UI.

### 2.2 Separation of responsibilities

Keep these responsibilities separate:

- **Practical/UI layer:** presents the predefined practical, collects permitted parameters, and displays validation or execution feedback.
- **Module loading/registry layer:** resolves and dynamically imports the modules required by a practical.
- **Calculation modules:** validate domain inputs and perform deterministic calculations.
- **Visualisation layer:** renders supplied signal data.

A calculation module must not depend on DOM elements, Django templates, UI framework components, or charting-library objects. The visualisation layer may depend on the chosen charting library; calculation modules must not.

### 2.3 Determinism and numerical behaviour

- The same valid input must produce the same output.
- Do not use random values in these operations.
- Do not mutate caller-owned input objects or arrays.
- Reject non-finite numeric parameters and non-finite signal samples.
- JavaScript Number arithmetic uses IEEE 754 double precision. Tests must use tolerances for floating-point comparisons where appropriate; do not rely on exact equality for general calculated decimal values.
- Do not silently round, clamp, interpolate, or coerce invalid input.
- Any tolerance used for coordinate compatibility must be centralized and documented, not scattered as unrelated magic numbers.

## 3. Shared signal data contract

All numerical generation and operation modules must use the following shared signal representation. Property names and exported operation function names are now fixed by this specification.

### 3.1 Numerical signal object

```js
{
  kind: "signal",
  signalType: "sine",
  domain: "discrete",
  axis: {
    symbol: "n",
    unit: "sample",
    coordinates: [/* integer indices */]
  },
  samples: [/* finite numeric samples */],
  metadata: {}
}
```

The fields are normative:

| Field | Requirement |
|---|---|
| `kind` | Literal `"signal"` for every numerical signal. |
| `signalType` | One of `"impulse"`, `"step"`, `"ramp"`, `"sine"`, `"cosine"`, `"exponential"`, `"square"`, or `"composite"`. |
| `domain` | `"continuous"` or `"discrete"`. |
| `axis.symbol` | `"t"` for continuous-time or `"n"` for discrete-time. |
| `axis.unit` | `"s"` for continuous-time or `"sample"` for discrete-time in Part 1. |
| `axis.coordinates` | Independent-variable coordinates, in strictly increasing order. |
| `samples` | Finite real sample values; each position corresponds to the coordinate at the same position. |
| `metadata` | A plain object for optional provenance and operation details. It is not required to interpret the signal. |

Use camelCase for JavaScript object properties. Do not add redundant aliases such as `values`, `independent_variable`, or `signal_type`.

For generated signals, `signalType` identifies the generated family. Unary operations preserve the input `signalType`. Binary addition, subtraction, and multiplication return `signalType: "composite"`. Metadata should record the operation and relevant source signal types without copying complete source arrays into metadata.

The axis symbol and unit must agree with the domain. Reject inconsistent combinations rather than silently correcting them.

### 3.2 Symbolic continuous-time impulse

The ideal continuous-time impulse is a separate discriminated object and must not contain numerical sample arrays:

```js
{
  kind: "impulse",
  signalType: "impulse",
  domain: "continuous",
  location: 0,
  weight: 1,
  metadata: {
    representation: "dirac-delta"
  }
}
```

Its `location` and `weight` must be finite real numbers. This symbolic object is valid for generation and visualisation only under the initial scope. Numerical operation functions must reject it as specified in section 4.10.

A discrete-time impulse uses the ordinary numerical signal object with `kind: "signal"`, `signalType: "impulse"`, and integer coordinates.

### 3.3 Shared validation rules

Requirements:

- `axis.coordinates` and `samples` have equal lengths. Generated signals must be non-empty. A derived discrete-time compression result may be empty when no input index is divisible by the compression factor; this is the sole initial exception. Consumers, including visualisation, must handle that empty result explicitly.
- Every sample corresponds to the coordinate at the same array position.
- Discrete coordinates are integers and strictly increasing.
- Continuous coordinates are finite, strictly increasing, and contain at least two points so that a uniform grid spacing can be established. Generated continuous grids are uniformly spaced. A continuous signal with fewer than two points is invalid in this initial contract.
- Numerical samples are finite real JavaScript numbers.
- Metadata describes provenance or operation details; it must not be required to interpret the signal arrays.
- Returned outputs are new objects and new arrays. Input objects and arrays remain unchanged.
- A valid numerical signal must use the axis symbol and unit prescribed for its domain.
- An empty numerical signal is valid only for a discrete-time compression result that retains no input indices. Such a result must carry `metadata.emptyResult: "discrete-time-compression"`. Non-empty signals must not carry this marker. Operations that preserve an empty result must preserve the marker; binary operations may combine an empty operand with a non-empty operand using the documented zero-extension rule. Combining two empty signals is rejected because there is no represented coordinate range.

## 4. Signal Operations — normative specification

### 4.1 General contract

Each operation:

1. Receives one or more valid signal objects and its explicit operation parameters.
2. Validates the input structure, domain, coordinate data, samples, and operation-specific parameters.
3. Applies the mathematical operation using the conventions in this document.
4. Returns a new standardized signal object (or a clear validation/compatibility error).
5. Does not mutate any input.
6. Does not plot, access the DOM, make network requests, or perform backend execution.

Operation functions must not infer missing parameters from UI state. Defaults, where a practical provides them, belong in the practical configuration and must be passed explicitly.

The public calculation API uses these named ES module exports and positional arguments:

```js
scaleAmplitude(signal, factor)
shiftAmplitude(signal, offset)
addSignals(left, right)
subtractSignals(left, right)
multiplySignals(left, right)
shiftTime(signal, amount)
reverseTime(signal)
scaleTime(signal, factor, mode)
```

Each function returns a new signal object or throws a documented `TypeError` for malformed structure/type inputs and a `RangeError` for finite-but-out-of-range or mathematically incompatible parameters/coordinates. Do not return error-shaped objects from calculation functions. The practical/UI layer catches these errors and presents user-facing feedback. Error messages must identify the invalid field or incompatibility without exposing internal stack traces.

The shared signal-contract module owns structural validation and coordinate comparison. Operation modules must call that shared validation rather than maintain competing validators. Keep internal helper functions private unless another module has a concrete need to import them.

### 4.2 Amplitude scaling

**Purpose:** Multiply every sample by a scalar.

`y(t) = A*x(t); y[n] = A*x[n]`

Input:
- One numerical signal.
- A finite real scalar (A).

Rules:
- Apply the scalar to every sample.
- Negative and zero scalars are valid.
- Preserve the domain and independent-variable coordinates.
- Return a new signal with updated values.
- Do not change the time coordinates.

### 4.3 Amplitude shifting

**Purpose:** Add a constant offset to every represented sample.

`y(t) = x(t) + B; y[n] = x[n] + B`

Input:
- One numerical signal.
- A finite real offset (B).

Rules:
- Add (B) to each value in the supplied finite representation.
- Preserve the domain and independent-variable coordinates.
- The operation applies to the represented interval only; it does not invent samples outside the input's represented range.
- Return a new signal.

### 4.4 Addition

**Purpose:** Add two signals point by point.

`y(t) = x1(t) + x2(t); y[n] = x1[n] + x2[n]`

Input:
- Two numerical signals.
- Both signals must have the same domain.

Compatibility rules:
- Discrete signals use integer indices. Their represented index ranges may differ. Align by index, not by array position. The result spans the union of the represented index ranges. Each operand is treated as zero at every result index it does not represent, including indices outside that operand's represented range. This is an explicit zero-extension convention for these finite practical signals; it is not a claim that every physical signal is zero outside the displayed interval.
- Continuous signals must use compatible uniform evaluation grids: equal spacing and the same grid lattice within the documented coordinate tolerance. Their represented ranges may differ. The result spans the union of the represented coordinate ranges. Each operand contributes zero at result coordinates outside its represented range. This is an explicit finite-record zero-extension convention; it does not infer the unknown behaviour of an underlying continuous-time signal outside its displayed interval.
- If continuous grid spacing or lattice alignment is incompatible, reject the operation. Do not interpolate or resample implicitly.
- Do not combine continuous-time and discrete-time signals.

Output:
- A new signal on the aligned result coordinates.
- Values are the pointwise sum.
- Metadata identifies addition and the source signal types as appropriate.

### 4.5 Subtraction

**Purpose:** Subtract the second signal from the first point by point.

`y(t) = x1(t) - x2(t); y[n] = x1[n] - x2[n]`

Use the same domain, coordinate alignment, union-range, zero-extension, and incompatibility rules as addition. Operand order is significant and must be preserved.

### 4.6 Multiplication

**Purpose:** Multiply two signals point by point.

`y(t) = x1(t)*x2(t); y[n] = x1[n]*x2[n]`

Use the same domain and coordinate compatibility rules as addition and subtraction.

For a coordinate present in only one represented operand range, the other operand contributes zero. Therefore, the product is zero at that coordinate. Do not align by array position or interpolate.

### 4.7 Time shifting

**Purpose:** Translate a signal along its independent-variable axis without changing its sample amplitudes.

Continuous-time:

`y(t) = x(t - t0)`

Discrete-time:

`y[n] = x[n - n0]`

Input:
- One numerical signal.
- Continuous: finite real shift (t_0).
- Discrete: integer shift (n_0).

Rules:
- Shift every independent-variable coordinate by the requested amount.
- Preserve sample order and sample values.
- Positive shifts move the represented signal to the right; negative shifts move it to the left.
- Do not implement shifting by changing array values or by padding an arbitrary number of samples.
- Return a new signal.

### 4.8 Time reversal

**Purpose:** Reflect a signal around the origin.

`y(t) = x(-t); y[n] = x[-n]`

Rules:
- Negate every independent-variable coordinate.
- Preserve each sample's association with its original signal value.
- Return coordinates in strictly increasing order. The implementation may reorder coordinate/value pairs after negation to satisfy the shared data contract.
- Do not merely reverse the values array while leaving the original coordinates unchanged.
- Return a new signal.

### 4.9 Time scaling

**Purpose:** Compress or expand a signal along its independent-variable axis.

Continuous-time:

`scaleTime(signal, factor)` with no `mode` argument.

`y(t) = x(a*t), where a > 0`

Rules:
- (a) is a finite positive real number.
- (a>1) compresses the signal in time.
- (0<a<1) expands the signal in time.
- Transform coordinates consistently with the equation: an input coordinate (t_x) maps to output coordinate (t_y=t_x/a).
- Preserve sample values and their coordinate association.
- Negative scaling factors are excluded because time reversal is a separate operation.

Discrete-time:

`scaleTime(signal, factor, mode)` requires an explicit mode of `"expand"` or `"compress"`. Omitting the mode or supplying any other value is a `TypeError`. Only integer-factor transformations are supported initially.

**Expansion by integer factor (L), selected with `mode: "expand"`:**

```text
y[n] = x[n/L] when n is divisible by L; otherwise y[n] = 0.
L is an integer and L >= 2.
```

Rules:
- Multiply each input index by (L).
- Preserve each original sample at its mapped index.
- Insert zero-valued samples at the intervening integer indices.
- The output index range runs from (L n_{min}) through (L n_{max}), inclusive.

**Compression by integer factor (M), selected with `mode: "compress"`:**

```text
y[n] = x[M*n]
M is an integer and M >= 2.
```

Rules:
- Retain only input samples whose original indices are divisible by (M).
- Map each retained input index (k) to output index (n=k/M).
- Do not interpolate or invent values between retained samples.
- The output contains only mapped retained indices, in increasing order. If no input index is divisible by (M), return a valid empty discrete signal with empty coordinate and value arrays and operation metadata. Downstream consumers must handle it explicitly.

A factor of one is an identity operation and may be represented as a no-op only if the public API explicitly documents that behaviour. Fractional factors, fractional indices, and interpolation are not supported.

### 4.10 Ideal continuous-time impulse compatibility

An ideal Dirac impulse is symbolic, not an ordinary numerical array. The initial Signal Operations implementation must not silently coerce it into sampled data.

Until a dedicated symbolic impulse result representation is implemented and tested:

- Numerical amplitude scaling, shifting, addition, subtraction, multiplication, reversal, and scaling APIs must reject an ideal continuous impulse with a clear unsupported-representation error.
- Discrete-time impulses are ordinary numerical sequences and follow the numerical operation rules.
- Adding symbolic impulse support is a separate specification change, not an implementation convenience.

This restriction does not prevent the generator or visualiser from representing an ideal continuous impulse.

## 5. Validation and error handling

Reject inputs when any of the following applies:

- Missing or invalid signal object structure.
- Unknown domain or signal representation type.
- Mismatched coordinate/value array lengths. Empty arrays are invalid for generated signals and ordinary operation inputs; the explicitly documented empty result from discrete-time compression is the sole exception and must remain consumable by downstream modules.
- Non-finite coordinates or sample values.
- Non-integer discrete indices.
- Non-increasing coordinates or duplicate coordinates.
- Non-uniform continuous grids where an operation requires a uniform grid.
- Domain mismatch between two operands.
- Incompatible continuous grid spacing or lattice alignment.
- Non-finite amplitude, offset, or time-shift parameter.
- Fractional discrete-time shift.
- Non-positive or non-finite continuous time-scale factor.
- Discrete time-scale factor that is not a safe integer of at least two.
- Missing or unsupported discrete time-scaling mode (`"expand"` or `"compress"`).
- An operation applied to an unsupported symbolic representation.

Errors must be predictable and actionable. Do not silently coerce types, drop invalid samples, interpolate, clamp parameters, or fall back to array-position alignment.

Continuous-grid compatibility uses one centralized absolute/relative comparison. The relative component is scaled to the grid step, not the absolute coordinate magnitude, so a large time offset cannot create an excessively permissive tolerance.

```js
const GRID_ABSOLUTE_TOLERANCE = 1e-9;
const GRID_RELATIVE_TOLERANCE = 1e-9;

function gridValuesMatch(a, b, referenceStep) {
  const tolerance = Math.max(
    GRID_ABSOLUTE_TOLERANCE,
    GRID_RELATIVE_TOLERANCE * Math.abs(referenceStep)
  );

  return Math.abs(a - b) <= tolerance;
}
```

For adjacent-step compatibility, compare the two calculated step sizes using the larger step as `referenceStep`. For lattice alignment, calculate the coordinate difference between the grid origins, find the nearest integer number of steps, calculate the residual from that integer multiple, and compare the residual with zero using the grid step as `referenceStep`. Do not compare only the first coordinates or only the nominal step sizes.

The tolerance is a numerical comparison allowance, not a resampling rule. It must not be used to merge grids with genuinely different spacing or phase. Tests must include coordinates that differ only by ordinary floating-point representation noise and grids whose spacing or phase differs by more than the tolerance. Do not round stored coordinates to make a comparison pass.

## 6. Acceptance tests

The implementation is not complete until the relevant tests cover the following.

### General behaviour

- Valid input structures are accepted.
- Invalid structures and non-finite values are rejected.
- Inputs are not mutated.
- Output objects and arrays are independent from their inputs.
- Repeated calls with identical inputs produce equivalent outputs.
- Output coordinate/value lengths match.
- Generated signals are non-empty. The documented discrete-compression edge case may produce an empty derived signal; all consumers must handle it without throwing.
- Discrete output coordinates remain integer and strictly increasing. Empty coordinates are permitted only for the documented empty discrete-compression result.
- Continuous output coordinates remain finite, strictly increasing, and contain at least two points.
- Contract validation rejects unknown `kind` or `signalType` values, incorrect axis symbols/units, and malformed metadata objects.
- Continuous-grid comparison accepts harmless floating-point representation noise within the documented tolerance.
- Continuous-grid comparison rejects genuinely different spacing and phase beyond the documented tolerance.

### Individual operations

- Amplitude scaling with positive, negative, fractional, and zero factors; verify every sample and unchanged coordinates.
- Amplitude shifting with positive, negative, and zero offsets; verify every represented sample is shifted and no unrepresented interval is inferred.
- Addition, subtraction, and multiplication with equal ranges; verify each result sample.
- Binary operations with different discrete index ranges; verify union-range output and zero contribution outside each operand's represented range.
- Binary operations with gaps in discrete coordinates; verify gaps contribute zero rather than causing positional alignment.
- Operations on continuous grids with compatible spacing/lattice but different represented ranges; verify union-grid output and zero extension.
- Continuous-grid comparisons accept harmless floating-point representation noise and reject spacing or phase differences beyond tolerance.
- Rejection of mismatched domains and incompatible continuous grids; verify no interpolation or resampling occurs.
- Time shifting by positive and negative amounts in both domains; verify coordinate mappings and unchanged sample order.
- Discrete time shift rejects fractional shifts.
- Time reversal verifies both coordinates and corresponding values, with output coordinates strictly increasing.
- Continuous time scaling verifies compression and expansion while preserving coordinate/value associations.
- Discrete expansion inserts zeros at the correct integer indices, including negative input indices.
- Discrete compression retains only input indices divisible by the factor and maps them to the correct output indices.
- Discrete compression handles ranges with no retained index by returning the documented empty signal.
- Ideal continuous impulses are rejected by numerical operation APIs with the documented error.
- Discrete impulses are processed as numerical sequences.

Tests must assert mathematical values and coordinate mappings, not merely that a function returns an object. Include immutability checks that compare the complete input objects and their nested arrays before and after each operation.

## 7. Explicit exclusions

Do not implement these as part of this specification:

- Fractional-index discrete-time scaling.
- Interpolation or resampling.
- Automatic conversion between continuous-time and discrete-time signals.
- Automatic grid reconciliation through interpolation.
- Convolution or correlation.
- Differentiation or integration.
- Filtering or frequency-domain operations.
- Arbitrary symbolic algebra.
- Arbitrary user-defined mathematical expressions.
- Random/noise operations.
- Chart rendering inside calculation functions.

## 8. Signal Operations module layout

The initial implementation remains browser-native JavaScript ES modules. Keep the calculation layer independent of Django templates, DOM APIs, charting libraries, network requests, and UI state.

Use the existing `static/js/` asset structure. The initial module layout is:

```text
static/js/dsp/
  signal-contract.js
  operations/
    amplitude.js
    binary.js
    time.js
    index.js

tests/js/dsp/
  signal-contract.test.mjs
  operations/
    amplitude.test.mjs
    binary.test.mjs
    time.test.mjs
```

Responsibilities:

- `signal-contract.js` owns the shared numerical/symbolic signal validation, domain/axis consistency checks, and continuous-grid comparison helpers. Export only helpers that have a real cross-module use.
- `operations/amplitude.js` exports `scaleAmplitude` and `shiftAmplitude`.
- `operations/binary.js` exports `addSignals`, `subtractSignals`, and `multiplySignals`.
- `operations/time.js` exports `shiftTime`, `reverseTime`, and `scaleTime`.
- `operations/index.js` re-exports the eight public functions. Consumers should import the public API from this entry point rather than depend on internal file locations.
- Tests mirror the operation groups and import the calculation modules directly. They must not require a browser, Django server, chart renderer, or user interface.

Do not create a class hierarchy, generic operation pipeline, plugin registry, or configurable execution framework for these eight deterministic functions. Keep the functions and shared validation straightforward. A later implementation may revise file grouping if actual code demonstrates a concrete maintenance problem, but it must preserve the public API and documented signal contract or update this specification first.

### Test execution

Use Node 22's built-in test runner and assertions; do not add a test framework dependency for this calculation layer. The repository does not declare JavaScript as an ES-module package, so keep the package-wide module mode unchanged and invoke the built-in test discovery with `node --experimental-default-type=module --test`. Run the suite locally with `npm run test:dsp`; the dedicated GitHub Actions workflow runs the same command on changes to the DSP modules, tests, or test configuration.

The first test pass should cover the shared contract and all eight operations before any practical UI or visualisation integration begins.

## 9. Implementation sequence

When implementation is authorized, use this order:

1. Finalize and test the shared signal data contract.
2. Implement common validation and coordinate-alignment helpers.
3. Implement amplitude scaling and amplitude shifting.
4. Implement addition, subtraction, and multiplication.
5. Implement time shifting and time reversal.
6. Implement continuous and discrete time scaling.
7. Add acceptance tests for every operation and edge case.
8. Integrate the calculation module with the dynamic module loader and predefined practical UI.
9. Connect the output to the independent visualisation module.

Do not begin UI integration before the calculation contract and operation tests are stable. Do not implement the visualisation layer as part of the calculation module.

## 10. Progress, limitations, and next direction

### Progress

- [x] Part 1 defined as Signal Generation, Signal Operations, and Signal Visualisation.
- [x] Frontend-native dynamically imported JavaScript modules established as an architectural constraint.
- [x] Eight Signal Operations adopted: amplitude scaling, amplitude shifting, addition, subtraction, multiplication, time shifting, time reversal, and time scaling.
- [x] Discrete time scaling restricted to integer-factor expansion and compression.
- [x] Detailed operation equations, input requirements, alignment rules, validation, exclusions, and acceptance tests documented.
- [x] Shared numerical and symbolic signal object contracts finalized.
- [x] Public Signal Operations function names and signatures finalized, including an explicit mode for discrete time scaling.
- [x] Continuous-grid absolute/relative tolerance and lattice comparison method documented.
- [x] Signal Operations module grouping and public entry point documented.
- [x] Calculation-only test layout and acceptance coverage documented.
- [x] Shared signal contract and eight Signal Operations functions implemented as browser-native ES modules.
- [x] Node 22 test suite added for contract validation and operation behaviour.
- [x] Dedicated GitHub Actions workflow added for DSP JavaScript tests.

### Limitations and open decisions

- The shared numerical and symbolic signal object shapes, property names, signal-type values, and eight public operation function signatures are now fixed in sections 3 and 4.
- Continuous-grid absolute and relative tolerances are fixed at 1e-9 in section 5; acceptance tests must verify both harmless-noise acceptance and genuine-grid-mismatch rejection.
- The student-facing Generation and Operations workflows remain outstanding. The visualisation workspace uses the Chart.js renderer specified in section 1.3.1.
- Symbolic continuous-time impulse operations are intentionally unsupported by the initial numerical operations API.

### Next direction

The shared data contract, operation signatures, coordinate tolerance, module grouping, and acceptance-test structure are specified. Discrete `scaleTime` requires an explicit `"expand"` or `"compress"` mode; continuous `scaleTime` uses the two-argument form. The shared contract and Signal Operations functions have been implemented with tests. The initial Signal Visualisation renderer and its student-facing workspace are now integrated. The Generation and Operations student-facing workflows remain outstanding. Any further deviation must be reviewed and documented first.


## 11. Labs page and experiment selection

The Labs entry is available from the existing workspace actions panel. On narrow screens the panel is opened through the workspace **More** control; on wider screens the existing Help control opens the same panel. The Labs link is part of the shared panel, so the navigation remains consistent with the current responsive workspace layout.

The dedicated `/labs/` page presents exactly these three independent Part 1 experiments:

1. **Generation of Basic Signals**
2. **Operations on Discrete-Time Signals**
3. **Visualisation and Representation of Signals**

These are individual experiments, not categories. Do not add another grouping layer or expand the selection without an explicit scope decision.

The selection page uses an editorial, numbered list rather than a generic dashboard or nested category cards. Each experiment has a concise scope description and a selectable control. Selection is keyboard accessible and announced through a polite live region. The page and its selection state support the existing light/dark theme and responsive layout.

### Current UI scope

- [x] Add Labs to the existing workspace actions panel.
- [x] Add the dedicated responsive `/labs/` selection page.
- [x] Present exactly the three adopted experiments as independent choices.
- [x] Add accessible selection feedback and responsive signal illustrations.
- [x] Add Django route and template/navigation tests.
- [x] Connect Signal Visualisation to its interactive experiment workspace.
- [ ] Connect Signal Generation and Signal Operations to their respective experiment workspaces.
- [ ] Verify the page in a real browser at desktop and mobile viewport sizes.

### Limitations and next direction

The page implements experiment discovery and selection. Signal Visualisation now has a dedicated /labs/visualisation/ workspace; Generation and Operations remain selection-only until their own workflows are implemented. Do not add a new category hierarchy or route DSP calculations through Django's Python execution workflow.

## 12. Integrated Part 1 signal flow and visualisation workspace

### 12.1 Component relationship

The three experiments are individual student-facing components in one integrated laboratory workflow. They are not isolated tools and they are not categories:

1. **Signal Generation** creates a signal using the existing generation API.
2. **Signal Operations** receives one or more signals, applies an operation, and produces a transformed signal.
3. **Signal Visualisation** receives a generated or transformed signal and renders it.

The intended flow is:

`Signal Generation → Signal Operations → Signal Visualisation`

Signal Generation may also send a signal directly to Signal Visualisation for inspection before an operation. Signal Operations must be able to send its actual operation result to Signal Visualisation. The visualiser must not create substitute input signals or repeat generation/operation calculations.

All three experiments remain separate student-facing experiments. Their communication is owned by the DSP laboratory and must not use Plottwist's original MATLAB workspace, workspace state, Groq translation, Python subprocess, generated Python figures, or backend execution pipeline.

### 12.2 Shared signal hand-off

- The canonical signal data contract remains the one defined in section 3. Producers must pass the complete numerical or symbolic signal object; they must not reconstruct samples for the visualiser.
- `static/js/labs/signal-transfer.js` owns the visualisation hand-off.
- Producers call `sendSignalsToVisualisation(entries, { source })` before navigating to the visualisation experiment. Each entry has a `signal` field and an optional display `label`; the source identifies the producing experiment.
- The transfer validates each signal against the shared contract and serialises a detached snapshot into tab-scoped `sessionStorage`.
- The visualisation workspace calls `receiveSignalsForVisualisation()` once on load. Receiving consumes the queued transfer so a refresh does not replay stale input.
- `clearVisualisationTransfer()` explicitly clears a pending transfer.
- This is temporary hand-off, not saved history. No account database, permanent browser storage, or server-side signal storage is introduced.
- The transfer is laboratory-owned. It must not import or depend on original workspace state or APIs.

Example producer call:

```js
sendSignalsToVisualisation(
  [{ label: "Scaled sequence", signal: operationResult }],
  { source: "Signal Operations" }
);
```

### 12.3 Visualisation workspace scope

- [x] Consume validated signals transferred from another laboratory experiment.
- [x] Accept both numerical signals and symbolic continuous-time impulses.
- [x] Identify the source experiment and display label for each received signal.
- [x] Plot an individual received signal.
- [x] Compare two or more selected signals when they share a domain.
- [x] Preserve each signal's original coordinates and sample arrays; no interpolation, resampling, or index-based alignment.
- [x] Render continuous numerical signals as line plots and discrete numerical signals as stem plots.
- [x] Render continuous ideal impulses symbolically.
- [x] Inspect numerical coordinates and samples in a read-only table, limited to the first 100 values.
- [x] Provide empty, validation, incompatibility, and display-simplification feedback.
- [x] Destroy chart instances when the page is left or plotted signals are cleared.
- [x] Provide responsive desktop/mobile layout, keyboard focus styles, live status announcements, and reduced-motion support.

### 12.4 Architecture and decisions

- `static/js/dsp/generation/` and `static/js/dsp/operations/` remain pure calculation modules. They do not import the chart renderer or manipulate the DOM.
- `static/js/labs/signal-transfer.js` is the only cross-experiment hand-off boundary for visualisation input.
- `static/js/labs/visualisation.js` owns receiving, page-memory signal selection, plotting, sample inspection, and chart lifecycle.
- `static/js/dist/dsp-visualisation.js` remains the Chart.js 4.6.3 renderer bundle.
- `static/js/dist/signal-visualisation.js` is the bundled visualisation workspace entry point.
- The visualisation page no longer contains signal-generation controls and does not call the generator API. It only displays signals received from the other experiments.
- The signal list exists in page memory after receipt. Clearing the list does not alter the source experiment's signal or its operation result.

### 12.5 Current limitations and remaining work

- The transfer contract and visualisation receiver are implemented. The student-facing Generation and Operations producer workflows still need to call the documented hand-off API.
- Until those producer workflows are integrated, the visualisation page correctly shows an empty state when no signal has been sent to it.
- The transfer is tab-scoped and temporary. It is not persistent history and is not shared across browser tabs.
- The sample table is read-only and limited to the first 100 samples.
- Plot export, zoom/pan, frequency-domain views, and interactive sample editing remain excluded.
- Browser-level visual and interaction verification remains outstanding. Node 22 CI passes for the signal transfer contract and the existing renderer tests; the static asset build workflow completed successfully.
- Django test investigation remains outside this implementation task.

### 12.6 Verification

- [x] Add Node tests for one-time transfer of numerical and symbolic signals.
- [x] Test rejection of invalid signal data and explicit transfer clearing.
- [x] Run the complete Node 22 DSP test workflow on the updated branch.
- [x] Build the bundled static assets on the updated branch.
- [ ] Verify the visualisation page in a real browser at desktop and mobile widths.
- [ ] Verify light and dark themes and chart resize behaviour.

### 12.7 Next direction

Implement the student-facing Generation and Operations workflows as the producers of this shared contract. Generation must be able to send its generated signal to Operations or directly to Visualisation. Operations must consume generated input, produce its operation result using the existing calculation API, and send that exact result to Visualisation. Do not add a second signal format, duplicate calculations in the UI, or connect any of these workflows to the original MATLAB workspace.


## 13. Integrated three-experiment workflow

The three student-facing experiments are coordinated components of one practical workflow, not disconnected pages and not a later integration phase:

`Signal Generation → Signal Operations → Signal Visualisation`

The direct `Signal Generation → Signal Visualisation` path is also supported. The integrated workspace is a single page with three clearly identified experiment sections. A single page-memory collection owns the signal objects. Generation appends validated outputs; Operations selects one or two entries, invokes the existing pure operation functions, and appends each derived result; Visualisation plots any collection entry. Derived outputs remain eligible for further operations. No JSON serialization, session storage, database, server execution, or cross-page transfer is used.

### Component boundaries
- Generation owns generator selection, domain and sampling parameters, and calls the seven functions exported by `static/js/dsp/generation/index.js`.
- Operations owns signal selection and operation parameters, and calls the eight functions exported by `static/js/dsp/operations/index.js`. Discrete time scaling explicitly selects expansion or compression; continuous scaling uses the existing two-argument API.
- Visualisation owns plot selection, comparison, chart lifecycle and numerical inspection. It consumes the exact signal objects in the shared collection and does not generate or transform signals.
- The shared collection is page-local state. Refresh/navigation clears it. It is not connected to the MATLAB workspace or backend execution.
- `static/js/labs/signal-transfer.js` is legacy from the earlier disconnected-page design and is not used by the integrated workspace.

### Implementation status and limitations
- Implemented in this branch: integrated single-page UI, seven generator controls, eight operation controls, derived-result chaining, direct plotting, multi-signal comparison, symbolic impulse rendering, numerical sample inspection (first 100 samples), remove/clear actions, responsive styling and live status feedback.
- Existing pure DSP calculation modules and Chart.js renderer remain the source of calculations and plotting.
- No persistence, export, zoom/pan, frequency-domain analysis, interpolation, arbitrary student-defined operations, MATLAB workspace integration, or server-side calculation is included.
- Browser verification and Django test investigation remain outstanding. Node DSP tests and static bundle build must pass in CI before release.
