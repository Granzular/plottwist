# Experiment 03: Digital Low-Pass Filtering

## Scope

Experiment 03 demonstrates a digital finite impulse response (FIR) low-pass filter. It accepts one generated input signal at a time and supports selectable sine and square waveforms. It does not add noise, implement noise reduction, upload audio, or play audio.

## Signal and processing model

- The browser-side C/WebAssembly DSP engine generates the signal at 2,000 samples per second in batches of 64.
- The source controls select sine or square waveform, amplitude, and fundamental frequency.
- The filter controls set cutoff frequency and an odd tap count (31–251 in the interface).
- Filtering reuses the existing windowed-sinc FIR implementation and Hamming window.
- The frequency-response plot is calculated from the same normalized windowed-sinc coefficient design and is refreshed when filter parameters change.

## Rolling-window convolution

The FIR implementation uses centred convolution. An output sample uses input samples on both sides of its time coordinate. Experiment 03 therefore retains an extended rolling buffer containing the one-second visible interval plus `(taps - 1)` context samples: half before and half after the visible interval.

The filter processes that extended buffer. Only the central one-second interval is displayed. This prevents the zero-padding at the outer processing-buffer boundaries from contaminating the displayed interval. The visible interval ends half a filter length behind the newest generated sample, because the centred calculation needs future context. The input and output plots use the same sample coordinates, so they remain aligned.

When the buffer does not yet contain the required context, the experiment waits instead of displaying boundary-contaminated output. Increasing the tap count can temporarily require additional samples before a complete window is available.

## Interaction

- Start/Stop controls the live source.
- Freeze captures the current extended signal buffer. The live source continues in the background; filter settings can still be changed and applied to the frozen snapshot.
- Resume returns to the latest live rolling window.
- Source controls are disabled while frozen.
- Changing source parameters regenerates the current buffered source values and affects subsequent generated batches.
- Filter changes reprocess the current window without restarting the source.

## Visualizations

1. Original input signal.
2. FIR-filtered output, aligned to the input time coordinates.
3. Magnitude frequency response in decibels, calculated from the filter coefficients.

The plots are data-driven and use the same renderer for both waveform choices. Desktop uses a comparison grid; mobile stacks the plots vertically.

## Limitations and interpretation

- This is a batch-processing visualization, not a causal real-time audio filter. The centred convolution uses future samples already generated into the rolling buffer.
- The displayed signal intentionally trails the newest generated samples by half the FIR length.
- The startup display waits until both sides of the visible interval have enough context. It does not fabricate missing prehistory.
- The frequency response uses a finite sampled frequency grid for display.
- The Hamming-window FIR has a transition region; the cutoff is not an ideal brick-wall boundary.
- Filter cost grows with both the tap count and the number of samples in the extended window.
- No browser audio playback, file import/export, or noise-reduction workflow is included.

## Practical notes and future refinement

A future refinement should add mathematical formulas to Practical notes where they clarify the FIR convolution and frequency-response concepts. This may require a LaTeX-compatible math-rendering framework. Formula rendering is not part of the current implementation; evaluate it after visual verification rather than introducing it during the feature pause.

## Verification

Node tests cover coefficient symmetry and normalization, passband/stopband response, invalid filter configurations, rolling-window context bounds, and selectable sine/square generation through WebAssembly. Run:

```sh
npm run build:wasm
npm run test:dsp
npm run build:dsp
```

Also run the repository's Django checks and manually inspect the workspace at desktop and mobile widths. Browser-level visual and interactive verification must be recorded separately; passing unit tests does not establish that verification. The user will perform the initial visual verification. Feature development is paused until that review is complete; subsequent work should refine this milestone rather than add another experiment.
