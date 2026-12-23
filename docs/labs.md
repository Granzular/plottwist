# Plottwist Labs

## Status

The Labs implementation is being rebuilt as a browser-native DSP laboratory. The previous JavaScript calculation modules, signal contract, integrated lab controller, and visualisation pipeline are superseded and must not be used as a migration foundation.

The main MATLAB-to-Python workspace is separate and is not part of this implementation.

## Architecture

The laboratory has three connected stages:

`Signal Generation → Signal Processing → Signal Visualisation`

- **C/WebAssembly engine** — performs numerical signal generation and DSP operations in the browser.
- **JavaScript bridge and controller** — validates form input, allocates WebAssembly memory, passes typed numerical arrays to exported C functions, keeps the page-local signal collection, and coordinates the stages.
- **Chart.js** — renders continuous-time signals as line plots and discrete-time sequences as stem plots. It is a presentation layer, not a calculation engine.
- **Django** — serves the page and static assets. Signal calculations do not call Django views, the MATLAB translator, or the Python execution service.

The C engine is compiled to `static/wasm/dsp-engine.wasm`. Its source is `static/wasm/dsp-engine.c`. The JavaScript bridge loads the module directly and supplies the small math imports it needs. It does not depend on an Emscripten-generated global `Module` object.

The signal object passed between stages contains:
- `type` and `domain` metadata;
- `coordinates` and `samples` as independent `Float64Array` values;
- `sampleRate` for filtering;
- `symbolic` for the continuous ideal-impulse representation;
- operation/generation parameters for display and inspection.

Signal objects remain in page memory. Refreshing or leaving the page clears the collection. No signal data is uploaded or persisted.

## Implemented feature scope

### Signal generation

Seven predefined signal families are supported:
- Impulse
- Step
- Ramp
- Sine
- Cosine
- Exponential
- Square

Continuous signals use a finite, uniformly sampled time interval. Discrete signals use integer indices and an explicit sample rate. A continuous ideal impulse is represented as a symbolic location/amplitude point rather than pretending it is an ordinary sampled function.

The engine currently limits a generated signal to 4,096 samples.

### Signal processing

The initial operations are:
- Amplitude scaling
- Amplitude shifting
- Addition
- Subtraction
- Multiplication
- Time shifting
- Time reversal
- Windowed-sinc FIR low-pass filtering with a Hamming window

Binary operations require matching domains and matching coordinate arrays. The first implementation rejects incompatible inputs rather than silently interpolating or resampling them.

The FIR filter accepts odd tap counts from 3 through 501. Its cutoff must be positive and below the input signal's Nyquist frequency. Boundary samples use zero extension.

### Signal visualisation

- Continuous numerical signals use line plots.
- Discrete numerical signals use stem plots.
- A continuous ideal impulse is displayed as a symbolic point.
- The selected signal's numerical values can be inspected in a table. The table shows at most the first 100 samples while reporting the full sample count.
- Original and derived signals share the same collection and can be selected as later operation inputs.

## Explicit exclusions

The current implementation does not:
- execute user-written code or arbitrary expressions;
- capture microphone/audio-device input or emulate a physical ADC;
- connect to an ML model or the MATLAB workspace;
- persist signals across page refreshes or accounts;
- perform FFT/DCT, IIR filtering, convolution, correlation, interpolation, or resampling;
- use Python, NumPy, or SciPy for Labs calculations.

An audio acquisition and preprocessing practical—from sampled input through filtering and preparation for a downstream model—is a future direction, not a claim about the current feature set.

## Build and test

Build the WebAssembly binary after changing the C source:

```sh
npm run build:wasm
```

Build the JavaScript bundle:

```sh
npm run build:dsp
```

Run the engine tests with Node 22:

```sh
npm run test:dsp
```

The static-asset workflow compiles the C source to WebAssembly, bundles the JavaScript with Chart.js, and commits the generated assets on feature branches.

## Progress and verification

- [x] Establish the clean-slate C/WebAssembly architecture.
- [x] Add the C source and compiled WebAssembly engine.
- [x] Add the JavaScript memory bridge and predefined signal operations.
- [x] Add the integrated three-stage laboratory template and responsive stylesheet.
- [x] Add Node tests for signal generation, amplitude scaling, and FIR filtering.
- [x] Compile the C engine and build the Chart.js bundle in GitHub Actions.
- [x] Run the Node 22 engine tests: signal generation, amplitude scaling, binary operations, time shifting/reversal, symbolic impulses, and FIR filtering pass.
- [x] Run the Django suite: the Labs-specific route/template tests pass. The full 249-test suite reports seven failures and one error in non-Labs tests (AI assistant, account/workspace browser checks, and public-page browser setup); those failures need separate investigation.
- [ ] Verify the complete Labs page in a real browser at desktop and mobile widths, including keyboard interaction and theme behaviour.
- [ ] Verify offline loading with all assets served locally.

The C/WebAssembly engine is compiled and its Node tests pass. The JavaScript bundle builds successfully. Browser interaction and mobile viewport behaviour have not yet been verified. The full Django suite is not green because of the seven non-Labs failures listed above; this Labs change does not modify the main MATLAB-to-Python workspace implementation.

## Next direction

First complete automated and browser verification of this implementation. Then expand processing based on the practical syllabus. The next larger practical direction is a sampled-audio pipeline: acquisition/input representation, preprocessing, filtering, and preparation of samples for a downstream model. Keep each mathematical operation in the C/WebAssembly engine and keep the UI/controller free of DSP calculations.
