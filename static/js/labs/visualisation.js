import {
  renderSignalPlot,
  getSignalPlotDisplayInfo,
  destroySignalPlot,
} from "../dist/dsp-visualisation.js";
import { receiveSignalsForVisualisation } from "./signal-transfer.js";

(() => {
  const root = document.querySelector(".signal-lab-page");
  if (!root) return;

  const signalList = root.querySelector("#signal-list");
  const compareButton = root.querySelector("#compare-signals");
  const clearButton = root.querySelector("#clear-signals");
  const plotCanvas = root.querySelector("#signal-plot");
  const plotEmpty = root.querySelector("#signal-plot-empty");
  const plotStatus = root.querySelector("#signal-plot-status");
  const sampleSelect = root.querySelector("#sample-signal");
  const sampleTable = root.querySelector("#signal-sample-table");
  const sampleStatus = root.querySelector("#signal-sample-status");
  const sourceStatus = root.querySelector("#signal-source-status");

  const signals = [];
  let nextId = 1;
  let plottedIds = [];

  function setStatus(element, message, state = "neutral") {
    element.textContent = message;
    element.dataset.state = state;
  }

  function signalCount(signal) {
    return signal.kind === "impulse" ? "Symbolic impulse" : `${signal.samples.length.toLocaleString()} samples`;
  }

  function updateActions() {
    const selected = signalList.querySelectorAll('input[name="compare-signal"]:checked').length;
    compareButton.disabled = selected < 2;
    clearButton.disabled = signals.length === 0;
  }

  function renderSignalList() {
    signalList.replaceChildren();
    if (signals.length === 0) {
      const empty = document.createElement("li");
      empty.className = "signal-list-empty";
      empty.textContent = "No signals received. Send a signal from Generation or an operation result from Signal Operations.";
      signalList.append(empty);
    }

    signals.forEach((entry) => {
      const item = document.createElement("li");
      item.className = "signal-list-item";
      const details = document.createElement("div");
      details.className = "signal-list-details";
      const name = document.createElement("strong");
      name.textContent = entry.label;
      const meta = document.createElement("span");
      meta.textContent = `${entry.signal.domain}-time · ${signalCount(entry.signal)} · from ${entry.source}`;
      details.append(name, meta);

      const actions = document.createElement("div");
      actions.className = "signal-list-actions";
      const compareLabel = document.createElement("label");
      compareLabel.className = "signal-compare-choice";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.name = "compare-signal";
      checkbox.value = String(entry.id);
      checkbox.checked = plottedIds.includes(entry.id);
      checkbox.addEventListener("change", updateActions);
      const compareText = document.createElement("span");
      compareText.textContent = "Compare";
      compareLabel.append(checkbox, compareText);

      const plot = document.createElement("button");
      plot.type = "button";
      plot.className = "signal-text-button";
      plot.textContent = "Plot";
      plot.setAttribute("aria-label", `Plot ${entry.label} alone`);
      plot.addEventListener("click", () => plotSignals([entry.id]));

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "signal-remove-button";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", `Remove ${entry.label}`);
      remove.addEventListener("click", () => removeSignal(entry.id));

      actions.append(compareLabel, plot, remove);
      item.append(details, actions);
      signalList.append(item);
    });
    updateActions();
  }

  function updateSampleTable(id) {
    sampleTable.replaceChildren();
    const entry = signals.find((item) => item.id === Number(id));
    if (!entry) {
      sampleStatus.textContent = "Receive a signal to inspect its samples.";
      return;
    }
    if (entry.signal.kind === "impulse") {
      sampleStatus.textContent = "Ideal continuous-time impulse: symbolic Dirac delta. It has no finite sample array.";
      return;
    }
    const { coordinates } = entry.signal.axis;
    const { samples } = entry.signal;
    const limit = Math.min(samples.length, 100);
    for (let index = 0; index < limit; index += 1) {
      const row = document.createElement("tr");
      const coordinate = document.createElement("td");
      const value = document.createElement("td");
      coordinate.textContent = String(coordinates[index]);
      value.textContent = String(samples[index]);
      row.append(coordinate, value);
      sampleTable.append(row);
    }
    sampleStatus.textContent = samples.length > limit
      ? `Showing the first ${limit} of ${samples.length.toLocaleString()} samples.`
      : `${samples.length.toLocaleString()} samples shown.`;
  }

  function updateSampleOptions(preferredId) {
    sampleSelect.replaceChildren();
    sampleSelect.disabled = signals.length === 0;
    signals.forEach((entry) => {
      const option = document.createElement("option");
      option.value = String(entry.id);
      option.textContent = entry.label;
      sampleSelect.append(option);
    });
    if (signals.length) {
      sampleSelect.value = String(preferredId ?? signals[0].id);
      updateSampleTable(sampleSelect.value);
    } else {
      updateSampleTable(null);
    }
  }

  function updatePlotInformation(selected) {
    const info = getSignalPlotDisplayInfo(plotCanvas);
    const description = selected.map((entry) => entry.label).join(", ");
    if (!info) return;
    if (info.originalSampleCount === 0) {
      setStatus(plotStatus, `Rendered ${description}. Symbolic impulse shown without a finite sample amplitude.`, "success");
    } else if (info.simplified) {
      setStatus(plotStatus, `Rendered ${description}. Display simplified for performance: ${info.displayedSampleCount.toLocaleString()} of ${info.originalSampleCount.toLocaleString()} numerical samples are drawn. Signal data is unchanged.`, "notice");
    } else {
      setStatus(plotStatus, `Rendered ${description}. ${info.originalSampleCount.toLocaleString()} numerical samples displayed without display reduction.`, "success");
    }
  }

  function plotSignals(ids) {
    const selected = ids.map((id) => signals.find((entry) => entry.id === id)).filter(Boolean);
    if (!selected.length) {
      setStatus(plotStatus, "Select at least one signal to plot.", "error");
      return;
    }
    try {
      renderSignalPlot(plotCanvas, selected.map((entry) => entry.signal), {
        labels: selected.map((entry) => entry.label),
      });
      plotCanvas.hidden = false;
      plotEmpty.hidden = true;
      plottedIds = selected.map((entry) => entry.id);
      setStatus(plotStatus, `Plot updated: ${selected.map((entry) => entry.label).join(", ")}.`, "success");
      updatePlotInformation(selected);
      renderSignalList();
      updateSampleOptions(selected[0].id);
    } catch (error) {
      setStatus(plotStatus, error instanceof Error ? error.message : "The selected signals could not be plotted.", "error");
    }
  }

  function removeSignal(id) {
    const index = signals.findIndex((entry) => entry.id === id);
    if (index < 0) return;
    signals.splice(index, 1);
    const remaining = plottedIds.filter((plottedId) => plottedId !== id);
    if (plottedIds.includes(id)) {
      if (remaining.length) plotSignals(remaining);
      else {
        plottedIds = [];
        destroySignalPlot(plotCanvas);
        plotCanvas.hidden = true;
        plotEmpty.hidden = false;
        setStatus(plotStatus, "The plotted signal was removed. Choose another signal to plot.");
      }
    }
    renderSignalList();
    updateSampleOptions();
  }

  sampleSelect.addEventListener("change", () => updateSampleTable(sampleSelect.value));
  compareButton.addEventListener("click", () => {
    const ids = [...signalList.querySelectorAll('input[name="compare-signal"]:checked')]
      .map((input) => Number(input.value));
    plotSignals(ids);
  });
  clearButton.addEventListener("click", () => {
    signals.splice(0, signals.length);
    plottedIds = [];
    destroySignalPlot(plotCanvas);
    plotCanvas.hidden = true;
    plotEmpty.hidden = false;
    renderSignalList();
    updateSampleOptions();
    setStatus(sourceStatus, "Received signals cleared from this visualisation session.");
    setStatus(plotStatus, "No plot has been rendered yet.");
  });

  try {
    const received = receiveSignalsForVisualisation();
    received.forEach((entry) => signals.push({ ...entry, id: nextId++ }));
    setStatus(sourceStatus, received.length
      ? `Received ${received.length} signal${received.length === 1 ? "" : "s"} from the laboratory.`
      : "No signal has been sent here yet. Return to Signal Generation or Signal Operations to send one.");
  } catch (error) {
    setStatus(sourceStatus, error instanceof Error ? error.message : "Transferred signal data could not be read.", "error");
  }

  renderSignalList();
  updateSampleOptions();
  if (signals.length) plotSignals([signals[0].id]);

  window.addEventListener("pagehide", (event) => {
    if (!event.persisted) destroySignalPlot(plotCanvas);
  });
})();
