import test from "node:test";
import assert from "node:assert/strict";
import { generateSine, generateImpulse } from "../../../../static/js/dsp/generation/index.js";
import { scaleAmplitude } from "../../../../static/js/dsp/operations/index.js";
import {
  sendSignalsToVisualisation,
  receiveSignalsForVisualisation,
  clearVisualisationTransfer,
} from "../../../../static/js/labs/signal-transfer.js";

function createStorage() {
  const values = new Map();
  return {
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) { values.set(key, String(value)); },
    removeItem(key) { values.delete(key); },
  };
}

test("signal hand-off transfers validated numerical and symbolic signals once", () => {
  const storage = createStorage();
  const numerical = generateSine({
    domain: "discrete", start: 0, end: 4,
    amplitude: 1, frequency: 0.25, phase: 0, offset: 0,
  });
  const symbolic = generateImpulse({ domain: "continuous", location: 2, weight: 3 });
  const operationResult = scaleAmplitude(numerical, 3);

  assert.equal(sendSignalsToVisualisation([
    { label: "Input sine", signal: numerical },
    { label: "Ideal impulse", signal: symbolic },
  ], { storage, source: "Signal Generation" }), 2);
  assert.equal(sendSignalsToVisualisation([
    { label: "Scaled sine", signal: operationResult },
  ], { storage, source: "Signal Operations" }), 1);

  const received = receiveSignalsForVisualisation({ storage });
  assert.equal(received.length, 1);
  assert.equal(received[0].label, "Scaled sine");
  assert.equal(received[0].source, "Signal Operations");
  assert.deepEqual(received[0].signal.samples, operationResult.samples);
  assert.deepEqual(receiveSignalsForVisualisation({ storage }), []);
});

test("signal hand-off rejects invalid data and can be explicitly cleared", () => {
  const storage = createStorage();
  assert.throws(() => sendSignalsToVisualisation([], { storage }), /at least one signal/);
  assert.throws(() => sendSignalsToVisualisation([{ label: "bad", signal: {} }], { storage }), /Signal/);

  const signal = generateSine({
    domain: "discrete", start: 0, end: 2,
    amplitude: 1, frequency: 0.25, phase: 0, offset: 0,
  });
  sendSignalsToVisualisation([{ signal }], { storage });
  clearVisualisationTransfer({ storage });
  assert.deepEqual(receiveSignalsForVisualisation({ storage }), []);
});
