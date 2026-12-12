import test from "node:test";
import assert from "node:assert/strict";
import { decimateStemPoints } from "../../../../static/js/dsp/visualisation/decimation.js";

test("stem decimation preserves endpoints and local extrema in each bucket", () => {
  const points = Array.from({ length: 100 }, (_, index) => ({
    x: index,
    y: index % 10 === 0 ? -10 : index % 10 === 5 ? 12 : 1,
  }));
  const reduced = decimateStemPoints(points, 12);

  assert.ok(reduced.length <= 12);
  assert.deepEqual(reduced[0], points[0]);
  assert.deepEqual(reduced.at(-1), points.at(-1));
  assert.ok(reduced.some((point) => point.y === -10));
  assert.ok(reduced.some((point) => point.y === 12));
  assert.ok(reduced.every((point, index) => index === 0 || point.x > reduced[index - 1].x));
});

test("small stem datasets are copied without decimation", () => {
  const points = [{ x: 0, y: 1 }, { x: 1, y: -1 }];
  const result = decimateStemPoints(points, 4);
  assert.deepEqual(result, points);
  assert.notEqual(result, points);
});

test("stem decimation does not mutate source points", () => {
  const points = Array.from({ length: 20 }, (_, x) => ({ x, y: x - 10 }));
  const before = structuredClone(points);
  decimateStemPoints(points, 6);
  assert.deepEqual(points, before);
});

test("invalid points, coordinate order, and budgets are rejected", () => {
  assert.throws(() => decimateStemPoints(null, 4), TypeError);
  assert.throws(() => decimateStemPoints([{ x: 0, y: Infinity }], 4), TypeError);
  assert.throws(() => decimateStemPoints([{ x: 1, y: 1 }, { x: 0, y: 2 }], 4), RangeError);
  assert.throws(() => decimateStemPoints([], 3), RangeError);
});
