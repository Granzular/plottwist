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
    assert "scipy" in code and ("np.arange(" in code or "np.array(" in code)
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

    indexing = """
x = [10 20 30 40];
first = x(1);
middle = x(2:3);
whole = x(:);
x(2) = 99;
row = [1 2 3];
column = row.';
row_again = column.';
mask = [true false true];
selected = row(mask);
row(mask) = 9;
"""
    index_code, _ = compile_source(indexing)
    index_namespace = {}
    exec(compile(index_code, "<matlab-indexing>", "exec"), index_namespace)
    assert index_namespace["first"] == 10
    assert np.array_equal(index_namespace["middle"], [[20, 30]])
    assert np.array_equal(index_namespace["whole"], [[10], [20], [30], [40]])
    assert np.array_equal(index_namespace["x"], [[10, 99, 30, 40]])
    assert index_namespace["column"].shape == (3, 1)
    assert index_namespace["row_again"].shape == (1, 3)
    assert np.array_equal(index_namespace["selected"], [[1, 3]])
    assert np.array_equal(index_namespace["row"], [[9, 2, 9]])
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
    print("PASS: contextual end indexing in ranges and indexed assignment")

    loop_code, _ = compile_source("total = 0; for k = 1:3\n total = total + k;\nend")
    loop_namespace = {}
    exec(compile(loop_code, "<matlab-for-loop>", "exec"), loop_namespace)
    assert loop_namespace["total"] == 6
    invalid_index_code, _ = compile_source("x = [1 2 3]; y = x(0);")
    try:
        exec(compile(invalid_index_code, "<matlab-invalid-index>", "exec"), {})
    except IndexError:
        pass
    else:
        raise AssertionError("Generated MATLAB index zero must be rejected")
    print("PASS: colon loops, logical indexing, orientation and native index bounds")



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
right_scalar = A \\ 2;
left_scalar = 2 / B;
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
    assert np.allclose(native_namespace["right_scalar"], np.linalg.inv(np.array([[1, 2], [3, 5]])) * 2)
    assert np.allclose(native_namespace["left_scalar"], 2 * np.linalg.inv(np.array([[2, 1], [1, 3]])))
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



def extended_function_contracts() -> None:
    source = """
A = [1 2; 3 4];
v = [1 2 3];
dim_beyond = size(A, 3);
dim_first = size(A, 1);
full_size = size(A);
largest = length(A);
sample_count = length(v);
first_element = v(1);
indexed_scaled = A / first_element;
expression_scaled = A / (sample_count + 1);
vector_scaled = v / sample_count;
direct_scaled = v / length(v);
fft_values = fft(v, 8);
normalized_fft = fft_values / sample_count;
power_size = 2^nextpow2(sample_count);
row_maximum = max(v);
elementwise_maximum = max(A, 2);
row_all = all(v);
matrix_all_beyond = all(A, 3);
column_all = all(A, 2);
powers = nextpow2([0 1 2 4 9]);
scalar_fft = fft(5);
scalar_filter = filter([2], [4], 3);
randn_vector = randn([3]);
randn_matrix = randn([2 3]);
randn_square = randn(2);
randn_noarg = randn();
[ba, aa] = butter(2, 100, 'low', 's');
[ba3, aa3] = butter(2, 100, 's');
[response, frequencies] = freqz([1 1], [1 -0.5], 16, 1000);
[zeros_out, poles_out, gain_out] = tf2zp([1 1], [1 -0.5]);
[impulse, samples] = impz([1], [1 -0.5], 8);
[bd, ad] = bilinear([1 1], [1 2 1], 1000);
rng(42, 'twister');
plot(v);
stem(v);
xline(1, 'r--', 'cutoff');
xlim('auto');
xlim('tight');
figure('Name', 'Function contract');
subplot(1, 1, 1);
title('Function contracts');
xlabel('x');
ylabel('y');
grid();
close('all');
grid('off');
"""
    code, _ = compile_source(source)
    namespace = {}
    exec(compile(code, "<extended-native-function-contracts>", "exec"), namespace)

    assert namespace["dim_beyond"] == 1
    assert namespace["dim_first"] == 2
    assert tuple(namespace["full_size"]) == (2, 2)
    assert namespace["largest"] == 2
    assert namespace["sample_count"] == 3
    assert namespace["first_element"] == 1
    assert np.allclose(namespace["indexed_scaled"], namespace["A"])
    assert np.allclose(namespace["expression_scaled"], namespace["A"] / 4)
    assert np.allclose(namespace["vector_scaled"], [[1 / 3, 2 / 3, 1]])
    assert np.allclose(namespace["direct_scaled"], [[1 / 3, 2 / 3, 1]])
    assert np.allclose(namespace["normalized_fft"], np.fft.fft([[1, 2, 3]], n=8, axis=1) / 3)
    assert namespace["power_size"] == 4
    assert "np.linalg.solve(" not in code
    assert np.array_equal(namespace["row_maximum"], [[3]])
    assert np.array_equal(namespace["elementwise_maximum"], [[2, 2], [3, 4]])
    assert np.asarray(namespace["row_all"]).shape == (1, 1)
    assert bool(np.asarray(namespace["row_all"]).item())
    assert np.array_equal(namespace["matrix_all_beyond"], np.asarray([[True, True], [True, True]]))
    assert np.array_equal(namespace["column_all"], [[True], [True]])
    assert np.array_equal(namespace["powers"], [[0, 0, 1, 2, 4]])
    assert namespace["scalar_fft"] == 5
    assert namespace["scalar_filter"] == 1.5
    assert namespace["randn_vector"].shape == (3, 3)
    assert namespace["randn_matrix"].shape == (2, 3)
    assert namespace["randn_square"].shape == (2, 2)
    assert np.ndim(namespace["randn_noarg"]) == 0
    assert namespace["impulse"].shape == (8, 1)
    assert namespace["samples"].shape == (1, 8)
    assert namespace["response"].shape == (16, 1)
    assert namespace["frequencies"].shape == (16, 1)
    assert np.isfinite(namespace["ba"]).all() and np.isfinite(namespace["aa"]).all()
    assert np.isfinite(namespace["ba3"]).all() and np.isfinite(namespace["aa3"]).all()
    assert np.isfinite(namespace["bd"]).all() and np.isfinite(namespace["ad"]).all()
    assert np.isfinite(namespace["zeros_out"]).all()
    assert np.isfinite(namespace["poles_out"]).all()
    assert np.asarray(namespace["gain_out"]).shape == (1, 1)
    assert "plt.axvline" in code and "cutoff" in code
    assert "np.random.seed(42)" in code
    assert code.count("signal.freqz(") == 1
    assert code.count("signal.tf2zpk(") == 1
    assert code.count("signal.bilinear(") == 1

    # Unsupported argument forms must fail during translation, not fall
    # through to a superficially plausible but semantically wrong library call.
    for unsupported in (
        "x = [1 2]; y = filter([1], [1], x, 0);",
        "x = [1 2]; [h, w] = freqz([1], [1], 8, 1000, 'whole');",
        "[b, a] = bilinear([1], [1], 1000, 2);",
        "x = nextpow2([1 2], 3);",
    ):
        tree, _ = assert_parses(unsupported, "unsupported_function_form.m")
        script = MissHitAdapter().adapt(tree, "unsupported_function_form.m")
        from core.transpiler.semantic import analyze_script
        result = generate_python(analyze_script(script))
        assert not result.success, unsupported

    print("PASS: array/reduction dimensions, vector nextpow2 and MATLAB scalar DSP cases")
    print("PASS: randn dimension-vector semantics and single-evaluation DSP tuple results")
    print("PASS: Butterworth analog flag, pole-zero, impulse, bilinear and graphics forms")
    print("PASS: unsupported function argument forms fail closed")



def semantic_lowering_requirements() -> None:
    source = """
A = [1 0; 0 1; 1 1];
B = [1 2; 2 1; 3 3];
left = A \\ B;
left_call = mldivide(A, B);
product = A * [1; 2];
R = [1 2 3; 2 1 4];
S = [1 0 1; 0 1 1; 1 1 2; 2 1 3];
right = R / S;
right_call = mrdivide(R, S);
scalar = length(A);
scaled = A / scalar;
labels = string([true false]);
text_label = string('DSP');
scalar_power = mpower(2, 3);
fprintf('n=%d\\n', 5);
step = length([1 2]) / 20;
stop = length([1 2 3]) / 10;
values = 0:step:stop;
folded = (2 + 3) * 1;
reduced = (folded + 0) * 1;
"""
    code, analysis = compile_source(source)
    namespace = {}
    import io
    import contextlib
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        exec(compile(code, "<semantic-lowering-requirements>", "exec"), namespace)

    expected_left = np.linalg.lstsq(
        np.array([[1, 0], [0, 1], [1, 1]], dtype=float),
        np.array([[1, 2], [2, 1], [3, 3]], dtype=float),
        rcond=None,
    )[0]
    expected_right = np.linalg.lstsq(
        np.array([[1, 0, 1, 2], [0, 1, 1, 1], [1, 1, 2, 3]], dtype=float),
        np.array([[1, 2], [2, 1], [3, 4]], dtype=float),
        rcond=None,
    )[0].T
    assert np.allclose(namespace["left"], expected_left)
    assert np.allclose(namespace["left_call"], expected_left)
    assert np.allclose(namespace["product"], np.array([[1], [2], [3]]))
    assert np.allclose(namespace["right"], expected_right)
    assert np.allclose(namespace["right_call"], expected_right)
    assert np.allclose(namespace["scaled"], np.array([[1, 0], [0, 1], [1, 1]]) / 3)
    assert np.array_equal(namespace["labels"], np.array([["true", "false"]]))
    assert namespace["text_label"] == "DSP"
    assert namespace["scalar_power"] == 8
    assert stream.getvalue() == "n=5\n"
    assert np.allclose(namespace["values"], [[0, 0.1, 0.2, 0.3]])
    assert namespace["folded"] == 5 and namespace["reduced"] == 5
    assert any(fact.kind == "scalar" and fact.shape == (1, 1) for fact in analysis.operand_facts)
    assert any(fact.kind == "array" and fact.shape == (3, 2) for fact in analysis.operand_facts)
    assert any(getattr(fact.expression, "operator", None) == "*" and fact.shape == (3, 1) for fact in analysis.operand_facts)
    assert any(getattr(fact.expression, "operator", None) == "\\" and fact.shape == (2, 2) for fact in analysis.operand_facts)
    assert any(getattr(fact.expression, "operator", None) == "/" and fact.shape == (2, 4) for fact in analysis.operand_facts)
    assert "np.linalg.solve(" not in code
    assert "np.linalg.lstsq(" in code
    assert "print(" in code
    assert "import sys" not in code
    assert "folded = 5" in code and "reduced = folded" in code

    unresolved, _ = assert_parses("if true\n x = 1;\nelse\n x = [1 2];\nend\ny = x * 2;", "unresolved_operand.m")
    unresolved_script = MissHitAdapter().adapt(unresolved, "unresolved_operand.m")
    from core.transpiler.semantic import analyze_script
    unresolved_analysis = analyze_script(unresolved_script)
    unresolved_result = generate_python(unresolved_analysis)
    assert not unresolved_result.success
    assert any(item.code == "UNRESOLVED_MATRIX_OPERAND_KIND" for item in unresolved_result.diagnostics)

    invalid_index, _ = compile_source("x = [1 2 3]; y = x(1.5);")
    try:
        exec(compile(invalid_index, "<fractional-matlab-index>", "exec"), {})
    except IndexError:
        pass
    else:
        raise AssertionError("Fractional MATLAB indices must be rejected")

    print("PASS: semantic operand categories and known dimensions")
    print("PASS: rectangular matrix division and direct mrdivide/mldivide calls")
    print("PASS: string arrays, fprintf return count, runtime colon endpoint")
    print("PASS: generated Python AST structural simplification and index validation")



def compile_time_dsp_lowering() -> None:
    source = """
t = 0:0.25:1;
x = sin(t);
transformed = fft(x);
filtered = filter([1], [1], x);
[ba, aa] = butter(2, 0.2, 'low');
"""
    code, _ = compile_source(source)
    assert "np.fft.fft(x, axis=1)" in code
    assert "signal.lfilter(np.asarray" in code and ", axis=1)" in code
    assert "np.ndim(x)" not in code
    assert "next((i for i, n in enumerate(np.shape(x))" not in code
    assert "btype='lowpass'" in code
    assert "analog=False" in code
    assert "str('low').lower()" not in code
    assert "if str(" not in code
    scalar_code, _ = compile_source("""
scalar_fft = fft(5, 4);
scalar_all = all(1);
scalar_max = max(5);
mode = 'low';
[dynamic_b, dynamic_a] = butter(2, 0.2, mode, 's');
""")
    assert "np.fft.fft(np.asarray(5).reshape(1, 1), n=int(4), axis=1)" in scalar_code
    assert "np.asarray(1, dtype=bool).reshape(1, 1)" in scalar_code
    assert "np.asarray(5).reshape(1, 1)" in scalar_code
    assert "btype='lowpass'" in scalar_code
    assert "analog=True" in scalar_code
    assert "str(mode).lower()" not in scalar_code
    assert "str('s').lower()" not in scalar_code
    assert "if str(" not in scalar_code
    assert "np.fft.fft(np.asarray(5).reshape(1, 1), n=int(4), axis=1)" in scalar_code
    scalar_namespace = {}
    exec(compile(scalar_code, "<static-dsp-edge-cases>", "exec"), scalar_namespace)
    assert scalar_namespace["scalar_fft"].shape == (1, 4)
    assert scalar_namespace["scalar_all"].shape == (1, 1)
    assert scalar_namespace["scalar_max"].shape == (1, 1)
    assert np.isclose(scalar_namespace["scalar_fft"][0, 0], 5)
    print("PASS: scalar DSP shapes and statically known Butterworth analog flags")
    print("PASS: statically known FFT/filter axes and Butterworth options are lowered at compile time")

    known_shapes, _ = compile_source("""
A = randn(2, 3);
B = fft(A);
C = filter([1], [1], A);
D = unwrap(A);
E = all(A);
F = randn([4 5]);
G = fft(F);
H = randn(1, 6);
I = fft(H);
J = [1 2; 3 4];
dim = size(J, 2);
reduced = all(J, dim);
""")
    assert "B = np.fft.fft(A, axis=0)" in known_shapes
    assert "np.ndim(A)" not in known_shapes
    assert "next((i for i, n in enumerate(np.shape(A))" not in known_shapes
    assert "D = np.unwrap(A, axis=0)" in known_shapes
    assert "E = np.all(A, axis=0, keepdims=True)" in known_shapes
    assert "G = np.fft.fft(F, axis=0)" in known_shapes
    assert "I = np.fft.fft(H, axis=1)" in known_shapes
    assert "dim = 2" in known_shapes
    assert "lambda __pt_dim" not in known_shapes
    assert "reduced = np.all(J, axis=1, keepdims=True)" in known_shapes
    direct_size, _ = compile_source("""
J = [1 2; 3 4];
reduced = all(J, size(J, 2));
""")
    assert "reduced = np.all(J, axis=1, keepdims=True)" in direct_size
    assert "lambda __pt_dim" not in direct_size

    merged_constants, _ = compile_source("""
if true
    mode = 'low';
else
    mode = 'low';
end
[b, a] = butter(2, 0.2, mode);
""")
    assert "btype='lowpass'" in merged_constants
    assert "str(mode).lower()" not in merged_constants

    dynamic_values, _ = compile_source("""
if true
    mode = 'low';
else
    mode = 'high';
end
[b, a] = butter(2, 0.2, mode);
""")
    assert "str(mode).lower()" in dynamic_values

    genuinely_dynamic, _ = compile_source("""
if true
    x = 5;
else
    x = [1 2 3];
end
y = fft(x);
""")
    assert "np.ndim(x)" in genuinely_dynamic

    category_known_shape_dynamic, _ = compile_source("""
n = randn();
x = randn(n, 3);
y = fft(x);
""")
    assert "np.ndim(x)" not in category_known_shape_dynamic
    assert "next((i for i, n in enumerate(np.shape(x))" in category_known_shape_dynamic
    print("PASS: randn literal dimensions, compile-time size folding and branch fact intersection")
    print("PASS: runtime dispatch remains only for genuinely unresolved value categories or dimensions")


if __name__ == "__main__":
    main()
    extended_function_contracts()
    semantic_lowering_requirements()
    compile_time_dsp_lowering()
