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
    if float(exponent).is_integer():
        return np.linalg.matrix_power(value, int(exponent))
    from scipy.linalg import fractional_matrix_power
    return fractional_matrix_power(value, exponent)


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
    """MATLAB A/B: solve X*B=A, with scalar denominator division."""
    a, b = np.asarray(left), np.asarray(right)
    if b.ndim == 0:
        return a / b
    if a.ndim == 0:
        a = a.reshape(1, 1)
    return np.linalg.lstsq(b.conj().T, a.conj().T, rcond=None)[0].conj().T


def mldivide(left, right):
    """MATLAB A\\B: solve A*X=B, with scalar numerator division."""
    a, b = np.asarray(left), np.asarray(right)
    if a.ndim == 0:
        return b / a
    if b.ndim == 0:
        b = b.reshape(1, 1)
    return np.linalg.lstsq(a, b, rcond=None)[0]


def length(value):
    """MATLAB length: largest dimension (scalar length is one)."""
    array = np.asarray(value)
    if array.size == 0:
        return 0
    return int(np.max(array.shape)) if array.ndim else 1


def size(value, dimension=None):
    """MATLAB size for the dimensions represented by a NumPy array."""
    array = np.asarray(value)
    shape = (1, 1) if array.ndim == 0 else ((1, array.size) if array.ndim == 1 else array.shape)
    if dimension is None:
        return np.asarray(shape, dtype=int).reshape(1, -1)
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
    return np.asarray(response).reshape(-1, 1), np.arange(count).reshape(-1, 1)


def all(value):
    """MATLAB all for the 1-D and 2-D cases used by the DSP examples."""
    array = np.asarray(value)
    if array.ndim == 0:
        return bool(array)
    axis = _first_nonsingleton_axis(array)
    return np.all(array, axis=axis, keepdims=True)


def max(value, other=None):
    """MATLAB max for bounded one-input reductions and two-input elementwise use."""
    array = np.asarray(value)
    if other is not None:
        return np.fmax(array, np.asarray(other))
    if array.size == 0:
        return array.copy()
    if array.ndim == 0:
        return array
    axis = _first_nonsingleton_axis(array)
    return np.nanmax(array, axis=axis, keepdims=True)


def _checked_index(value, dimension_size):
    numeric = np.asarray(value)
    if numeric.dtype == bool:
        if numeric.size != dimension_size:
            raise IndexError("Logical index has a different size from its dimension.")
        return numeric
    if not np.issubdtype(numeric.dtype, np.number) or np.iscomplexobj(numeric):
        raise IndexError("MATLAB numeric indices must be real integers.")
    if not np.all(np.isfinite(numeric)) or not np.all(numeric == np.floor(numeric)):
        raise IndexError("MATLAB numeric indices must be integers; fractional indices are invalid.")
    if np.any(numeric < 1) or np.any(numeric > dimension_size):
        raise IndexError("MATLAB index exceeds array bounds.")
    numeric = numeric.astype(int)
    return int(numeric) - 1 if numeric.ndim == 0 else numeric - 1


def index(value, indices):
    """MATLAB 1-based linear and subscript indexing with vector orientation."""
    array = np.asarray(value)
    if not isinstance(indices, tuple):
        indices = (indices,)
    if array.ndim > 2 or len(indices) > 2:
        raise ValueError("Full N-D MATLAB indexing is not supported by the native subset.")
    if len(indices) == 1:
        index_value = indices[0]
        flat = array.ravel(order="F")
        source_is_vector = array.ndim <= 1 or (array.ndim == 2 and 1 in array.shape)
        if isinstance(index_value, slice):
            selected = flat[index_value]
            return selected.reshape(-1, 1)
        raw = np.asarray(index_value)
        if raw.ndim == 0:
            position = _checked_index(raw, flat.size)
            return flat[position]
        if raw.dtype == bool:
            if raw.size != flat.size:
                raise IndexError("Logical index has a different number of elements.")
            selected = flat[raw.reshape(-1, order="F")]
            if source_is_vector:
                return selected.reshape(1, -1) if array.ndim == 2 and array.shape[0] == 1 else selected.reshape(-1, 1)
            return selected.reshape(-1, 1)
        positions = _checked_index(raw, flat.size)
        selected = flat[np.asarray(positions).reshape(-1)]
        if source_is_vector:
            return selected.reshape(1, -1) if array.ndim == 2 and array.shape[0] == 1 else selected.reshape(-1, 1)
        index_shape = raw.shape if raw.ndim > 1 else (1, raw.size)
        return selected.reshape(index_shape, order="F")

    if len(indices) < array.ndim:
        collapsed_shape = array.shape[:len(indices) - 1] + (
            int(np.prod(array.shape[len(indices) - 1:], dtype=int)),
        )
        array = array.reshape(collapsed_shape, order="F")
    if len(indices) > array.ndim:
        array = array.reshape(array.shape + (1,) * (len(indices) - array.ndim))
    vectors = []
    for position, item in enumerate(indices):
        dimension_size = array.shape[position]
        if isinstance(item, slice):
            vectors.append(np.arange(dimension_size)[item])
            continue
        raw = np.asarray(item)
        if raw.ndim > 2 or (raw.ndim == 2 and min(raw.shape) > 1):
            raise ValueError("Matrix-valued subscripts are outside the supported MATLAB indexing subset.")
        if raw.dtype == bool:
            if raw.size != dimension_size:
                raise IndexError("Logical index has a different size from its dimension.")
            vectors.append(np.flatnonzero(raw.reshape(-1, order="F")))
            continue
        checked = _checked_index(raw, dimension_size)
        vectors.append(np.asarray(checked).reshape(-1))
    return array[np.ix_(*vectors)]

def set_index(value, indices, replacement):
    """Apply supported MATLAB indexed assignment while preserving array shape."""
    array = np.array(value, copy=True)
    if not isinstance(indices, tuple):
        indices = (indices,)
    if array.ndim > 2 or len(indices) > 2:
        raise ValueError("Full N-D MATLAB indexed assignment is not supported by the native subset.")
    replacement_array = np.asarray(replacement)

    if len(indices) == 1:
        flat = array.ravel(order="F")
        item = indices[0]
        if isinstance(item, slice):
            positions = np.arange(flat.size)[item]
            is_scalar = False
        else:
            raw = np.asarray(item)
            if raw.dtype == bool:
                if raw.size != flat.size:
                    raise IndexError("Logical index has a different number of elements.")
                positions = np.flatnonzero(raw.reshape(-1, order="F"))
            else:
                checked = _checked_index(raw, flat.size)
                positions = np.asarray(checked).reshape(-1)
            is_scalar = raw.ndim == 0

        if replacement_array.size == 0:
            flat = np.delete(flat, positions)
            if array.ndim == 2 and array.shape[0] == 1:
                return flat.reshape(1, -1)
            if array.ndim == 2 and array.shape[1] == 1:
                return flat.reshape(-1, 1)
            if array.ndim <= 1:
                return flat
            if positions.size == array.size:
                return np.empty((0, 0), dtype=array.dtype)
            raise ValueError("Linear deletion from a non-vector MATLAB array is unsupported.")

        if is_scalar:
            if positions.size != 1:
                raise IndexError("MATLAB scalar index is invalid.")
            flat[positions[0]] = replacement_array.reshape(-1, order="F")[0]
        else:
            values = replacement_array.reshape(-1, order="F")
            if values.size == 1:
                flat[positions] = values[0]
            elif values.size == positions.size:
                flat[positions] = values
            else:
                raise ValueError("MATLAB indexed assignment requires a scalar or matching number of elements.")
        return flat.reshape(array.shape, order="F")

    if len(indices) < array.ndim:
        collapsed_shape = array.shape[:len(indices) - 1] + (
            int(np.prod(array.shape[len(indices) - 1:], dtype=int)),
        )
        array = array.reshape(collapsed_shape, order="F")
    if len(indices) > array.ndim:
        array = array.reshape(array.shape + (1,) * (len(indices) - array.ndim))

    vectors = []
    for position, item in enumerate(indices):
        dimension_size = array.shape[position]
        if isinstance(item, slice):
            vectors.append(np.arange(dimension_size)[item])
        else:
            raw = np.asarray(item)
            if raw.ndim > 2 or (raw.ndim == 2 and min(raw.shape) > 1):
                raise ValueError("Matrix-valued subscripts are outside the supported MATLAB indexing subset.")
            if raw.dtype == bool:
                if raw.size != dimension_size:
                    raise IndexError("Logical index has a different size from its dimension.")
                vectors.append(np.flatnonzero(raw.reshape(-1, order="F")))
            else:
                vectors.append(np.asarray(_checked_index(raw, dimension_size)).reshape(-1))
    selection = np.ix_(*vectors)
    target_shape = array[selection].shape

    if replacement_array.size == 0:
        full_axes = [
            axis for axis, item in enumerate(indices)
            if not isinstance(item, slice) and sum(
                isinstance(other_item, slice)
                and vectors[other_axis].size == array.shape[other_axis]
                for other_axis, other_item in enumerate(indices)
                if other_axis != axis
            ) == len(vectors) - 1
        ]
        if len(full_axes) != 1:
            raise ValueError("MATLAB deletion must remove complete rows or columns.")
        return np.delete(array, vectors[full_axes[0]], axis=full_axes[0])

    target_size = int(np.prod(target_shape, dtype=int))
    if replacement_array.size == 1:
        replacement_value = replacement_array.reshape(-1)[0]
    elif replacement_array.shape == target_shape:
        replacement_value = replacement_array
    else:
        raise ValueError(
            f"MATLAB indexed assignment replacement shape {replacement_array.shape} "
            f"does not match selected shape {target_shape}."
        )
    array[selection] = replacement_value
    return array


# ---- Benchmark 4 compatibility extensions ---------------------------------

_rng = np.random.RandomState()


def rng(seed, generator="twister"):
    """Reset the bounded MT19937 random stream.

    This initializes Plottwist's pinned NumPy RandomState MT19937 stream.
    Identical seeds and call sequences are reproducible within the same
    Plottwist runtime. The generated sequence need not match a MATLAB release's
    internal normal transform; the semantic contract is deterministic normal
    pseudorandom sampling, not cross-implementation sequence identity.
    """
    if string(generator).lower() not in {"twister", "mt19937", "mt19937ar"}:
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
    option_values = [string(item).lower() for item in options]
    analog = "s" in option_values
    filter_options = [item for item in option_values if item != "s"]
    if len(filter_options) > 1:
        raise ValueError("MATLAB butter accepts only one filter type option.")
    option = filter_options[0] if filter_options else "low"
    if option in {"low", "lowpass"}:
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

    fmt = string(format_string)
    escapes = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "\\": "\\"}
    fmt = re.sub(r"\\([ntrbfv\\])", lambda match: escapes[match.group(1)], fmt)
    fmt = fmt.replace("%%", "\x00")
    if not values:
        fmt = fmt.replace("\x00", "%")
        print(fmt, end="")
        return len(fmt)
    # MATLAB cycles the format specification over column-major input values.
    flattened = []
    for value in values:
        array = np.asarray(value)
        if array.dtype.kind in {"U", "S"}:
            flattened.append(string(value))
        else:
            flattened.extend(array.ravel(order="F").tolist() if array.ndim else [array.item()])
    pattern = r"%(?:[-+0 #]*\d*(?:\.\d+)?)?[diuoxXfFeEgGcs]"
    matches = list(re.finditer(pattern, fmt))
    if not matches:
        fmt = fmt.replace("\x00", "%")
        print(fmt, end="")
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
                rendered = token % (chr(int(value)) if isinstance(value, (int, np.integer)) else string(value)[0])
            else:
                rendered = token % string(value)
            output.append(rendered)
            cursor = match.end()
            value_index += 1
        if value_index < len(flattened):
            output.append(fmt[cursor:])
            cursor = 0
    output.append(fmt[cursor:])
    rendered = "".join(output).replace("\x00", "%")
    print(rendered, end="")
    return len(rendered)


def figure(*args, **kwargs):
    import matplotlib.pyplot as plt
    name = kwargs.get("Name")
    for index in range(0, len(args) - 1, 2):
        if string(args[index]).lower() == "name":
            name = args[index + 1]
    fig = plt.figure()
    if name is not None:
        fig.canvas.manager.set_window_title(string(name))
    return fig


def _plot_kwargs(args):
    kwargs = {}
    values = list(args)
    if values and np.asarray(values[0]).dtype.kind in {"U", "S"} and string(values[0]).lower() not in {
        "color", "linewidth", "markersize", "linestyle", "marker", "displayname",
        "fontsize", "fontweight", "fontstyle",
    }:
        style = string(values.pop(0))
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
        key = string(values.pop(0))
        if not values:
            raise ValueError(f"Missing value for MATLAB graphics property {key!r}.")
        value = values.pop(0)
        property_name = key.lower()
        if property_name == "linewidth":
            kwargs["linewidth"] = float(value)
        elif property_name == "markersize":
            kwargs["markersize"] = float(value)
        elif property_name == "color":
            kwargs["color"] = string(value)
        elif property_name == "linestyle":
            kwargs["linestyle"] = string(value)
        elif property_name == "marker":
            kwargs["marker"] = string(value)
        elif property_name == "displayname":
            kwargs["label"] = string(value)
        elif property_name == "fontsize":
            kwargs["fontsize"] = float(value)
        elif property_name == "fontweight":
            kwargs["fontweight"] = str(value)
        elif property_name == "fontstyle":
            kwargs["fontstyle"] = str(value)
        else:
            raise ValueError(f"Unsupported MATLAB graphics property {key!r}.")
    return kwargs


def plot(x, *args):
    import matplotlib.pyplot as plt
    if args:
        y, properties = args[0], args[1:]
    else:
        y = x
        y_array = np.asarray(y).squeeze()
        x = np.arange(1, y_array.size + 1)
        properties = ()
    return plt.plot(np.asarray(x).squeeze(), np.asarray(y).squeeze(), **_plot_kwargs(properties))


def stem(x, *args):
    import matplotlib.pyplot as plt
    if args:
        y, properties = args[0], args[1:]
    else:
        y = x
        y_array = np.asarray(y).squeeze()
        x = np.arange(1, y_array.size + 1)
        properties = ()
    return plt.stem(np.asarray(x).squeeze(), np.asarray(y).squeeze(), **_plot_kwargs(properties))


def title(value, *args):
    import matplotlib.pyplot as plt
    return plt.title(string(value), **_plot_kwargs(args))


def xlabel(value, *args):
    import matplotlib.pyplot as plt
    return plt.xlabel(string(value), **_plot_kwargs(args))


def ylabel(value, *args):
    import matplotlib.pyplot as plt
    return plt.ylabel(string(value), **_plot_kwargs(args))


def xline(value, *args):
    import matplotlib.pyplot as plt
    style = string(args[0]) if args else "-"
    label = string(args[1]) if len(args) > 1 else None
    kwargs = _plot_kwargs((style,))
    line = plt.axvline(float(value), **kwargs)
    if label:
        axis = plt.gca()
        low, high = axis.get_ylim()
        axis.text(float(value), high, label, rotation=90, va="top", ha="right")
    return line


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
    array = np.asarray(value)
    if array.dtype.kind in {"U", "S"}:
        return "".join(array.ravel(order="F").tolist())
    if array.size == 1 and array.dtype.kind == "b":
        return "1" if bool(array.item()) else "0"
    if array.size == 1:
        return str(array.item())
    return str(value)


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
