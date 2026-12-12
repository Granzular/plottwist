import {
  generateImpulse,
  generateStep,
  generateRamp,
  generateSine,
  generateCosine,
  generateExponential,
  generateSquare,
} from "../dsp/generation/index.js";

const GENERATORS = {
  impulse: generateImpulse,
  step: generateStep,
  ramp: generateRamp,
  sine: generateSine,
  cosine: generateCosine,
  exponential: generateExponential,
  square: generateSquare,
};

const PARAMETERS = {
  impulse: ["location", "weight"],
  step: ["amplitude", "origin"],
  ramp: ["slope", "origin"],
  sine: ["amplitude", "frequency", "phase", "offset"],
  cosine: ["amplitude", "frequency", "phase", "offset"],
  exponential: ["amplitude", "rate", "origin"],
  square: ["amplitude", "frequency", "phase"],
};

const LABELS = {
  impulse: "Impulse",
  step: "Step",
  ramp: "Ramp",
  sine: "Sine",
  cosine: "Cosine",
  exponential: "Exponential",
  square: "Square",
};

export function getSignalParameterNames(signalType) {
  const names = PARAMETERS[signalType];
  if (!names) throw new TypeError("Choose a supported signal type.");
  return [...names];
}

export function createGeneratedSignal(config) {
  if (!config || typeof config !== "object" || Array.isArray(config)) {
    throw new TypeError("Signal settings must be an object.");
  }

  const { signalType, domain } = config;
  const generator = GENERATORS[signalType];
  if (!generator) throw new TypeError("Choose a supported signal type.");
  if (domain !== "continuous" && domain !== "discrete") {
    throw new TypeError("Choose a continuous-time or discrete-time domain.");
  }

  const options = { domain };
  for (const key of PARAMETERS[signalType]) {
    const value = config[key];
    if (typeof value !== "number" || !Number.isFinite(value)) {
      throw new TypeError(`${key} must be a finite number.`);
    }
    options[key] = value;
  }

  if (signalType !== "impulse" || domain === "discrete") {
    if (typeof config.start !== "number" || !Number.isFinite(config.start)) {
      throw new TypeError("Start must be a finite number.");
    }
    if (typeof config.end !== "number" || !Number.isFinite(config.end)) {
      throw new TypeError("End must be a finite number.");
    }
    options.start = config.start;
    options.end = config.end;
    if (domain === "continuous") {
      if (typeof config.step !== "number" || !Number.isFinite(config.step)) {
        throw new TypeError("Step must be a finite number.");
      }
      options.step = config.step;
    }
  }

  return generator(options);
}

export function getSignalDisplayName(signalType, index) {
  const label = LABELS[signalType];
  if (!label) throw new TypeError("Unknown signal type.");
  return `${label} ${index + 1}`;
}
