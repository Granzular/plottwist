
import numpy as np
from scipy import signal


# BENCHMARK 5: filter, ifft, and freqz Semantics
# Focused native-transpiler reference translation.
#
# MATLAB-to-SciPy conventions used here:
#   - MATLAB dimension 1 -> NumPy axis 0
#   - MATLAB dimension 2 -> NumPy axis 1
#   - MATLAB default transform/filter dimension -> first
#     nonsingleton dimension
#   - scipy.signal.freqz returns (w, h), not (h, w)
#   - MATLAB freqz outputs are column vectors for the
#     default/count/whole-circle forms used below.
#
# This is a reference translation, not a substitute for
# validating the native transpiler's semantic analysis.


# ============================================================
# 1. FILTER: default zero initial conditions, row input
# ============================================================

b = np.array([0.5, 0.5])
a = np.array([1, -0.25])
x_row = np.array([1, 2, 3, 4, 5])

# A 1-D vector has only one dimension to filter along.
y_filter_default = signal.lfilter(b, a, x_row, axis=0)

print("\nFILTER / default row input")
print(y_filter_default)
print(y_filter_default.shape)


# ============================================================
# 2. FILTER: nonzero initial conditions and final state
# ============================================================

zi = np.array([0.75])

y_filter_state, zf = signal.lfilter(
    b, a, x_row, zi=zi, axis=0
)

print("\nFILTER / nonzero initial state")
print(y_filter_state)
print("Final state:", zf)


# ============================================================
# 3. FILTER: column-vector orientation
# ============================================================

x_col = x_row.reshape(-1, 1)

# MATLAB's default dimension for a column vector is dimension 1.
# Explicit axis=0 preserves the column-vector shape.
y_filter_col = signal.lfilter(b, a, x_col, axis=0)

print("\nFILTER / column input")
print(y_filter_col)
print(y_filter_col.shape)


# ============================================================
# 4. FILTER: matrix input along explicit dimensions
# ============================================================

x_matrix = np.array([
    [1, 2, 3, 4],
    [5, 6, 7, 8],
    [9, 10, 11, 12]
])

# MATLAB dimension 1 maps to NumPy axis 0.
y_filter_dim1 = signal.lfilter(
    b, a, x_matrix, axis=0
)

# MATLAB dimension 2 maps to NumPy axis 1.
y_filter_dim2 = signal.lfilter(
    b, a, x_matrix, axis=1
)

print("\nFILTER / matrix, dimension 1")
print(y_filter_dim1)
print(y_filter_dim1.shape)

print("\nFILTER / matrix, dimension 2")
print(y_filter_dim2)
print(y_filter_dim2.shape)


# ============================================================
# 5. FILTER: complex input and coefficients
# ============================================================

b_complex = np.array([
    1 + 1j,
    0.5 - 0.25j
])

a_complex = np.array([
    1,
    -0.2 + 0.1j
])

x_complex = np.array([
    1 + 2j,
    2 - 1j,
    -1 + 0.5j,
    0.25 - 0.75j
])

y_filter_complex = signal.lfilter(
    b_complex, a_complex, x_complex, axis=0
)

print("\nFILTER / complex values")
print(y_filter_complex)


# ============================================================
# 6. IFFT: default inverse transform
# ============================================================

X = np.array([
    4,
    1 + 2j,
    2,
    1 - 2j
])

# X is a 1-D vector, so axis=0 is its transform dimension.
x_ifft_default = np.fft.ifft(X, axis=0)

print("\nIFFT / default")
print(x_ifft_default)
print(x_ifft_default.shape)


# ============================================================
# 7. IFFT: explicit length, zero-padding and truncation
# ============================================================

# n=8 zero-pads the input to length 8.
x_ifft_padded = np.fft.ifft(X, n=8, axis=0)

# n=2 truncates the input to length 2 before transforming.
x_ifft_truncated = np.fft.ifft(X, n=2, axis=0)

print("\nIFFT / zero-padded to length 8")
print(x_ifft_padded)
print(x_ifft_padded.shape)

print("\nIFFT / truncated to length 2")
print(x_ifft_truncated)
print(x_ifft_truncated.shape)


# ============================================================
# 8. IFFT: explicit transform dimension
# ============================================================

X_matrix = np.array([
    [1, 2, 3, 4],
    [5, 6, 7, 8],
    [9, 10, 11, 12]
])

# MATLAB ifft(X_matrix, [], 1)
# Empty transform length means retain the existing dimension size.
x_ifft_dim1 = np.fft.ifft(
    X_matrix, axis=0
)

# MATLAB ifft(X_matrix, [], 2)
x_ifft_dim2 = np.fft.ifft(
    X_matrix, axis=1
)

print("\nIFFT / matrix, dimension 1")
print(x_ifft_dim1)
print(x_ifft_dim1.shape)

print("\nIFFT / matrix, dimension 2")
print(x_ifft_dim2)
print(x_ifft_dim2.shape)


# ============================================================
# 9. IFFT: empty length placeholder with explicit dimension
# ============================================================

# MATLAB: ifft(X_matrix, [], 2)
# The empty length placeholder does not change the transform length.
x_ifft_empty_n = np.fft.ifft(
    X_matrix, axis=1
)

print("\nIFFT / empty length, explicit dimension 2")
print(x_ifft_empty_n)
print(x_ifft_empty_n.shape)


# ============================================================
# 10. IFFT: column-vector orientation and complex data
# ============================================================

X_col = X.reshape(-1, 1)

# MATLAB's default dimension for a column vector is dimension 1.
# Explicit axis=0 prevents NumPy from transforming across
# the singleton second dimension.
x_ifft_col = np.fft.ifft(
    X_col, axis=0
)

print("\nIFFT / column input")
print(x_ifft_col)
print(x_ifft_col.shape)


# ============================================================
# 11. FREQZ: default frequency grid
# ============================================================

b_freqz = np.array([0.25, 0.5, 0.25])
a_freqz = np.array([1, -0.4, 0.12])

# SciPy returns (w, h), whereas MATLAB returns [H, W].
W_default, H_default = signal.freqz(
    b_freqz, a_freqz
)

# Match MATLAB's column-vector output orientation.
H_default = H_default.reshape(-1, 1)
W_default = W_default.reshape(-1, 1)

print("\nFREQZ / default grid")
print("H size:", H_default.shape)
print("W size:", W_default.shape)
print("First response values:")
print(H_default[0:4])


# ============================================================
# 12. FREQZ: explicit point count and sampling frequency
# ============================================================

# MATLAB: freqz(b, a, 64, 8000)
# SciPy:  freqz(b, a, worN=64, fs=8000)
F_count_fs, H_count_fs = signal.freqz(
    b_freqz,
    a_freqz,
    worN=64,
    fs=8000
)

# Match MATLAB's column-vector output orientation.
H_count_fs = H_count_fs.reshape(-1, 1)
F_count_fs = F_count_fs.reshape(-1, 1)

print("\nFREQZ / 64 points at 8 kHz")
print("H size:", H_count_fs.shape)
print("F size:", F_count_fs.shape)
print(
    "Frequency endpoints:",
    np.array([
        F_count_fs[0, 0],
        F_count_fs[-1, 0]
    ])
)


# ============================================================
# 13. FREQZ: explicit frequency vector
# ============================================================

w = np.array([
    0,
    np.pi / 8,
    np.pi / 4,
    np.pi / 2,
    3 * np.pi / 4,
    np.pi
])

# SciPy returns (w, h), not (h, w).
W_at_w, H_at_w = signal.freqz(
    b_freqz,
    a_freqz,
    worN=w
)

# The supplied MATLAB frequency vector is a row vector.
# Preserve that orientation in the translated outputs.
H_at_w = H_at_w.reshape(1, -1)
W_at_w = W_at_w.reshape(1, -1)

print("\nFREQZ / explicit radian-frequency vector")
print(H_at_w)
print(W_at_w)
print(H_at_w.shape)
print(W_at_w.shape)


# ============================================================
# 14. FREQZ: whole-circle frequency response
# ============================================================

# MATLAB:
#   freqz(b, a, 64, 'whole', 8000)
#
# SciPy:
#   freqz(b, a, worN=64, whole=True, fs=8000)

F_whole, H_whole = signal.freqz(
    b_freqz,
    a_freqz,
    worN=64,
    whole=True,
    fs=8000
)

# Match MATLAB's column-vector output orientation.
H_whole = H_whole.reshape(-1, 1)
F_whole = F_whole.reshape(-1, 1)

print("\nFREQZ / whole circle")
print("H size:", H_whole.shape)
print("F size:", F_whole.shape)
print(
    "Frequency endpoints:",
    np.array([
        F_whole[0, 0],
        F_whole[-1, 0]
    ])
)


# ============================================================
# 15. FREQZ: complex coefficients and output orientation
# ============================================================

b_freqz_complex = np.array([
    1 + 0.5j,
    0.25 - 0.1j
])

a_freqz_complex = np.array([
    1,
    -0.3 + 0.2j
])

# SciPy returns (w, h), whereas MATLAB returns [H, W].
W_complex, H_complex = signal.freqz(
    b_freqz_complex,
    a_freqz_complex,
    worN=32
)

# Match MATLAB's column-vector output orientation.
H_complex = H_complex.reshape(-1, 1)
W_complex = W_complex.reshape(-1, 1)

print("\nFREQZ / complex coefficients")
print(H_complex[0:5])
print(H_complex.shape)
print(W_complex.shape)


print("\nBENCHMARK 5 COMPLETE")