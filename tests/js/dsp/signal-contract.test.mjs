import test from "node:test";
import assert from "node:assert/strict";
import { validateNumericalSignal, validateSignal, gridValuesMatch } from "../../../static/js/dsp/signal-contract.js";
import { discrete, continuous } from "./helpers.mjs";

test("accepts valid discrete and continuous numerical signals", () => {
  const discreteSignal = discrete();
  const continuousSignal = continuous();
  assert.equal(validateNumericalSignal(discreteSignal), discreteSignal);
  assert.equal(validateNumericalSignal(continuousSignal), continuousSignal);
});

test("rejects malformed structure, signal type, axis, metadata and mismatched arrays", () => {
  assert.throws(() => validateNumericalSignal(null), TypeError);
  assert.throws(() => validateNumericalSignal({ ...discrete(), signalType: "unknown" }), TypeError);
  assert.throws(() => validateNumericalSignal({ ...discrete(), axis: { ...discrete().axis, symbol: "t" } }), TypeError);
  assert.throws(() => validateNumericalSignal({ ...discrete(), metadata: [] }), TypeError);
  assert.throws(() => validateNumericalSignal({ ...discrete(), samples: [1] }), TypeError);
  assert.throws(() => validateNumericalSignal(discrete([0, 0], [1, 2])), RangeError);
  assert.throws(() => validateNumericalSignal(discrete([0.5], [1])), RangeError);
  assert.throws(() => validateNumericalSignal(continuous([0, 1, 2.2], [1, 2, 3])), RangeError);
  assert.throws(() => validateNumericalSignal(discrete([0, 1], [1, Infinity])), RangeError);
});

test("validates symbolic continuous impulses separately", () => {
  const impulse = { kind: "impulse", signalType: "impulse", domain: "continuous",
    location: 0, weight: 2, metadata: { representation: "dirac-delta" } };
  assert.equal(validateSignal(impulse), impulse);
  assert.throws(() => validateNumericalSignal(impulse), TypeError);
  assert.throws(() => validateSignal({ ...impulse, metadata: {} }), TypeError);
});

test("permits only marked empty discrete compression results", () => {
  const empty = { ...discrete([], []), metadata: { emptyResult: "discrete-time-compression" } };
  assert.equal(validateNumericalSignal(empty), empty);
  assert.throws(() => validateNumericalSignal(discrete([], [])), RangeError);
  assert.throws(() => validateNumericalSignal(empty, { allowEmpty: false }), RangeError);
});

test("grid tolerance accepts representation noise but not meaningful spacing or phase changes", () => {
  assert.equal(gridValuesMatch(1, 1 + 1e-10, 1), true);
  assert.equal(gridValuesMatch(1, 1 + 1e-6, 1), false);
});
