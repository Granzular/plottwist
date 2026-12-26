"""Small MATLAB-compatible helpers used by generated native-transpiler code."""
from __future__ import annotations

import numpy as np
from scipy import signal


def colon(start, step, stop):
    """Return MATLAB-style inclusive colon values for finite numeric inputs."""
    start, step, stop = float(start), float(step), float(stop)
    if step == 0:
        raise ValueError("MATLAB colon step cannot be zero.")
    if (step > 0 and start > stop) or (step < 0 and start < stop):
        return np.empty((1, 0), dtype=float)
    count = int(np.floor((stop - start) / step + 1e-12)) + 1
    values = start + step * np.arange(count if count > 0 else 0, dtype=float)
    tolerance = 1e-12 * np.max([1.0, abs(start), abs(stop)])
    selected = values[values <= stop + tolerance] if step > 0 else values[values >= stop - tolerance]
    # MATLAB colon expressions produce row vectors, including empty results.
    return selected.reshape(1, -1)


def mtimes(left, right):
    """MATLAB *: scalar multiplication or matrix multiplication."""
    a, b = np.asarray(left), np.asarray(right)
    if a.ndim == 0 or b.ndim == 0:
        return a * b
    return np.matmul(a, b)


def mpower(base, exponent):
    """MATLAB ^ for scalar powers and square matrix integer powers."""
    value = np.asarray(base)
    if value.ndim == 0:
        return value ** exponent
    if not float(exponent).is_integer():
        raise ValueError("Matrix powers currently require an integer exponent.")
    return np.linalg.matrix_power(value, int(exponent))


def ctranspose(value):
    """MATLAB conjugate transpose, retaining vector orientation."""
    array = np.asarray(value)
    if array.ndim == 0:
        return array
    if array.ndim == 1:
        array = array.reshape(1, -1)
    return np.conjugate(array).T


def transpose(value):
    """MATLAB nonconjugate transpose, retaining vector orientation."""
    array = np.asarray(value)
    if array.ndim == 0:
        return array
    if array.ndim == 1:
        array = array.reshape(1, -1)
    return array.T


def mrdivide(left, right):
    """MATLAB A/B: solve X*B=A, with scalar division as a special case."""
    a, b = np.asarray(left), np.asarray(right)
    if b.ndim == 0:
        return a / b
    if a.ndim == 0:
        return a * np.linalg.inv(b)
    return np.linalg.solve(b.T, a.T).T


def mldivide(left, right):
    """MATLAB A\\B: solve A*X=B."""
    a, b = np.asarray(left), np.asarray(right)
    if a.ndim == 0:
        return b / a
    if b.ndim == 0:
        return np.linalg.inv(a) * b
    return np.linalg.solve(a, b)


def length(value):
    """MATLAB length: largest dimension (scalar length is one)."""
    array = np.asarray(value)
    return int(np.max(array.shape)) if array.ndim else 1


def size(value, dimension=None):
    """MATLAB size for the dimensions represented by a NumPy array."""
    array = np.asarray(value)
    shape = (1, 1) if array.ndim == 0 else ((1, array.size) if array.ndim == 1 else array.shape)
    if dimension is None:
        return shape
    dimension = int(dimension)
    if dimension < 1:
        raise ValueError("MATLAB size dimension must be positive.")
    return shape[dimension - 1] if dimension <= len(shape) else 1


def nextpow2(value):
    """MATLAB nextpow2 for non-negative scalar inputs."""
    magnitude = abs(float(value))
    if magnitude == 0 or magnitude == 1:
        return 0
    return int(np.ceil(np.log2(magnitude)))


def _first_nonsingleton_axis(array):
    """MATLAB's default dimension: the first dimension whose size is not one."""
    if array.ndim == 0:
        return None
    if array.ndim == 1:
        return 0
    return next((axis for axis, length in enumerate(array.shape) if length != 1), 0)


def butter(*args, **kwargs):
    """Design a SciPy Butterworth filter and retain MATLAB row coefficients."""
    numerator, denominator = signal.butter(*args, **kwargs)
    return np.asarray(numerator).reshape(1, -1), np.asarray(denominator).reshape(1, -1)


def filter(numerator, denominator, value):
    """MATLAB filter for the supported zero-state, first-nonsingleton cases."""
    array = np.asarray(value)
    if array.ndim == 0:
        array = array.reshape(1, 1)
    elif array.ndim == 1:
        array = array.reshape(1, -1)
    axis = _first_nonsingleton_axis(array)
    return signal.lfilter(
        np.asarray(numerator).reshape(-1),
        np.asarray(denominator).reshape(-1),
        array,
        axis=axis,
    )


def freqz(numerator, denominator, worN=512, fs=2 * np.pi):
    """MATLAB-style column outputs for the supported freqz argument forms."""
    frequency, response = signal.freqz(
        np.asarray(numerator).reshape(-1),
        np.asarray(denominator).reshape(-1),
        worN=worN,
        fs=fs,
    )
    return np.asarray(response).reshape(-1, 1), np.asarray(frequency).reshape(-1, 1)


def fft(value, n=None):
    """MATLAB FFT along the first nonsingleton dimension."""
    array = np.asarray(value)
    if array.ndim == 0:
        array = array.reshape(1, 1)
    elif array.ndim == 1:
        array = array.reshape(1, -1)
    return np.fft.fft(array, n=n, axis=_first_nonsingleton_axis(array))


def ifft(value, n=None):
    """MATLAB inverse FFT along the first nonsingleton dimension."""
    array = np.asarray(value)
    if array.ndim == 0:
        array = array.reshape(1, 1)
    elif array.ndim == 1:
        array = array.reshape(1, -1)
    return np.fft.ifft(array, n=n, axis=_first_nonsingleton_axis(array))


def tf2zp(numerator, denominator):
    """Convert transfer-function coefficients and retain MATLAB column roots."""
    zeros, poles, gain = signal.tf2zpk(
        np.asarray(numerator).reshape(-1),
        np.asarray(denominator).reshape(-1),
    )
    return (
        np.asarray(zeros).reshape(-1, 1),
        np.asarray(poles).reshape(-1, 1),
        np.asarray(gain).reshape(1, 1),
    )


def impz(numerator, denominator, sample_count=64):
    """Finite causal IIR impulse response and MATLAB column sample indices."""
    count = int(sample_count)
    if count < 0:
        raise ValueError("Impulse-response sample count cannot be negative.")
    impulse = np.zeros(count, dtype=float)
    if count:
        impulse[0] = 1.0
    response = signal.lfilter(
        np.asarray(numerator).reshape(-1),
        np.asarray(denominator).reshape(-1),
        impulse,
    )
    return np.asarray(response).reshape(-1, 1), np.arange(count).reshape(1, -1)


def all(value):
    """MATLAB all for the 1-D and 2-D cases used by the DSP examples."""
    array = np.asarray(value)
    if array.ndim == 0:
        return bool(array)
    axis = _first_nonsingleton_axis(array)
    return np.all(array, axis=axis, keepdims=True)


def max(value):
    """MATLAB one-input max for scalar and vector DSP results."""
    array = np.asarray(value)
    if array.ndim == 0:
        return array
    axis = _first_nonsingleton_axis(array)
    return np.max(array, axis=axis, keepdims=True)


def _checked_index(value, dimension_size):
    numeric = np.asarray(value)
    if numeric.dtype == bool:
        if numeric.size != dimension_size:
            raise IndexError("Logical index has a different size from its dimension.")
        return numeric
    numeric = np.asarray(numeric, dtype=int)
    if np.any(numeric < 1) or np.any(numeric > dimension_size):
        raise IndexError("MATLAB index exceeds array bounds.")
    return int(numeric) - 1 if numeric.ndim == 0 else numeric - 1


def index(value, indices):
    """MATLAB 1-based indexing for scalar, vector and full-colon cases."""
    array = np.asarray(value)
    if not isinstance(indices, tuple):
        indices = (indices,)
    if len(indices) == 1:
        index_value = indices[0]
        flat = array.ravel(order="F")
        if isinstance(index_value, slice):
            return flat[index_value].reshape(-1, 1)
        if np.isscalar(index_value):
            position = int(index_value)
            if position < 1 or position > flat.size:
                raise IndexError("MATLAB index exceeds array bounds.")
            return flat[position - 1]
        raw_indices = np.asarray(index_value)
        if raw_indices.dtype == bool:
            if raw_indices.size != flat.size:
                raise IndexError("Logical index has a different number of elements.")
            selected = flat[raw_indices.reshape(-1, order="F")]
        else:
            numeric = np.asarray(raw_indices, dtype=int)
            if np.any(numeric < 1) or np.any(numeric > flat.size):
                raise IndexError("MATLAB index exceeds array bounds.")
            selected = flat[numeric - 1]
        return selected.reshape(1, -1)
    converted = tuple(
        slice(None) if isinstance(item, slice)
        else _checked_index(item, array.shape[position])
        for position, item in enumerate(indices)
    )
    return array[converted]


def index_range(start, step, stop):
    """Convert an inclusive MATLAB numeric index range to zero-based indices."""
    return colon(start, step, stop).astype(int)


def set_index(value, indices, replacement):
    """Return a copied array after a supported MATLAB indexed assignment."""
    array = np.array(value, copy=True)
    if not isinstance(indices, tuple):
        indices = (indices,)
    if len(indices) == 1:
        flat = array.ravel(order="F")
        index_value = indices[0]
        if isinstance(index_value, slice):
            flat[index_value] = replacement
        elif np.isscalar(index_value):
            position = int(index_value)
            if position < 1 or position > flat.size:
                raise IndexError("MATLAB index exceeds array bounds.")
            flat[position - 1] = replacement
        else:
            raw_indices = np.asarray(index_value)
            if raw_indices.dtype == bool:
                if raw_indices.size != flat.size:
                    raise IndexError("Logical index has a different number of elements.")
                flat[raw_indices.reshape(-1, order="F")] = replacement
            else:
                numeric = np.asarray(raw_indices, dtype=int)
                if np.any(numeric < 1) or np.any(numeric > flat.size):
                    raise IndexError("MATLAB index exceeds array bounds.")
                flat[numeric - 1] = replacement
        return flat.reshape(array.shape, order="F")
    converted = tuple(
        slice(None) if isinstance(item, slice)
        else _checked_index(item, array.shape[position])
        for position, item in enumerate(indices)
    )
    array[converted] = replacement
    return array


# ---- Benchmark 4 compatibility extensions ---------------------------------

_rng = np.random.RandomState()


def rng(seed, generator="twister"):
    """Reset the bounded MT19937 random stream.

    This is a reproducible MT19937-backed approximation, not a claim of
    bit-for-bit MATLAB randn compatibility: MATLAB applies its own Ziggurat
    normal transform and stream initialization. The transpiler acceptance
    suite must compare this stream against a MathWorks reference before
    treating seeded randn as MATLAB-equivalent.
    """
    if str(generator).lower() not in {"twister", "mt19937", "mt19937ar"}:
        raise ValueError(f"Unsupported MATLAB RNG generator: {generator}")
    global _rng
    _rng = np.random.RandomState(int(seed))
    return None


def randn(*shape):
    """Generate normal samples with MATLAB-style requested output shape."""
    if len(shape) == 1 and np.asarray(shape[0]).ndim > 0:
        dimensions = tuple(int(item) for item in np.asarray(shape[0]).ravel())
    else:
        dimensions = tuple(int(item) for item in shape)
    if not dimensions:
        return _rng.standard_normal()
    if any(item < 0 for item in dimensions):
        raise ValueError("randn dimensions must be non-negative.")
    return _rng.standard_normal(dimensions)


def bilinear(numerator, denominator, sample_rate):
    """MATLAB bilinear transform using SciPy's analog-to-digital transform."""
    b, a = signal.bilinear(
        np.asarray(numerator).reshape(-1),
        np.asarray(denominator).reshape(-1),
        fs=float(sample_rate),
    )
    return np.asarray(b).reshape(1, -1), np.asarray(a).reshape(1, -1)


def butter(order, cutoff, *options):
    """MATLAB butter subset: digital low-pass and analog ('s') designs."""
    option = str(options[0]).lower() if options else "low"
    analog = option == "s"
    if analog:
        btype = "lowpass"
    elif option in {"low", "lowpass"}:
        btype = "lowpass"
    elif option in {"high", "highpass"}:
        btype = "highpass"
    elif option in {"stop", "bandstop"}:
        btype = "bandstop"
    elif option in {"bandpass", "pass"}:
        btype = "bandpass"
    else:
        raise ValueError(f"Unsupported MATLAB butter option: {option}")
    numerator, denominator = signal.butter(
        int(order), np.asarray(cutoff).squeeze(), btype=btype,
        analog=analog, output="ba",
    )
    return np.asarray(numerator).reshape(1, -1), np.asarray(denominator).reshape(1, -1)


def fprintf(format_string, *values):
    """MATLAB-like formatted output for the conversion tokens used in scripts."""
    import re
    import sys

    if isinstance(format_string, np.ndarray):
        format_string = str(format_string.squeeze())
    fmt = str(format_string)
    if not values:
        sys.stdout.write(fmt)
        return 0
    # MATLAB cycles the format specification over column-major input values.
    flattened = []
    for value in values:
        array = np.asarray(value)
        flattened.extend(array.ravel(order="F").tolist() if array.ndim else [array.item()])
    spec = re.compile(r"%(?:[-+0 #]*\d*(?:\.\d+)?)?[diuoxXfFeEgGcs]")
    matches = list(spec.finditer(fmt))
    if not matches:
        sys.stdout.write(fmt)
        return len(fmt)
    output = []
    cursor = 0
    value_index = 0
    while value_index < len(flattened):
        for match in matches:
            if value_index >= len(flattened):
                break
            output.append(fmt[cursor:match.start()])
            token = match.group(0)
            value = flattened[value_index]
            conversion = token[-1]
            if conversion in "diuoxX":
                rendered = token % int(value)
            elif conversion in "fFeEgG":
                rendered = token % float(value)
            elif conversion == "c":
                rendered = token % (chr(int(value)) if isinstance(value, (int, np.integer)) else str(value)[0])
            else:
                rendered = token % str(value)
            output.append(rendered)
            cursor = match.end()
            value_index += 1
        if value_index < len(flattened):
            output.append(fmt[cursor:])
            cursor = 0
    output.append(fmt[cursor:])
    rendered = "".join(output)
    sys.stdout.write(rendered)
    return len(rendered)


def matlab_string(value):
    """Convert scalar logical/numeric values to MATLAB-like display strings."""
    array = np.asarray(value)
    if array.size == 1 and array.dtype.kind == "b":
        return "1" if bool(array.item()) else "0"
    if array.size == 1:
        return str(array.item())
    return str(value)


def clear(*_args):
    return None


def clc(*_args):
    return None


def close(*args):
    import matplotlib.pyplot as plt
    if not args or str(args[0]).lower() == "all":
        plt.close("all")
    else:
        plt.close(args[0])


def figure(*args, **kwargs):
    import matplotlib.pyplot as plt
    name = kwargs.get("Name")
    for index in range(0, len(args) - 1, 2):
        if str(args[index]).lower() == "name":
            name = args[index + 1]
    fig = plt.figure()
    if name:
        fig.canvas.manager.set_window_title(str(name))
    return fig


def subplot(*args):
    import matplotlib.pyplot as plt
    return plt.subplot(*[int(np.asarray(item).item()) for item in args])


def _plot_kwargs(args):
    kwargs = {}
    values = list(args)
    if values and isinstance(values[0], str) and not values[0].startswith("LineWidth"):
        style = values.pop(0)
        if style:
            for color in "bgrcmykw":
                if color in style:
                    kwargs["color"] = color
                    break
            for line_style in ("--", "-.", ":", "-"):
                if line_style in style:
                    kwargs["linestyle"] = line_style
                    break
            for marker in ("o", "s", "^", "v", "x", "+", "*", "."):
                if marker in style:
                    kwargs["marker"] = marker
                    break
    while values:
        key = str(values.pop(0))
        if not values:
            raise ValueError(f"Missing value for MATLAB graphics property {key!r}.")
        value = values.pop(0)
        if key.lower() == "linewidth":
            kwargs["linewidth"] = float(value)
        elif key.lower() == "markersize":
            kwargs["markersize"] = float(value)
    return kwargs


def plot(x, y, *properties):
    import matplotlib.pyplot as plt
    return plt.plot(np.asarray(x).squeeze(), np.asarray(y).squeeze(), **_plot_kwargs(properties))


def stem(x, y, *properties):
    import matplotlib.pyplot as plt
    return plt.stem(np.asarray(x).squeeze(), np.asarray(y).squeeze(), **_plot_kwargs(properties))


def grid(state="on"):
    import matplotlib.pyplot as plt
    plt.grid(str(state).lower() not in {"off", "false", "0"})


def title(value, *args):
    import matplotlib.pyplot as plt
    return plt.title(str(value))


def xlabel(value, *args):
    import matplotlib.pyplot as plt
    return plt.xlabel(str(value))


def ylabel(value, *args):
    import matplotlib.pyplot as plt
    return plt.ylabel(str(value))


def xline(value, *args):
    import matplotlib.pyplot as plt
    style = str(args[0]) if args else "-"
    label = str(args[1]) if len(args) > 1 else None
    kwargs = _plot_kwargs((style,))
    line = plt.axvline(float(value), **kwargs)
    if label:
        axis = plt.gca()
        low, high = axis.get_ylim()
        axis.text(float(value), high, label, rotation=90, va="top", ha="right")
    return line


def xlim(limits):
    import matplotlib.pyplot as plt
    values = np.asarray(limits).ravel()
    if values.size != 2:
        raise ValueError("MATLAB xlim expects a two-element limits vector.")
    return plt.xlim(float(values[0]), float(values[1]))


def zplane(numerator, denominator):
    """Draw a pole-zero diagram with a unit circle."""
    import matplotlib.pyplot as plt
    zeros, poles, _gain = signal.tf2zpk(
        np.asarray(numerator).ravel(), np.asarray(denominator).ravel()
    )
    angles = np.linspace(0, 2 * np.pi, 512)
    axis = plt.gca()
    axis.plot(np.cos(angles), np.sin(angles), "k--", linewidth=0.8)
    if zeros.size:
        axis.plot(zeros.real, zeros.imag, "ob", markerfacecolor="none")
    if poles.size:
        axis.plot(poles.real, poles.imag, "xr")
    axis.axhline(0, color="black", linewidth=0.5)
    axis.axvline(0, color="black", linewidth=0.5)
    axis.set_aspect("equal", adjustable="box")
    axis.set_xlabel("Real")
    axis.set_ylabel("Imaginary")
    return axis


def string(value):
    return matlab_string(value)


def end_index(value, dimension, subscript_count):
    """Resolve MATLAB contextual end for a specific subscript position."""
    shape = np.asarray(value).shape
    dimension = int(dimension) - 1
    subscript_count = int(subscript_count)
    if subscript_count == 1:
        return int(np.asarray(value).size)
    if dimension < 0:
        raise ValueError("MATLAB end dimension must be positive.")
    if dimension >= len(shape):
        return 1
    if dimension == subscript_count - 1:
        return int(np.prod(shape[dimension:], dtype=int))
    return int(shape[dimension])


def unwrap(value):
    """MATLAB unwrap along the first nonsingleton dimension."""
    array = np.asarray(value)
    if array.ndim == 0:
        return array
    return np.unwrap(array, axis=_first_nonsingleton_axis(array))
