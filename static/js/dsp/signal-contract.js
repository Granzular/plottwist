const SIGNAL_TYPES = new Set(["impulse", "step", "ramp", "sine", "cosine", "exponential", "square", "composite"]);
const GRID_ABSOLUTE_TOLERANCE = 1e-9;
const GRID_RELATIVE_TOLERANCE = 1e-9;
const EMPTY_RESULT_MARKER = "discrete-time-compression";

function isPlainObject(value) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
  const prototype = Object.getPrototypeOf(value);
  return prototype === Object.prototype || prototype === null;
}

function assertFiniteNumber(value, name) {
  if (typeof value !== "number") throw new TypeError(`${name} must be a number.`);
  if (!Number.isFinite(value)) throw new RangeError(`${name} must be finite.`);
}

function assertStrictlyIncreasing(coordinates) {
  for (let index = 1; index < coordinates.length; index += 1) {
    if (coordinates[index] <= coordinates[index - 1]) {
      throw new RangeError("Signal coordinates must be strictly increasing.");
    }
  }
}

export function gridValuesMatch(a, b, referenceStep) {
  const tolerance = Math.max(GRID_ABSOLUTE_TOLERANCE, GRID_RELATIVE_TOLERANCE * Math.abs(referenceStep));
  return Math.abs(a - b) <= tolerance;
}

function validateSymbolicImpulse(signal) {
  if (signal.signalType !== "impulse") throw new TypeError('A symbolic impulse must use signalType "impulse".');
  if (signal.domain !== "continuous") throw new TypeError("A symbolic impulse must use the continuous domain.");
  if ("axis" in signal || "samples" in signal) throw new TypeError("A symbolic impulse must not contain numerical signal arrays.");
  assertFiniteNumber(signal.location, "Impulse location");
  assertFiniteNumber(signal.weight, "Impulse weight");
  if (!isPlainObject(signal.metadata) || signal.metadata.representation !== "dirac-delta") {
    throw new TypeError('A symbolic impulse must have plain metadata declaring representation "dirac-delta".');
  }
  return signal;
}

function validateContinuousCoordinates(coordinates) {
  if (coordinates.length < 2) throw new RangeError("A continuous signal must contain at least two coordinates.");
  const step = coordinates[1] - coordinates[0];
  if (!Number.isFinite(step) || step <= 0) throw new RangeError("Continuous signal grid spacing must be finite and positive.");
  for (let index = 1; index < coordinates.length; index += 1) {
    const currentStep = coordinates[index] - coordinates[index - 1];
    if (!gridValuesMatch(currentStep, step, Math.max(step, currentStep))) {
      throw new RangeError("Continuous signal coordinates must form a uniform grid.");
    }
    const expected = coordinates[0] + index * step;
    if (!Number.isFinite(expected) || !gridValuesMatch(coordinates[index], expected, step)) {
      throw new RangeError("Continuous signal coordinates must remain on one uniform grid lattice.");
    }
  }
}

export function validateNumericalSignal(signal, { allowEmpty = true } = {}) {
  if (!isPlainObject(signal)) throw new TypeError("Signal must be a plain object.");
  if (signal.kind !== "signal") {
    if (signal.kind === "impulse") throw new TypeError("Symbolic continuous-time impulses are not supported by numerical operations.");
    throw new TypeError('Numerical signal kind must be "signal".');
  }
  if (!SIGNAL_TYPES.has(signal.signalType)) throw new TypeError("Signal signalType is not supported.");
  if (signal.domain !== "continuous" && signal.domain !== "discrete") {
    throw new TypeError('Signal domain must be "continuous" or "discrete".');
  }
  if (!isPlainObject(signal.axis)) throw new TypeError("Signal axis must be a plain object.");
  const continuous = signal.domain === "continuous";
  if (signal.axis.symbol !== (continuous ? "t" : "n") || signal.axis.unit !== (continuous ? "s" : "sample")) {
    throw new TypeError("Signal axis symbol and unit must match its domain.");
  }
  if (!Array.isArray(signal.axis.coordinates) || !Array.isArray(signal.samples)) {
    throw new TypeError("Signal coordinates and samples must be arrays.");
  }
  if (signal.axis.coordinates.length !== signal.samples.length) throw new TypeError("Signal coordinates and samples must have equal lengths.");
  if (!isPlainObject(signal.metadata)) throw new TypeError("Signal metadata must be a plain object.");

  const { coordinates } = signal.axis;
  if (coordinates.length > 0 && signal.metadata.emptyResult === EMPTY_RESULT_MARKER) {
    throw new TypeError("metadata.emptyResult is only valid on an empty compression result.");
  }
  if (coordinates.length === 0) {
    const validEmpty = !continuous && signal.metadata.emptyResult === EMPTY_RESULT_MARKER;
    if (!allowEmpty || !validEmpty) throw new RangeError("Empty signals are only valid as documented discrete-time compression results.");
    return signal;
  }
  if ("emptyResult" in signal.metadata) {
    throw new TypeError("Non-empty signals must not carry the emptyResult marker.");
  }

  for (const coordinate of coordinates) assertFiniteNumber(coordinate, "Signal coordinate");
  for (const sample of signal.samples) assertFiniteNumber(sample, "Signal sample");
  assertStrictlyIncreasing(coordinates);

  if (continuous) validateContinuousCoordinates(coordinates);
  else {
    for (const coordinate of coordinates) {
      if (!Number.isSafeInteger(coordinate)) throw new RangeError("Discrete signal coordinates must be safe integers.");
    }
  }
  return signal;
}

export function validateSignal(signal) {
  if (!isPlainObject(signal)) throw new TypeError("Signal must be a plain object.");
  if (signal.kind === "impulse") return validateSymbolicImpulse(signal);
  return validateNumericalSignal(signal);
}

export function getContinuousGrid(signal) {
  validateNumericalSignal(signal, { allowEmpty: false });
  if (signal.domain !== "continuous") throw new TypeError("A continuous signal is required to inspect a continuous grid.");
  return { origin: signal.axis.coordinates[0], step: signal.axis.coordinates[1] - signal.axis.coordinates[0] };
}

export { EMPTY_RESULT_MARKER };
