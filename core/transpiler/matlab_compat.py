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
