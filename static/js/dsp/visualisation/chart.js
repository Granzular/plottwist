import {
  Chart,
  Decimation,
  Legend,
  LineController,
  LineElement,
  LinearScale,
  PointElement,
  ScatterController,
  Title,
  Tooltip,
} from "chart.js";
import { decimateStemPoints } from "./decimation.js";
import { prepareSignalPlot, formatNumber } from "./model.js";

Chart.register(
  Decimation,
  Legend,
  LineController,
  LineElement,
  LinearScale,
  PointElement,
  ScatterController,
  Title,
  Tooltip
);

const SERIES_COLORS = [
  "#31543f",
  "#276b91",
  "#a45b2a",
  "#78568f",
  "#a44850",
  "#557c78",
];

const chartInstances = new WeakMap();

function readTheme(canvas) {
  const style = window.getComputedStyle(canvas);
  const read = (name, fallback) => style.getPropertyValue(name).trim() || fallback;
  return {
    ink: read("--color-ink", "#222a24"),
    muted: read("--color-muted", "#616a63"),
    rule: read("--color-rule", "#d9ded7"),
  };
}

const stemPlugin = {
  id: "dspStemRenderer",

  beforeElementsUpdate(chart, args, options) {
    if (!options?.enabled) return;
    const pointsPerPixel = options.pointsPerPixel ?? 4;
    const maximumPoints = Math.max(4, Math.floor(chart.width * pointsPerPixel));

    for (const dataset of chart.data.datasets) {
      if (dataset.dspStemSource) {
        dataset.data = decimateStemPoints(dataset.dspStemSource, maximumPoints);
      }
    }
  },

  beforeDatasetsDraw(chart, args, options) {
    if (!options?.enabled) return;
    const xScale = chart.scales.x;
    const yScale = chart.scales.y;
    const baseline = yScale.getPixelForValue(0);
    const { ctx, chartArea } = chart;

    ctx.save();
    ctx.lineWidth = 1;
    ctx.beginPath();

    for (const dataset of chart.data.datasets) {
      if (!dataset.dspStem) continue;
      ctx.strokeStyle = dataset.borderColor;
      for (const point of dataset.data) {
        const x = xScale.getPixelForValue(point.x);
        const y = yScale.getPixelForValue(point.y);
        if (
          x < chartArea.left || x > chartArea.right ||
          y < chartArea.top || y > chartArea.bottom
        ) continue;
        ctx.moveTo(x, baseline);
        ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.beginPath();
    }

    ctx.restore();
  },
};

const displayInfoPlugin = {
  id: "dspDisplayInfo",

  afterDatasetsUpdate(chart) {
    const datasets = chart.data.datasets.filter((dataset) => Array.isArray(dataset.dspSourceData));
    const originalSampleCount = datasets.reduce((total, dataset) => total + dataset.dspSourceData.length, 0);
    const displayedSampleCount = datasets.reduce((total, dataset) => total + dataset.data.length, 0);
    chart.$dspVisualisation = {
      originalSampleCount,
      displayedSampleCount,
      simplified: displayedSampleCount < originalSampleCount,
    };
  },
};

const impulsePlugin = {
  id: "dspImpulseRenderer",

  afterDatasetsDraw(chart, args, options) {
    const impulses = options?.items ?? [];
    if (impulses.length === 0) return;

    const xScale = chart.scales.x;
    const yScale = chart.scales.y;
    const { ctx, chartArea } = chart;
    const baseline = yScale.getPixelForValue(0);
    const arrowLength = chartArea.height * 0.34;

    ctx.save();
    ctx.font = "12px sans-serif";
    ctx.textBaseline = "middle";

    for (const impulse of impulses) {
      const x = xScale.getPixelForValue(impulse.location);
      if (x < chartArea.left || x > chartArea.right) continue;

      const color = SERIES_COLORS[impulse.sourceIndex % SERIES_COLORS.length];
      const direction = impulse.weight < 0 ? 1 : -1;
      const tipY = baseline + direction * arrowLength;

      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x, baseline);
      if (impulse.weight === 0) {
        ctx.arc(x, baseline, 3, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        ctx.lineTo(x, tipY);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(x, tipY);
        ctx.lineTo(x - 5, tipY - direction * 7);
        ctx.lineTo(x + 5, tipY - direction * 7);
        ctx.closePath();
        ctx.fill();
      }

      const label = `${impulse.label}: δ(t − ${formatNumber(impulse.location)}), w=${formatNumber(impulse.weight)}`;
      const labelX = Math.min(x + 8, chartArea.right - 170);
      const labelY = impulse.weight < 0
        ? Math.min(tipY + 12, chartArea.bottom - 8)
        : Math.max(tipY - 12, chartArea.top + 8);
      ctx.fillText(label, Math.max(chartArea.left + 4, labelX), labelY);
    }

    ctx.restore();
  },
};

function buildDatasets(model) {
  const datasets = model.datasets.map((dataset, index) => {
    const color = SERIES_COLORS[dataset.sourceIndex % SERIES_COLORS.length];
    if (model.domain === "discrete") {
      return {
        type: "scatter",
        label: dataset.label,
        data: dataset.data,
        dspSourceData: dataset.data,
        dspStem: true,
        dspStemSource: dataset.data,
        borderColor: color,
        backgroundColor: color,
        pointRadius: 2.5,
        pointHoverRadius: 5,
        showLine: false,
      };
    }

    return {
      type: "line",
      label: dataset.label,
      data: dataset.data,
      dspSourceData: dataset.data,
      borderColor: color,
      backgroundColor: color,
      borderWidth: 2,
      pointRadius: 0,
      pointHoverRadius: 4,
      tension: 0,
      fill: false,
    };
  });

  model.impulses.forEach((impulse) => {
    const color = SERIES_COLORS[impulse.sourceIndex % SERIES_COLORS.length];
    datasets.push({
      type: "scatter",
      label: `${impulse.label} (symbolic impulse)`,
      data: [],
      borderColor: color,
      backgroundColor: color,
      pointStyle: "triangle",
      pointRadius: 5,
      showLine: false,
    });
  });

  return datasets;
}

export function renderSignalPlot(canvas, signals, options = {}) {
  if (!canvas || typeof canvas.getContext !== "function") {
    throw new TypeError("Signal plot rendering requires a Canvas element.");
  }

  const model = prepareSignalPlot(signals, options);
  const theme = readTheme(canvas);
  const previous = chartInstances.get(canvas);
  if (previous) {
    previous.destroy();
    chartInstances.delete(canvas);
  }

  const datasets = buildDatasets(model);
  const hasMultipleSeries = datasets.length > 1;
  const chart = new Chart(canvas, {
    type: model.domain === "continuous" ? "line" : "scatter",
    data: { datasets },
    plugins: [stemPlugin, displayInfoPlugin, impulsePlugin],
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      parsing: false,
      normalized: false,
      interaction: {
        mode: "nearest",
        intersect: false,
      },
      plugins: {
        legend: {
          display: hasMultipleSeries,
          labels: { color: theme.ink, usePointStyle: true, boxWidth: 9 },
        },
        title: {
          display: Boolean(model.title),
          text: model.title,
          color: theme.ink,
        },
        tooltip: {
          callbacks: {
            label(context) {
              return `${context.dataset.label}: ${model.xLabel}=${formatNumber(context.parsed.x)}, ${model.yLabel}=${formatNumber(context.parsed.y)}`;
            },
          },
        },
        decimation: {
          enabled: model.domain === "continuous",
          algorithm: "min-max",
        },
        dspStemRenderer: {
          enabled: model.domain === "discrete",
          pointsPerPixel: 4,
        },
        dspImpulseRenderer: {
          items: model.impulses.map((impulse) => ({
            ...impulse,
            color: SERIES_COLORS[impulse.sourceIndex % SERIES_COLORS.length],
          })),
        },
      },
      scales: {
        x: {
          type: "linear",
          min: model.xMin < model.xMax ? model.xMin : undefined,
          max: model.xMin < model.xMax ? model.xMax : undefined,
          title: { display: true, text: model.xLabel, color: theme.ink },
          ticks: { color: theme.muted, maxTicksLimit: 8 },
          grid: { color: theme.rule },
        },
        y: {
          type: "linear",
          min: model.yMin,
          max: model.yMax,
          beginAtZero: true,
          title: { display: true, text: model.yLabel, color: theme.ink },
          ticks: { color: theme.muted, maxTicksLimit: 8 },
          grid: { color: theme.rule },
        },
      },
    },
  });

  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", model.summary);
  chartInstances.set(canvas, chart);
  return chart;
}

function resolveChart(target) {
  if (!target) return null;
  if (typeof target.destroy === "function") return target;
  if (typeof target.getContext === "function") return chartInstances.get(target) ?? null;
  return null;
}

export function getSignalPlotDisplayInfo(target) {
  const chart = resolveChart(target);
  return chart?.$dspVisualisation
    ? { ...chart.$dspVisualisation }
    : null;
}

export function destroySignalPlot(target) {
  const chart = resolveChart(target);
  if (!chart) return;
  chart.destroy();
  if (chart.canvas) chartInstances.delete(chart.canvas);
}
