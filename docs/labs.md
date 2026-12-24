# Plottwist Labs

## Status
Labs is being rebuilt around continuous browser-side signal data flow. The first experiment is a continuous sine source connected to an amplitude-gain processor and two independent visualisations. The previous finite-array interface is superseded; reusable finite-array engine operations remain for later experiments. The main MATLAB-to-Python workspace is separate.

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
