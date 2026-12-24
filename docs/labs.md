# Plottwist Labs

## Status
Labs uses continuous browser-side signal data flow across three implemented practicals: continuous signal generation and gain, sampling and quantization, and digital FIR low-pass filtering. The main MATLAB-to-Python workspace is separate. The current milestone is paused for user-led visual verification; subsequent work should focus on refinement rather than expanding feature scope.

## Architecture
`Continuous source → Sample batches → Gain processor → Original / processed plots`
- **C/WebAssembly** generates each sine batch and applies gain to processed batches.
- **JavaScript** owns the generator iterator, sample index, phase accumulator, browser scheduler, rolling buffers, snapshot lifecycle, and stage coordination.
- **Chart.js** renders original and processed samples on separate chart instances. It does not generate or transform data.
- **Django** serves the page and local assets. Labs calculations do not call the MATLAB translator or Python execution service.

The module is compiled from `static/wasm/dsp-engine.c` to `static/wasm/dsp-engine.wasm`. JavaScript loads it directly; no Emscripten global `Module` is required.

## Implemented experiment
### Continuous sine source
- Produces successive batches of 64 samples at a logical sample rate of 2,000 samples per second.
- Maintains a monotonically increasing sample index and phase accumulator.
- Amplitude and frequency changes apply to subsequent batches without resetting sample position. Phase continuity is maintained across frequency changes.
- The source is deterministic; no noise or artificial chart movement is added.

### Processing
- Each live source batch passes through the C/WebAssembly amplitude-scaling function.
- Gain can change while the stream is running.
- Processing does not mutate source samples.
- While frozen, changing gain reprocesses the captured source samples; it does not process newer live samples.

### Visualisation and freeze semantics
- Original and processed signals have separate Chart.js instances and canvases.
- Each chart displays the latest one-second sample window.
- Lines use a 3 px stroke without point markers.
- Chart updates do not animate or alter sample values.
- **Freeze captures an immutable-by-convention copy of the currently displayed source and processed samples.** Both charts render that snapshot. New source samples may continue to be generated in the background, but they are not added to the frozen snapshot or passed through the processing stage.
- While frozen, the gain control applies the processing operation to the captured source snapshot and updates the captured processed result. The live source and its newer samples are not used for that operation.
- **Resume returns the charts and processing stage to the live stream.** Samples generated during the frozen interval are processed from the current live buffer using the current gain; subsequent batches follow the normal live pipeline.

### Controls
- Start/Stop controls sample production.
- Freeze/Resume switches the active data context between a captured snapshot and the live stream.
- Amplitude and frequency affect subsequently generated source batches.
- Gain affects incoming live batches; while frozen, it reprocesses the frozen source snapshot.
- Switch-like controls are buttons with `aria-pressed` state.

## Timing model and limitations
This is a browser-scheduled stream simulation, not hardware real-time acquisition.
- Logical sample time derives from sample index and sample rate.
- JavaScript schedules batches at the nominal batch interval.
- Browser scheduling can be delayed by main-thread work, background-tab throttling, power management, and device load. This is not a precision audio clock.
- No microphone, ADC, audio output, AudioWorklet, or hardware input is implemented.
- The first experiment uses one sine source and amplitude gain.
- The rolling display is limited to one second.
- Stream state and freeze snapshots are page-local and are not persisted.
- Snapshot isolation is implemented by copying the displayed sample arrays at freeze time; the copied arrays are treated as read-only by the controller.

Hardware-timed audio or acquisition will require a separate clocking and buffering design. Introduce it when actual audio input/output is in scope.

## Build and test
```sh
npm run build:wasm
npm run build:dsp
npm run test:dsp
```
The feature-branch asset workflow compiles WASM and bundles JavaScript. The DSP test workflow compiles C before running Node 22 tests.

## Progress and verification
- [x] Add a WASM batch function for continuous sine generation.
- [x] Add a JavaScript generator iterator with persistent sample index and phase.
- [x] Add batch gain processing through C/WebAssembly.
- [x] Add separate original and processed charts.
- [x] Implement freeze snapshots as the active processing/inspection context.
- [x] Reprocess frozen source samples when gain changes; keep newer live samples outside the snapshot.
- [x] Add Start/Stop and Freeze/Resume toggle controls.
- [x] Document browser timing and hardware-clock limitations.
- [ ] Verify the page in a real browser at desktop and mobile widths.
- [ ] Verify keyboard operation, theme behaviour, and background-tab recovery.
- [ ] Confirm CI results for the updated revision.

Browser visual and interactive verification has not yet been completed. Do not treat the feature as browser-verified until those checks are performed.

## Next directions
1. Verify the stream experiment in a browser and on a constrained device.
2. Establish the shared Labs shell and experiment boundary around the producer/consumer model.
3. Add signal sources and processing stages as separate connected experiments.
4. Add stateful streaming filters only with correct cross-batch filter history.
5. Consider worker scheduling or AudioWorklet only when measured timing or actual audio acquisition requires them.


## Experiment 02 — Sampling and quantization

**Scope:** an interactive browser-side analog-to-digital conversion practical using the shared live signal-source model from Experiment 01. It reuses the C/WASM stream engine and its source-control semantics.

### Pipeline and controls
`Continuous analog source → Uniform time sampling → Uniform amplitude quantization → Quantization error`
- The analog source reuses the existing C/WebAssembly continuous sine stream at 2,000 samples per second, with 64-sample batches and a rolling one-second display window. Start/Stop controls generation; Freeze/Resume captures and restores the inspection snapshot without disconnecting the live stream.
- Source amplitude and frequency are adjustable.
- Sampling frequency is adjustable from 10 to 200 Hz. Samples are placed at exact uniform sampling instants. Their amplitudes are linearly interpolated from the 2,000 Hz live source grid, avoiding nearest-index time errors for rates that do not divide 2,000 evenly.
- Bit depth is adjustable from 2 to 8 bits. The quantizer uses a fixed ±1.5 full-scale range and uniform mid-rise levels, with `2^bits` permitted amplitude values.
- The error plot displays quantized value minus sampled value. The readout reports the maximum absolute error in the current one-second interval.
- The Nyquist readout compares source frequency with half the sampling frequency and flags an undersampled setting.

### Visualisation and learning
- Four independent SVG plots show the analog input, discrete samples, quantized samples and quantization error.
- Desktop uses a two-column plot grid. At narrow/mobile widths the plots stack in processing order.
- Controls remain in one dedicated sidebar, separate from the plots.
- Practical notes are collapsed by default. They explain sampling, the Nyquist criterion, quantization and binary representation.
- Exercise prompts are plain text within Practical notes; they do not act as controls or change parameters.
- Experiment 01 now has the same collapsed practical-notes pattern and parameter-based mini exercises for frequency and gain.

### Numerical and conceptual boundaries
- This is a numerical teaching simulation, not a hardware ADC. It does not acquire microphone or sensor input.
- The continuous source is represented by a 2,000 Hz numerical stream. Sampling at experiment rates uses linear interpolation between adjacent source points; it is a high-rate numerical approximation, not an analytic evaluation of the continuous waveform.
- Quantization uses a fixed full-scale range. Values outside that range saturate at the nearest representable level. The source amplitude control extends to 3 while quantizer full scale is ±1.5, so overload saturation can be demonstrated directly.
- The practical visualises quantized amplitude levels but does not yet display each sample's binary codeword, implement a DAC, reconstruct the analog waveform, or model noise/jitter.
- The Nyquist indicator is a simple single-tone check. Real signals with multiple frequency components require considering the highest frequency component and anti-alias filtering.
- SVG plots are drawn directly in the browser; Chart.js remains used by Experiment 01 only.

## Shared learning interface

Each experiment has a compact learning area:
- Practical notes are disclosure content, hidden until requested.
- Exercise prompts are explanatory text inside Practical notes; they are not action buttons or parameter presets.
- Practical-notes body text uses a larger 0.96rem size with increased line height for readability.
- Experiment-specific controls and plots remain the primary workspace; learning content does not occupy a permanent large panel.

## Progress and verification — current feature branch
- [x] Add Experiment 02 route and Labs index entry.
- [x] Add the Experiment 01 amplitude and frequency source controls, plus sampling-rate and bit-depth controls.
- [x] Derive uniformly timed samples from the live 2,000 Hz WASM source using interpolation.
- [x] Add uniform quantization with configurable bit depth and saturation.
- [x] Add analog, sampled, quantized and error plots.
- [x] Add Nyquist comparison and maximum-error readout.
- [x] Add responsive desktop plot grid and mobile processing-order stack.
- [x] Add collapsed practical notes with text-only exploratory prompts to Experiment 02.
- [x] Add collapsed practical notes with text-only exploratory prompts to Experiment 01.
- [x] Extract quantization and error calculations into testable pure functions.
- [x] Add unit tests for quantization levels, bit-depth resolution, error calculation and invalid parameters.
- [ ] Run the repository build and DSP test suite on the feature branch.
- [ ] Verify Django template rendering and URL resolution.
- [ ] Verify desktop/mobile rendering, keyboard operation, dark theme and resize behaviour in a real browser.

The implementation is committed to the feature branch. Build, test and browser verification remain outstanding until executed in the project environment. Do not treat the feature as browser-verified.


## Experiment 03 — Digital low-pass filtering

Experiment 03 accepts one generated sine or square source at a time and applies the existing centred, windowed-sinc FIR low-pass filter. Its visualisations show the input waveform, filtered waveform, and magnitude frequency response. Source and filter controls remain grouped separately from the plots. Desktop uses a responsive comparison grid; mobile stacks the plots vertically. See [the Experiment 03 implementation notes](labs-experiment-03.md) for the rolling-window context strategy, interaction semantics, numerical limitations, and verification instructions.

### Milestone state
- [x] Implement Experiment 03 and add it to the Labs selection page.
- [x] Document its numerical model and limitations.
- [ ] User visual verification at desktop and mobile widths.
- [ ] Refine the milestone based on visual-verification findings.

Adding mathematical formulas to Practical notes is a refinement item. Evaluate a LaTeX-compatible renderer if needed, but do not implement it during the current feature pause. Experiment 03 is not browser-verified until the user completes and reports the visual review.
