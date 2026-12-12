import { validateNumericalSignal } from "../signal-contract.js";
import { assertFiniteParameter, assertFiniteOutput, buildSignal } from "./shared.js";

export function scaleAmplitude(signal, factor) {
  validateNumericalSignal(signal);
  assertFiniteParameter(factor, "Amplitude scale factor");
  const samples = signal.samples.map((sample) => sample * factor).map((sample) => sample === 0 ? 0 : sample);
  assertFiniteOutput(samples, "Amplitude scaling");
  return buildSignal(signal, signal.axis.coordinates, samples, "scaleAmplitude", { factor });
}

export function shiftAmplitude(signal, offset) {
  validateNumericalSignal(signal);
  assertFiniteParameter(offset, "Amplitude offset");
  const samples = signal.samples.map((sample) => sample + offset);
  assertFiniteOutput(samples, "Amplitude shifting");
  return buildSignal(signal, signal.axis.coordinates, samples, "shiftAmplitude", { offset });
}
