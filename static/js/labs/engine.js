const SIGNAL_TYPES = Object.freeze({
  impulse: 0, step: 1, ramp: 2, sine: 3, cosine: 4, exponential: 5, square: 6,
});
const MAX_SAMPLES = 4096;
const HEAP_START = 4096;

function finite(value, label) {
  const number = Number(value);
  if (!Number.isFinite(number)) throw new TypeError(`${label} must be a finite number.`);
  return number;
}

function createAllocator(memory) {
  let cursor = HEAP_START;
  return {
    reset() { cursor = HEAP_START; },
    allocate(bytes) {
      cursor = (cursor + 7) & ~7;
      const pointer = cursor;
      cursor += bytes;
      if (cursor > memory.buffer.byteLength) {
        const pages = Math.ceil((cursor - memory.buffer.byteLength) / 65536);
        memory.grow(pages);
      }
      return pointer;
    },
    doubles(pointer, length) {
      return new Float64Array(memory.buffer, pointer, length);
    },
  };
}

// The C module exports its functions and linear memory directly; no Emscripten runtime is required.
export async function createDspEngine(wasmUrl) {
  const response = await fetch(wasmUrl);
  if (!response.ok) throw new Error(`DSP engine could not be loaded (${response.status}).`);
  const bytes = await response.arrayBuffer();
  const { instance } = await WebAssembly.instantiate(bytes, {
    env: { sin: Math.sin, cos: Math.cos, exp: Math.exp },
  });
  const wasm = instance.exports;
  const memory = wasm.memory;
  const heap = createAllocator(memory);

  function inputPointer(values) {
    const pointer = heap.allocate(values.length * Float64Array.BYTES_PER_ELEMENT);
    heap.doubles(pointer, values.length).set(values);
    return pointer;
  }

  function outputPointer(length) {
    return heap.allocate(length * Float64Array.BYTES_PER_ELEMENT);
  }

  function read(pointer, length) {
    return Float64Array.from(heap.doubles(pointer, length));
  }

  function generate(options) {
    const type = options.type;
    const domain = options.domain;
    if (!(type in SIGNAL_TYPES)) throw new TypeError("Choose a supported signal family.");
    if (!["continuous", "discrete"].includes(domain)) throw new TypeError("Choose a supported signal domain.");

    const start = finite(options.start, "Start");
    const end = finite(options.end, "End");
    const step = domain === "discrete" ? 1 : finite(options.step, "Step");
    if ((domain === "discrete" && (!Number.isInteger(start) || !Number.isInteger(end))) ||
      step <= 0 || end < start || (domain === "continuous" && end === start)) {
      throw new RangeError("The signal interval or step is invalid.");
    }
    const intervalCount = (end - start) / step;
    if (domain === "continuous" && Math.abs(intervalCount - Math.round(intervalCount)) > 1e-8) {
      throw new RangeError("The continuous interval must contain a whole number of time steps.");
    }
    const count = Math.round(intervalCount) + 1;
    if (count < 2 || count > MAX_SAMPLES) {
      throw new RangeError(`Choose an interval containing between 2 and ${MAX_SAMPLES} samples.`);
    }

    const parameters = {
      amplitude: finite(options.amplitude ?? 1, "Amplitude"),
      frequency: finite(options.frequency ?? 1, "Frequency"),
      phase: finite(options.phase ?? 0, "Phase"),
      offset: finite(options.offset ?? 0, "Offset"),
      rate: finite(options.rate ?? 1, "Rate"),
      origin: finite(options.origin ?? 0, "Origin"),
    };
    if (type === "impulse" && domain === "discrete" && !Number.isInteger(parameters.origin)) {
      throw new RangeError("A discrete impulse must be located at an integer sample index.");
    }

    heap.reset();
    const xPointer = outputPointer(count);
    const yPointer = outputPointer(count);
    let resultCount;

    if (type === "impulse" && domain === "continuous") {
      resultCount = 1;
      heap.doubles(xPointer, 1)[0] = parameters.origin;
      heap.doubles(yPointer, 1)[0] = parameters.amplitude;
    } else {
      resultCount = wasm.generate_signal(
        SIGNAL_TYPES[type], domain === "discrete" ? 1 : 0,
        start, end, step, parameters.amplitude, parameters.frequency,
        parameters.phase, parameters.offset, parameters.rate, parameters.origin,
        xPointer, yPointer, count,
      );
    }

    if (resultCount < 1) throw new Error("The DSP engine rejected the signal parameters.");
    return {
      type,
      domain,
      coordinates: read(xPointer, resultCount),
      samples: read(yPointer, resultCount),
      sampleRate: domain === "continuous" ? 1 / step : finite(options.sampleRate ?? 100, "Sample rate"),
      symbolic: type === "impulse" && domain === "continuous",
      parameters,
    };
  }

  function operate(signal, operation, options = {}, secondSignal = null) {
    if (!signal || !signal.samples?.length) throw new TypeError("Choose a valid input signal.");
    if (secondSignal?.symbolic) throw new TypeError("A symbolic impulse cannot be used as a numerical operand.");
    if (secondSignal && (signal.domain !== secondSignal.domain ||
      signal.coordinates.length !== secondSignal.coordinates.length ||
      signal.coordinates.some((value, index) => Math.abs(value - secondSignal.coordinates[index]) > 1e-9))) {
      throw new RangeError("Binary operations require matching signal domains and sample coordinates.");
    }
    if (signal.symbolic) throw new TypeError("Apply numerical operations to a sampled signal, not a symbolic impulse.");

    const count = signal.samples.length;
    heap.reset();
    const xIn = inputPointer(signal.coordinates);
    const yIn = inputPointer(signal.samples);
    const xOut = outputPointer(count);
    const yOut = outputPointer(count);
    let resultCount = count;
    let coordinates;

    switch (operation) {
      case "scale":
        wasm.scale_amplitude(yIn, yOut, count, finite(options.value, "Scale factor"));
        coordinates = signal.coordinates;
        break;
      case "offset":
        wasm.shift_amplitude(yIn, yOut, count, finite(options.value, "Amplitude offset"));
        coordinates = signal.coordinates;
        break;
      case "add":
      case "subtract":
      case "multiply": {
        if (!secondSignal) throw new TypeError("Choose a second input signal.");
        const second = inputPointer(secondSignal.samples);
        wasm.binary_operation(yIn, second, yOut, count, operation === "add" ? 0 : operation === "subtract" ? 1 : 2);
        coordinates = signal.coordinates;
        break;
      }
      case "time-shift": {
        const amount = finite(options.value, "Time shift");
        if (signal.domain === "discrete" && !Number.isInteger(amount)) {
          throw new RangeError("Discrete-time shifts must use an integer number of samples.");
        }
        wasm.shift_time(xIn, yIn, xOut, yOut, count, amount);
        coordinates = read(xOut, count);
        break;
      }
      case "reverse":
        wasm.reverse_time(xIn, yIn, xOut, yOut, count);
        coordinates = read(xOut, count);
        break;
      case "lowpass":
        resultCount = wasm.fir_lowpass(
          yIn, yOut, count, finite(options.cutoff, "Cutoff frequency"),
          finite(signal.sampleRate, "Sample rate"), Number(options.taps),
        );
        if (resultCount < 1) throw new RangeError("Use an odd tap count from 3 to 501 and a cutoff below the Nyquist frequency.");
        coordinates = signal.coordinates;
        break;
      default:
        throw new TypeError("Choose a supported signal operation.");
    }

    return {
      type: "derived",
      domain: signal.domain,
      coordinates: Float64Array.from(coordinates),
      samples: read(yOut, resultCount),
      sampleRate: signal.sampleRate,
      symbolic: false,
      parameters: { operation, ...options },
    };
  }

  return Object.freeze({ generate, operate });
}
