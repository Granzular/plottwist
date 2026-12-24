# Plottwist Labs

## Status
Labs is being rebuilt around continuous browser-side signal data flow. The first experiment is a continuous sine source connected to an amplitude-gain processor and two independent visualisations. The previous finite-array interface is superseded; reusable finite-array engine operations remain for later experiments. The main MATLAB-to-Python workspace is separate.

## Architecture
\`Continuous source → Sample batches → Gain processor → Original / processed plots\`
- **C/WebAssembly** generates each sine batch and applies gain to processed batches.
- **JavaScript** owns the generator iterator, sample index, phase accumulator, browser scheduler, rolling buffers, and stage coordination.
- **Chart.js** renders original and processed samples on separate chart instances. It does not generate or transform data.
- **Django** serves the page and local assets. Labs calculations do not call the MATLAB translator or Python execution service.

The module is compiled from \`static/wasm/dsp-engine.c\` to \`static/wasm/dsp-engine.wasm\`. JavaScript loads it directly; no Emscripten global \`Module\` is required.

## Implemented experiment
### Continuous sine source
- Produces successive batches of 64 samples at a logical sample rate of 2,000 samples per second.
- Maintains a monotonically increasing sample index and phase accumulator.
- Amplitude and frequency changes apply to subsequent batches without resetting sample position. Phase continuity is maintained across frequency changes.
- The source is deterministic; no noise or artificial chart movement is added.

### Processing
- Each source batch passes through the C/WebAssembly amplitude-scaling function.
- Gain can change while the stream is running.
- Processing does not mutate source samples.

### Visualisation
- Original and processed signals have separate Chart.js instances and canvases.
- Each chart displays the latest one-second sample window.
- Lines use a 3 px stroke without point markers.
- Chart updates do not animate or alter sample values.
- Freeze affects display updates only. Production and processing continue; resuming displays the latest window.

### Controls
- Start/Stop controls sample production.
- Freeze/Resume controls visual inspection independently.
- Amplitude, frequency, and gain are adjustable while running.
- Switch-like controls are buttons with \`aria-pressed\` state.

## Timing model and limitations
This is a browser-scheduled stream simulation, not hardware real-time acquisition.
- Logical sample time derives from sample index and sample rate.
- JavaScript schedules batches at the nominal batch interval.
- Browser scheduling can be delayed by main-thread work, background-tab throttling, power management, and device load. This is not a precision audio clock.
- No microphone, ADC, audio output, AudioWorklet, or hardware input is implemented.
- The first experiment uses one sine source and amplitude gain.
- The rolling display is limited to one second.
- Stream state is page-local and is not persisted.

Hardware-timed audio or acquisition will require a separate clocking and buffering design. Introduce it when actual audio input/output is in scope.

## Build and test
\`\`\`sh
npm run build:wasm
npm run build:dsp
npm run test:dsp
\`\`\`
The feature-branch asset workflow compiles WASM and bundles JavaScript. The DSP test workflow compiles C before running Node 22 tests.

## Progress and verification
- [x] Add a WASM batch function for continuous sine generation.
- [x] Add a JavaScript generator iterator with persistent sample index and phase.
- [x] Add batch gain processing through C/WebAssembly.
- [x] Add separate original and processed charts.
- [x] Add Start/Stop and Freeze/Resume toggle controls.
- [x] Document browser timing and hardware-clock limitations.
- [x] Run updated Node 22 engine tests in GitHub Actions.
- [ ] Verify the page in a real browser at desktop and mobile widths.
- [ ] Verify keyboard operation, theme behaviour, and background-tab recovery.

Browser visual and interactive verification has not yet been completed. CI results must be checked after this commit.

## Next directions
1. Verify the stream experiment in a browser and on a constrained device.
2. Establish the shared Labs shell and experiment boundary around the producer/consumer model.
3. Add signal sources and processing stages as separate connected experiments.
4. Add stateful streaming filters only with correct cross-batch filter history.
5. Consider worker scheduling or AudioWorklet only when measured timing or actual audio acquisition requires them.
