import { Chart, Legend, LinearScale, LineController, LineElement, PointElement, Tooltip } from "chart.js";
import { createDspEngine } from "./engine.js";

Chart.register(Legend, LinearScale, LineController, LineElement, PointElement, Tooltip);

const stems = {
  id: "dsp-stems",
  beforeDatasetsDraw(chart) {
    if (chart.data.datasets[0]?.dspDomain !== "discrete") return;
    const { ctx, scales: { x, y } } = chart;
    const baseline = y.getPixelForValue(0);
    ctx.save();
    ctx.lineWidth = 1;
    ctx.strokeStyle = chart.data.datasets[0].borderColor;
    for (const point of chart.getDatasetMeta(0).data) {
      const position = point.getProps(["x", "y"], true);
      ctx.beginPath();
      ctx.moveTo(position.x, baseline);
      ctx.lineTo(position.x, position.y);
      ctx.stroke();
    }
    ctx.restore();
  },
};

Chart.register(stems);

const root = document.querySelector("[data-labs-workspace]");
if (root) initialise(root);

async function initialise(root) {
  const $ = (selector) => root.querySelector(selector);
  const state = { engine: null, signals: [], nextId: 1, chart: null };
  const generationForm = $("#labs-generate-form");
  const processingForm = $("#labs-process-form");
  const generationStatus = $("#labs-generation-status");
  const processingStatus = $("#labs-processing-status");
  const plotStatus = $("#labs-plot-status");

  const format = (value) => Number(value).toLocaleString(undefined, {
    maximumFractionDigits: 5,
    useGrouping: false,
  });

  function setStatus(element, message, kind = "") {
    element.textContent = message;
    element.dataset.state = kind;
  }

  function signalById(id) {
    return state.signals.find((signal) => String(signal.id) === String(id));
  }

  function renderSignalOptions() {
    const selects = [$("#labs-signal-a"), $("#labs-signal-b"), $("#labs-plot-signal")];
    for (const select of selects) {
      const previous = select.value;
      select.replaceChildren();
      for (const signal of state.signals) {
        const option = document.createElement("option");
        option.value = String(signal.id);
        option.textContent = signal.name;
        select.append(option);
      }
      select.disabled = state.signals.length === 0;
      if (state.signals.some((signal) => String(signal.id) === previous)) {
        select.value = previous;
      } else if (state.signals.length) {
        select.value = String(state.signals[state.signals.length - 1].id);
      }
    }
    if (state.signals.length > 1 && $("#labs-signal-b").value === $("#labs-signal-a").value) {
      const alternate = state.signals.find((signal) => String(signal.id) !== $("#labs-signal-a").value);
      if (alternate) $("#labs-signal-b").value = String(alternate.id);
    }
    $("#labs-clear-signals").disabled = !state.signals.length;
    updateOperationFields();
    $("#labs-collection-empty").hidden = state.signals.length > 0;

    const list = $("#labs-signal-list");
    list.replaceChildren();
    for (const signal of state.signals) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.signalId = String(signal.id);
      button.textContent = signal.name;
      button.setAttribute("aria-pressed", String($("#labs-plot-signal").value === String(signal.id)));
      button.addEventListener("click", () => {
        $("#labs-plot-signal").value = String(signal.id);
        renderPlot();
      });
      item.append(button);
      list.append(item);
    }
    if (state.signals.length) renderPlot();
    else clearPlot();
  }

  function clearPlot() {
    if (state.chart) {
      state.chart.destroy();
      state.chart = null;
    }
    $("#labs-chart").hidden = true;
    $("#labs-chart-empty").hidden = false;
    $("#labs-sample-count").textContent = "0 samples";
    $("#labs-sample-rows").innerHTML = '<tr><td colspan="2">No samples to display.</td></tr>';
    setStatus(plotStatus, "Plots update when you select a signal.");
  }

  function renderPlot() {
    const signal = signalById($("#labs-plot-signal").value);
    if (!signal) return clearPlot();

    $("#labs-chart-empty").hidden = true;
    $("#labs-chart").hidden = false;
    const points = Array.from(signal.samples, (sample, index) => ({
      x: signal.coordinates[index],
      y: sample,
    }));
    const canvas = $("#labs-chart");
    if (state.chart) state.chart.destroy();
    const style = getComputedStyle(root);
    const ink = style.getPropertyValue("--color-ink").trim() || "#253027";
    const muted = style.getPropertyValue("--color-muted").trim() || "#657066";
    const rule = style.getPropertyValue("--color-rule").trim() || "#dce1da";
    const accent = style.getPropertyValue("--color-accent").trim() || "#36724d";

    state.chart = new Chart(canvas, {
      type: "line",
      data: {
        datasets: [{
          label: signal.name,
          dspDomain: signal.domain,
          data: points,
          borderColor: accent,
          backgroundColor: accent,
          borderWidth: 2,
          pointRadius: signal.domain === "discrete" || signal.symbolic ? 3 : 0,
          pointHoverRadius: 5,
          showLine: signal.domain === "continuous" && !signal.symbolic,
          tension: 0,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        parsing: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title(items) { return `t / n = ${format(items[0].parsed.x)}`; },
              label(item) { return `Amplitude = ${format(item.parsed.y)}`; },
            },
          },
        },
        scales: {
          x: {
            type: "linear",
            title: { display: true, text: signal.domain === "discrete" ? "Index (n)" : "Time (t)", color: muted },
            ticks: { color: muted, maxTicksLimit: 9 },
            grid: { color: rule },
          },
          y: {
            title: { display: true, text: "Amplitude", color: muted },
            ticks: { color: muted, maxTicksLimit: 8 },
            grid: { color: rule },
          },
        },
      },
    });
    $("#labs-sample-count").textContent = `${signal.samples.length} samples`;
    const rows = $("#labs-sample-rows");
    rows.replaceChildren();
    const limit = Math.min(signal.samples.length, 100);
    for (let index = 0; index < limit; index += 1) {
      const row = document.createElement("tr");
      const coordinate = document.createElement("td");
      const sample = document.createElement("td");
      coordinate.textContent = format(signal.coordinates[index]);
      sample.textContent = format(signal.samples[index]);
      row.append(coordinate, sample);
      rows.append(row);
    }
    if (signal.samples.length > limit) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 2;
      cell.textContent = `First ${limit} of ${signal.samples.length} samples shown.`;
      row.append(cell);
      rows.append(row);
    }
    setStatus(plotStatus, `Showing ${signal.name}.`, "success");
    renderSignalOptionsWithoutPlot();
  }

  function renderSignalOptionsWithoutPlot() {
    for (const button of $("#labs-signal-list").querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.signalId === $("#labs-plot-signal").value));
    }
  }

  function addSignal(signal, name) {
    state.signals.push({ ...signal, id: state.nextId++, name });
    renderSignalOptions();
  }

  function updateGeneratorFields() {
    const type = $("#labs-signal-type").value;
    const domain = $("#labs-domain").value;
    const visible = {
      frequency: ["sine", "cosine", "square"].includes(type),
      phase: ["sine", "cosine", "square"].includes(type),
      offset: ["sine", "cosine", "exponential"].includes(type),
      rate: type === "exponential",
    };
    for (const [name, show] of Object.entries(visible)) {
      const field = root.querySelector(`[data-param="${name}"]`);
      field.hidden = !show;
      field.querySelector("input").disabled = !show;
    }
    $("#labs-step-field").hidden = domain === "discrete";
    $("#labs-step-field").querySelector("input").disabled = domain === "discrete";
    $("#labs-sample-rate-field").hidden = domain !== "discrete";
    $("#labs-sample-rate-field").querySelector("input").disabled = domain !== "discrete";
  }

  function updateOperationFields() {
    const operation = $("#labs-operation").value;
    const binary = ["add", "subtract", "multiply"].includes(operation);
    const numerical = ["scale", "offset", "time-shift"].includes(operation);
    $("#labs-signal-b-field").hidden = !binary;
    $("#labs-signal-b").disabled = !binary || state.signals.length < 2;
    $("#labs-operation-value-field").hidden = !numerical;
    $("#labs-operation-value").disabled = !numerical;
    $("#labs-cutoff-field").hidden = operation !== "lowpass";
    $("#labs-cutoff-field").querySelector("input").disabled = operation !== "lowpass";
    $("#labs-taps-field").hidden = operation !== "lowpass";
    $("#labs-taps-field").querySelector("input").disabled = operation !== "lowpass";
    const labels = {
      scale: "Scale factor", offset: "Amplitude offset", "time-shift": "Time shift",
    };
    $("#labs-operation-value-label").textContent = labels[operation] || "Value";
    $("#labs-process-button").disabled = !state.engine || state.signals.length === 0 ||
      (binary && state.signals.length < 2);
  }

  $("#labs-signal-type").addEventListener("change", updateGeneratorFields);
  $("#labs-domain").addEventListener("change", updateGeneratorFields);
  $("#labs-operation").addEventListener("change", updateOperationFields);
  $("#labs-plot-signal").addEventListener("change", renderPlot);

  generationForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!state.engine) return;
    try {
      const values = Object.fromEntries(new FormData(generationForm));
      const signal = state.engine.generate(values);
      const label = values.type.charAt(0).toUpperCase() + values.type.slice(1);
      addSignal(signal, `${label} · ${values.domain}`);
      setStatus(generationStatus, `${label} generated (${signal.samples.length} samples).`, "success");
    } catch (error) {
      setStatus(generationStatus, error.message, "error");
    }
  });

  processingForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!state.engine) return;
    try {
      const values = Object.fromEntries(new FormData(processingForm));
      const input = signalById(values.signalA);
      const second = ["add", "subtract", "multiply"].includes(values.operation)
        ? signalById(values.signalB) : null;
      if (second && second.id === input.id) throw new RangeError("Choose two different input signals.");
      const result = state.engine.operate(input, values.operation, values, second);
      const operationNames = {
        scale: "Scaled", offset: "Amplitude-shifted", add: "Added",
        subtract: "Subtracted", multiply: "Multiplied", "time-shift": "Time-shifted",
        reverse: "Time-reversed", lowpass: "Low-pass filtered",
      };
      addSignal(result, `${operationNames[values.operation]} · ${input.name}`);
      setStatus(processingStatus, `${operationNames[values.operation]} result added to the collection.`, "success");
    } catch (error) {
      setStatus(processingStatus, error.message, "error");
    }
  });

  $("#labs-clear-signals").addEventListener("click", () => {
    state.signals = [];
    state.nextId = 1;
    renderSignalOptions();
    setStatus(processingStatus, "Signal collection cleared.");
  });

  updateGeneratorFields();
  updateOperationFields();
  try {
    state.engine = await createDspEngine(root.dataset.wasmUrl);
    $("#labs-generate-button").disabled = false;
    setStatus(generationStatus, "WebAssembly engine ready.", "success");
    $("#labs-process-button").disabled = state.signals.length === 0;
  } catch (error) {
    setStatus(generationStatus, `DSP engine unavailable: ${error.message}`, "error");
    generationForm.querySelector("button[type=submit]").disabled = true;
  }
}
