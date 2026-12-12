import { validateSignal } from "../dsp/signal-contract.js";

const STORAGE_KEY = "plottwist:dsp-lab:visualisation-input";
const VERSION = 1;

function getStorage(storage) {
  const target = storage ?? globalThis.sessionStorage;
  if (!target || typeof target.getItem !== "function" || typeof target.setItem !== "function") {
    throw new Error("The browser session store is unavailable.");
  }
  return target;
}

function normaliseEntry(entry, index) {
  if (!entry || typeof entry !== "object") throw new TypeError(`Signal entry ${index + 1} must be an object.`);
  validateSignal(entry.signal);
  const label = typeof entry.label === "string" && entry.label.trim()
    ? entry.label.trim()
    : `Signal ${index + 1}`;
  return { label, source: entry.source ?? "lab", signal: entry.signal };
}

/**
 * Queue signals for the visualisation experiment.
 * Call this from Signal Generation or Signal Operations before navigating to
 * the visualisation experiment. The signal objects are validated and copied
 * through JSON so the receiving experiment gets a detached data snapshot.
 */
export function sendSignalsToVisualisation(entries, { storage, source = "lab" } = {}) {
  if (!Array.isArray(entries) || entries.length === 0) {
    throw new TypeError("Provide at least one signal to send to visualisation.");
  }
  const signals = entries.map((entry, index) => normaliseEntry({ ...entry, source }, index));
  const payload = { version: VERSION, signals: JSON.parse(JSON.stringify(signals)) };
  getStorage(storage).setItem(STORAGE_KEY, JSON.stringify(payload));
  return signals.length;
}

/**
 * Consume the queued signal snapshot once. A refresh or later visit will not
 * replay a hand-off that has already been received.
 */
export function receiveSignalsForVisualisation({ storage } = {}) {
  const target = getStorage(storage);
  const raw = target.getItem(STORAGE_KEY);
  if (raw === null) return [];
  target.removeItem(STORAGE_KEY);

  let payload;
  try {
    payload = JSON.parse(raw);
  } catch {
    throw new TypeError("The transferred signal data is invalid JSON.");
  }
  if (!payload || payload.version !== VERSION || !Array.isArray(payload.signals)) {
    throw new TypeError("The transferred signal data uses an unsupported format.");
  }
  return payload.signals.map((entry, index) => normaliseEntry(entry, index));
}

export function clearVisualisationTransfer({ storage } = {}) {
  getStorage(storage).removeItem(STORAGE_KEY);
}
