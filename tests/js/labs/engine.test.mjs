import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { createDspEngine } from "../../../static/js/labs/engine.js";

const wasmBytes = await readFile(new URL("../../../static/wasm/dsp-engine.wasm", import.meta.url));
const originalFetch = globalThis.fetch;
globalThis.fetch = async () => new Response(wasmBytes);
const engine = await createDspEngine("local-test-wasm");
globalThis.fetch = originalFetch;

test("C/WASM generates a sampled sine wave", () => {
  const signal = engine.generate({
    type: "sine", domain: "continuous", start: 0, end: 1,
    step: 0.25, amplitude: 1, frequency: 1, phase: 0,
  });
  assert.deepEqual([...signal.coordinates], [0, 0.25, 0.5, 0.75, 1]);
  assert.ok(Math.abs(signal.samples[1] - 1) < 1e-12);
  assert.ok(Math.abs(signal.samples[3] + 1) < 1e-12);
});

test("C/WASM applies amplitude scaling without mutating the input", () => {
  const input = engine.generate({
    type: "step", domain: "discrete", start: -2, end: 2,
    amplitude: 2, origin: 0,
  });
  const before = [...input.samples];
  const output = engine.operate(input, "scale", { value: -3 });
  assert.deepEqual([...input.samples], before);
  assert.deepEqual([...output.samples].map((value) => Object.is(value, -0) ? 0 : value), [0, 0, -6, -6, -6]);
});

test("C/WASM applies a windowed-sinc FIR low-pass filter", () => {
  const count = 1000;
  const coordinates = Float64Array.from({ length: count }, (_, i) => i / 100);
  const samples = Float64Array.from(coordinates, (t) =>
    Math.sin(2 * Math.PI * 5 * t) + Math.sin(2 * Math.PI * 25 * t));
  const input = { type: "composite", domain: "continuous", coordinates, samples, sampleRate: 100 };
  const output = engine.operate(input, "lowpass", { cutoff: 10, taps: 51 });
  const rms = (values) => Math.sqrt(values.reduce((sum, value) => sum + value * value, 0) / values.length);
  assert.equal(output.samples.length, count);
  assert.ok(rms(output.samples.slice(100, -100)) < rms(samples.slice(100, -100)) * 0.9);
});

test("C/WASM performs binary operations on matching sample grids", () => {
  const first = engine.generate({
    type: "step", domain: "discrete", start: -2, end: 2, amplitude: 2, origin: 0,
  });
  const second = engine.generate({
    type: "step", domain: "discrete", start: -2, end: 2, amplitude: 1, origin: 0,
  });
  const sum = engine.operate(first, "add", {}, second);
  const product = engine.operate(first, "multiply", {}, second);
  assert.deepEqual([...sum.samples], [0, 0, 3, 3, 3]);
  assert.deepEqual([...product.samples], [0, 0, 2, 2, 2]);
  assert.throws(() => engine.operate(first, "add", {}, engine.generate({
    type: "step", domain: "discrete", start: 0, end: 2,
  })), /matching signal domains and sample coordinates/);
});

test("C/WASM shifts and reverses the time axis without changing sample values", () => {
  const input = engine.generate({
    type: "step", domain: "discrete", start: -2, end: 2, amplitude: 2, origin: 0,
  });
  const shifted = engine.operate(input, "time-shift", { value: 3 });
  const reversed = engine.operate(input, "reverse");
  assert.deepEqual([...shifted.coordinates], [1, 2, 3, 4, 5]);
  assert.deepEqual([...shifted.samples], [...input.samples]);
  assert.deepEqual([...reversed.coordinates].map((value) => Object.is(value, -0) ? 0 : value), [-2, -1, 0, 1, 2]);
  assert.deepEqual([...reversed.samples], [2, 2, 2, 0, 0]);
});

test("continuous impulses remain symbolic and discrete impulses use integer indices", () => {
  const symbolic = engine.generate({
    type: "impulse", domain: "continuous", start: -1, end: 1, step: 0.1,
    amplitude: 2, origin: 0.5,
  });
  assert.equal(symbolic.symbolic, true);
  assert.deepEqual([...symbolic.coordinates], [0.5]);
  assert.deepEqual([...symbolic.samples], [2]);
  assert.throws(() => engine.generate({
    type: "impulse", domain: "discrete", start: -2, end: 2, origin: 0.5,
  }), /integer sample index/);
});

test("C/WASM streams selectable sine and square waveforms on one sample clock", () => {
  const parameters = { waveform: "sine", amplitude: 1, frequency: 5, phase: 0, sampleRate: 2000, batchSize: 64 };
  const stream = engine.createWaveStream(parameters);
  const first = stream.next().value;
  assert.equal(first.samples.length, 64);
  assert.equal(first.coordinates[0], 0);
  assert.ok(Math.abs(first.samples[10] - Math.sin(2 * Math.PI * 5 * 10 / 2000)) < 1e-12);
  parameters.waveform = "square";
  const second = stream.next().value;
  assert.equal(second.coordinates[0], 64 / 2000);
  assert.ok([...second.samples].every(value => value === 1 || value === -1));
});
