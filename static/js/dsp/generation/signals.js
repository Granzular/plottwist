import { validateSignal, validateNumericalSignal } from "../signal-contract.js";

const MAX_SIGNAL_LENGTH = 1_000_000;
const CONTINUOUS_GRID_TOLERANCE = 1e-9;
const TWO_PI = 2 * Math.PI;

function assertOptions(options, name) {
  if (options === null || typeof options !== "object" || Array.isArray(options)) {
    throw new TypeError(`${name} options must be a plain object.`);
  }
  const prototype = Object.getPrototypeOf(options);
  if (prototype !== Object.prototype && prototype !== null) {
    throw new TypeError(`${name} options must be a plain object.`);
  }
}

function assertFiniteNumber(value, name) {
  if (typeof value !== "number") throw new TypeError(`${name} must be a number.`);
  if (!Number.isFinite(value)) throw new RangeError(`${name} must be finite.`);
}

function assertDomain(domain) {
  if (domain !== "continuous" && domain !== "discrete") {
    throw new TypeError('Signal domain must be "continuous" or "discrete".');
  }
}

function readGrid(options, generatorName) {
  assertOptions(options, generatorName);
  assertDomain(options.domain);
  assertFiniteNumber(options.start, "Start");
  assertFiniteNumber(options.end, "End");

  if (options.domain === "continuous" && options.end <= options.start) {
    throw new RangeError("Continuous-time end must be greater than start.");
  }
  if (options.domain === "discrete" && options.end < options.start) {
    throw new RangeError("Discrete-time end must not be less than start.");
  }

  let coordinates;
  let axis;

  if (options.domain === "continuous") {
    assertFiniteNumber(options.step, "Continuous-time step");
    if (options.step <= 0) throw new RangeError("Continuous-time step must be positive.");

    const intervalCount = (options.end - options.start) / options.step;
    const nearestIntervalCount = Math.round(intervalCount);
    if (
      !Number.isSafeInteger(nearestIntervalCount) ||
      nearestIntervalCount < 1 ||
      Math.abs(intervalCount - nearestIntervalCount) > CONTINUOUS_GRID_TOLERANCE
    ) {
      throw new RangeError("The continuous-time interval must contain a whole number of steps.");
    }

    const length = nearestIntervalCount + 1;
    assertLength(length, 2);
    coordinates = Array.from({ length }, (_, index) => options.start + index * options.step);
    coordinates[length - 1] = options.end;
    axis = { symbol: "t", unit: "s", coordinates };
  } else {
    if ("step" in options) {
      throw new TypeError("Discrete-time generation uses integer start and end indices; step is not accepted.");
    }
    if (!Number.isSafeInteger(options.start) || !Number.isSafeInteger(options.end)) {
      throw new RangeError("Discrete-time start and end must be safe integers.");
    }
    const length = options.end - options.start + 1;
    assertLength(length, 1);
    coordinates = Array.from({ length }, (_, index) => options.start + index);
    axis = { symbol: "n", unit: "sample", coordinates };
  }

  return { domain: options.domain, axis };
}

function assertLength(length, minimum) {
  if (!Number.isSafeInteger(length) || length < minimum || length > MAX_SIGNAL_LENGTH) {
    throw new RangeError(`Generated signal length must be between ${minimum} and 1000000 samples.`);
  }
}

function readParameter(options, key, label) {
  assertFiniteNumber(options[key], label);
  return options[key];
}

function buildNumericalSignal(signalType, grid, samples, parameters) {
  for (const sample of samples) {
    if (!Number.isFinite(sample)) {
      throw new RangeError(`${signalType} generation produced a non-finite sample.`);
    }
  }

  const signal = {
    kind: "signal",
    signalType,
    domain: grid.domain,
    axis: grid.axis,
    samples,
    metadata: {
      generator: signalType,
      parameters: { ...parameters },
    },
  };
  return validateNumericalSignal(signal, { allowEmpty: false });
}

function evaluateOnGrid(options, generatorName, signalType, formula, parameters) {
  const grid = readGrid(options, generatorName);
  const samples = grid.axis.coordinates.map(formula);
  return buildNumericalSignal(signalType, grid, samples, parameters);
}

export function generateImpulse(options) {
  assertOptions(options, "Impulse");
  assertDomain(options.domain);
  const location = readParameter(options, "location", "Impulse location");
  const weight = readParameter(options, "weight", "Impulse weight");

  if (options.domain === "continuous") {
    if ("start" in options || "end" in options || "step" in options) {
      throw new TypeError("A continuous-time ideal impulse is symbolic and does not accept a sampling grid.");
    }
    return validateSignal({
      kind: "impulse",
      signalType: "impulse",
      domain: "continuous",
      location,
      weight,
      metadata: { representation: "dirac-delta", generator: "impulse" },
    });
  }

  if (!Number.isSafeInteger(location)) {
    throw new RangeError("Discrete-time impulse location must be a safe integer.");
  }
  const grid = readGrid(options, "Impulse");
  const samples = grid.axis.coordinates.map((coordinate) => coordinate === location ? weight : 0);
  return buildNumericalSignal("impulse", grid, samples, { location, weight });
}

export function generateStep(options) {
  assertOptions(options, "Step");
  const amplitude = readParameter(options, "amplitude", "Step amplitude");
  const origin = readParameter(options, "origin", "Step origin");
  return evaluateOnGrid(
    options,
    "Step",
    "step",
    (coordinate) => coordinate >= origin ? amplitude : 0,
    { amplitude, origin }
  );
}

export function generateRamp(options) {
  assertOptions(options, "Ramp");
  const slope = readParameter(options, "slope", "Ramp slope");
  const origin = readParameter(options, "origin", "Ramp origin");
  return evaluateOnGrid(
    options,
    "Ramp",
    "ramp",
    (coordinate) => coordinate >= origin ? slope * (coordinate - origin) : 0,
    { slope, origin }
  );
}

export function generateSine(options) {
  assertOptions(options, "Sine");
  const amplitude = readParameter(options, "amplitude", "Sine amplitude");
  const frequency = readParameter(options, "frequency", "Sine frequency");
  const phase = readParameter(options, "phase", "Sine phase");
  const offset = readParameter(options, "offset", "Sine offset");
  if (frequency <= 0) throw new RangeError("Sine frequency must be positive.");
  return evaluateOnGrid(
    options,
    "Sine",
    "sine",
    (coordinate) => amplitude * Math.sin(TWO_PI * frequency * coordinate + phase) + offset,
    { amplitude, frequency, phase, offset }
  );
}

export function generateCosine(options) {
  assertOptions(options, "Cosine");
  const amplitude = readParameter(options, "amplitude", "Cosine amplitude");
  const frequency = readParameter(options, "frequency", "Cosine frequency");
  const phase = readParameter(options, "phase", "Cosine phase");
  const offset = readParameter(options, "offset", "Cosine offset");
  if (frequency <= 0) throw new RangeError("Cosine frequency must be positive.");
  return evaluateOnGrid(
    options,
    "Cosine",
    "cosine",
    (coordinate) => amplitude * Math.cos(TWO_PI * frequency * coordinate + phase) + offset,
    { amplitude, frequency, phase, offset }
  );
}

export function generateExponential(options) {
  assertOptions(options, "Exponential");
  const amplitude = readParameter(options, "amplitude", "Exponential amplitude");
  const rate = readParameter(options, "rate", "Exponential rate");
  const origin = readParameter(options, "origin", "Exponential origin");
  return evaluateOnGrid(
    options,
    "Exponential",
    "exponential",
    (coordinate) => amplitude * Math.exp(rate * (coordinate - origin)),
    { amplitude, rate, origin }
  );
}

export function generateSquare(options) {
  assertOptions(options, "Square");
  const amplitude = readParameter(options, "amplitude", "Square amplitude");
  const frequency = readParameter(options, "frequency", "Square frequency");
  const phase = readParameter(options, "phase", "Square phase");
  if (frequency <= 0) throw new RangeError("Square frequency must be positive.");
  return evaluateOnGrid(
    options,
    "Square",
    "square",
    (coordinate) => {
      const cycles = frequency * coordinate + phase / TWO_PI;
      const cyclePosition = cycles - Math.floor(cycles);
      return cyclePosition < 0.5 ? amplitude : -amplitude;
    },
    { amplitude, frequency, phase, dutyCycle: 0.5, polarity: "bipolar" }
  );
}
