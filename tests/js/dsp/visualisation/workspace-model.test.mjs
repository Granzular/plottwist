import test from "node:test";
import assert from "node:assert/strict";
import {
  createGeneratedSignal,
  getSignalParameterNames,
  getSignalDisplayName,
} from "../../../../static/js/labs/visualisation-model.js";

test("visualisation source model uses the existing continuous-time generator", () => {
  const signal = createGeneratedSignal({
    signalType: "sine",
    domain: "continuous",
    start: 0,
    end: 1,
    step: 0.5,
    amplitude: 2,
    frequency: 1,
    phase: 0,
    offset: 0,
  });

  assert.deepEqual(signal.axis.coordinates, [0, 0.5, 1]);
  assert.equal(signal.signalType, "sine");
  assert.equal(signal.samples[0], 0);
  assert.ok(Math.abs(signal.samples[1] - 0) < 1e-12);
  assert.ok(Math.abs(signal.samples[2] - 0) < 1e-12);
});

test("visualisation source model creates discrete sequences on integer indices", () => {
  const signal = createGeneratedSignal({
    signalType: "step",
    domain: "discrete",
    start: -2,
    end: 2,
    amplitude: 3,
    origin: 0,
  });

  assert.deepEqual(signal.axis.coordinates, [-2, -1, 0, 1, 2]);
  assert.deepEqual(signal.samples, [0, 0, 3, 3, 3]);
});

test("continuous ideal impulses remain symbolic", () => {
  const signal = createGeneratedSignal({
    signalType: "impulse",
    domain: "continuous",
    location: 0.5,
    weight: -2,
  });

  assert.equal(signal.kind, "impulse");
  assert.equal(signal.location, 0.5);
  assert.equal(signal.weight, -2);
  assert.equal("samples" in signal, false);
});

test("discrete impulses use the ordinary numerical sequence contract", () => {
  const signal = createGeneratedSignal({
    signalType: "impulse",
    domain: "discrete",
    start: -1,
    end: 2,
    location: 1,
    weight: 4,
  });

  assert.deepEqual(signal.samples, [0, 0, 4, 0]);
});

test("square wave remains bipolar with the generator's fixed duty cycle", () => {
  const signal = createGeneratedSignal({
    signalType: "square",
    domain: "discrete",
    start: 0,
    end: 3,
    amplitude: 2,
    frequency: 0.25,
    phase: 0,
  });

  assert.deepEqual(signal.samples, [2, 2, -2, -2]);
});

test("signal family parameters are constrained to the selected family", () => {
  assert.deepEqual(getSignalParameterNames("ramp"), ["slope", "origin"]);
  assert.throws(() => getSignalParameterNames("noise"), TypeError);
  assert.equal(getSignalDisplayName("square", 2), "Square 3");
});

test("invalid domains, missing parameters, and invalid grids are rejected", () => {
  assert.throws(() => createGeneratedSignal({ signalType: "sine", domain: "mixed" }), TypeError);
  assert.throws(() => createGeneratedSignal({
    signalType: "sine", domain: "continuous", start: 0, end: 1, step: 0.3,
    amplitude: 1, frequency: 1, phase: 0, offset: 0,
  }), RangeError);
  assert.throws(() => createGeneratedSignal({
    signalType: "step", domain: "discrete", start: 0, end: 1, amplitude: 1,
  }), TypeError);
});
