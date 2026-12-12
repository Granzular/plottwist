import { validateNumericalSignal } from "../signal-contract.js";
import { assertFiniteParameter, assertFiniteOutput, assertOutputLength, buildSignal } from "./shared.js";

export function shiftTime(signal, amount) {
  validateNumericalSignal(signal);
  assertFiniteParameter(amount, "Time shift");
  if (signal.domain === "discrete" && !Number.isSafeInteger(amount)) {
    throw new RangeError("Discrete-time shift must be a safe integer.");
  }
  const coordinates = signal.axis.coordinates.map((coordinate) => coordinate + amount);
  assertFiniteOutput(coordinates, "Time shifting");
  if (signal.domain === "discrete" && coordinates.some((coordinate) => !Number.isSafeInteger(coordinate))) {
    throw new RangeError("Discrete-time shift produced an unsafe integer index.");
  }
  return buildSignal(signal, coordinates, signal.samples, "shiftTime", { amount });
}

export function reverseTime(signal) {
  validateNumericalSignal(signal);
  const coordinates = signal.axis.coordinates.map((coordinate) => -coordinate).reverse().map((coordinate) => coordinate === 0 ? 0 : coordinate);
  const samples = [...signal.samples].reverse();
  assertFiniteOutput(coordinates, "Time reversal");
  return buildSignal(signal, coordinates, samples, "reverseTime");
}

export function scaleTime(signal, factor, mode) {
  validateNumericalSignal(signal);
  assertFiniteParameter(factor, "Time scale factor");

  if (signal.domain === "continuous") {
    if (arguments.length >= 3) throw new TypeError("Continuous time scaling accepts only signal and factor.");
    if (factor <= 0) throw new RangeError("Continuous time scale factor must be positive.");
    const coordinates = signal.axis.coordinates.map((coordinate) => coordinate / factor);
    assertFiniteOutput(coordinates, "Continuous time scaling");
    return buildSignal(signal, coordinates, signal.samples, "scaleTime", { mode: "continuous", factor });
  }

  if (mode !== "expand" && mode !== "compress") {
    throw new TypeError('Discrete time scaling requires mode "expand" or "compress".');
  }
  if (!Number.isSafeInteger(factor) || factor < 2) {
    throw new RangeError("Discrete time scale factor must be a safe integer of at least two.");
  }

  const inputCoordinates = signal.axis.coordinates;
  if (mode === "compress") {
    const coordinates = [];
    const samples = [];
    for (let index = 0; index < inputCoordinates.length; index += 1) {
      const coordinate = inputCoordinates[index];
      if (coordinate % factor === 0) {
        coordinates.push(coordinate / factor);
        samples.push(signal.samples[index]);
      }
    }
    return buildSignal(signal, coordinates, samples, "scaleTime", { mode, factor });
  }

  if (inputCoordinates.length === 0) {
    return buildSignal(signal, [], [], "scaleTime", { mode, factor });
  }
  const start = inputCoordinates[0] * factor;
  const end = inputCoordinates[inputCoordinates.length - 1] * factor;
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end)) {
    throw new RangeError("Discrete expansion produced an unsafe integer index.");
  }
  const length = end - start + 1;
  assertOutputLength(length, "Discrete expansion output");
  const coordinates = new Array(length);
  const samples = new Array(length).fill(0);
  for (let index = 0; index < length; index += 1) coordinates[index] = start + index;
  for (let index = 0; index < inputCoordinates.length; index += 1) {
    const outputIndex = inputCoordinates[index] * factor - start;
    samples[outputIndex] = signal.samples[index];
  }
  return buildSignal(signal, coordinates, samples, "scaleTime", { mode, factor });
}
