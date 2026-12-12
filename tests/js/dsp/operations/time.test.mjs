import test from "node:test";
import assert from "node:assert/strict";
import { shiftTime, reverseTime, scaleTime } from "../../../../static/js/dsp/operations/time.js";
import { discrete, continuous, snapshot } from "../helpers.mjs";

test("time shifting maps coordinates and preserves samples", () => {
  assert.deepEqual(shiftTime(discrete([-1, 0], [4, 5]), 3).axis.coordinates, [2, 3]);
  assert.deepEqual(shiftTime(continuous([0, 0.5, 1], [1, 2, 3]), -2).axis.coordinates, [-2, -1.5, -1]);
  assert.throws(() => shiftTime(discrete(), 0.5), RangeError);
});

test("time reversal reflects coordinate/value pairs and keeps coordinates increasing", () => {
  const result = reverseTime(discrete([-2, 0, 3], [10, 20, 30]));
  assert.deepEqual(result.axis.coordinates, [-3, 0, 2]);
  assert.deepEqual(result.samples, [30, 20, 10]);
});

test("continuous time scaling compresses and expands coordinates", () => {
  const signal = continuous([0, 1, 2], [3, 4, 5]);
  assert.deepEqual(scaleTime(signal, 2).axis.coordinates, [0, 0.5, 1]);
  assert.deepEqual(scaleTime(signal, 0.5).axis.coordinates, [0, 2, 4]);
  assert.throws(() => scaleTime(signal, 2, "expand"), TypeError);
  assert.throws(() => scaleTime(signal, 0), RangeError);
});

test("discrete expansion requires explicit mode and inserts zeros at mapped indices", () => {
  const signal = discrete([-1, 1], [7, 9]);
  assert.deepEqual(scaleTime(signal, 3, "expand").axis.coordinates, [-3, -2, -1, 0, 1, 2, 3]);
  assert.deepEqual(scaleTime(signal, 3, "expand").samples, [7, 0, 0, 0, 0, 0, 9]);
  assert.throws(() => scaleTime(signal, 3), TypeError);
  assert.throws(() => scaleTime(signal, 3, "other"), TypeError);
});

test("discrete compression retains divisible indices and maps them", () => {
  const result = scaleTime(discrete([-3, -2, 0, 1, 4], [3, 2, 5, 6, 8]), 2, "compress");
  assert.deepEqual(result.axis.coordinates, [-1, 0, 2]);
  assert.deepEqual(result.samples, [3, 5, 8]);
});

test("compression with no retained indices returns a valid marked empty result", () => {
  const result = scaleTime(discrete([1, 3, 5], [2, 4, 6]), 2, "compress");
  assert.deepEqual(result.axis.coordinates, []);
  assert.deepEqual(result.samples, []);
  assert.equal(result.metadata.emptyResult, "discrete-time-compression");
  assert.doesNotThrow(() => shiftTime(result, 2));
});

test("time operations do not mutate their input", () => {
  const signal = discrete([-1, 0, 1], [2, 3, 4]);
  const before = snapshot(signal);
  scaleTime(signal, 2, "expand");
  reverseTime(signal);
  shiftTime(signal, 2);
  assert.deepEqual(signal, before);
});

test("time operations reject unsafe or overflowing coordinates", () => {
  assert.throws(() => shiftTime(discrete([Number.MAX_SAFE_INTEGER], [1]), 1), RangeError);
  assert.throws(() => scaleTime(discrete(), 1, "expand"), RangeError);
  assert.throws(() => scaleTime(discrete(), 2.5, "compress"), RangeError);
});
