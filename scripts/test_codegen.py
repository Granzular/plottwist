"""End-to-end tests for the first native Python generation slice."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from miss_hit_poc import assert_parses
from core.transpiler.miss_hit_adapter import MissHitAdapter
from core.transpiler.codegen import generate_python
from core.transpiler import matlab_compat


def compile_source(source: str):
    tree, _ = assert_parses(source, "codegen_fixture.m")
    script = MissHitAdapter().adapt(tree, "codegen_fixture.m")
    from core.transpiler.semantic import analyze_script
    analysis = analyze_script(script)
    result = generate_python(analysis)
    assert result.success, result.error
    return result.python_code, analysis


def main() -> None:
    source = """
fs = 1000;
T = 1;
t = 0:1/fs:T-1/fs;
f0 = 5;
A = 2;
x = A*cos(2*pi*f0*t);
[b, a] = butter(4, 100/(fs/2));
y = filter(b, a, x);
[H, f] = freqz(b, a, 256, fs);
X = fft(x);
z = ifft(X);
"""
    code, analysis = compile_source(source)
    namespace = {}
    exec(compile(code, "<generated-matlab>", "exec"), namespace)
    assert np.asarray(namespace["t"]).shape == (1, 1000)
    assert np.asarray(namespace["x"]).shape == (1, 1000)
    assert np.asarray(namespace["y"]).shape == (1, 1000)
    assert np.asarray(namespace["H"]).shape == (256, 1)
    assert np.asarray(namespace["f"]).shape == (256, 1)
    assert np.allclose(namespace["z"], namespace["x"], atol=1e-10)
    assert np.isfinite(namespace["y"]).all()
    routine_adaptation_codes = {
        "MATLAB_INDEX_BASE_ADJUSTMENT",
        "MATLAB_RANGE_INCLUSIVE_ENDPOINT",
        "MATLAB_OPERATOR_MATRIX_MULTIPLICATION",
        "MATLAB_OPERATOR_CONJUGATE_TRANSPOSE",
    }
    warning_codes = {item.code for item in analysis.warnings}
    assert not (warning_codes & routine_adaptation_codes), warning_codes
    assert "scipy" in code and "np.arange(" in code
    assert "_mt." not in code
    assert "_pt_compat_" not in code
    assert "signal.freqz" in code and "signal.lfilter" in code
    print("PASS: MATLAB DSP fixture generated valid executable Python")
    print("PASS: inclusive range, Butterworth design, filtering and frequency response")
    print("PASS: FFT/IFFT round-trip numerical check")

    benchmark_slice = """
fs = 2000;
fc = 120;
[bz, az] = butter(5, fc/(fs/2), 'low');
[z, p, k] = tf2zp(bz, az);
[impulse_response, impulse_samples] = impz(bz, az, 64);
N = length(impulse_samples);
nfft = 2^nextpow2(N);
Omega = 2*pi*fc/fs;
magnitude = abs(fft(impulse_response, nfft));
peak_pole = max(abs(p));
is_stable = all(abs(p) < 1);
"""
    benchmark_code, _ = compile_source(benchmark_slice)
    benchmark_namespace = {}
    exec(compile(benchmark_code, "<benchmark4-numeric-slice>", "exec"), benchmark_namespace)
    assert len(benchmark_namespace["z"]) == 5
    assert len(benchmark_namespace["p"]) == 5
    assert benchmark_namespace["N"] == 64
    assert benchmark_namespace["nfft"] == 64
    assert np.asarray(benchmark_namespace["is_stable"]).item() is True
    assert np.isfinite(benchmark_namespace["magnitude"]).all()
    print("PASS: Benchmark 4 Butterworth, pole-zero, impulse and FFT numeric slice")
    print("PASS: routine semantic adaptations remain warning-free alongside generated code")

    # Scalar and matrix multiplication/power helpers are tested independently.
    assert matlab_compat.mtimes(2, 3) == 6
    assert np.array_equal(matlab_compat.mtimes([[1, 2]], [[3], [4]]), [[11]])
    assert matlab_compat.mpower([[1, 1], [0, 1]], 2).tolist() == [[1, 2], [0, 1]]
    assert np.allclose(matlab_compat.colon(0, 0.1, 0.3), [[0, 0.1, 0.2, 0.3]])
    assert matlab_compat.length(np.zeros((3, 5))) == 5
    assert matlab_compat.size(np.zeros((3, 5)), 2) == 5
    assert matlab_compat.size(np.zeros(5)) == (1, 5)
    assert matlab_compat.size(3) == (1, 1)
    assert np.array_equal(matlab_compat.max([[1, 8], [4, 2]]), [[4, 8]])
    assert np.array_equal(matlab_compat.all([[1, 1], [1, 0]]), [[True, False]])
    assert matlab_compat.nextpow2(9) == 4
    impulse, samples = matlab_compat.impz([1.0], [1.0, -0.5], 8)
    assert np.array_equal(samples, np.arange(8).reshape(1, -1))
    assert np.allclose(impulse, (0.5 ** np.arange(8)).reshape(-1, 1))
    print("PASS: MATLAB compatibility helpers for colon, dimensions, powers and impulse response")

    indexing = """
x = [10 20 30 40];
first = x(1);
middle = x(2:3);
whole = x(:);
x(2) = 99;
"""
    index_code, _ = compile_source(indexing)
    index_namespace = {}
    exec(compile(index_code, "<matlab-indexing>", "exec"), index_namespace)
    assert index_namespace["first"] == 10
    assert np.array_equal(index_namespace["middle"], [[20, 30]])
    assert np.array_equal(index_namespace["whole"], [[10], [20], [30], [40]])
    assert np.array_equal(index_namespace["x"], [[10, 99, 30, 40]])
    print("PASS: 1-based scalar, range and colon indexing plus indexed assignment")

    contextual_end = """
x = [10 20 30 40];
y = x(2:end-1);
x(2:end-1) = 99;
"""
    end_code, _ = compile_source(contextual_end)
    end_namespace = {}
    exec(compile(end_code, "<matlab-contextual-end>", "exec"), end_namespace)
    assert np.array_equal(end_namespace["y"], [[20, 30]])
    assert np.array_equal(end_namespace["x"], [[10, 99, 99, 40]])
    assert matlab_compat.end_index(np.zeros((3, 4, 5)), 2, 2) == 20
    assert matlab_compat.end_index(np.zeros((3, 4, 5)), 2, 3) == 4
    print("PASS: contextual end indexing in ranges and indexed assignment")

    # MATLAB distinguishes row and column vectors. NumPy's 1-D transpose
    # does not; the compatibility layer must preserve the MATLAB distinction.
    row = np.array([[1, 2, 3]])
    column = matlab_compat.transpose(row)
    assert column.shape == (3, 1)
    assert matlab_compat.transpose(column).shape == (1, 3)
    assert matlab_compat.ctranspose(np.array([1 + 2j])).shape == (1, 1)
    try:
        matlab_compat.index(row, (0,))
    except IndexError:
        pass
    else:
        raise AssertionError("MATLAB index zero must be rejected")
    print("PASS: row/column orientation, transpose and one-based bounds")

    loop_code, _ = compile_source("total = 0; for k = 1:3\n total = total + k;\nend")
    loop_namespace = {}
    exec(compile(loop_code, "<matlab-for-loop>", "exec"), loop_namespace)
    assert loop_namespace["total"] == 6
    mask = np.array([True, False, True])
    assert np.array_equal(matlab_compat.index(row, (mask,)), [[1, 3]])
    assert np.array_equal(
        matlab_compat.set_index(row, (mask,), 9), [[9, 2, 9]]
    )
    try:
        matlab_compat.set_index(row, (4,), 7)
    except IndexError:
        pass
    else:
        raise AssertionError("Out-of-bounds MATLAB assignment must be rejected")
    print("PASS: colon loop iteration, logical indexing and assignment bounds")



    native_source = """
rng(42, 'twister');
v = [1 2 3];
dims = size(v);
n1 = randn(dims);
rng(42, 'twister');
n2 = randn(dims);
A = [1 2; 3 5];
B = [2 1; 1 3];
product = mtimes(A, B);
power = mpower(A, 2);
right = A / B;
left = A \\ B;
plain_transpose = transpose(A);
conjugate_transpose = ctranspose(A);
largest_dimension = length(v);
power_of_two = nextpow2(9);
column_maximum = max(A);
all_true = all([1 1 1]);
label = string(5);
[bd, ad] = bilinear([1 1], [1 2 1], 1000);
fprintf('native=%d', 5);
"""
    native_code, _ = compile_source(native_source)
    native_namespace = {}
    exec(compile(native_code, "<native-semantic-lowering>", "exec"), native_namespace)
    assert np.array_equal(native_namespace["n1"], native_namespace["n2"])
    assert native_namespace["n1"].shape == (1, 3)
    assert np.array_equal(native_namespace["product"], np.matmul([[1, 2], [3, 5]], [[2, 1], [1, 3]]))
    assert np.array_equal(native_namespace["power"], np.linalg.matrix_power([[1, 2], [3, 5]], 2))
    assert np.allclose(native_namespace["right"], np.linalg.solve(np.array([[2, 1], [1, 3]]).T, np.array([[1, 2], [3, 5]]).T).T)
    assert np.allclose(native_namespace["left"], np.linalg.lstsq(np.array([[1, 2], [3, 5]]), np.array([[2, 1], [1, 3]]), rcond=None)[0])
    assert native_namespace["plain_transpose"].shape == (2, 2)
    assert native_namespace["conjugate_transpose"].shape == (2, 2)
    assert native_namespace["largest_dimension"] == 3
    assert native_namespace["power_of_two"] == 4
    assert np.array_equal(native_namespace["column_maximum"], [[3, 5]])
    assert bool(np.asarray(native_namespace["all_true"]).item())
    assert native_namespace["label"] == "5"
    assert np.isfinite(native_namespace["bd"]).all()
    assert np.isfinite(native_namespace["ad"]).all()
    assert "_pt_compat_" not in native_code and "_mt." not in native_code
    print("PASS: native matrix, dimension, reduction, transpose and RNG lowering")

    graphics_source = """
figure();
subplot(2, 1, 1);
plot([0 1 2], [0 1 0], 'r-', 'LineWidth', 2);
grid('on');
title('Native plot');
xlabel('Time');
ylabel('Amplitude');
xline(1);
xlim([0 2]);
subplot(2, 1, 2);
stem([0 1 2], [0 1 0]);
zplane([1 -0.5], [1 -0.2]);
close('all');
"""
    graphics_code, _ = compile_source(graphics_source)
    graphics_namespace = {}
    exec(compile(graphics_code, "<native-graphics-lowering>", "exec"), graphics_namespace)
    assert "matplotlib.pyplot" in graphics_code
    assert "_pt_compat_" not in graphics_code and "_mt." not in graphics_code
    print("PASS: native Matplotlib lowering for plotting and pole-zero graphics")



if __name__ == "__main__":
    main()
