import test from "node:test";
import assert from "node:assert/strict";
import { scaleAmplitude, shiftAmplitude } from "../../../../static/js/dsp/operations/amplitude.js";
import { discrete, snapshot } from "../helpers.mjs";

test("amplitude scaling supports positive, negative, fractional and zero factors", () => {
  const signal = discrete([-1, 0, 1], [2, -4, 6]);
  for (const [factor, expected] of [[2, [4, -8, 12]], [-1, [-2, 4, -6]], [0.5, [1, -2, 3]], [0, [0, 0, 0]]]) {
    assert.deepEqual(scaleAmplitude(signal, factor).samples, expected);
  }
});

test("amplitude shifting changes represented samples and preserves coordinates", () => {
  const signal = discrete([2, 3], [4, 8]);
  assert.deepEqual(shiftAmplitude(signal, -3).samples, [1, 5]);
  assert.deepEqual(shiftAmplitude(signal, 0).axis.coordinates, [2, 3]);
});

test("amplitude operations return independent outputs and do not mutate input", () => {
  const signal = discrete([0, 1], [2, 3]);
  const before = snapshot(signal);
  const result = scaleAmplitude(signal, 3);
  assert.deepEqual(signal, before);
  assert.notEqual(result, signal);
  assert.notEqual(result.samples, signal.samples);
  assert.notEqual(result.axis.coordinates, signal.axis.coordinates);
});

test("amplitude operations reject invalid parameters and overflow", () => {
  const signal = discrete();
  assert.throws(() => scaleAmplitude(signal, "2"), TypeError);
  assert.throws(() => shiftAmplitude(signal, Infinity), RangeError);
  assert.throws(() => scaleAmplitude(signal, Number.MAX_VALUE), RangeError);
});
