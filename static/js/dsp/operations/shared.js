import { EMPTY_RESULT_MARKER, validateNumericalSignal } from "../signal-contract.js";

export function assertFiniteParameter(value, name) {
  if (typeof value !== "number") throw new TypeError(`${name} must be a number.`);
  if (!Number.isFinite(value)) throw new RangeError(`${name} must be finite.`);
}

export function assertFiniteOutput(values, name) {
  for (const value of values) if (!Number.isFinite(value)) throw new RangeError(`${name} produced a non-finite result.`);
}

export function assertOutputLength(length, name = "Operation output") {
  if (!Number.isSafeInteger(length) || length < 0 || length > 1_000_000) {
    throw new RangeError(`${name} exceeds the supported result length (maximum 1000000).`);
  }
}

export function buildSignal(source, coordinates, samples, operation, details = {}) {
  const metadata = { ...source.metadata, ...details, operation };
  if (coordinates.length === 0) metadata.emptyResult = EMPTY_RESULT_MARKER;
  else delete metadata.emptyResult;
  const result = {
    kind: "signal",
    signalType: source.signalType,
    domain: source.domain,
    axis: { symbol: source.axis.symbol, unit: source.axis.unit, coordinates: [...coordinates] },
    samples: [...samples],
    metadata,
  };
  return validateNumericalSignal(result);
}

export function assertSameDomain(left, right) {
  if (left.domain !== right.domain) throw new RangeError("Both signals must use the same domain.");
}
