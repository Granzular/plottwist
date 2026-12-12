import test from "node:test";
import assert from "node:assert/strict";
import { addSignals, subtractSignals, multiplySignals } from "../../../../static/js/dsp/operations/binary.js";
import { discrete, continuous, snapshot } from "../helpers.mjs";

test("binary operations align discrete signals by index over union range with zero extension", () => {
  const a = discrete([-1, 0, 2], [2, 3, 4]);
  const b = discrete([0, 1], [10, 20]);
  assert.deepEqual(addSignals(a, b).axis.coordinates, [-1, 0, 1, 2]);
  assert.deepEqual(addSignals(a, b).samples, [2, 13, 20, 4]);
  assert.deepEqual(subtractSignals(a, b).samples, [2, -7, -20, 4]);
  assert.deepEqual(multiplySignals(a, b).samples, [0, 30, 0, 0]);
  assert.equal(addSignals(a, b).signalType, "composite");
});

test("binary operations preserve operand order and handle gaps by coordinate", () => {
  const a = discrete([0, 2], [5, 7]);
  const b = discrete([1, 2], [3, 4]);
  assert.deepEqual(subtractSignals(a, b).samples, [5, -3, 3]);
});

test("continuous binary operations align compatible lattices and zero extend", () => {
  const a = continuous([0, 1, 2], [1, 2, 3]);
  const b = continuous([1, 2, 3], [10, 20, 30]);
  assert.deepEqual(addSignals(a, b).axis.coordinates, [0, 1, 2, 3]);
  assert.deepEqual(addSignals(a, b).samples, [1, 12, 23, 30]);
});

test("continuous alignment accepts floating noise but rejects spacing and phase mismatch", () => {
  const a = continuous([0, 1, 2], [1, 2, 3]);
  const noise = continuous([1 + 1e-10, 2 + 1e-10, 3 + 1e-10], [4, 5, 6]);
  assert.doesNotThrow(() => addSignals(a, noise));
  assert.throws(() => addSignals(a, continuous([1, 2.00001, 3.00002], [1, 2, 3])), RangeError);
  assert.throws(() => addSignals(a, continuous([1.00001, 2.00001, 3.00001], [1, 2, 3])), RangeError);
});

test("binary operations reject domain mismatch and symbolic impulses", () => {
  assert.throws(() => addSignals(discrete(), continuous()), RangeError);
  const impulse = { kind: "impulse", signalType: "impulse", domain: "continuous",
    location: 0, weight: 1, metadata: { representation: "dirac-delta" } };
  assert.throws(() => addSignals(impulse, impulse), TypeError);
});

test("binary operations do not mutate operands", () => {
  const a = discrete([0, 1], [1, 2]);
  const b = discrete([1, 2], [3, 4]);
  const beforeA = snapshot(a), beforeB = snapshot(b);
  addSignals(a, b);
  assert.deepEqual(a, beforeA);
  assert.deepEqual(b, beforeB);
});

test("empty compression results can participate in binary operations", () => {
  const empty = { ...discrete([], []), metadata: { emptyResult: "discrete-time-compression" } };
  assert.deepEqual(addSignals(empty, discrete([2, 3], [5, 6])).samples, [5, 6]);
  assert.throws(() => addSignals(empty, empty), RangeError);
});
