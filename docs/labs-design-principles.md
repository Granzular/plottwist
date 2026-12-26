# DSP Labs design and implementation principles

This document records the product, engineering, learning, and copy principles that guide new Plottwist Labs work. These are design constraints for future experiments, not a claim that every proposed module or composition capability already exists in the current UI.

## 1. Build Labs as a modular system

Labs is designed around reusable signal-processing modules rather than isolated, one-off pages.

A module has a defined contract:

- **Inputs:** the signal or data it accepts, including its representation and sampling context.
- **Outputs:** the signal or measurements it produces.
- **Parameters:** the controls that configure its behaviour.
- **Processing behaviour:** the operation applied to its inputs, including state carried between batches where required.

A lab is a connected arrangement of modules. Predefined experiments are useful configurations of those modules, not a reason to hard-code every future experiment as a separate architecture. Keep module boundaries clear so sources, processors, and visualisers can be reused and connected where their contracts are compatible.

Do not introduce a generic module framework, registry, or abstraction before a real reuse/composition requirement justifies it. Preserve the modular direction without speculative infrastructure.

## 2. Keep the signal path explicit

The core interaction model is:

`Configurable source → Processing stages → Visualisation`

- Signal generation produces actual sample data; charts must not simulate activity through decorative movement.
- Processing consumes the generated data and produces a distinct result. Preserve the input unless an operation explicitly defines in-place behaviour.
- Outputs propagate to downstream stages automatically when upstream data or parameters change.
- Visualisation reads the resulting data. It does not generate or transform the signal.
- Use continuous, incrementally generated data where the experiment teaches continuous operation. Keep sample position and phase coherent across batches and parameter changes.
- Treat browser scheduling as best-effort. A browser-driven stream is not a hardware real-time clock.

C/WebAssembly is the numerical execution layer for the current Labs engine. JavaScript coordinates module state, parameters, scheduling, buffers, and data flow. The renderer presents the data. Django serves the application and static assets.

## 3. Separate shared behaviour from experiment-specific design

Keep the common laboratory shell and interaction model consistent, while allowing each experiment to define its own:

- signal type and source-specific controls;
- experiment parameters and processing stages;
- plots, measurements, and comparison views;
- learning objective and practical notes.

Keep fundamental source controls, such as amplitude and frequency, available where they apply. Add waveform-specific and experiment-specific controls within the same dedicated controls area; do not scatter them through unrelated parts of the page.

Use a clear processing order. On desktop, arrange plots to support comparison without obscuring that order. On mobile, stack plots in processing order. Keep controls distinct from the visualisation area.

## 4. Make state and inspection semantics explicit

- Parameter changes should affect the relevant live or inspected data predictably.
- Freeze is an inspection snapshot, not an implied pause of the underlying generator. The implementation must define whether new samples continue in the background, which data is captured, which controls remain active, and what Resume restores.
- Resume returns the user to the live data flow without silently mixing snapshot data with newer samples.
- Stateful processors must preserve the required history across batch boundaries. Do not process independent chunks as if they were a continuous signal when the algorithm requires prior samples.
- Validate buffer sizes, memory boundaries, finite numerical output, and long-running workloads along the actual browser-to-WASM execution path.

Freeze details may differ by experiment. Document and test each experiment's exact semantics instead of assuming one implementation fits all.

## 5. Keep learning content secondary and useful

- The experiment workspace is the primary interface: controls and plots should remain immediately available.
- Put explanatory material and exercises in a collapsed **Practical notes** disclosure.
- Exercises are text prompts for the learner to investigate by changing controls. They are not action buttons, parameter presets, or hidden state-changing workflows.
- Tie each prompt to a visible parameter, plot, or measurable effect.
- Explain assumptions and boundaries where they affect interpretation. Do not imply hardware acquisition, audio playback, ideal filters, or other capabilities the experiment does not implement.
- Prefer a small number of focused explanations over a long tutorial embedded in the workspace.

## 6. Write concise, technical, user-focused copy

The interface should speak to a learner working with a technical experiment, not imitate a conversational assistant.

- State the task, parameter, effect, or limitation directly.
- Prefer concrete verbs and technical nouns: generate, sample, quantize, filter, compare, amplitude, frequency, error, response.
- Keep headings, control labels, statuses, and descriptions short.
- Add helper text only when it explains a non-obvious effect, assumption, constraint, or consequence of changing a control.
- Remove text that merely repeats the label or tells the user to use the control they are already looking at.
- Avoid greetings, encouragement, filler, chatty asides, vague promotional language, and generic calls to “explore” when a precise action can be named.
- Keep terminology consistent across controls, plots, status messages, Practical notes, and documentation.
- Use direct exercise prompts, such as “Reduce the sampling rate and compare the sampled points with the input.”
- Prefer user-facing concepts over implementation jargon when the distinction is not useful. Retain precise engineering terms when they matter to the experiment.

## 7. Preserve the academic interface

Labs should remain a focused scientific workspace, not a generic SaaS dashboard.

- Use restrained visual hierarchy and consistent controls.
- Avoid decorative motion, unnecessary cards, gradients, and persistent explanatory panels.
- Use plot styling to clarify axes, units, stages, and comparisons.
- Respect keyboard access, visible focus, semantic controls, status announcements, responsive layouts, and reduced-motion preferences.
- Treat desktop and mobile as distinct interaction contexts and verify both.

## 8. Change and verification discipline

For each experiment change:

1. State the learning objective and the signal-processing model.
2. Define source, processor, and output contracts, including units, sample rate, boundaries, and state.
3. Identify which behaviours are shared and which are experiment-specific.
4. Implement the numerical path and test it independently against a reference where practical.
5. Test parameter changes, batch boundaries, freeze/resume, invalid values, and sustained operation.
6. Verify the actual JavaScript-to-WASM memory layout and buffer boundaries; source-level correctness alone is insufficient.
7. Verify plots against the data passed to them, including axis units and clipping.
8. Review desktop and mobile interaction, keyboard behaviour, status/error states, and copy.
9. Document implemented behaviour, assumptions, limitations, verification performed, and outstanding checks.

Do not report a feature as browser-verified unless it has been exercised in a real browser. Keep unverified behaviour explicitly open.
