import {
  renderSignalPlot,
  getSignalPlotDisplayInfo,
  destroySignalPlot,
} from "../dist/dsp-visualisation.js";
import {
  createGeneratedSignal,
  getSignalParameterNames,
  getSignalDisplayName,
} from "./visualisation-model.js";

(() => {
  const form = document.querySelector("#signal-source-form");
  if (!form) return;

  const signalType = form.querySelector("#signal-type");
  const domain = form.querySelector("#signal-domain");
  const parameterFields = [...form.querySelectorAll("[data-signal-parameter]")];
  const gridFields = form.querySelector("[data-signal-grid]");
  const stepField = form.querySelector("#signal-step-field");
  const sourceStatus = document.querySelector("#signal-source-status");
  const signalList = document.querySelector("#signal-list");
  const compareButton = document.querySelector("#compare-signals");
  const clearButton = document.querySelector("#clear-signals");
  const plotCanvas = document.querySelector("#signal-plot");
  const plotEmpty = document.querySelector("#signal-plot-empty");
  const plotStatus = document.querySelector("#signal-plot-status");
  const sampleSelect = document.querySelector("#sample-signal");
  const sampleTable = document.querySelector("#signal-sample-table");
  const sampleStatus = document.querySelector("#signal-sample-status");

  const signals = [];
  let nextId = 1;
  let plottedIds = [];

  const parameterLabels = {
    amplitude: "Amplitude",
    frequency: "Frequency",
    phase: "Phase (radians)",
    offset: "Vertical offset",
    slope: "Slope",
    origin: "Origin",
    rate: "Exponential rate",
    location: "Impulse location",
    weight: "Impulse weight",
  };

  function setStatus(element, message, state = "neutral") {
    element.textContent = message;
    element.dataset.state = state;
  }

  function updateParameterFields() {
    const visible = new Set(getSignalParameterNames(signalType.value));
    parameterFields.forEach((field) => {
      const key = field.dataset.signalParameter;
      field.hidden = !visible.has(key);
      const input = field.querySelector("input");
      input.required = visible.has(key);
    });

    const symbolicImpulse = signalType.value === "impulse" && domain.value === "continuous";
    gridFields.hidden = symbolicImpulse;
    stepField.hidden = domain.value !== "continuous" || symbolicImpulse;
    const intervalLabels = form.querySelectorAll("[data-domain-label]");
    intervalLabels.forEach((label) => {
      label.textContent = domain.value === "continuous" ? "Time" : "Index";
    });
    form.querySelector("#signal-grid-help").textContent = domain.value === "continuous"
      ? "Use a uniformly spaced time grid. The end point must align with the step."
      : "Discrete-time indices are integers and both interval endpoints are included.";
  }

  function readNumber(name) {
    const input = form.elements.namedItem(name);
    if (!input || input.value.trim() === "") {
      throw new TypeError(`Enter a value for ${parameterLabels[name] || name}.`);
    }
    const value = Number(input.value);
    if (!Number.isFinite(value)) {
      throw new TypeError(`${parameterLabels[name] || name} must be a finite number.`);
    }
    return value;
  }

  function readConfig() {
    const config = {
      signalType: signalType.value,
      domain: domain.value,
    };

    getSignalParameterNames(signalType.value).forEach((name) => {
      config[name] = readNumber(name);
    });

    if (!(signalType.value === "impulse" && domain.value === "continuous")) {
      config.start = readNumber("start");
      config.end = readNumber("end");
      if (domain.value === "continuous") config.step = readNumber("step");
    }
    return config;
  }

  function getSignalCount(signal) {
    return signal.kind === "impulse" ? "Symbolic impulse" : `${signal.samples.length.toLocaleString()} samples`;
  }

  function renderSignalList() {
    signalList.replaceChildren();
    if (signals.length === 0) {
      const empty = document.createElement("li");
      empty.className = "signal-list-empty";
      empty.textContent = "No signals added yet.";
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
      meta.textContent = `${entry.signal.domain}-time · ${getSignalCount(entry.signal)}`;
      details.append(name, meta);

      const actions = document.createElement("div");
      actions.className = "signal-list-actions";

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

      const compareLabel = document.createElement("label");
      compareLabel.className = "signal-compare-choice";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = String(entry.id);
      checkbox.name = "compare-signal";
      checkbox.checked = plottedIds.includes(entry.id);
      checkbox.addEventListener("change", updateActions);
      const compareText = document.createElement("span");
      compareText.textContent = "Compare";
      compareLabel.append(checkbox, compareText);

      actions.append(compareLabel, plot, remove);
      item.append(details, actions);
      signalList.append(item);
    });
    updateActions();
  }

  function updateActions() {
    const selected = signalList.querySelectorAll('input[name="compare-signal"]:checked').length;
    compareButton.disabled = selected < 2;
    clearButton.disabled = signals.length === 0;
  }

  function updateSampleTable(id) {
    sampleTable.replaceChildren();
    const entry = signals.find((item) => item.id === Number(id));
    if (!entry) {
      sampleStatus.textContent = "Add a signal to inspect its samples.";
      return;
    }

    if (entry.signal.kind === "impulse") {
      sampleStatus.textContent = "Ideal continuous-time impulse: symbolic Dirac delta. It has no finite sample array.";
      return;
    }

    const coordinates = entry.signal.axis.coordinates;
    const samples = entry.signal.samples;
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
    if (!info) {
      setStatus(plotStatus, "No plot has been rendered yet.");
      return;
    }
    if (info.originalSampleCount === 0) {
      setStatus(plotStatus, `Rendered ${description}. Symbolic impulse shown without a finite sample amplitude.`, "success");
    } else if (info.simplified) {
      setStatus(
        plotStatus,
        `Rendered ${description}. Display simplified for performance: ${info.displayedSampleCount.toLocaleString()} of ${info.originalSampleCount.toLocaleString()} numerical samples are drawn. Signal data is unchanged.`,
        "notice"
      );
    } else {
      setStatus(
        plotStatus,
        `Rendered ${description}. ${info.originalSampleCount.toLocaleString()} numerical samples displayed without display reduction.`,
        "success"
      );
    }
  }

  function plotSignals(ids) {
    const selected = ids.map((id) => signals.find((entry) => entry.id === id)).filter(Boolean);
    if (!selected.length) {
      setStatus(plotStatus, "Select at least one signal to plot.", "error");
      return;
    }

    try {
      plotEmpty.hidden = true;
      plotCanvas.hidden = false;
      renderSignalPlot(
        plotCanvas,
        selected.map((entry) => entry.signal),
        { labels: selected.map((entry) => entry.label) }
      );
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
    const remainingPlotIds = plottedIds.filter((plottedId) => plottedId !== id);

    if (plottedIds.includes(id) && remainingPlotIds.length > 0) {
      plotSignals(remainingPlotIds);
    } else if (plottedIds.includes(id)) {
      plottedIds = [];
      destroySignalPlot(plotCanvas);
      plotCanvas.hidden = true;
      plotEmpty.hidden = false;
      setStatus(plotStatus, "The plotted signal was removed. Choose another signal to plot.");
    }

    renderSignalList();
    updateSampleOptions();
  }

  signalType.addEventListener("change", updateParameterFields);
  domain.addEventListener("change", updateParameterFields);
  sampleSelect.addEventListener("change", () => updateSampleTable(sampleSelect.value));

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    setStatus(sourceStatus, "Validating signal settings…");
    try {
      const signal = createGeneratedSignal(readConfig());
      const id = nextId++;
      const label = getSignalDisplayName(signal.signalType, id - 1);
      signals.push({ id, label, signal });
      renderSignalList();
      updateSampleOptions(id);
      setStatus(sourceStatus, `${label} added. Select Plot to inspect it or Compare to overlay it with another compatible signal.`, "success");
      plotSignals([id]);
    } catch (error) {
      setStatus(sourceStatus, error instanceof Error ? error.message : "The signal could not be generated.", "error");
    }
  });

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
    setStatus(sourceStatus, "All signals cleared.");
    setStatus(plotStatus, "No plot has been rendered yet.");
  });

  window.addEventListener("pagehide", (event) => {
    if (!event.persisted) destroySignalPlot(plotCanvas);
  });

  updateParameterFields();
  renderSignalList();
  updateSampleOptions();
})();
