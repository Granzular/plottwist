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
        return np.array([], dtype=float)
    count = int(np.floor((stop - start) / step + 1e-12)) + 1
    values = start + step * np.arange(count if count > 0 else 0, dtype=float)
    tolerance = 1e-12 * np.max([1.0, abs(start), abs(stop)])
    return values[values <= stop + tolerance] if step > 0 else values[values >= stop - tolerance]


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
    return np.conjugate(array).T


def transpose(value):
    """MATLAB nonconjugate transpose, retaining vector orientation."""
    return np.asarray(value).T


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
    shape = np.asarray(value).shape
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


def impz(numerator, denominator, sample_count=64):
    """Finite causal IIR impulse response and zero-based sample indices."""
    count = int(sample_count)
    if count < 0:
        raise ValueError("Impulse-response sample count cannot be negative.")
    impulse = np.zeros(count, dtype=float)
    if count:
        impulse[0] = 1.0
    response = np.asarray(signal.lfilter(numerator, denominator, impulse))
    return response, np.arange(count)


def all(value):
    """MATLAB all for the 1-D and 2-D cases used by the DSP examples."""
    array = np.asarray(value)
    if array.ndim <= 1:
        return bool(np.all(array))
    return np.all(array, axis=0)


def max(value):
    """MATLAB one-input max for scalar and vector DSP results."""
    return np.max(np.asarray(value))


def index(value, indices):
    """MATLAB 1-based indexing for scalar, vector and full-colon cases."""
    array = np.asarray(value)
    if not isinstance(indices, tuple):
        indices = (indices,)
    if len(indices) == 1:
        index_value = indices[0]
        flat = array.ravel(order="F")
        if isinstance(index_value, slice):
            return flat[index_value]
        if np.isscalar(index_value):
            return flat[int(index_value) - 1]
        return flat[np.asarray(index_value, dtype=int) - 1]
    converted = tuple(
        slice(None) if isinstance(item, slice)
        else int(item) - 1 if np.isscalar(item)
        else np.asarray(item, dtype=int) - 1
        for item in indices
    )
    return array[converted]


def index_range(start, step, stop):
    """Convert an inclusive MATLAB numeric index range to zero-based indices."""
    return colon(start, step, stop).astype(int) - 1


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
            flat[int(index_value) - 1] = replacement
        else:
            flat[np.asarray(index_value, dtype=int) - 1] = replacement
        return flat.reshape(array.shape, order="F")
    converted = tuple(
        slice(None) if isinstance(item, slice)
        else int(item) - 1 if np.isscalar(item)
        else np.asarray(item, dtype=int) - 1
        for item in indices
    )
    array[converted] = replacement
    return array
