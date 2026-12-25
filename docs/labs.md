# Plottwist Labs

## Status and scope

DSP Labs is a browser-based set of three interactive signal-processing practicals. It is separate from the main MATLAB-to-Python workspace: Labs does not submit source to Groq and does not invoke the server-side Python execution service.

The current set is:

1. **Experiment 01 — Continuous signal generation and gain.**
2. **Experiment 02 — Sampling and quantization.**
3. **Experiment 03 — Digital low-pass filtering.**

The shared numerical engine is compiled from C to WebAssembly. JavaScript coordinates experiment state, controls, sample buffers, and rendering. The plots are rendered in the browser. The experiments are numerical teaching simulations; they do not acquire microphone/sensor data or provide audio playback.

## Design and implementation principles

The Labs architecture and interaction constraints are recorded in [`labs-design-principles.md`](labs-design-principles.md). They cover modular signal-processing components, explicit data flow, shared versus experiment-specific behaviour, state and snapshot semantics, learning content, concise technical copy, academic UI standards, and verification discipline. Apply these principles when extending an experiment; do not interpret the modular direction as a claim that a general-purpose module registry already exists.

## Shared architecture and interaction

- **C/WebAssembly** performs the numerical work exposed by the DSP engine.
- **JavaScript** coordinates source generation, sample indexing, processing stages, rolling buffers, snapshots, and experiment controls.
- **Rendering** is experiment-specific and browser-native. Experiment 01 uses Chart.js; Experiments 02 and 03 use SVG plots.
- **Django** serves the Labs pages and static assets. The experiments do not require a server-side numerical request.
- Source and processing controls are distinct from the plot area. Practical notes are collapsed by default and contain explanations and text-only exercise prompts, not parameter presets.
- The experiments are page-local. Stream state and freeze snapshots are not persisted as workspace history.

The continuous source model uses a logical sample rate of 2,000 samples per second and 64-sample batches. Browser scheduling is not a precision real-time clock: background-tab throttling, main-thread work, power management, and device load can delay updates.

## Experiment 01 — Continuous signal generation and gain

Experiment 01 generates a continuous sine source and sends each sample batch through an amplitude-gain stage.

- Source amplitude and frequency can be adjusted while running; changes affect subsequent batches without resetting sample position or phase continuity.
- Gain can be changed while the stream runs and applies to incoming batches.
- Original and processed signals use separate charts with a rolling one-second display window.
- Freeze captures the currently displayed source and processed samples as an inspection snapshot. The source can continue generating in the background, but newer samples do not enter the frozen snapshot or pass through its processing stage. While frozen, changing gain reprocesses the captured source samples; it does not substitute newer live samples into the snapshot.
- Resume returns the display and processing stage to the live stream.

This is a browser-scheduled numerical stream, not hardware real-time acquisition or audio output. It does not use a microphone, ADC, AudioWorklet, or hardware input.

## Experiment 02 — Sampling and quantization

Experiment 02 demonstrates a numerical analog-to-digital conversion path:

`Continuous source → Uniform time sampling → Uniform amplitude quantization → Quantization error`

- It reuses the 2,000 Hz continuous source model, with 64-sample batches and a rolling one-second display.
- Sampling frequency is adjustable from 10 to 200 Hz. Samples are placed at uniform sampling instants using linear interpolation between adjacent points on the numerical source grid.
- Bit depth is adjustable from 2 to 8 bits. Quantization uses a fixed ±1.5 full-scale range and uniform mid-rise levels; values outside the range saturate at the nearest representable level.
- Four SVG plots show the analog input, sampled values, quantized values, and quantization error.
- Readouts show maximum absolute error for the current interval and a single-tone comparison with the Nyquist frequency.
- Freeze/Resume provides an inspection snapshot, consistent with the shared stream model.

This is not a hardware ADC. The source is represented by a 2,000 Hz numerical stream rather than evaluated analytically at each sample instant. The practical does not display binary codewords, implement a DAC, reconstruct the analog waveform, or model noise/jitter. Its Nyquist indicator is a single-tone teaching check, not a complete analysis for arbitrary multi-component signals.

## Experiment 03 — Digital low-pass filtering

Experiment 03 applies a finite impulse response (FIR) low-pass filter to one generated source at a time. The source can be a sine or square waveform.

- The source uses the browser-side engine at 2,000 samples per second in 64-sample batches.
- Source controls select waveform, amplitude, and fundamental frequency.
- Filter controls select cutoff frequency and an odd tap count from 31 to 251.
- The filter reuses a windowed-sinc design with a Hamming window. The magnitude response is calculated from the same normalized coefficients.
- Three plots show the input, filtered output, and magnitude frequency response.
- Freeze captures the extended signal buffer; filter settings can still be changed against that snapshot. Resume returns to the latest live rolling window.

### Centred rolling-window convolution

The FIR implementation uses centred convolution, so an output sample depends on input samples on both sides of its time coordinate. The processing buffer therefore contains the visible one-second interval plus `taps - 1` context samples, split before and after the visible interval. Only the central interval is displayed.

The visible interval trails the newest generated sample by half the filter length because the centred calculation requires future context. Input and output plots use the same sample coordinates. When enough context is not available, the experiment waits instead of showing boundary-contaminated output.

### Interpretation and limitations

- This is centred batch processing, not a causal real-time audio filter. Future samples already generated into the rolling buffer are used.
- Startup waits for sufficient context rather than fabricating missing prehistory.
- The Hamming-window FIR has a transition region; its cutoff is not an ideal brick-wall boundary.
- The displayed frequency response uses a finite sampled frequency grid.
- Filter cost increases with tap count and processing-window size.
- No audio playback, audio upload, file import/export, or noise-reduction workflow is included.

## Build and test

From the repository root:

```sh
npm run build:wasm
npm run build:dsp
npm run test:dsp
```

The DSP test workflow uses Node.js 22 and compiles the C source before running the JavaScript tests. These checks cover numerical functions and engine behaviour; they do not replace browser visual and interaction verification.

## Verification record and remaining checks

The FIR engine has regression coverage for multiple window lengths and tap counts, including continuous processing across successive windows. The implementation also validates non-finite filter output before plotting and clips plotted output to the visible chart region.

The Experiment 03 output has been visually inspected by the project owner after the FIR/WASM memory-boundary correction. The project owner has also verified the mobile workspace-tour correction. A complete browser matrix across desktop/mobile, themes, keyboard operation, resize behaviour, and background-tab recovery remains outstanding.

- [x] Three experiments implemented and linked from the Labs index.
- [x] Shared learning-area behaviour documented.
- [x] Experiment 03 centred-convolution model and numerical limitations documented.
- [x] FIR/WASM regression coverage added.
- [ ] Complete desktop and mobile browser verification for all three experiments.
- [ ] Verify keyboard operation, theme behaviour, resize behaviour, and background-tab recovery.
- [x] Mobile workspace-tour correction verified by the project owner.
- [ ] Verify the Labs steps and broader workspace tour flow in a real browser.

## Direction

Keep the current three-experiment scope stable while the Version 2 milestone is consolidated. Prioritise verification and refinement of existing practicals over adding another experiment. Mathematical formulas in Practical notes are a separate refinement item; evaluate a LaTeX-compatible renderer only when that work is scheduled.
