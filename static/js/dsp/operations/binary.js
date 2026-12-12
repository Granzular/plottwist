import { getContinuousGrid, gridValuesMatch, validateNumericalSignal } from "../signal-contract.js";
import { assertOutputLength, assertSameDomain, buildSignal } from "./shared.js";

function combine(a, b, operation) {
  if (operation === "addSignals") return a + b;
  if (operation === "subtractSignals") return a - b;
  return a * b;
}

function buildDiscreteResult(left, right, operation) {
  const lc = left.axis.coordinates;
  const rc = right.axis.coordinates;
  if (lc.length === 0 && rc.length === 0) {
    return buildSignal(left, [], [], operation, { sourceSignalTypes: [left.signalType, right.signalType] });
  }
  let start = Infinity;
  let end = -Infinity;
  for (const coordinate of [...lc, ...rc]) {
    start = Math.min(start, coordinate);
    end = Math.max(end, coordinate);
  }
  const length = end - start + 1;
  assertOutputLength(length, "Discrete binary-operation output");
  const lm = new Map(lc.map((coordinate, index) => [coordinate, left.samples[index]]));
  const rm = new Map(rc.map((coordinate, index) => [coordinate, right.samples[index]]));
  const coordinates = new Array(length);
  const samples = new Array(length);
  for (let index = 0; index < length; index += 1) {
    const coordinate = start + index;
    coordinates[index] = coordinate;
    samples[index] = combine(lm.get(coordinate) ?? 0, rm.get(coordinate) ?? 0, operation);
    if (!Number.isFinite(samples[index])) throw new RangeError("Binary operation produced non-finite samples.");
  }
  return buildSignal(left, coordinates, samples, operation, { sourceSignalTypes: [left.signalType, right.signalType] });
}

function buildContinuousResult(left, right, operation) {
  const lg = getContinuousGrid(left);
  const rg = getContinuousGrid(right);
  const step = Math.max(lg.step, rg.step);
  if (!gridValuesMatch(lg.step, rg.step, step)) throw new RangeError("Continuous signals must have compatible grid spacing.");

  const originDifference = rg.origin - lg.origin;
  const rightOffset = Math.round(originDifference / lg.step);
  if (!Number.isSafeInteger(rightOffset)) throw new RangeError("Continuous signal grid offset is outside the supported integer range.");
  const residual = originDifference - rightOffset * lg.step;
  if (!gridValuesMatch(residual, 0, lg.step)) throw new RangeError("Continuous signals must share the same grid lattice.");

  const leftEnd = left.samples.length - 1;
  const rightEnd = rightOffset + right.samples.length - 1;
  const firstIndex = Math.min(0, rightOffset);
  const lastIndex = Math.max(leftEnd, rightEnd);
  const length = lastIndex - firstIndex + 1;
  assertOutputLength(length, "Continuous binary-operation output");

  const coordinates = new Array(length);
  const samples = new Array(length);
  for (let index = 0; index < length; index += 1) {
    const gridIndex = firstIndex + index;
    const li = gridIndex;
    const ri = gridIndex - rightOffset;
    const lv = li >= 0 && li < left.samples.length ? left.samples[li] : 0;
    const rv = ri >= 0 && ri < right.samples.length ? right.samples[ri] : 0;
    coordinates[index] = lg.origin + gridIndex * lg.step;
    samples[index] = combine(lv, rv, operation);
    if (!Number.isFinite(coordinates[index]) || !Number.isFinite(samples[index])) {
      throw new RangeError("Continuous binary operation produced a non-finite result.");
    }
    if (index > 0 && coordinates[index] <= coordinates[index - 1]) {
      throw new RangeError("Continuous binary operation could not represent a strictly increasing output grid.");
    }
  }
  return buildSignal(left, coordinates, samples, operation, { sourceSignalTypes: [left.signalType, right.signalType] });
}

function runBinaryOperation(left, right, operation) {
  validateNumericalSignal(left);
  validateNumericalSignal(right);
  assertSameDomain(left, right);
  const result = left.domain === "discrete"
    ? buildDiscreteResult(left, right, operation)
    : buildContinuousResult(left, right, operation);
  result.signalType = "composite";
  return result;
}

export const addSignals = (left, right) => runBinaryOperation(left, right, "addSignals");
export const subtractSignals = (left, right) => runBinaryOperation(left, right, "subtractSignals");
export const multiplySignals = (left, right) => runBinaryOperation(left, right, "multiplySignals");
