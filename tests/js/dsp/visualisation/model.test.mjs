import test from "node:test";
import assert from "node:assert/strict";
import { prepareSignalPlot } from "../../../../static/js/dsp/visualisation/model.js";

function discrete(coordinates, samples, signalType = "sine") {
  return {
    kind: "signal",
    signalType,
    domain: "discrete",
    axis: { symbol: "n", unit: "sample", coordinates },
    samples,
    metadata: {},
  };
}

function continuous(coordinates, samples, signalType = "sine") {
  return {
    kind: "signal",
    signalType,
    domain: "continuous",
    axis: { symbol: "t", unit: "s", coordinates },
    samples,
    metadata: {},
  };
}

function impulse(location, weight) {
  return {
    kind: "impulse",
    signalType: "impulse",
    domain: "continuous",
    location,
    weight,
    metadata: { representation: "dirac-delta" },
  };
}

test("continuous plot models preserve each signal's actual grid without resampling", () => {
  const first = continuous([0, 0.5, 1], [0, 1, 0]);
  const second = continuous([0, 0.25, 0.5, 0.75, 1], [2, 1, 0, -1, -2]);
  const before = structuredClone([first, second]);

  const model = prepareSignalPlot([first, second], { labels: ["A", "B"], title: "Comparison" });

  assert.equal(model.domain, "continuous");
  assert.equal(model.title, "Comparison");
  assert.equal(model.xLabel, "t (s)");
  assert.deepEqual(model.datasets[0].data, [
    { x: 0, y: 0 }, { x: 0.5, y: 1 }, { x: 1, y: 0 },
  ]);
  assert.equal(model.datasets[1].data.length, 5);
  assert.equal(model.datasets[0].label, "A");
  assert.equal(model.datasets[1].label, "B");
  assert.deepEqual([first, second], before);
});

test("discrete plot models preserve integer coordinates and allow different ranges", () => {
  const model = prepareSignalPlot([
    discrete([-2, 0, 2], [1, 0, -1]),
    discrete([0, 1], [3, 4], "step"),
  ]);

  assert.equal(model.domain, "discrete");
  assert.equal(model.xLabel, "n");
  assert.deepEqual(model.datasets[0].data, [
    { x: -2, y: 1 }, { x: 0, y: 0 }, { x: 2, y: -1 },
  ]);
  assert.deepEqual(model.datasets[1].data, [
    { x: 0, y: 3 }, { x: 1, y: 4 },
  ]);
  assert.equal(model.yMin, -4.6);
  assert.equal(model.yMax, 4.6);
});

test("single-sample discrete signals are plottable", () => {
  const model = prepareSignalPlot([discrete([7], [2])]);
  assert.deepEqual(model.datasets[0].data, [{ x: 7, y: 2 }]);
  assert.equal(model.sampleCount, 1);
});

test("mixed continuous and discrete domains are rejected", () => {
  assert.throws(
    () => prepareSignalPlot([continuous([0, 1], [0, 1]), discrete([0, 1], [0, 1])]),
    TypeError
  );
});

test("symbolic impulses remain symbolic and can overlay continuous signals", () => {
  const model = prepareSignalPlot([
    continuous([-1, 0, 1], [-2, 0, 2]),
    impulse(0.5, -3),
  ], { labels: ["Ramp", "Impulse"] });

  assert.equal(model.impulses.length, 1);
  assert.deepEqual(model.impulses[0], {
    label: "Impulse", location: 0.5, weight: -3, sourceIndex: 1,
  });
  assert.equal(model.yMin, -2.3);
  assert.equal(model.yMax, 2.3);
  assert.equal(model.xMax, 1);
  assert.match(model.summary, /Ramp, Impulse/);
});

test("impulse-only plots receive a finite display range without inventing samples", () => {
  const model = prepareSignalPlot([impulse(4, 2)]);
  assert.equal(model.sampleCount, 0);
  assert.equal(model.datasets.length, 0);
  assert.equal(model.xMin, 3);
  assert.equal(model.xMax, 5);
  assert.equal(model.yMin, -1.15);
  assert.equal(model.yMax, 1.15);
});

test("empty discrete compression results are retained only alongside plottable data", () => {
  const empty = {
    ...discrete([], []),
    metadata: { emptyResult: "discrete-time-compression" },
  };
  const model = prepareSignalPlot([empty, discrete([0, 1], [2, 3])]);
  assert.equal(model.datasets[0].empty, true);
  assert.equal(model.datasets[1].empty, false);
  assert.throws(() => prepareSignalPlot([empty]), RangeError);
});

test("plot labels and options are validated", () => {
  assert.throws(() => prepareSignalPlot([]), TypeError);
  assert.throws(() => prepareSignalPlot([discrete([0], [1])], { labels: [] }), TypeError);
  assert.throws(() => prepareSignalPlot([discrete([0], [1])], { labels: [" "] }), TypeError);
  assert.throws(() => prepareSignalPlot([discrete([0], [1])], { xLabel: 12 }), TypeError);
});
