import { validateSignal } from "../signal-contract.js";

function assertOptions(options) {
  if (options === null || typeof options !== "object" || Array.isArray(options)) {
    throw new TypeError("Plot options must be a plain object.");
  }
  const prototype = Object.getPrototypeOf(options);
  if (prototype !== Object.prototype && prototype !== null) {
    throw new TypeError("Plot options must be a plain object.");
  }
}

function readTextOption(options, key) {
  const value = options[key];
  if (value === undefined) return undefined;
  if (typeof value !== "string") throw new TypeError(`Plot option "${key}" must be a string.`);
  return value.trim();
}

function formatNumber(value) {
  return Number.isInteger(value) ? String(value) : Number(value.toPrecision(6)).toString();
}

export function prepareSignalPlot(signals, options = {}) {
  if (!Array.isArray(signals) || signals.length === 0) {
    throw new TypeError("A plot requires a non-empty array of signals.");
  }
  assertOptions(options);

  const validated = signals.map((signal) => validateSignal(signal));
  const domain = validated[0].domain;
  if (validated.some((signal) => signal.domain !== domain)) {
    throw new TypeError("A plot can only contain signals from one domain.");
  }

  let labels;
  if (options.labels !== undefined) {
    if (!Array.isArray(options.labels) || options.labels.length !== validated.length) {
      throw new TypeError("Plot labels must contain one entry for each signal.");
    }
    labels = options.labels.map((label, index) => {
      if (typeof label !== "string" || !label.trim()) {
        throw new TypeError(`Plot label ${index + 1} must be a non-empty string.`);
      }
      return label.trim();
    });
  } else {
    labels = validated.map((_, index) => `Signal ${index + 1}`);
  }

  const datasets = [];
  const impulses = [];
  let xMin = Infinity;
  let xMax = -Infinity;
  let sampleMin = Infinity;
  let sampleMax = -Infinity;
  let sampleCount = 0;

  for (let index = 0; index < validated.length; index += 1) {
    const signal = validated[index];
    const label = labels[index];

    if (signal.kind === "impulse") {
      impulses.push({
        label,
        location: signal.location,
        weight: signal.weight,
        sourceIndex: index,
      });
      xMin = Math.min(xMin, signal.location);
      xMax = Math.max(xMax, signal.location);
      continue;
    }

    const coordinates = signal.axis.coordinates;
    const data = coordinates.map((coordinate, sampleIndex) => ({
      x: coordinate,
      y: signal.samples[sampleIndex],
    }));

    datasets.push({
      label,
      signalType: signal.signalType,
      data,
      sourceIndex: index,
      empty: data.length === 0,
    });

    sampleCount += data.length;
    if (data.length > 0) {
      xMin = Math.min(xMin, coordinates[0]);
      xMax = Math.max(xMax, coordinates[coordinates.length - 1]);
      for (const sample of signal.samples) {
        sampleMin = Math.min(sampleMin, sample);
        sampleMax = Math.max(sampleMax, sample);
      }
    }
  }

  if (sampleCount === 0 && impulses.length === 0) {
    throw new RangeError("There are no represented samples or impulses to plot.");
  }

  const hasNumericSamples = sampleCount > 0;
  if (!hasNumericSamples) {
    const spread = xMax - xMin;
    const padding = spread > 0 ? spread * 0.1 : 1;
    xMin -= padding;
    xMax += padding;
  }

  let yMin;
  let yMax;
  if (impulses.length > 0) {
    const extent = Math.max(
      hasNumericSamples ? Math.abs(sampleMin) : 0,
      hasNumericSamples ? Math.abs(sampleMax) : 0,
      1
    ) * 1.15;
    yMin = -extent;
    yMax = extent;
  } else {
    yMin = Math.min(0, sampleMin);
    yMax = Math.max(0, sampleMax);
    if (yMin === yMax) {
      yMin = -1;
      yMax = 1;
    }
  }

  const title = readTextOption(options, "title");
  const xLabel = readTextOption(options, "xLabel") ??
    (domain === "continuous" ? "t (s)" : "n");
  const yLabel = readTextOption(options, "yLabel") ?? "Amplitude";

  const impulseSummary = impulses.length
    ? `; ${impulses.map((impulse) => `${impulse.label} at ${formatNumber(impulse.location)} (weight ${formatNumber(impulse.weight)})`).join("; ")}`
    : "";
  const labelSummary = labels.join(", ");
  const summary = `${domain}-time plot: ${labelSummary}; ${sampleCount} numerical sample${sampleCount === 1 ? "" : "s"}${impulseSummary}.`;

  return {
    domain,
    title,
    xLabel,
    yLabel,
    xMin,
    xMax,
    yMin,
    yMax,
    datasets,
    impulses,
    sampleCount,
    summary,
  };
}

export { formatNumber };
