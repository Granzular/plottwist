"""Small MATLAB-compatible helpers used by generated native-transpiler code."""
from __future__ import annotations

import numpy as np


def colon(start, step, stop):
    """Return MATLAB-style inclusive colon values for finite numeric inputs."""
    start, step, stop = float(start), float(step), float(stop)
    if step == 0:
        raise ValueError("MATLAB colon step cannot be zero.")
    if (step > 0 and start > stop) or (step < 0 and start < stop):
        return np.array([], dtype=float)
    count = int(np.floor((stop - start) / step + 1e-12)) + 1
    values = start + step * np.arange(max(count, 0), dtype=float)
    tolerance = 1e-12 * max(1.0, abs(start), abs(stop))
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
