export function discrete(coordinates = [0, 1, 2], samples = [1, 2, 3], extra = {}) {
  return { kind: "signal", signalType: "sine", domain: "discrete",
    axis: { symbol: "n", unit: "sample", coordinates: [...coordinates] },
    samples: [...samples], metadata: {}, ...extra };
}
export function continuous(coordinates = [0, 1, 2], samples = [1, 2, 3]) {
  return { kind: "signal", signalType: "sine", domain: "continuous",
    axis: { symbol: "t", unit: "s", coordinates: [...coordinates] },
    samples: [...samples], metadata: {} };
}
export function snapshot(value) { return structuredClone(value); }
