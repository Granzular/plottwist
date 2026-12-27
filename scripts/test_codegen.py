"""End-to-end tests for the first native Python generation slice."""
from __future__ import annotations

from pathlib import Path
from contextlib import redirect_stdout
from io import StringIO
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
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
    assert "scipy" in code and "_pt_compat_colon" in code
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
    assert np.array_equal(matlab_compat.size(np.zeros(5)), [[1, 5]])
    assert np.array_equal(matlab_compat.size(3), [[1, 1]])
    assert np.array_equal(matlab_compat.max([[1, 8], [4, 2]]), [[4, 8]])
    assert np.array_equal(matlab_compat.all([[1, 1], [1, 0]]), [[True, False]])
    assert matlab_compat.nextpow2(9) == 4
    impulse, samples = matlab_compat.impz([1.0], [1.0, -0.5], 8)
    assert np.array_equal(samples, np.arange(8).reshape(-1, 1))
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


    # MATLAB concatenation must join blocks, not nest them as extra dimensions.
    concat_code, _ = compile_source("""
a = [1 2];
b = [3 4];
horizontal = [a b];
vertical = [a; b];
mixed = [a 5 6];
""")
    concat_namespace = {}
    exec(compile(concat_code, "<matlab-concatenation>", "exec"), concat_namespace)
    assert np.array_equal(concat_namespace["horizontal"], [[1, 2, 3, 4]])
    assert np.array_equal(concat_namespace["vertical"], [[1, 2], [3, 4]])
    assert np.array_equal(concat_namespace["mixed"], [[1, 2, 5, 6]])

    # Single-output assignment receives MATLAB's first output, not a tuple.
    single_output_code, _ = compile_source("""
b = butter(2, 0.2);
H = freqz([1], [1], 8);
z = tf2zp([1, 0], [1, -0.5]);
""")
    single_output_namespace = {}
    exec(compile(single_output_code, "<matlab-single-output>", "exec"), single_output_namespace)
    assert isinstance(single_output_namespace["b"], np.ndarray)
    assert single_output_namespace["b"].ndim == 2
    assert single_output_namespace["H"].shape == (8, 1)
    assert isinstance(single_output_namespace["z"], np.ndarray)

    # Multi-index reads preserve MATLAB row/column dimensions.
    matrix = np.array([[1, 2], [3, 4]])
    assert matlab_compat.index(matrix, (1, slice(None))).shape == (1, 2)
    assert matlab_compat.index(matrix, (slice(None), 2)).shape == (2, 1)
    assert np.array_equal(matlab_compat.index(matrix, (np.array([[1], [2]]),)), [[1], [3]])
    assert np.array_equal(matlab_compat.index(matrix, ([1, 2],)), [[1, 3]])
    assert np.array_equal(
        matlab_compat.index(np.array([[1], [2], [3]]), (np.array([False, True, True]),)),
        [[2], [3]],
    )
    assert np.array_equal(
        matlab_compat.index(matrix, (slice(None),)),
        [[1], [3], [2], [4]],
    )

    # Fractional numeric indices are rejected, never silently truncated.
    try:
        matlab_compat.index(np.array([[10, 20, 30]]), (1.9,))
    except IndexError:
        pass
    else:
        raise AssertionError("Fractional MATLAB indices must be rejected.")

    # Indexed assignment normalizes replacement orientation and supports deletion.
    assert np.array_equal(
        matlab_compat.set_index(matrix, (slice(None), 1), np.array([[9], [8]])),
        [[9, 2], [8, 4]],
    )
    assert np.array_equal(
        matlab_compat.set_index(np.array([[1, 2]]), (1,), np.empty((0, 0))),
        [[2]],
    )
    assert np.array_equal(
        matlab_compat.set_index(matrix, (slice(None), 1), np.empty((0, 0))),
        [[2], [4]],
    )
    assert np.array_equal(
        matlab_compat.set_index(matrix, (1, slice(None)), [[9, 8]]),
        [[9, 8], [3, 4]],
    )
    assert matlab_compat.set_index(
        matrix, (np.array([[1], [2]]), slice(None)), np.empty((0, 0))
    ).shape == (0, 2)
    try:
        matlab_compat.set_index(matrix, (slice(None), 1), np.array([[9, 8]]))
    except ValueError:
        pass
    else:
        raise AssertionError("Indexed assignment must preserve row/column replacement orientation.")
    try:
        matlab_compat.index(np.zeros((2, 2, 2)), (1, 1, 1))
    except ValueError:
        pass
    else:
        raise AssertionError("Unsupported N-D indexing must be rejected.")
    try:
        matlab_compat.index(matrix, (np.array([[1, 2], [3, 4]]), slice(None)))
    except ValueError:
        pass
    else:
        raise AssertionError("Matrix-valued subscripts must be rejected.")

    # MATLAB constants, escaped quotes, char arrays and contextual end.
    literals_code, _ = compile_source('''
truth = true;
falsehood = false;
missing = NaN;
infinity = Inf;
escaped = 'it''s';
double_escaped = "say ""hi""";
chars = ['ab'; 'cd'];
x = [10 20 30 40];
last = x(end*1);
''')
    literals_namespace = {}
    exec(compile(literals_code, "<matlab-literals>", "exec"), literals_namespace)
    assert literals_namespace["truth"] is True
    assert literals_namespace["falsehood"] is False
    assert np.isnan(literals_namespace["missing"])
    assert np.isinf(literals_namespace["infinity"])
    assert "".join(literals_namespace["escaped"].ravel(order="F").tolist()) == "it's"
    assert literals_namespace["escaped"].shape == (1, 4)
    assert literals_namespace["double_escaped"] == 'say "hi"'
    assert literals_namespace["chars"].shape == (2, 2)
    assert literals_namespace["chars"].tolist() == [["a", "b"], ["c", "d"]]
    assert literals_namespace["last"] == 40

    try:
        compile_source("x = end;")
    except AssertionError as error:
        assert "end" in str(error).lower()
    else:
        raise AssertionError("Bare MATLAB end must fail translation.")

    # DSP option order, NaN handling, two-input max and empty-range length.
    high_b, high_a = matlab_compat.butter(2, 100, "high", "s")
    expected_b, expected_a = __import__("scipy").signal.butter(
        2, 100, btype="highpass", analog=True
    )
    assert np.allclose(high_b.ravel(), expected_b)
    assert np.allclose(high_a.ravel(), expected_a)
    assert np.array_equal(matlab_compat.max([[1, np.nan, 3]]), [[3]])
    assert np.array_equal(matlab_compat.max([[1, 5]], [[3, 2]]), [[3, 5]])
    assert matlab_compat.length(matlab_compat.colon(5, 1, 1)) == 0
    assert matlab_compat.max(np.empty((1, 0))).shape == (1, 0)

    # Rectangular matrix division uses least-squares semantics; fractional powers work.
    solution = matlab_compat.mldivide(
        [[1, 0], [0, 1], [1, 1]], [[1], [2], [3]]
    )
    assert np.allclose(solution, [[1], [2]])
    assert np.allclose(
        matlab_compat.mpower([[4, 0], [0, 9]], 0.5),
        [[2, 0], [0, 3]],
    )
    assert np.allclose(
        matlab_compat.mrdivide([[1, 2]], [[1, 0], [0, 1], [1, 1]]),
        [[0, 1, 1]],
    )
    complex_right = matlab_compat.mrdivide(
        [[1 + 1j, 2]], [[1 + 1j, 0], [0, 1]]
    )
    assert np.allclose(complex_right @ np.array([[1 + 1j, 0], [0, 1]]), [[1 + 1j, 2]])

    # Graphics property/value pairs are not mistaken for line-style strings.
    assert matlab_compat._plot_kwargs(("Color", "r")) == {"color": "r"}
    assert matlab_compat._plot_kwargs(("LineWidth", 2)) == {"linewidth": 2.0}
    assert matlab_compat.string(np.array(list("hello"), ndmin=2)) == "hello"
    assert matlab_compat._plot_kwargs((np.array(list("r--"), ndmin=2),)) == {
        "color": "r", "linestyle": "--"
    }

    output = StringIO()
    with redirect_stdout(output):
        written = matlab_compat.fprintf(r"value=%d\nrate=100%%", 7)
    assert output.getvalue() == "value=7\nrate=100%"
    assert written == len("value=7\nrate=100%")
    output = StringIO()
    with redirect_stdout(output):
        matlab_compat.fprintf(
            np.array(list("label=%s"), ndmin=2),
            np.array(list("DSP"), ndmin=2),
        )
    assert output.getvalue() == "label=DSP"



    # Translate and execute the complete repository DSP integration benchmark.
    benchmark4_source = (ROOT / "docs" / "benchmark4.m").read_text(encoding="utf-8")
    benchmark4_code, _ = compile_source(benchmark4_source)
    assert "_mt." not in benchmark4_code
    assert "core.transpiler" not in benchmark4_code
    assert "import numpy as _pt_numpy" in benchmark4_code
    assert "from scipy import signal as _pt_signal" in benchmark4_code
    assert "import matplotlib.pyplot as _pt_pyplot" in benchmark4_code
    plt.close("all")
    benchmark4_namespace = {}
    exec(compile(benchmark4_code, "<benchmark4-native>", "exec"), benchmark4_namespace)
    assert benchmark4_namespace["t"].shape == (1, 4000)
    assert benchmark4_namespace["x"].shape == (1, 4000)
    assert benchmark4_namespace["y"].shape == (1, 4000)
    assert benchmark4_namespace["impulse_response"].shape == (64, 1)
    assert benchmark4_namespace["impulse_samples"].shape == (64, 1)
    assert benchmark4_namespace["H"].shape == (2048, 1)
    assert benchmark4_namespace["f"].shape == (2048, 1)
    assert benchmark4_namespace["P1_x"].shape == (1, 2049)
    assert benchmark4_namespace["P1_y"].shape == (1, 2049)
    assert bool(benchmark4_namespace["is_stable"].item())
    assert np.allclose(
        benchmark4_namespace["bz"], benchmark4_namespace["b_ref"],
        rtol=1e-8, atol=1e-10,
    )
    assert np.allclose(
        benchmark4_namespace["az"], benchmark4_namespace["a_ref"],
        rtol=1e-8, atol=1e-10,
    )
    assert len(plt.get_fignums()) == 5
    for variable in (
        "x", "y", "x_signal", "x_noise1", "x_noise2", "noise",
        "impulse_response", "H", "f", "P1_x", "P1_y",
    ):
        assert np.isfinite(benchmark4_namespace[variable]).all(), variable
    plt.close("all")
    print("PASS: complete native Benchmark 4 translation, standalone generation and execution")

    print("PASS: MATLAB concatenation, output arity, indexing and literal semantics")
    print("PASS: DSP options, reductions, empty ranges, linear algebra and graphics properties")




if __name__ == "__main__":
    main()
