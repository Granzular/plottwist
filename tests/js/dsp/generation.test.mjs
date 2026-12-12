import test from "node:test";
import assert from "node:assert/strict";
import {
  generateImpulse,
  generateStep,
  generateRamp,
  generateSine,
  generateCosine,
  generateExponential,
  generateSquare,
} from "../../../static/js/dsp/generation/index.js";

const close = (actual, expected, tolerance = 1e-9) => {
  assert.ok(Math.abs(actual - expected) <= tolerance, `Expected ${actual} to be within ${tolerance} of ${expected}`);
};

const continuous = { domain: "continuous", start: -1, end: 1, step: 0.5 };
const discrete = { domain: "discrete", start: -2, end: 2 };

test("continuous impulse is represented symbolically as a Dirac delta", () => {
  const signal = generateImpulse({ domain: "continuous", location: 0.25, weight: 3 });
  assert.deepEqual(signal, {
    kind: "impulse",
    signalType: "impulse",
    domain: "continuous",
    location: 0.25,
    weight: 3,
    metadata: { representation: "dirac-delta", generator: "impulse" },
  });
});

test("discrete impulse is an ordinary indexed sequence", () => {
  const signal = generateImpulse({ ...discrete, location: 0, weight: 4 });
  assert.deepEqual(signal.axis.coordinates, [-2, -1, 0, 1, 2]);
  assert.deepEqual(signal.samples, [0, 0, 4, 0, 0]);
  assert.equal(signal.kind, "signal");
});

test("step applies its amplitude at and after the origin", () => {
  const signal = generateStep({ ...discrete, amplitude: 2, origin: 0 });
  assert.deepEqual(signal.samples, [0, 0, 2, 2, 2]);
});

test("ramp is zero before its origin and rises linearly from it", () => {
  const signal = generateRamp({ ...discrete, slope: 2, origin: -1 });
  assert.deepEqual(signal.samples, [0, 0, 2, 4, 6]);
});

test("sine uses amplitude, frequency, phase in radians, and offset", () => {
  const signal = generateSine({
    domain: "continuous", start: 0, end: 0.75, step: 0.25,
    amplitude: 2, frequency: 1, phase: 0, offset: 1,
  });
  close(signal.samples[0], 1);
  close(signal.samples[1], 3);
  close(signal.samples[2], 1);
  close(signal.samples[3], -1);
});

test("cosine uses amplitude, frequency, phase in radians, and offset", () => {
  const signal = generateCosine({
    domain: "continuous", start: 0, end: 0.5, step: 0.25,
    amplitude: 2, frequency: 1, phase: 0, offset: -1,
  });
  close(signal.samples[0], 1);
  close(signal.samples[1], -1);
  close(signal.samples[2], -3);
});

test("exponential supports growth and decay through the signed rate", () => {
  const growth = generateExponential({
    domain: "discrete", start: 0, end: 2, amplitude: 2, rate: Math.log(2), origin: 0,
  });
  assert.deepEqual(growth.samples, [2, 4, 8]);

  const decay = generateExponential({
    domain: "discrete", start: 0, end: 2, amplitude: 8, rate: -Math.log(2), origin: 0,
  });
  close(decay.samples[0], 8);
  close(decay.samples[1], 4);
  close(decay.samples[2], 2);
});

test("square is bipolar with a fixed 50 percent duty cycle", () => {
  const signal = generateSquare({
    domain: "continuous", start: 0, end: 1, step: 0.125,
    amplitude: 3, frequency: 1, phase: 0,
  });
  assert.deepEqual(signal.samples, [3, 3, 3, 3, -3, -3, -3, -3, 3]);
  assert.equal(signal.metadata.parameters.dutyCycle, 0.5);
  assert.equal(signal.metadata.parameters.polarity, "bipolar");
});

test("continuous grids include both endpoints and require an aligned interval", () => {
  const signal = generateStep({
    domain: "continuous", start: -1, end: 1, step: 0.25, amplitude: 1, origin: 0,
  });
  assert.equal(signal.axis.coordinates.length, 9);
  assert.equal(signal.axis.coordinates[0], -1);
  assert.equal(signal.axis.coordinates.at(-1), 1);
  assert.throws(
    () => generateStep({ domain: "continuous", start: 0, end: 1, step: 0.3, amplitude: 1, origin: 0 }),
    RangeError
  );
});

test("discrete grids use inclusive safe-integer indices", () => {
  const signal = generateStep({ domain: "discrete", start: -2, end: 1, amplitude: 1, origin: 0 });
  assert.deepEqual(signal.axis.coordinates, [-2, -1, 0, 1]);
});

test("generation rejects invalid domains, ranges, parameters, and grid options", () => {
  assert.throws(() => generateStep({ domain: "other", start: 0, end: 1, amplitude: 1, origin: 0 }), TypeError);
  assert.throws(() => generateStep({ domain: "discrete", start: 1, end: 0, amplitude: 1, origin: 0 }), RangeError);
  assert.throws(() => generateStep({ domain: "discrete", start: 0.5, end: 2, amplitude: 1, origin: 0 }), RangeError);
  assert.throws(() => generateStep({ domain: "discrete", start: 0, end: 2, step: 1, amplitude: 1, origin: 0 }), TypeError);
  assert.throws(() => generateSine({ ...discrete, amplitude: 1, frequency: 0, phase: 0, offset: 0 }), RangeError);
  assert.throws(() => generateRamp({ ...discrete, slope: Infinity, origin: 0 }), RangeError);
  assert.throws(() => generateImpulse({ domain: "discrete", ...discrete, location: 0.5, weight: 1 }), RangeError);
});

test("generation rejects non-finite calculated samples", () => {
  assert.throws(
    () => generateExponential({
      domain: "continuous", start: 0, end: 1, step: 0.5,
      amplitude: 1, rate: 1000, origin: 0,
    }),
    RangeError
  );
});

test("generated numerical signals are accepted by the shared signal contract", () => {
  const signal = generateSine({
    domain: "discrete", start: -3, end: 3, amplitude: 1, frequency: 0.25, phase: 0, offset: 0,
  });
  assert.equal(signal.signalType, "sine");
  assert.equal(signal.axis.symbol, "n");
  assert.equal(signal.axis.unit, "sample");
  assert.equal(signal.samples.length, signal.axis.coordinates.length);
});


test("step and ramp also generate continuous-time samples", () => {
  const step = generateStep({
    domain: "continuous", start: -1, end: 1, step: 0.5, amplitude: 3, origin: 0,
  });
  assert.deepEqual(step.samples, [0, 0, 3, 3, 3]);

  const ramp = generateRamp({
    domain: "continuous", start: -1, end: 1, step: 0.5, slope: 2, origin: 0,
  });
  assert.deepEqual(ramp.samples, [0, 0, 0, 1, 2]);
});

test("sine and cosine also generate discrete-time sequences", () => {
  const sine = generateSine({
    domain: "discrete", start: 0, end: 2, amplitude: 1, frequency: 0.25, phase: 0, offset: 0,
  });
  close(sine.samples[0], 0);
  close(sine.samples[1], 1);
  close(sine.samples[2], 0);

  const cosine = generateCosine({
    domain: "discrete", start: 0, end: 2, amplitude: 1, frequency: 0.25, phase: 0, offset: 0,
  });
  close(cosine.samples[0], 1);
  close(cosine.samples[1], 0);
  close(cosine.samples[2], -1);
});

test("exponential and square also generate continuous and discrete forms", () => {
  const exponential = generateExponential({
    domain: "continuous", start: 0, end: 1, step: 0.5,
    amplitude: 1, rate: Math.log(2), origin: 0,
  });
  close(exponential.samples[0], 1);
  close(exponential.samples[1], Math.sqrt(2));
  close(exponential.samples[2], 2);

  const square = generateSquare({
    domain: "discrete", start: 0, end: 3, amplitude: 2, frequency: 0.25, phase: 0,
  });
  assert.deepEqual(square.samples, [2, 2, -2, -2]);
});

test("generator inputs are not mutated", () => {
  const options = {
    domain: "continuous", start: 0, end: 1, step: 0.5,
    amplitude: 2, frequency: 1, phase: 0, offset: 1,
  };
  const original = structuredClone(options);
  generateSine(options);
  assert.deepEqual(options, original);
});


test("discrete generation accepts a one-index inclusive interval", () => {
  const step = generateStep({
    domain: "discrete", start: 4, end: 4, amplitude: 3, origin: 4,
  });
  assert.deepEqual(step.axis.coordinates, [4]);
  assert.deepEqual(step.samples, [3]);

  const impulse = generateImpulse({
    domain: "discrete", start: -2, end: -2, location: -2, weight: 5,
  });
  assert.deepEqual(impulse.axis.coordinates, [-2]);
  assert.deepEqual(impulse.samples, [5]);
});

test("continuous generation still requires at least two samples", () => {
  assert.throws(
    () => generateStep({
      domain: "continuous", start: 1, end: 1, step: 0.1, amplitude: 1, origin: 1,
    }),
    RangeError
  );
});
